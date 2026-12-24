    /// Single owner: begin + run + end in one call (startup, tests).
    pub fn build(
        &mut self,
        view: &View,
        tris: &[V],
        snapshot: u32,
        scope: Scope,
        plan: &Plan,
        policy: &Policy,
        guard: &dyn Guard,
    ) -> Outcome {
        let mut job = match self.begin(view, tris, snapshot, scope, plan, guard) {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(&mut job, tris, plan, policy, guard, &mut |mid, pages, pool| {
            let _ = self.publish_from(pool, mid, pages, job_view(mid, view), snapshot);
        });
        self.end(job, r, guard)
    }

    /// Shared owner: the frame thread keeps calling `acquire`/`complete` on
    /// the same Mutex while this runs; the lock is held only in `begin`, the
    /// optional intermediate publish and `end`, never during rasterisation.
    pub fn build_shared(
        cell: &Mutex<Self>,
        view: &View,
        tris: &[V],
        snapshot: u32,
        scope: Scope,
        plan: &Plan,
        policy: &Policy,
        guard: &dyn Guard,
    ) -> Outcome {
        let begun = cell.lock().unwrap().begin(view, tris, snapshot, scope, plan, guard);
        let mut job = match begun {
            Ok(j) => j,
            Err(o) => return o,
        };
        let r = Job::run(&mut job, tris, plan, policy, guard, &mut |mid, pages, pool| {
            let mut s = cell.lock().unwrap();
            let _ = s.publish_from(pool, mid, pages, *view, snapshot);
            s.flush_deferred();
        });
        cell.lock().unwrap().end(job, r, guard)
    }

    /// Short critical section: validate, fork/new the private DIR, plan
    /// strips, invalidate them, bin casters, and check out POOL + scratch.
    pub fn begin(
        &mut self,
        view: &View,
        tris: &[V],
        snapshot: u32,
        scope: Scope,
        plan: &Plan,
        guard: &dyn Guard,
    ) -> Result<Job, Outcome> {
        self.reclaim();
        if self.pool.is_none() {
            // One job per profile: cancel the old ticket and await its `end`.
            return Err(Outcome::Busy);
        }
        self.drop_pending();
        let [w, h] = view.grid;
        if plan.strip_rows == 0
            || plan.strip_rows % PAGE_SIDE != 0
            || w == 0
            || h == 0
            || w % PAGE_SIDE != 0
            || h % PAGE_SIDE != 0
        {
            return Err(Outcome::Rejected(Fault::Grid));
        }
        if tris.is_empty() || tris.len() % 3 != 0 {
            return Err(Outcome::Rejected(Fault::Size));
        }
        if !guard.live() {
            return Err(Outcome::Cancelled);
        }
        let epoch = self.next_epoch;
        self.next_epoch = self.next_epoch.wrapping_add(1).max(1);
        let (cw, ch) = (w / PAGE_SIDE, h / PAGE_SIDE);
        // Incremental only for the same projection with a live CPU copy;
        // anything else (new sun, grid, first build) rebuilds every strip.
        let incremental = matches!(scope, Scope::Coarse(_))
            && self.cpu_dir.is_some()
            && self.live_view.is_some_and(|v| same_view(&v, view));
        let dir = match (&self.cpu_dir, incremental) {
            (Some(d), true) => d.fork(snapshot, epoch),
            _ => DirBuf::new(view, snapshot, epoch, self.page_cap, self.flags),
        };
        let mut dir = dir.map_err(Outcome::Rejected)?;
        let strips = match (&scope, incremental) {
            (Scope::Coarse(ids), true) => {
                dirty_strips(ids, cw, ch, plan.strip_rows).ok_or(Outcome::Rejected(Fault::Grid))?
            }
            _ => (0..h)
                .step_by(plan.strip_rows as usize)
                .map(|y| Rect { x0: 0, y0: y, x1: w, y1: (y + plan.strip_rows).min(h) })
                .collect(),
        };
        let strips = prioritise(strips, plan.focus_row);
        // The build's own ticket, fixed before any worker starts (S3 checks it).
        let ticket = dir.ticket();
        // index_strip only accepts UNKNOWN targets: clear every rebuilt rect.
        // `retired` is advisory: the reference scan in `publish` decides.
        let mut dirty = Dirty::default();
        for r in &strips {
            layout::invalidate(&mut dir, *r, &mut dirty.retired);
        }
        let mut scratch = std::mem::take(&mut self.scratch);
        if !strips.is_empty() {
            bin(&mut scratch, view, tris, plan).map_err(|f| {
                self.scratch = std::mem::take(&mut scratch);
                Outcome::Rejected(f)
            })?;
        }
        let pool = self.pool.take().expect("checked above");
        Ok(Job { dir, pool, scratch, strips, ticket, snapshot, view: *view, dirty, faulted: 0 })
    }

    /// Short critical section: check POOL + scratch back in, then publish
    /// (or park as Pending) or discard the private candidate.
    pub fn end(&mut self, job: Job, r: Result<(), Outcome>, guard: &dyn Guard) -> Outcome {
        let Job { mut dir, pool, scratch, strips, snapshot, view, dirty, faulted, .. } = job;
        self.pool = Some(pool);
        self.flush_deferred();
        self.scratch = scratch;
        self.stats.scratch_bytes = self.stats.scratch_bytes.max(self.scratch.bytes());
        self.reclaim();
        let r = if r.is_ok() && !guard.live() { Err(Outcome::Cancelled) } else { r };
        if let Err(o) = r {
            // Private candidate: release unreferenced slots, live untouched.
            self.drop_unreferenced(&dirty.pages);
            self.stats.cancelled += 1;
            return o;
        }
        dir.seal_header();
        self.finish(dir, dirty.pages, view, snapshot, strips.len(), faulted)
    }

    /// `snapshot` is the caller's AS generation, never the header's own word.
    fn finish(
        &mut self,
        dir: DirBuf,
        written: Vec<u32>,
        view: View,
        snapshot: u32,
        strips: usize,
        faulted: usize,
    ) -> Outcome {
        let words = self.page_cap as usize * layout::PAGE_WORDS;
        if let Err(f) = DirBuf::validate(&dir.words, words, view.s, snapshot) {
            self.drop_unreferenced(&written);
            return Outcome::Rejected(f);
        }
        let before = self.stats.uploaded_bytes;
        match self.publish(&dir, &written, view, snapshot) {
            Ok(gen) => {
                self.drop_unreferenced(&written);
                let bytes = self.stats.uploaded_bytes - before;
                Outcome::Published { gen, strips, faulted, pages: written.len(), bytes }
            }
            Err(()) => {
                self.pending = Some(Candidate { dir, written, view, snapshot, strips });
                Outcome::Pending { strips }
            }
        }
    }
}

