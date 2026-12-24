//! Builds the hierarchies while flying. Nothing is prepared in advance: the
//! input is the mesh the loader has just made, the output goes live page by
//! page, nearest first. Until then a page is drawn the shipping way.
use super::{super::{render::View, scene::Scene}, runs::*, *};
use std::{fs, io::Write, sync::mpsc, time::{Duration, Instant}};

/// Background work must not take a fast core from the frame. 0x11 is "utility"
/// (slow cores first), 0x19 is "user initiated". LOD_QOS tries others.
fn polite() {
    extern "C" {
        fn pthread_set_qos_class_self_np(class: u32, relative: i32) -> i32;
    }
    static CLASS: std::sync::OnceLock<u32> = std::sync::OnceLock::new();
    let class = *CLASS.get_or_init(|| number("LOD_QOS", 0x11) as u32);
    // SAFETY: affects the calling thread only.
    assert_eq!(unsafe { pthread_set_qos_class_self_np(class, 0) }, 0);
}
struct Done {
    id: usize,
    /// None when there was no room: the page stays as it ships.
    page: Option<Send1<Page>>,
    /// Seconds since the start, and seconds spent on this page.
    at: f64,
    hierarchy: f64,
    upload: f64,
}
pub(super) struct Live {
    rx: mpsc::Receiver<Done>,
    pub left: usize,
    start: Instant,
}
/// Distance from the eye to the box around a page.
fn far(raw: &Raw, eye: Vec3) -> f32 {
    let (mut lo, mut hi) = (Vec3::MAX, Vec3::MIN);
    for v in raw.v.iter() {
        lo = lo.min(v.p.into());
        hi = hi.max(v.p.into());
    }
    (eye - eye.clamp(lo, hi)).length()
}
impl Live {
    /// `lanes` pages at a time, `threads` for each.
    pub fn start(d: &Device, raws: Vec<Arc<Raw>>, ground: Arc<Ground>, eye: Vec3, lanes: usize, threads: usize) -> Self {
        let total: u64 = raws.iter().map(|r| r.i.len() as u64 / 3).sum();
        // Every level halves, so twice the source is enough. Half a million
        // more for pages that are built again.
        let (_, gpu) = open(d, total * 2 + 2_000_000);
        let mut order: Vec<(f32, Arc<Raw>)> = parallel(&raws, 12, |r| (far(r, eye), r.clone()));
        order.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.id.cmp(&b.1.id)));
        let queue = Arc::new(Mutex::new(order.into_iter().map(|r| r.1).collect::<std::collections::VecDeque<_>>()));
        let (tx, rx) = mpsc::channel();
        let start = Instant::now();
        let left = raws.len();
        for _ in 0..lanes {
            let (queue, tx, ground, store, d) = (queue.clone(), tx.clone(), ground.clone(), gpu.store.clone(), Send1(d.clone()));
            std::thread::spawn(move || {
                polite();
                let d = d;
                loop {
                    let Some(raw) = queue.lock().unwrap().pop_front() else { break };
                    let now = Instant::now();
                    let s = Source::build(&raw, &ground, threads);
                    let hierarchy = now.elapsed().as_secs_f64();
                    let page = Page::new(&d.0, raw.id, &s, &store).map(Send1);
                    let upload = now.elapsed().as_secs_f64() - hierarchy;
                    if tx.send(Done { id: raw.id, page, at: start.elapsed().as_secs_f64(), hierarchy, upload }).is_err() { break }
                }
            });
        }
        Self { rx, left, start }
    }
    /// Between frames: put at most one finished page on the screen. Returns
    /// its number and the milliseconds this took.
    pub fn poll(&mut self) -> Option<(usize, f64, Done1)> {
        let d = match self.rx.try_recv() {
            Ok(d) => d,
            Err(mpsc::TryRecvError::Empty) => return None,
            Err(_) => { assert_eq!(self.left, 0, "a builder died"); return None }
        };
        let now = Instant::now();
        self.left -= 1;
        let id = d.id;
        let Some(Send1(page)) = d.page else { eprintln!("no room for page {id}"); return None };
        let tris = page.ix.len() / 3;
        STATE.with(|s| {
            let s = s.borrow();
            s.gpu.as_ref().unwrap().publish(&page);
            s.lod.as_ref().unwrap().pages.borrow_mut().push(Rc::new(page));
        });
        Some((id, now.elapsed().as_secs_f64() * 1e3, Done1 { at: d.at, hierarchy: d.hierarchy, upload: d.upload, tris }))
    }
}
pub(super) struct Done1 {
    pub at: f64,
    pub hierarchy: f64,
    pub upload: f64,
    pub tris: usize,
}
/// Scene as the game loads it, keeping the raw pages.
fn begin() -> (Lab, super::super::scene::Scene, Vec<Arc<Raw>>, Arc<Ground>) {
    sky_lod::dag::on_worker(polite);
    KEEP.store(true, Relaxed);
    let lab = Lab::new();
    let s = lab.scene();
    let raws = std::mem::take(&mut *RAW.lock().unwrap());
    assert_eq!(raws.len(), 23);
    let now = Instant::now();
    let t = crate::world::terrain_for(Default::default()).0;
    let ground = Arc::new(Ground::new(bytemuck::cast_slice(&t.vertices), &t.indices));
    eprintln!("terrain lookup {:?}", now.elapsed());
    (lab, s, raws, ground)
}

