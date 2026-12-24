// Pure export fixture. No UIKit, Metal, clock sampling, rendering or flight code.
#![allow(dead_code)]
mod lab218 {
    pub fn meta_json() -> String {
        r#"{"schema":1,"requested":"A","actual":"A","partial":"","resources":"CPU-FIXTURE","seal":"0123456789abcdef","seal_version":2,"content":"aabbccdd10203040"}"#.into()
    }
    pub fn seal() -> String {
        "0123456789abcdef".into()
    }
    pub fn announce() {}
    pub fn summary() -> String {
        "Duo219 CPU-FIXTURE".into()
    }
}
#[path = "meter/plan.rs"]
mod plan;
mod platform {
    pub static NOTIFY: std::sync::Mutex<Option<std::sync::mpsc::Sender<()>>> =
        std::sync::Mutex::new(None);
    mod queue {
        use std::ffi::c_void;
        mod objc {
            pub mod rc {
                pub fn autoreleasepool(f: impl FnOnce()) {
                    f()
                }
            }
        }
        include!(concat!(env!("I1_MODULE"), "/retire_body.rs"));
    }
    pub fn retire(f: impl FnOnce() + Send + 'static) {
        let notify = NOTIFY.lock().unwrap().take();
        queue::retire(move || {
            f();
            if let Some(tx) = notify {
                tx.send(()).unwrap();
            }
        });
    }
    pub fn footprint() -> Option<u64> {
        None
    }
    pub fn heat() -> isize {
        0
    }
    pub fn identity() -> (String, String, String) {
        ("220".into(), "CPU-FIXTURE".into(), "iPhone19,4".into())
    }
}
const SHAS: [&str; 2] = include!("meter/sha.in");
mod app {
    use super::{plan, platform, SHAS};
    pub mod report {
        include!(concat!(env!("I1_MODULE"), "/report_body.rs"));
        #[test]
        fn interrupted_publication_and_exclusive_retry() {
            let p = directory("CPU-FIXTURE-retry").unwrap();
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            let failure = stage(&p, |dir| {
                publish(dir, "meter.csv", b"partial")?;
                Err(io::Error::other("injected after CSV"))
            });
            assert!(failure.is_err() && !p.exists());
            let mut r = crate::fixture(crate::Mode::Quick);
            r.run = "CPU-FIXTURE-retry".into();
            r.export();
            assert!(r.saved && p.join("checks.json").exists());
            let empty = directory("CPU-FIXTURE-existing").unwrap();
            fs::create_dir(&empty).unwrap();
            assert!(stage(&empty, |dir| publish(dir, "meter.csv", b"new")).is_err());
            assert_eq!(fs::read_dir(empty).unwrap().count(), 0);
        }
    }
}
use app::report::{Report, Row};
use plan::{plan, Mode, Request};
use serde_json::json;
fn fixture(mode: Mode) -> Report {
    fixture_guard(mode, false)
}
fn fixture_guard(mode: Mode, guard: bool) -> Report {
    let req = Request {
        run: format!("CPU-FIXTURE-{}", mode.name()),
        mode,
        automatic: true,
        lean_host:false, dvfs_guard: guard,
        recovery: if guard { None } else { Some(vec![]) },
    };
    let mut r = Report::new(&req);
    r.gpu = "CPU-FIXTURE".into();
    r.rt = true;
    r.library_sha256 = SHAS[1];
    r.created = 3;
    r.peak_objects = 2;
    r.submitted = if mode == Mode::Full { 2 } else { 1 };
    r.completed = r.submitted;
    let offset = std::cell::Cell::new(0.0);
    let control = |r: &mut Report, job: plan::Job, role: &str, ordinal: usize| {
        let (test, n) = if role == "warmup" {
            (job.label, job.n)
        } else {
            ("writes", plan::N)
        };
        r.submitted += 1;
        r.completed += 1;
        let start = r.submitted as f64 * 0.001 + offset.get();
        r.record_sample(json!({"test":test,"n":n,"block":job.label,"block_n":job.n,"role":role,"ordinal":ordinal,
            "thermal0":0,"thermal1":0,"gpu_start":start,"gpu_end":start+0.0001,
            "loops":if role=="warmup"{job.loops()}else{1},"errors":0,"valid":false,"gpu_ms":0.1,"fixture":"CPU-FIXTURE"}));
    };
    control(&mut r, plan::REFERENCE, "reference_warmup", 0);
    let jobs = if matches!(mode, Mode::Cancel | Mode::Fail) {
        vec![plan::REFERENCE]
    } else {
        plan(mode == Mode::Full, true)
    };
    for job in jobs {
        control(&mut r, job, "warmup", 0);
        if guard && job.label == "alu" {
            offset.set(0.006);
            for i in 0..2 {
                control(&mut r, job, "dvfs_settle", i);
            }
        }
        for i in 0..3 {
            control(&mut r, job, "before", i);
        }
        let mut row = Row::new(job);
        row.post_warmup_cpu_ms = guard.then_some(0.2);
        if guard && job.label == "alu" {
            row.post_warmup_cpu_ms = Some(6.0);
            row.settle_trigger_ms = Some(6.0);
        }
        if matches!(job.kind, plan::Kind::Trace(..)) {
            row.hits = 131072;
        }
        let mut times = vec![];
        if job.label == "writes" && matches!(mode, Mode::Fail | Mode::Cancel) {
            if mode == Mode::Fail {
                r.injected = true;
                row.errors = 1;
                r.errors = 1;
            }
            r.submitted += 1;
            r.completed += 1;
            let start = r.submitted as f64 * 0.001;
            r.record_sample(json!({"thermal0":0,"thermal1":0,"gpu_start":start,"gpu_end":start+0.0001,"test":"writes","n":job.n,"block":job.label,"block_n":job.n,
                "role":"sample","ordinal":0,"cancelled":mode==Mode::Cancel,"errors":row.errors,"valid":false,
                "gpu_ms":0.1,"fixture":"CPU-FIXTURE"}));
            row.summarize(&[], &[0.1; 3], &[], mode == Mode::Cancel);
            r.tests.push(row);
            break;
        }
        for i in 0..job.repeats(mode) {
            let valid = job.measured() && job.label != "empty";
            let ms = (i + 1) as f64 / 100.;
            if valid {
                times.push(ms)
            }
            row.checks += 1;
            r.submitted += 1;
            r.completed += 1;
            let start = r.submitted as f64 * 0.001 + offset.get();
            r.record_sample(json!({"thermal0":0,"thermal1":0,"gpu_start":start,"gpu_end":start+ms/1000.,"test":job.label,"n":job.n,"block":job.label,"block_n":job.n,
                "role":if job.measured(){"sample"}else{"check"},"ordinal":i,"errors":0,"hits":row.hits,
                "valid":valid,"gpu_ms":ms,"fixture":"CPU-FIXTURE"}));
        }
        for i in 0..3 {
            control(&mut r, job, "after", i);
        }
        row.summarize(&times, &[0.1; 3], &[0.1; 3], false);
        r.tests.push(row);
    }
    match mode {
        Mode::Cancel => r.finish(Err("cancelled".into()), Some("auto-cancel")),
        Mode::Fail => r.finish(Err("injected memory lane".into()), None),
        _ => r.finish(Ok(()), None),
    }
    r
}
#[test]
fn four_exports_no_replacement() {
    for mode in [Mode::Quick, Mode::Full, Mode::Cancel, Mode::Fail] {
        let mut r = fixture(mode);
        assert!(r.expected());
        assert!(r.recovery_safe());
        assert!(!r.drift());
        r.export();
        assert!(r.saved, "{}", r.export_error);
        let mut other = fixture(mode);
        other.export();
        assert!(!other.saved);
    }
}
#[test]
fn ledgers_gate_success() {
    let req = Request {
        run: "CPU-FIXTURE-ERROR".into(),
        mode: Mode::Quick,
        automatic: true,
        lean_host:false, dvfs_guard: false,
        recovery: None,
    };
    for (live, completed) in [(0, 0), (1, 1)] {
        let mut r = Report::new(&req);
        r.live = live;
        r.submitted = 1;
        r.completed = completed;
        r.finish(Ok(()), Some("auto-cancel"));
        assert_eq!(r.status, "failed");
        assert!(r.errors > 0);
        assert!(!r.expected());
    }
}

