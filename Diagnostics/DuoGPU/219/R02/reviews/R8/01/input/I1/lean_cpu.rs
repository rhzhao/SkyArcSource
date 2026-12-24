// Host-only tests. Metal, clocks, Objective-C and system readings are stand-ins.
// The real plan, capture, worker preparation, block, audit and export are included.
#![allow(dead_code)]
#[path = "lean/full/graphics/src/apple/meter/plan.rs"]
mod plan;
#[path = "lean/full/graphics/src/apple/meter/verify.rs"]
mod verify;
use plan::{plan, Mode, Request};
use serde_json::json;
const SHAS: [&str; 2] = include!("meter/sha.in");
mod lab218 {
    pub fn meta_json() -> String {
        r#"{"schema":1,"requested":"A","actual":"A","partial":"","resources":"CPU-FIXTURE","seal":"0123456789abcdef","seal_version":2,"content":""}"#.into()
    }
    pub fn seal() -> String {
        "0123456789abcdef".into()
    }
}
mod platform {
    pub fn heat() -> isize {
        0
    }
    pub fn identity() -> (String, String, String) {
        ("220".into(), "CPU-FIXTURE".into(), "iPhone19,4".into())
    }
    pub fn footprint() -> Option<u64> {
        None
    }
}
mod app {
    use super::{plan, platform, SHAS};
    pub mod report {
        include!(concat!(env!("I1_MODULE"), "/report_body.rs"));
    }
}
use app::report::{Report, Row};
include!(concat!(env!("I1_MODULE"), "/synthetic.rs"));