/// The builder inside the engine makes exactly what the offline tool wrote.
#[test]
#[ignore = "compares a page built in memory with the file"]
fn lod01_live_equals_file() {
    let (_, _, raws, ground) = begin();
    for id in [3usize, 12, 21] {
        let raw = raws.iter().find(|r| r.id == id).unwrap();
        let a = Source::build(raw, &ground, 18);
        let b = Source::load(id);
        assert_eq!(a.differs(&b), None, "page {id}");
        eprintln!("page {id} equals its file: {} triangles in all levels", a.tris.len());
    }
}

/// Flight in real time at 60 Hz along the Nora route, starting right after
/// loading, with nothing prepared. LOD_ARMS=today is the control.
#[test]
#[ignore = "Arc07 Metal real-time flight with the builder running"]
fn lod01_live() {
    let (mut lab, mut s, raws, ground) = begin();
    let dir = folder();
    let arm = list("LOD_ARMS", "g1").remove(0);
    let (lanes, threads) = (number("LOD_LANES", 2), number("LOD_THREADS", 6));
    let (from, seconds) = (number("LOD_FROM", 60), number("LOD_SECONDS", 16));
    let t0 = super::super::route::nora::frame_time(from);
    let v = lab.view_at(t0);
    set(Mode::Today);
    for _ in 0..5 { lab.frame(&mut s, &v, false); }
    let mut live = (arm != "today").then(|| Live::start(&lab.d, raws, ground, v.pose.p + v.eye, lanes, threads));
    set(Mode::parse(&arm));
    let mut csv = fs::File::create(dir.join("live.csv")).unwrap();
    writeln!(csv, "frame,t,late_ms,encode_ms,gpu_ms,publish_ms,pages,main_tris,mirror_tris").unwrap();
    let mut log = fs::File::create(dir.join("pages.csv")).unwrap();
    writeln!(log, "page,ready_s,hierarchy_s,upload_s,publish_ms,triangles_all_levels").unwrap();
    let start = Instant::now();
    let mut ready = 0;
    for f in 0..seconds * 60 {
        let due = Duration::from_secs_f64(f as f64 / 60.);
        if let Some(wait) = due.checked_sub(start.elapsed()) { std::thread::sleep(wait); }
        let late = (start.elapsed().as_secs_f64() - due.as_secs_f64()) * 1e3;
        let mut publish = 0.;
        if let Some((id, ms, d)) = live.as_mut().and_then(Live::poll) {
            publish = ms;
            ready += 1;
            writeln!(log, "{id},{:.3},{:.3},{:.3},{ms:.3},{}", d.at, d.hierarchy, d.upload, d.tris).unwrap();
            if ready == 23 {
                eprintln!("all pages ready after {:.2} s", live.as_ref().unwrap().start.elapsed().as_secs_f64());
                STATE.with(|s| report(s.borrow().lod.as_ref().unwrap(), "live", start.elapsed()));
            }
        }
        let v: View = lab.view_at(t0 + f as f32 / 60.);
        let (cpu, gpu, _) = lab.frame(&mut s, &v, false);
        let [m, k] = if ready == 0 && arm != "today" { Default::default() } else { tally(s.lod01_mirrored()) };
        writeln!(csv, "{f},{:.4},{late:.3},{cpu:.3},{gpu:.3},{publish:.3},{ready},{},{}", f as f64 / 60., m.triangles, k.triangles).unwrap();
    }
    eprintln!("left {}", live.map_or(0, |l| l.left));
}