include!("cpu_menu.rs");

#[test]
fn bracket_reasons_and_seal_gate() {
    let mut row = Row::new(plan::REFERENCE);
    row.summarize(&[], &[0.2; 3], &[0.6; 2], false);
    assert!(row.drift_incomplete && !row.drift);
    row.summarize(&[], &[0.2; 3], &[0.6; 3], true);
    assert!(row.control_skipped && !row.drift);
    row.summarize(&[], &[0.2; 3], &[0.6; 3], false);
    assert!(row.control_drift && row.drift && !row.drift_incomplete);
    let mut r = fixture(Mode::Quick);
    r.seal_before = "stale".into();
    assert!(!r.recovery_safe());
    let mut r = fixture(Mode::Quick);
    r.app_libraries["resources"] = json!("other snapshot");
    r.finish(Ok(()), None);
    assert!(!r.metadata_stable && !r.recovery_safe());
}

#[test]
fn optional_build_metadata_is_not_exempt_from_snapshot_comparison() {
    for key in ["build_scope", "build_manifest"] {
        let mut r = fixture(Mode::Quick);
        let original = r.seal_before.clone();
        assert!(r.handoff_safe());
        r.app_libraries[key] = json!("other build");
        assert_eq!(r.seal_before, original);
        assert!(!r.handoff_safe());
        r.finish(Ok(()), None);
        assert!(!r.metadata_stable && !r.recovery_safe());
        assert_eq!(r.status, "failed");
    }
}

