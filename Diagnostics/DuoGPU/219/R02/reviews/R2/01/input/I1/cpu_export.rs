// Pure export fixture. No UIKit, Metal, clock sampling, rendering or flight code.
#![allow(dead_code)]
mod lab218 {
    pub fn meta_json() -> String {
        r#"{"schema":1,"requested":"A","actual":"A","partial":"","resources":"CPU-FIXTURE","seal":"0123456789abcdef"}"#.into()
    }
    pub fn seal() -> String {
        "0123456789abcdef".into()
    }
    pub fn summary() -> String {
        "Duo219 CPU-FIXTURE".into()
    }
}
#[path = "meter/plan.rs"]
mod plan;
mod platform {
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
    let req = Request {
        run: format!("CPU-FIXTURE-{}", mode.name()),
        mode,
        automatic: true,
        recovery: None,
    };
    let mut r = Report::new(&req);
    r.gpu = "CPU-FIXTURE".into();
    r.rt = true;
    r.library_sha256 = SHAS[1];
    r.created = 3;
    r.peak_objects = 2;
    let control = |r: &mut Report, job: plan::Job, role: &str, ordinal: usize| {
        let (test, n) = if role == "warmup" {
            (job.label, job.n)
        } else {
            ("writes", plan::N)
        };
        r.samples.push(json!({"test":test,"n":n,"block":job.label,"block_n":job.n,"role":role,"ordinal":ordinal,
            "errors":0,"valid":false,"gpu_ms":0.1,"fixture":"CPU-FIXTURE"}));
        r.submitted += 1;
        r.completed += 1;
    };
    control(&mut r, plan::REFERENCE, "reference_warmup", 0);
    let jobs = if matches!(mode, Mode::Cancel | Mode::Fail) {
        vec![plan::REFERENCE]
    } else {
        plan(mode == Mode::Full, true)
    };
    for job in jobs {
        control(&mut r, job, "warmup", 0);
        for i in 0..3 {
            control(&mut r, job, "before", i);
        }
        let mut row = Row::new(job);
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
            r.samples.push(json!({"test":"writes","n":job.n,"block":job.label,"block_n":job.n,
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
            r.samples.push(json!({"test":job.label,"n":job.n,"block":job.label,"block_n":job.n,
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