fn job_view(_: &DirBuf, v: &View) -> View {
    *v
}

/// A private build. Owns the POOL mirror and scratch between `begin` and
/// `end`; nothing in it is GPU-visible until `end`/intermediate publish.
pub struct Job {
    dir: DirBuf,
    pool: PoolBuf,
    scratch: Scratch,
    strips: Vec<Rect>,
    ticket: Ticket,
    snapshot: u32,
    view: View,
    dirty: Dirty,
    faulted: usize,
}

type Planes = (Vec<f32>, Vec<f32>);
type Msg = (usize, Result<[u64; 2], Fault>, Planes);

impl Job {
    /// No lock held. Parallel raster per strip (worker-local planes), single
    /// writer `index_strip` in fixed strip order. `publish_mid(dir, pages,
    /// pool)` is called once after `plan.first_publish` strips.
    pub fn run(
        job: &mut Job,
        tris: &[V],
        plan: &Plan,
        policy: &Policy,
        guard: &dyn Guard,
        publish_mid: &mut dyn FnMut(&DirBuf, &[u32], &PoolBuf),
    ) -> Result<(), Outcome> {
        let n = job.strips.len();
        if n == 0 {
            return Ok(());
        }
        let view = job.view;
        let view = &view;
        let snapshot = job.snapshot;
        let ticket = job.ticket;
        let threads = plan.threads.clamp(1, 64).min(n);
        let window = plan.window.max(threads);
        let row_band = plan.strip_rows;
        let Scratch { start, list, gather, planes, .. } = &mut job.scratch;
        let (start, list) = (&*start, &*list);
        gather.resize_with(gather.len().max(threads), Vec::new);
        let gathers = Mutex::new(std::mem::take(gather));
        let plane_pool = Mutex::new(std::mem::take(planes));
        let stop = AtomicBool::new(false);
        let next = AtomicUsize::new(0);
        let committed = Mutex::new(0usize);
        let wake = Condvar::new();
        let (tx, rx) = mpsc::channel::<Msg>();
        let strips = &job.strips;
        let dir = &mut job.dir;
        let pool = &mut job.pool;
        let dirty = &mut job.dirty;
        let faulted = &mut job.faulted;
        let mut fatal: Option<Fault> = None;
        let mut cancelled = false;
        std::thread::scope(|sc| {
            for _ in 0..threads {
                let tx = tx.clone();
                let (stop, next, committed, wake, plane_pool, gathers) =
                    (&stop, &next, &committed, &wake, &plane_pool, &gathers);
                sc.spawn(move || {
                    let mut gather = gathers.lock().unwrap().pop().unwrap_or_default();
                    loop {
                        if stop.load(Ordering::Acquire) || !guard.live() {
                            break;
                        }
                        let i = next.fetch_add(1, Ordering::AcqRel);
                        if i >= strips.len() {
                            break;
                        }
                        {
                            let mut c = committed.lock().unwrap();
                            while i >= *c + window && !stop.load(Ordering::Acquire) {
                                c = wake.wait(c).unwrap();
                            }
                        }
                        if stop.load(Ordering::Acquire) {
                            break;
                        }
                        let rect = strips[i];
                        let band = (rect.y0 / row_band) as usize;
                        let full = rect.x0 == 0 && rect.x1 == view.grid[0];
                        gather.clear();
                        for &t in &list[start[band] as usize..start[band + 1] as usize] {
                            let p = &tris[3 * t as usize..3 * t as usize + 3];
                            if full || touches_x(view, p, rect) {
                                gather.extend_from_slice(p);
                            }
                        }
                        if gather.is_empty() {
                            // S3 refuses empty input. A real AS triangle that
                            // misses this rect keeps the input an exact superset.
                            gather.extend_from_slice(&tris[0..3]);
                        }
                        let mut buf = plane_pool.lock().unwrap().pop().unwrap_or_default();
                        let len = rect.w() * rect.h();
                        buf.0.resize(len, 0.0);
                        buf.1.resize(len, 0.0);
                        let r = index::raster_strip(view, &gather, rect, &mut buf.0, &mut buf.1);
                        if tx.send((i, r, buf)).is_err() {
                            break;
                        }
                    }
                    gathers.lock().unwrap().push(gather);
                });
            }
            drop(tx);
            // Single writer in fixed strip order → deterministic DIR/POOL bytes.
            let mut held: BTreeMap<usize, (Result<[u64; 2], Fault>, Planes)> = BTreeMap::new();
            let mut k = 0usize;
            while k < n {
                if !guard.live() {
                    cancelled = true;
                    break;
                }
                let Some((r, buf)) = held.remove(&k) else {
                    match rx.recv() {
                        Ok((i, r, buf)) => {
                            held.insert(i, (r, buf));
                        }
                        // All workers left: only on a dead ticket.
                        Err(_) => cancelled = true,
                    }
                    if cancelled {
                        break;
                    }
                    continue;
                };
                match r {
                    Ok(_) => {
                        if let Err(f) = index::index_strip(
                            ticket, strips[k], &buf.0, &buf.1, dir, pool, policy, dirty,
                        ) {
                            fatal = Some(f);
                        }
                    }
                    // Raster fault (budget, size): that strip stays UNKNOWN.
                    Err(_) => *faulted += 1,
                }
                plane_pool.lock().unwrap().push(buf);
                if fatal.is_some() {
                    break;
                }
                k += 1;
                *committed.lock().unwrap() = k;
                wake.notify_all();
                if plan.first_publish > 0 && k == plan.first_publish && k < n && guard.live() {
                    // Progressive: nearest strips first, the rest stay UNKNOWN
                    // (original query). Ring busy → skipped, the final follows.
                    let mut mid = DirBuf { words: dir.words.clone() };
                    mid.seal_header();
                    let words = pool.page_cap() as usize * layout::PAGE_WORDS;
                    if DirBuf::validate(&mid.words, words, view.s, snapshot).is_ok() {
                        publish_mid(&mid, &dirty.pages, pool);
                    }
                }
            }
            stop.store(true, Ordering::Release);
            wake.notify_all();
            for (_, (_, buf)) in std::mem::take(&mut held) {
                plane_pool.lock().unwrap().push(buf);
            }
        });
        while let Ok((_, _, buf)) = rx.try_recv() {
            plane_pool.lock().unwrap().push(buf);
        }
        *planes = plane_pool.into_inner().unwrap();
        *gather = gathers.into_inner().unwrap();
        match (cancelled || !guard.live(), fatal) {
            (true, _) => Err(Outcome::Cancelled),
            (false, Some(f)) => Err(Outcome::Rejected(f)),
            (false, None) => Ok(()),
        }
    }
}