/// Shows the raster side only. The ray-tracing structure, the reflection
/// blocks, street lamps and trees still hold the house: its shadow and its
/// reflection stay. A client must change those in the same frame.
/// A house is taken out of the world. The same frame falls back to original
/// triangles there, at every distance. A finished rebuild replaces the page.
#[test]
#[ignore = "Arc07 Metal offline edit of a building"]
fn lod01_edit() {
    let (mut lab, mut s, raws, ground) = begin();
    let dir = folder();
    let serial = number("LOD_POINT", 211);
    let v = lab.view(serial);
    let eye = v.pose.p + v.eye;
    let mut live = Live::start(&lab.d, raws.clone(), ground.clone(), eye, 3, 6);
    while live.left > 0 { live.poll(); std::thread::sleep(Duration::from_millis(5)); }
    let first = |id: usize| STATE.with(|s| {
        let s = s.borrow();
        let pages = s.lod.as_ref().unwrap().pages.borrow();
        let at = pages.iter().position(|p| p.id == id).unwrap();
        (at, s.gpu.as_ref().unwrap().first(at))
    });
    let mut shot = |arm: &str, name: &str, s: &mut Scene| {
        set(Mode::parse(arm));
        lab.frame(s, &v, false);
        let f = lab.frame(s, &v, true).2;
        png(dir.join(format!("{name}.png")), &f);
        let [m, _] = tally(s.lod01_mirrored());
        eprintln!("EDIT {name}: {} triangles in the main view", m.triangles);
        f
    };
    shot("g1", "1-before", &mut s);
    // The building under this pixel: the nearest original cluster there.
    let [px, py] = [number("LOD_X", 505), number("LOD_Y", 775)].map(|x| x as f32);
    let target = STATE.with(|s| {
        let s = s.borrow();
        let pages = s.lod.as_ref().unwrap().pages.borrow();
        let mut best: Option<(f32, usize, [f32; 3])> = None;
        for p in pages.iter() {
            for c in p.clusters.iter().filter(|c| c.level == 0 && c.up != u32::MAX && c.bounds.r < 40.) {
                let q = Vec3::from(c.bounds.c) - v.pose.p;
                let h = v.vp * q.extend(1.);
                if h.w <= 0. { continue }
                let (x, y) = ((h.x / h.w * 0.5 + 0.5) * 1536., (0.5 - h.y / h.w * 0.5) * 1081.);
                if (x - px).hypot(y - py) < 12. && best.is_none_or(|b| h.w < b.0) { best = Some((h.w, p.id, c.bounds.c)); }
            }
        }
        best.expect("no building there")
    });
    let (_, id, c) = target;
    let size = number("LOD_SIZE", 40) as f32;
    let inside = |p: [f32; 3]| (p[0] - c[0]).abs() < size && (p[2] - c[2]).abs() < size && p[1] > c[1] - 30.;
    eprintln!("EDIT page {id} around {c:?}");
    // 1. At once: only small records change.
    let now = Instant::now();
    let (at, base) = first(id);
    let (hit, changed) = STATE.with(|st| {
        let st = st.borrow();
        let gpu = st.gpu.as_ref().unwrap();
        let lod = st.lod.as_ref().unwrap();
        let old = lod.pages.borrow()[at].clone();
        let mut page = old.with(old.clusters.clone(), old.groups.clone());
        let mut hit = vec![false; page.clusters.len()];
        let mut gone = 0u32;
        for (i, c) in page.clusters.iter().enumerate().filter(|(_, c)| c.level == 0) {
            let far = (0..3).any(|k| k != 1 && (c.bounds.c[k] - [target.2[0], 0., target.2[2]][k]).abs() > size + c.bounds.r);
            if far { continue }
            for t in c.first..c.first + c.count {
                if (0..3).all(|k| inside(old.place(old.ix[t as usize * 3 + k]))) {
                    gpu.store.erase(old.base / 3 + t);
                    hit[i] = true;
                    gone += 1;
                }
            }
        }
        let mut d = dag::Dag { clusters: std::mem::take(&mut page.clusters), groups: std::mem::take(&mut page.groups), ..Default::default() };
        // The page sorts clusters by clip state, `invalidate` needs levels.
        let mut order: Vec<u32> = (0..d.clusters.len() as u32).collect();
        order.sort_by_key(|&i| d.clusters[i as usize].level);
        d.clusters = order.iter().map(|&i| d.clusters[i as usize]).collect();
        let (clusters, groups) = d.invalidate(|i, _| hit[order[i] as usize]);
        page.clusters = old.clusters.clone();
        for (i, &o) in order.iter().enumerate() { page.clusters[o as usize] = d.clusters[i]; }
        page.groups = d.groups;
        let clusters: Vec<u32> = clusters.iter().map(|&i| order[i as usize]).collect();
        gpu.refresh(&page, base, &clusters, &groups);
        let n = clusters.len();
        lod.pages.borrow_mut()[at] = Rc::new(page);
        (gone, n)
    });
    eprintln!("EDIT {hit} triangles gone, {changed} records rewritten in {:.3} ms", now.elapsed().as_secs_f64() * 1e3);
    shot("g1", "2-same-frame", &mut s);
    let direct = shot("g0.35", "2-same-frame-original-detail", &mut s);
    // 2. Meanwhile: build the page again without the house and swap it in.
    let raw = raws.iter().find(|r| r.id == id).unwrap();
    let i: Vec<u32> = raw.i.chunks_exact(3).filter(|t| !t.iter().all(|&v| inside(raw.v[v as usize].p))).flatten().copied().collect();
    eprintln!("EDIT raw page {} -> {} triangles", raw.i.len() / 3, i.len() / 3);
    let raw = Raw { id, v: raw.v.clone(), i };
    let now = Instant::now();
    let store = STATE.with(|s| s.borrow().gpu.as_ref().unwrap().store.clone());
    let page = Rc::new(Page::new(&lab.d, id, &Source::build(&raw, &ground, 12), &store).expect("room for one page twice"));
    let built = now.elapsed();
    let now = Instant::now();
    STATE.with(|st| {
        let st = st.borrow();
        let gpu = st.gpu.as_ref().unwrap();
        let mut pages = st.lod.as_ref().unwrap().pages.borrow_mut();
        assert!(gpu.swap(at, &page), "a page that lost a house has fewer clusters");
        // No frame is in flight here. A client waits for three first.
        let old = std::mem::replace(&mut pages[at], page);
        gpu.store.free(&old);
    });
    eprintln!("EDIT page built again in {built:?}, swapped in {:.3} ms", now.elapsed().as_secs_f64() * 1e3);
    shot("g1", "3-rebuilt", &mut s);
    let again = shot("g0.35", "3-rebuilt-original-detail", &mut s);
    let differ = direct.chunks_exact(4).zip(again.chunks_exact(4)).filter(|(a, b)| a != b).count();
    eprintln!("EDIT shadows and reflections of the house are not updated: ray tracing still holds it");
    eprintln!("EDIT original detail right after the edit and after the rebuild: {differ} pixels differ");
}