#[test]
fn failed_receipt_is_never_certified() {
    for (status, code) in [(5, 7), (5, 1), (4, 0)] {
        let mut r = fixture(Mode::Cancel);
        r.completed -= 1;
        r.missing_receipt(status, code, status != 4);
        r.finish(
            Err("missing Metal completion callback".into()),
            Some("background"),
        );
        assert_eq!(r.status, "failed");
        assert_eq!(r.missing_callback, Some((status, code, r.submitted)));
        assert_eq!(r.metal_error.is_some(), status == 5);
        assert!(!r.retired() && !r.handoff_safe());
    }
}
#[test]
fn returned_thermal_and_warmup_are_visible() {
    for case in 0..3 {
        let mut r = fixture_guard(Mode::Quick, case == 2);
        if case == 0 {
            let row = &mut r.tests[4];
            assert_eq!(row.test, "alu");
            row.thermal0 = 1;
            row.thermal1 = 1;
            for sample in r.samples.iter_mut().filter(|s| s["block"] == "alu") {
                sample["thermal0"] = json!(1);
                sample["thermal1"] = json!(1);
            }
        } else if case == 1 {
            r.samples[0]["thermal1"] = json!(1);
        } else {
            r.settle_samples[0]["thermal0"] = json!(1);
        }
        r.finish(Ok(()), None);
        assert_eq!(r.thermal0, r.thermal1);
        assert!(r.drift());
        if case == 0 {
            assert_eq!(r.tests[4].drift_class, "thermal_tier");
            assert!(!r.tests[4].drift);
            r.run = "CPU-FIXTURE-returned".into();
            r.export();
            assert!(r.saved);
        }
    }
}
#[test]
fn negative_modes_need_rt_and_no_background_error() {
    for mode in [Mode::Cancel, Mode::Fail] {
        let mut r = fixture(mode);
        r.rt = false;
        assert!(!r.expected());
        r.rt = true;
        r.backgrounded = true;
        assert!(!r.expected());
    }
}
#[test]
fn settle_never_changes_core_plan() {
    let base = fixture(Mode::Quick);
    let mut r = fixture_guard(Mode::Quick, true);
    r.run = "CPU-FIXTURE-guard".into();
    assert_eq!(r.valid(), base.valid());
    assert_eq!(r.submitted, base.submitted + 2);
    assert_eq!(r.samples.len(), base.samples.len());
    assert!(r
        .settle_samples
        .iter()
        .all(|s| s["role"] == "dvfs_settle" && s["valid"] == false));
    assert!(r.tests.iter().all(|t| t.gpu_duty.is_some()));
    assert!(!r.handoff_safe());
    r.export();
    assert!(r.saved);
}

#[test]
fn zero_submissions_never_bind_content() {
    for (label, reason, content, panic) in [
        ("coldcancel", Some("background"), "", false),
        ("coldfail", None, "", false),
        ("readycancel", Some("memory"), "aabbccdd10203040", false),
        ("lostledger", None, "aabbccdd10203040", true),
    ] {
        let mut r = Report::new(&Request {
            mode: Mode::Quick,
            automatic: true,
            run: format!("CPU-FIXTURE-{label}"),
            recovery: Some(vec![]),
            lean_host:false, dvfs_guard: false,
        });
        r.gpu = "not started".into();
        r.app_libraries["content"] = json!(content);
        r.retirement_unknown = panic;
        r.backgrounded = reason == Some("background");
        r.finish(
            Err(if reason.is_some() {
                "cancelled"
            } else {
                "scene unavailable"
            }
            .into()),
            reason,
        );
        assert!(!r.expected() && !r.content_bound() && !r.metadata_stable && !r.handoff_safe());
        assert_eq!(r.retired(), !panic);
        assert_eq!(
            r.status,
            if reason.is_some() {
                "cancelled"
            } else {
                "failed"
            }
        );
        r.export();
        assert!(r.saved);
    }
}

#[test]
fn only_internal_bracket_gaps_contribute() {
    let mut r = fixture_guard(Mode::Quick, true);
    for s in r
        .samples
        .iter_mut()
        .chain(&mut r.settle_samples)
        .filter(|x| x["block"] == "alu")
    {
        if s["role"] == "warmup" {
            s["gpu_gap_ms"] = json!(25.0);
        }
        if s["role"] == "before" && s["ordinal"] == 0 {
            s["gpu_gap_ms"] = json!(9.0);
        }
    }
    r.tests[4].summarize(&[0.1; 4], &[0.1; 3], &[0.3; 3], false);
    r.finish(Ok(()), None);
    let a = &r.tests[4];
    assert_eq!(a.pre_warmup_gap_ms, Some(25.0));
    assert_eq!(a.max_gap_ms, Some(25.0));
    assert!(a.bracket_max_gap_ms.unwrap() < 1.0);
    assert_ne!(a.drift_class, "dvfs_idle_step");
    let i = r
        .samples
        .iter()
        .position(|s| s["block"] == "alu" && s["role"] == "sample")
        .unwrap();
    r.samples[i]["gpu_gap_ms"] = json!(7.0);
    r.finish(Ok(()), None);
    assert_eq!(r.tests[4].bracket_max_gap_ms, Some(7.0));
    assert_eq!(r.tests[4].drift_class, "dvfs_idle_step");
    r.samples[i]["gpu_gap_ms"] = json!(null);
    r.finish(Ok(()), None);
    assert_eq!(r.tests[4].bracket_max_gap_ms, None);
}
