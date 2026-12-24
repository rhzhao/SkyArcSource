"""Apply the fixed-scene 223 changes only to the isolated, freshly assembled R31."""
from pathlib import Path
import os
h=Path(os.environ["H"])
w=Path(os.environ["W"])
assert w==h/'work/solar'
g=w/'graphics/src/apple'
y=g/'solar219'
files={}
def edit(p,a,b,n=1):
    p=y/p
    s=files.setdefault(p,p.read_text())
    assert s.count(a)==n,(p,a[:80],s.count(a))
    files[p]=s.replace(a,b)
def cut(p,a,b,r):
    s=files.get(y/p,(y/p).read_text())
    i=s.index(a)
    edit(p,s[i:s.index(b,i)],r)
for p in ['graphics/Cargo.toml','Cargo.lock']:
    edit(w/p,'version = "0.10.32"','version = "0.10.33"')
edit(w/'platform/Apple/build-native.sh','CFBundleVersion="221"','CFBundleVersion="223"')
edit(g/'host.rs','SkyArc 221 · Metal check','SkyArc 223 · Metal check')
edit(g/'mod.rs','solar219::init(&args, lab218::arm()', 'solar219::init(&args, trial.is_some() && lab218::arm()')
edit('layout.rs','''        let (rows, rpool) = make(&hi, 8, COL_ROWS);
        let (base, bpool) = make(&hi, 8, 0);''','''        // Since R20 even a single unknown in a page suppresses all its row hints.
        let (mut partial, ppool) = make(&hi, 8, COL_ROWS);
        assert!(partial.get(2).partial());
        assert_eq!(partial.rows(2), 0);
        assert!(!partial.set_rows(2, 0b0010_0001));
        assert_eq!(DirBuf::validate_abi(&partial.words, ppool.words.len(), S, T, MAGIC_ROWS), Ok(()));
        let mut complete = clean.clone();
        complete[(8 + 6) * 16 + 3] = 10.0;
        let (rows, rpool) = make(&complete, 8, COL_ROWS);
        let (base, bpool) = make(&complete, 8, 0);''')
edit('layout.rs','Row 6 holds an unknown cell and is not.', 'Row 6 has one finite upper bound.')
cut('m2.rs','        // R30/R31 (N07-R29-02','        let Some(bytes) = total.checked_mul(36)', '''        // 223: a single whole-table job on the immutable final AS stream.
        // Reserve 8 MiB inside the user ceiling for two bounded worker stacks,
        // channels, the readback counters and allocator bookkeeping. No retries.
        let simple = Config { mode: cfg.mode, budget_mib: cfg.budget_mib, ..Config::default() };
        if cfg != simple || !matches!(cfg.mode, core::Mode::Day | core::Mode::Dusk)
            || !(9..=768).contains(&cfg.budget_mib)
        {
            eprintln!("SkyArc 07 unsupported experimental scope or budget: original hardware RT");
            return empty(Vec::new(), None);
        }
''')
edit('m2.rs','let limit = u64::from(cfg.budget_mib) << 20;', 'let limit = u64::from(cfg.budget_mib - 8) << 20;')
edit('m2.rs','upload::Plan { fused: cfg.fused, ..upload::Plan::default() }','upload::Plan { strip_rows: 128, threads: 2, window: 3, fused: cfg.fused, ..upload::Plan::default() }',2)
cut('m2.rs','/// R29 (N07-R28-01/02, J07-R28-01): arm EVERY','/// R25: marker of a refused actual route;', '')
cut('m2.rs','    let plan = Arc::new(\n        tracker\n            .begin_paths(request,','    if plan.abi() != abi','''    let held_split = reserve.ok_or("missing 07 budget")?.held();
    eprintln!("SkyArc 07 admitted {period} triangles={} {held_split:?}", tris.len()/3);
    let plan = Arc::new(tracker.begin_host_paths(request, view, deps, stamp, pc, &c, &grant, &admitted)
        .map_err(|e| format!("S6 begin_host_paths {e:?}"))?);
''')
edit('m2.rs','if let Err(e) = arm_ticket_limits(&mut solar, plan.ticket(), &r.held(), day_frozen) {','if let Err(e) = plan.arm_stage_budget(&mut solar, &r.held(), day_frozen).map_err(|e| format!("S6 arm {e:?}")) {')
edit('m2.rs','if let Err(e) = charge_fits(solar.last_charge().as_ref(), &r.held(), period == DAY) {','''eprintln!("SkyArc 07 receipt {:?}", solar.last_charge());
                if let Err(e) = tracker.check_stage_charge(&plan, &solar, &r.held()) {''')