mod worker {
    use super::{
        app::report::{Report, Row},
        plan::{plan, Job, Kind, Mode, N, REFERENCE},
        verify::{self, Board, Check, Word},
    };
    use serde_json::json;
    use std::{
        cell::{Cell, RefCell, UnsafeCell},
        ops::Deref,
        rc::Rc,
        sync::{Condvar, Mutex},
    };
    #[derive(Clone)]
    struct CommandBuffer;
    impl CommandBuffer {
        fn wait_until_scheduled(&self) {}
        fn wait_until_completed(&self) {}
    }
    struct DeviceRef;
    impl DeviceRef {
        fn current_allocated_size(&self) -> u64 {
            0
        }
    }
    struct Instant;
    impl Instant {
        fn now() -> Self {
            panic!("unexpected guard clock")
        }
    }
    fn milliseconds(_: Instant) -> f64 {
        panic!("host tests do not time anything")
    }
    fn autoreleasepool<T>(f: impl FnOnce() -> T) -> T {
        f()
    }
    fn command(_: &()) -> Result<(), String> {
        Ok(())
    }
    struct Buffer(UnsafeCell<Vec<Word>>);
    impl Buffer {
        fn contents(&self) -> *mut Word {
            // Single-threaded stand-in. No simultaneous host views of this allocation.
            unsafe { (*self.0.get()).as_mut_ptr() }
        }
    }
    struct TextureDescriptor(Cell<u64>);
    enum MTLPixelFormat {
        RGBA32Uint,
    }
    enum MTLTextureUsage {
        ShaderRead,
    }
    enum MTLStorageMode {
        Shared,
    }
    impl TextureDescriptor {
        fn new() -> Self {
            Self(Cell::new(0))
        }
        fn set_width(&self, w: u64) {
            assert_eq!(w, 1024)
        }
        fn set_height(&self, h: u64) {
            self.0.set(h)
        }
        fn set_pixel_format(&self, _: MTLPixelFormat) {}
        fn set_usage(&self, _: MTLTextureUsage) {}
        fn set_storage_mode(&self, _: MTLStorageMode) {}
    }
    struct MTLRegion(usize);
    impl MTLRegion {
        fn new_2d(x: u64, y: u64, w: u64, h: u64) -> Self {
            assert_eq!((x, w, h), (0, 1024, 64));
            Self(y as usize * 1024)
        }
    }
    struct Texture(RefCell<Vec<Word>>);
    impl Texture {
        fn replace_region(&self, r: MTLRegion, level: u64, ptr: *const Word, stride: u64) {
            assert_eq!((level, stride), (0, 16384));
            // CPU mock mirrors the actual 64-row scratch allocation.
            self.0.borrow_mut()[r.0..r.0 + 65536]
                .copy_from_slice(unsafe { std::slice::from_raw_parts(ptr, 65536) });
        }
        fn get_bytes(&self, ptr: *mut Word, stride: u64, r: MTLRegion, level: u64) {
            assert_eq!((level, stride), (0, 16384));
            unsafe { std::slice::from_raw_parts_mut(ptr, 65536) }
                .copy_from_slice(&self.0.borrow()[r.0..r.0 + 65536]);
        }
    }
    mod render {
        use super::*;
        pub(super) fn shared(_: &DeviceRef, bytes: u64) -> Result<Buffer, String> {
            Ok(Buffer(UnsafeCell::new(vec![[0; 4]; bytes as usize / 16])))
        }
        pub(super) fn allocate_texture(_: &DeviceRef, t: &TextureDescriptor) -> Option<Texture> {
            Some(Texture(RefCell::new(vec![
                [0; 4];
                1024 * t.0.get() as usize
            ])))
        }
        pub(super) fn buffer(_: &DeviceRef, _: &[u8]) -> Option<Buffer> {
            unreachable!()
        }
    }
    mod bytemuck {
        pub(super) fn cast_slice<A, B>(_: &[A]) -> &[B] {
            unreachable!("no O01 simulation")
        }
    }
    struct Gpu<'a> {
        d: &'a DeviceRef,
        gate: &'a Control,
        ledger: &'a Rc<Ledger>,
        q: (),
        layers: Option<((), Board)>,
        alu_reference: Vec<Word>,
        fixtures: Vec<Option<Buffers>>,
        seeds: Vec<Job>,
        captured: Option<verify::Capture>,
        expected: Vec<Word>,
    }
    include!(concat!(env!("I1_MODULE"), "/lean_body.rs"));
    impl Control {
        fn submit(&self, _: (), r: &mut Report, cancel: bool) -> Result<Stamp, String> {
            assert!(!cancel && !self.0.lock().unwrap().submissions_sealed);
            r.submitted += 1;
            r.completed += 1;
            let start = r.submitted as f64 / 1000.;
            Ok(Stamp {
                start,
                end: start + 0.0001,
                submit_us: 0.,
                wall_ms: 0.1,
                h0: 0,
                h1: 0,
            })
        }
    }
    impl Gpu<'_> {
        fn encode(&self, _: (), b: &Buffers) -> Result<(), String> {
            let read = match b.slot {
                Some(i) => self.fixtures[i].as_ref().unwrap(),
                None => b,
            };
            let dst = b.dst.as_ref().unwrap();
            // This fixture runs only the ALU and writes blocks. There is no
            // asynchronous work and the CPU owns both ends of every copy.
            let out = unsafe { std::slice::from_raw_parts_mut(dst.contents(), b.job.n) };
            if b.job.kind == Kind::Alu {
                assert_eq!(b.slot, Some(0));
                assert_eq!(
                    read.src.as_ref().unwrap().contents(),
                    self.fixtures[0]
                        .as_ref()
                        .unwrap()
                        .src
                        .as_ref()
                        .unwrap()
                        .contents()
                );
                out.copy_from_slice(&self.expected);
            } else {
                assert_eq!(b.job.kind, Kind::Writes);
                for (i, d) in out.iter_mut().enumerate() {
                    *d = verify::expected(b.job, i);
                }
            }
            Ok(())
        }
    }
    fn mock<'a>(gate: &'a Control, ledger: &'a Rc<Ledger>) -> Gpu<'a> {
        Gpu {
            gate,
            ledger,
            d: &DeviceRef,
            q: (),
            layers: None,
            alu_reference: vec![],
            fixtures: vec![],
            seeds: vec![],
            captured: None,
            expected: vec![],
        }
    }
    #[test]
    fn original_jobs_and_exact_input_groups() {
        for full in [false, true] {
            let jobs = plan(full, true);
            let seeds = fixture_plan(&jobs).unwrap();
            assert_eq!(jobs.len(), if full { 26 } else { 12 });
            let sizes = seeds.iter().map(|s| s.n).collect::<Vec<_>>();
            assert_eq!(
                sizes,
                if full {
                    vec![4194304, 65536, N, 4194304]
                } else {
                    vec![N, N]
                }
            );
            let slots = jobs
                .iter()
                .map(|&j| fixture_slot(&seeds, j).unwrap())
                .collect::<Vec<_>>();
            assert_eq!(slots.iter().flatten().count(), if full { 13 } else { 5 });
            assert_eq!(
                slots.iter().filter(|&&s| s == Some(0)).count(),
                if full { 7 } else { 3 }
            );
            assert!(fixture_slot(&[], jobs[4]).is_err());
            let mut over = jobs[4];
            over.n = seeds[0].n + 1;
            assert!(fixture_slot(&seeds, over).is_err());
        }
    }
    #[test]
    fn full_plan_excludes_large_overlap_and_rejects_budget_violation() {
        let mut jobs = plan(true, true);
        let seeds = fixture_plan(&jobs).unwrap();
        let (w, peak) = fixture_windows(&jobs, &seeds).unwrap();
        assert_eq!(peak, 136 * 1024 * 1024);
        assert_eq!(
            seeds.iter().map(|x| x.n * 16).sum::<usize>(),
            133 * 1024 * 1024
        );
        assert!(w[0].last < w[3].first && w[1].last < w[2].first && w[2].last < w[3].first);
        // Introduce a late reader of the 64 MiB source after the last texture.
        jobs.push(jobs[w[0].last]);
        assert_eq!(
            fixture_windows(&jobs, &seeds).unwrap_err(),
            "lean full fixture budget exceeded"
        );
    }
    fn scaled_full() -> Vec<Job> {
        // Same block order, identities and row boundaries with the three texture
        // extents reduced to 1 / 2 / 4 pages. No large hardware allocations.
        let mut jobs = plan(true, true);
        for job in &mut jobs {
            if matches!(
                job.kind,
                Kind::Contiguous | Kind::Scattered | Kind::Texlin | Kind::Texrand
            ) {
                job.n = match job.n {
                    65536 => 65536,
                    N => 131072,
                    4194304 => N,
                    _ => unreachable!(),
                };
            }
        }
        jobs
    }
    #[test]
    fn scaled_full_handoff_audits_and_drops_each_group_once() {
        let (gate, ledger) = (Control::default(), Rc::new(Ledger::default()));
        let mut gpu = mock(&gate, &ledger);
        let mut r = super::fixture(Mode::Full);
        r.lean_host = true;
        let jobs = scaled_full();
        let windows = gpu.prepare_fixtures(&jobs, &mut r).unwrap();
        assert_eq!(ledger.live.get(), 1);
        for (i, &job) in jobs.iter().enumerate() {
            gpu.group_edge(&windows, i, true, &mut r).unwrap();
            let slot = fixture_slot(&gpu.seeds, job).unwrap();
            if let Some(n) = slot {
                assert!(gpu.fixtures[n].is_some());
                if n == 3 {
                    assert!(gpu.fixtures[0].is_none())
                }
                let output = gpu.prepare(job, false).unwrap();
                assert!(output.dst.is_some());
                drop(output);
            }
            gpu.group_edge(&windows, i, false, &mut r).unwrap();
            if let Some(n) = slot {
                if i == windows[n].last {
                    assert!(gpu.fixtures[n].is_none());
                    assert!(gpu.prepare(job, false).is_err());
                    assert!(gpu.retire_input(n, &mut r).is_err());
                }
            }
        }
        assert_eq!(ledger.live.get(), 0);
        assert_eq!(r.fixture_audit["input_words_checked"], 11 * 65536);
        assert_eq!(r.fixture_audit["readers"], 13);
        assert_eq!(r.fixture_audit["planned_input_bytes"], 11 * 65536 * 16);
        let data = (0..N).map(verify::alu).collect::<Vec<_>>();
        let mut capture = verify::Capture::default();
        for _ in 0..9 {
            assert_eq!(capture.observe(&data).unwrap().errors, 0);
        }
        gpu.captured = Some(capture);
        gpu.audit(&mut r).unwrap();
        assert_eq!(r.fixture_audit["alu_outputs"], 9);
        assert_eq!(r.fixture_audit["alu_words_checked"], N);
        assert_eq!(r.fixture_audit["sealed_at"], r.submitted);
        assert!(gate.seal_submissions().is_err());
    }
    #[test]
    fn group_faults_stop_before_new_allocation_no_retry() {
        for fault in 0..5 {
            let (gate, ledger) = (Control::default(), Rc::new(Ledger::default()));
            let mut gpu = mock(&gate, &ledger);
            let mut r = super::fixture(Mode::Full);
            r.lean_host = true;
            let jobs = scaled_full();
            let w = gpu.prepare_fixtures(&jobs, &mut r).unwrap();
            let mut result = Ok(());
            for i in 0..=w[0].last {
                gpu.group_edge(&w, i, true, &mut r).unwrap();
                if i == w[0].last {
                    match fault {
                        0 => gate.cancel("memory"),
                        1 => r.completed -= 1,
                        2 => r.metal_error = Some((5, 2, r.submitted)),
                        3 => unsafe {
                            (*gpu.fixtures[0]
                                .as_ref()
                                .unwrap()
                                .src
                                .as_ref()
                                .unwrap()
                                .contents()
                                .add(N - 1))[0] ^= 1;
                        },
                        _ => r.retirement_unknown = true,
                    }
                }
                result = gpu.group_edge(&w, i, false, &mut r);
                if result.is_err() {
                    break;
                }
            }
            assert!(result.is_err() && gpu.fixtures[3].is_none());
            assert_eq!(r.fixture_audit["input_words_checked"], 3 * 65536);
            assert_eq!(ledger.created.get(), 3);
            drop(gpu);
            assert_eq!(ledger.live.get(), 0);
            r.finish(result, gate.close());
            assert!(!r.deferred_verified && !r.recovery_safe() && !r.expected());
            assert_eq!(r.valid(), 0);
        }
    }
    #[test]
    fn shared_inputs_detect_mutation_and_drop() {
        for which in 0..4 {
            let (gate, ledger) = (Control::default(), Rc::new(Ledger::default()));
            let mut gpu = mock(&gate, &ledger);
            let mut r = super::fixture(Mode::Quick);
            r.lean_host = true;
            r.recovery_requested = false;
            let jobs = plan(false, true);
            gpu.prepare_fixtures(&jobs, &mut r).unwrap();
            assert_eq!(ledger.live.get(), 2);
            for &job in jobs.iter().filter(|j| {
                matches!(
                    j.kind,
                    Kind::Alu | Kind::Contiguous | Kind::Scattered | Kind::Texlin | Kind::Texrand
                )
            }) {
                let b = gpu.prepare(job, false).unwrap();
                assert!(b.slot.is_some() && b.src.is_none() && b.tex.is_none() && b.dst.is_some());
                assert_eq!(ledger.live.get(), 3);
            }
            if which == 0 {
                unsafe {
                    (*gpu.fixtures[0]
                        .as_ref()
                        .unwrap()
                        .src
                        .as_ref()
                        .unwrap()
                        .contents()
                        .add(N - 1))[2] ^= 1;
                }
            } else if which == 1 {
                gpu.fixtures[1]
                    .as_mut()
                    .unwrap()
                    .tex
                    .as_ref()
                    .unwrap()
                    .0
                    .borrow_mut()[N - 1][3] ^= 1;
            } else if which == 2 {
                gpu.fixtures[1].as_mut().unwrap().tex.take();
            } else {
                gate.cancel("memory");
            }
            let error = gpu.audit(&mut r).unwrap_err();
            assert_eq!(
                error,
                [
                    "buffer input mutated",
                    "texture input mutated",
                    "missing or mismatched shared input",
                    "cancelled"
                ][which]
            );
            drop(gpu);
            assert_eq!(ledger.live.get(), 0);
            r.finish(Err(error), gate.close());
            assert_eq!(r.valid(), 0);
            assert!(r.samples.iter().all(|s| s["valid"] == false));
            assert!(!r.expected() && !r.handoff_safe() && !r.deferred_verified);
        }
    }
    #[test]
    fn deferred_error_or_cancel_never_publishes_provisional_counts() {
        for cancelled in [true, false] {
            let (gate, ledger) = (Control::default(), Rc::new(Ledger::default()));
            let mut gpu = mock(&gate, &ledger);
            let mut r = super::fixture(Mode::Quick);
            r.run = if cancelled {
                "CPU-FIXTURE-lean-stop"
            } else {
                "CPU-FIXTURE-lean-bad"
            }
            .into();
            r.lean_host = true;
            gpu.prepare_fixtures(&plan(false, true), &mut r).unwrap();
            if cancelled {
                gate.cancel("memory");
            } else {
                let mut out = (0..N).map(verify::alu).collect::<Vec<_>>();
                out[N - 1][3] = 0;
                let mut captured = verify::Capture::default();
                for _ in 0..5 {
                    assert_eq!(captured.observe(&out).unwrap().errors, 0);
                }
                gpu.captured = Some(captured);
            }
            let error = gpu.audit(&mut r).unwrap_err();
            if cancelled {
                assert_eq!(error, "cancelled");
            } else {
                assert!(error.contains("262143"));
                assert_eq!(r.fixture_audit["errors"], 1);
                assert_eq!(r.tests[4].errors, 1);
                assert!(r.fixture_audit["max_abs"].as_f64().unwrap() > 1e-5);
            }
            r.deferred_verify_ms = Some(0.0);
            drop(gpu);
            assert_eq!(ledger.live.get(), 0);
            r.finish(Err(error), gate.close());
            assert_eq!(r.status, if cancelled { "cancelled" } else { "failed" });
            assert!(r
                .tests
                .iter()
                .all(|t| t.valid == 0 && t.gpu_median_ms.is_none() && t.gpu_p95_ms.is_none()));
            assert!(r.samples.iter().all(|s| s["valid"] == false));
            assert!(!r.expected() && !r.recovery_safe() && !r.handoff_safe());
            r.export();
            assert!(r.saved);
        }
    }
    #[test]
    fn actual_quick_alu_block_and_deferred_oracle() {
        let (gate, ledger) = (Control::default(), Rc::new(Ledger::default()));
        let mut gpu = mock(&gate, &ledger);
        let jobs = plan(false, true);
        let mut r = super::fixture(Mode::Quick);
        r.lean_host = true;
        r.recovery_requested = false;
        gpu.prepare_fixtures(&jobs, &mut r).unwrap();
        gpu.expected = (0..N).map(verify::alu).collect();
        let mut scratch = super::fixture(Mode::Quick);
        scratch.lean_host = true;
        scratch.tests.clear();
        scratch.samples.clear();
        let mut reference = gpu.prepare(REFERENCE, false).unwrap();
        gpu.block(jobs[4], &mut reference, &mut scratch).unwrap();
        assert_eq!(scratch.samples.len(), 11);
        assert_eq!(gpu.captured.as_ref().unwrap().outputs, 5);
        assert!(gpu.alu_reference.is_empty());
        drop(reference);
        gpu.audit(&mut r).unwrap();
        assert!(gate.0.lock().unwrap().submissions_sealed);
        assert!(gate.seal_submissions().is_err());
        assert_eq!(r.fixture_audit["input_words_checked"], N * 2);
        assert_eq!(r.fixture_audit["alu_words_checked"], N);
        drop(gpu);
        assert_eq!(ledger.live.get(), 0);
        r.run = "CPU-FIXTURE-lean".into();
        r.deferred_verified = true;
        r.deferred_verify_ms = Some(0.0);
        r.finish(Ok(()), gate.close());
        assert!(r.expected() && !r.handoff_safe());
        r.export();
        assert!(r.saved);
    }
}
#[test]
fn lean_cli_and_mutual_exclusion() {
    let parse = |s: &str| plan::parse(&s.split_whitespace().map(str::to_owned).collect::<Vec<_>>());
    assert!(!parse("--duo meter").unwrap().lean_host);
    assert!(
        !parse("--duo meter --meter full --meter-lean-host off")
            .unwrap()
            .lean_host
    );
    for name in ["quick", "full"] {
        assert!(
            parse(&format!("--duo meter --meter {name} --meter-lean-host on"))
                .unwrap()
                .lean_host
        );
    }
    for extra in [
        "--meter-recover nora",
        "--meter fail",
        "--meter cancel",
        "--meter menu",
        "--meter lite",
        "--meter-lean-host off",
        "--meter-dvfs-guard on",
    ] {
        assert!(parse(&format!("--duo meter --meter-lean-host on {extra}")).is_err());
    }
}
#[test]
fn capture_checks_repeats_and_defers_first_identical_error() {
    let mut out = (0..4097).map(verify::alu).collect::<Vec<_>>();
    let mut c = verify::Capture::default();
    assert_eq!(c.observe(&out).unwrap().errors, 0);
    out[4096][2] ^= 1;
    assert!(c.observe(&out).unwrap().errors > 0);
    out[4096][2] = 0;
    let mut bad = verify::Capture::default();
    assert_eq!(bad.observe(&out).unwrap().errors, 0);
    let err = bad.audit(out.len(), || Ok(())).unwrap();
    assert!(err.errors > 0 && err.first.unwrap().contains("4096"));
    assert!(bad.audit(out.len(), || Err("cancelled".into())).is_err());
    out[1][2] = f32::NAN.to_bits();
    assert!(verify::Capture::default().observe(&out).unwrap().errors > 0);
}