/// Band index lists (CSR) for the strip row bands. Conservative superset:
/// projected y range ± PAD ± one cell, x culled with the same margin.
fn bin(s: &mut Scratch, view: &View, tris: &[V], plan: &Plan) -> Result<(), Fault> {
    let n = tris.len() / 3;
    let bands = view.grid[1].div_ceil(plan.strip_rows) as usize;
    if bands >= u16::MAX as usize || n > u32::MAX as usize {
        return Err(Fault::Size);
    }
    s.band.clear();
    s.band.try_reserve(n).map_err(|_| Fault::Budget)?;
    s.band.resize(n, [1, 0]);
    let threads = plan.threads.clamp(1, 64);
    let chunk = n.div_ceil(threads).max(1);
    let bad = AtomicBool::new(false);
    let rows = plan.strip_rows as f64;
    std::thread::scope(|sc| {
        for (c, out) in s.band.chunks_mut(chunk).enumerate() {
            let bad = &bad;
            sc.spawn(move || {
                let base = c * chunk;
                for (j, o) in out.iter_mut().enumerate() {
                    let p = &tris[3 * (base + j)..3 * (base + j) + 3];
                    if !p.iter().flatten().all(|x| x.is_finite() && x.abs() <= DOMAIN) {
                        bad.store(true, Ordering::Relaxed);
                        return;
                    }
                    *o = band_range(view, p, rows);
                }
            });
        }
    });
    if bad.load(Ordering::Relaxed) {
        return Err(Fault::NonFinite);
    }
    s.start.clear();
    s.start.resize(bands + 1, 0);
    for b in &s.band {
        if b[0] <= b[1] {
            for k in b[0]..=b[1] {
                s.start[k as usize + 1] += 1;
            }
        }
    }
    for k in 0..bands {
        s.start[k + 1] += s.start[k];
    }
    let total = s.start[bands] as usize;
    s.list.clear();
    s.list.try_reserve(total).map_err(|_| Fault::Budget)?;
    s.list.resize(total, 0);
    let mut fill: Vec<u32> = s.start[..bands].to_vec();
    for (t, b) in s.band.iter().enumerate() {
        if b[0] <= b[1] {
            for k in b[0]..=b[1] {
                let f = &mut fill[k as usize];
                s.list[*f as usize] = t as u32;
                *f += 1;
            }
        }
    }
    Ok(())
}