edit('m2.rs','budget post-build accounting refused: {e}', 'budget post-build accounting refused: {e:?}')
edit('m2.rs','return Err(format!("P2 build {other:?}"));','return Err(format!("P2 build {other:?} charge {:?}", solar.last_charge()));')
edit('index.rs',"impl<'a> Writer<'a> {",'''impl<'a> Writer<'a> {
    /// Only for the immutable 16K Whole recipe. The inline array never changes
    /// representation between seed and seal. Report payload, not stack RSS.
    pub(super) fn measured_inline(&self) -> Option<u64> {
        match &self.bits {
            WriterBits::Inline(words) if self.format.cap == 16384 && !self.direct
                && self.next == self.strips.len() && !self.stopped =>
                Some(std::mem::size_of_val(words) as u64),
            _ => None,
        }
    }''')
edit('upload.rs','    pub claims_actual: u64,','''    pub claims_actual: u64,
    // Kept separate from total_peak. The split already charges these in work
    // (inline bitmap) and resident (written list). Exact fixed recipe only.
    pub writer_inline_bytes: Option<u64>,
    pub writer_list_bytes: Option<u64>,''')
edit('upload.rs','    full_seal: Option<index::FullSeal>,','    full_seal: Option<index::FullSeal>,\n    inline_bytes: Option<u64>,')
edit('upload.rs','            full_seal: None,','            full_seal: None,\n            inline_bytes: None,')
edit('upload.rs','            full_seal,\n            mut claims,','            full_seal,\n            inline_bytes,\n            mut claims,')
edit('upload.rs','            job.claims.resize(words, 0);','''            job.claims.resize(words, 0);
            if cap == 16384 && job.ledger.is_none() && !job.runs && !job.cluster
                && job.work_limit.is_some() {
                if job.dirty.pages.capacity() != 0 || job.dirty.retired.capacity() != 0 {
                    return Err(Outcome::Rejected(Fault::Check));
                }
                job.dirty.pages.try_reserve_exact(cap as usize).map_err(|_| Outcome::Rejected(Fault::Budget))?;
                if job.dirty.pages.capacity() != cap as usize || job.claims.capacity() != words {
                    return Err(Outcome::Rejected(Fault::Budget));
                }
            }''')
edit('upload.rs','                    let seal = w.finish_into(&mut job.claims).map_err(Outcome::Rejected)?;', '''                    if !runs && !cluster && job.work_limit.is_some() {
                        job.inline_bytes = w.measured_inline();
                    }
                    let seal = w.finish_into(&mut job.claims).map_err(Outcome::Rejected)?;''')
edit('upload.rs','        let unmeasured: u32 = 1 | if full { 0 } else { 2 };','''        let writer_list_bytes = index::stage_list_bytes(&dirty.pages, &dirty.retired).ok();
        let writer_accounted = full && !self.direct && base_gen.is_none() && full_seal.is_some()
            && inline_bytes == Some(2048) && claims_actual == 2048
            && writer_list_bytes == Some(65536) && dirty.retired.capacity() == 0;
        let unmeasured: u32 = u32::from(!writer_accounted) | if full { 0 } else { 2 };''')
edit('upload.rs','                    claims_actual,\n                    unmeasured,','''                    claims_actual,
                    writer_inline_bytes: inline_bytes,
                    writer_list_bytes,
                    unmeasured,''')
edit('dirty.rs','            || (!plan.all() && charge.claims_actual != 0)','''            || !plan.all() || direct || deps.runs || key.inputs.selection as u32 != 16384
            || charge.writer_inline_bytes != Some(2048) || charge.claims_actual != 2048
            || self.split.items.claimed != 2048 || charge.writer_list_bytes != Some(65536)
            || self.split.resident < 65536 + 2048''')
edit('upload.rs','                sc.spawn(move || {\n                    // R9 (S2)', '''                let spawn = std::thread::Builder::new().stack_size(2 << 20).spawn_scoped(sc, move || {
                    // R9 (S2)''')
edit('upload.rs','''                });
            }
            drop(tx);
            // Single writer''','''                });
                if spawn.is_err() {
                    fatal = Some(Fault::Budget);
                    stop.store(true, Ordering::Release);
                    wake.notify_all();
                    break;
                }
            }
            drop(tx);
            // Single writer''')
edit('upload.rs','            while k < n {\n                if !guard.live()', '            while k < n && fatal.is_none() {\n                if !guard.live()')
edit('upload.rs','            sc.spawn(move || {\n                let base = c * chunk;', '''            if std::thread::Builder::new().stack_size(2 << 20).spawn_scoped(sc, move || {
                let base = c * chunk;''')
edit('upload.rs','''                    *o = band_range(view, p, rows);
                }
            });''','''                    *o = band_range(view, p, rows);
                }
            }).is_err() {
                bad.store(true, Ordering::Relaxed);
                break;
            }''')
for path,s in files.items():
    assert not path.is_symlink()
    path.write_text(s)
    print(path.relative_to(w))
