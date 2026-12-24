// Pure export fixture. No UIKit, Metal, clock sampling, rendering or flight code.
#![allow(dead_code)]
mod lab218 {
    pub fn meta_json() -> String {
        r#"{"schema":1,"actual":"A","source":"CPU-FIXTURE"}"#.into()
    }
}
#[path = "meter/plan.rs"]
mod plan;
mod platform {
    pub fn heat() -> isize {
        0
    }
    pub fn identity() -> (String, String, String) {
        ("219".into(), "CPU-FIXTURE".into(), "iPhone19,4".into())
    }
}
const SHAS: [&str; 2] = include!("meter/sha.in");
mod app {
    use super::{plan, platform, SHAS};
    pub mod report {
        include!(concat!(env!("I1_MODULE"), "/report_body.rs"));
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
    for job in plan(mode == Mode::Full, true) {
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
        row.summarize(&times, &[0.1; 3], &[0.1; 3]);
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
