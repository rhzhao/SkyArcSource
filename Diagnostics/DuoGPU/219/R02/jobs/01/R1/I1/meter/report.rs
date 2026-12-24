//! Export exactly one independent record per run. checks.json is the commit marker.
use super::plan::{drift, stats, Job, Mode, Request};
use super::platform;
pub use super::platform::heat;
use serde::Serialize;
use serde_json::{json, Value};
use std::{
    fs,
    io::{self, Write},
    path::{Path, PathBuf},
};
#[derive(Serialize)]
pub struct Row {
    pub test: &'static str,
    pub n: usize,
    pub loops: u32,
    pub valid: usize,
    pub gpu_median_ms: Option<f64>,
    pub gpu_p95_ms: Option<f64>,
    pub hits: u64,
    pub errors: u64,
    pub thermal0: isize,
    pub thermal1: isize,
    pub peak_bytes: u64,
    pub drift: bool,
    pub checks: usize,
    pub control_before_ms: Option<f64>,
    pub control_after_ms: Option<f64>,
    pub missed_timestamps: usize,
}
impl Row {
    pub fn new(job: Job) -> Self {
        let h = heat();
        Self {
            test: job.label,
            n: job.n,
            loops: job.loops(),
            valid: 0,
            gpu_median_ms: None,
            gpu_p95_ms: None,
            hits: 0,
            errors: 0,
            thermal0: h,
            thermal1: h,
            peak_bytes: 0,
            drift: false,
            checks: 0,
            control_before_ms: None,
            control_after_ms: None,
            missed_timestamps: 0,
        }
    }
    pub fn summarize(&mut self, times: &[f64], before: &[f64], after: &[f64]) {
        self.thermal1 = heat();
        self.valid = times.len();
        (self.gpu_median_ms, self.gpu_p95_ms) = stats(times);
        self.control_before_ms = stats(before).0;
        self.control_after_ms = stats(after).0;
        self.drift |= self.thermal0 != self.thermal1 || drift(before, after);
    }
}

pub struct Report {
    pub run: String,
    pub mode: Mode,
    pub status: &'static str,
    pub reason: String,
    pub build: String,
    pub os: String,
    pub model: String,
    pub gpu: String,
    pub rt: bool,
    pub rt_reason: String,
    pub library_sha256: &'static str,
    pub app_libraries: Value,
    pub thermal0: isize,
    pub thermal1: isize,
    pub initial_bytes: u64,
    pub peak_bytes: u64,
    pub retired_bytes: u64,
    pub compile_ms: f64,
    pub warmup_ms: f64,
    pub setup_ms: f64,
    pub samples: Vec<Value>,
    pub tests: Vec<Row>,
    pub errors: u64,
    pub submitted: u64,
    pub completed: u64,
    pub created: u64,
    pub live: u64,
    pub peak_objects: u64,
    pub injected: bool,
    pub saved: bool,
    pub export_error: String,
}
impl Report {
    pub fn new(req: &Request) -> Self {
        let (build, os, model) = platform::identity();
        let thermal0 = heat();
        Self {
            run: req.run.clone(),
            mode: req.mode,
            status: "failed",
            reason: String::new(),
            build,
            os,
            model,
            gpu: String::new(),
            rt: false,
            rt_reason: String::new(),
            library_sha256: super::SHAS[0],
            app_libraries: serde_json::from_str(&super::super::lab218::meta_json())
                .unwrap_or(Value::Null),
            thermal0,
            thermal1: thermal0,
            initial_bytes: 0,
            peak_bytes: 0,
            retired_bytes: 0,
            compile_ms: 0.,
            warmup_ms: 0.,
            setup_ms: 0.,
            samples: vec![],
            tests: vec![],
            errors: 0,
            submitted: 0,
            completed: 0,
            created: 0,
            live: 0,
            peak_objects: 0,
            injected: false,
            saved: false,
            export_error: String::new(),
        }
    }
    pub fn valid(&self) -> usize {
        self.tests.iter().map(|r| r.valid).sum()
    }
    pub fn drift(&self) -> bool {
        self.thermal0 != self.thermal1 || self.tests.iter().any(|r| r.drift)
    }
    pub fn finish(&mut self, result: Result<(), String>, stop: Option<&'static str>) {
        self.thermal1 = heat();
        let failure = result.err().filter(|r| r != "cancelled");
        if self.live != 0 {
            self.reason = "meter resource leak".into();
            self.errors += 1;
        } else if self.completed != self.submitted {
            self.reason = "callback count mismatch".into();
            self.errors += 1;
        } else if let Some(e) = failure {
            self.reason = e;
            self.errors = self.errors.max(1);
        } else if let Some(e) = stop {
            self.reason = e.into();
            self.status = "cancelled";
        } else if self.errors != 0
            || !self.rt
            || self.valid() == 0
            || self.injected
            || self.build.is_empty()
            || self.model == "unknown"
            || self.os.is_empty()
            || !self.app_libraries.is_object()
        {
            self.reason = "incomplete measurement or device metadata".into();
            self.errors = self.errors.max(1);
        } else {
            self.status = "passed";
            self.reason = "ok".into();
        }
    }
    pub fn expected(&self) -> bool {
        match self.mode {
            Mode::Fail => {
                self.status == "failed"
                    && self.injected
                    && self.errors == 1
                    && self.reason.starts_with("injected")
            }
            Mode::Cancel => {
                self.status == "cancelled" && self.reason == "auto-cancel" && self.completed > 0
            }
            _ => self.status == "passed",
        }
    }
    pub fn export(&mut self) {
        if self.saved {
            return;
        }
        match self.write_all() {
            Ok(()) => {
                self.saved = true;
                self.export_error.clear();
            }
            Err(e) => {
                self.export_error = e.to_string();
                eprintln!("Duo meter export error run={} error={e}", self.run);
            }
        }
    }
    pub fn log(&self) {
        eprintln!("Duo meter done run={} status={} exported={} mode={} valid={} errors={} drift={} submitted={} completed={} live={} reason={:?}",
            self.run,self.status,self.saved,self.mode.name(),self.valid(),self.errors,self.drift(),self.submitted,self.completed,self.live,self.reason);
    }
    fn common(&self) -> Value {
        json!({"schema":1,"run":self.run,"mode":self.mode.name(),"status":self.status,
            "cancelled":self.status=="cancelled","build":self.build,"library_sha256":self.library_sha256})
    }
    fn write_all(&self) -> io::Result<()> {
        let path = directory(&self.run)?;
        fs::create_dir_all(
            path.parent()
                .ok_or_else(|| io::Error::other("missing parent"))?,
        )?;
        // Reserve once. Never merge an existing export, even when the label matches.
        fs::create_dir(&path)?;
        let mut csv=String::from("run,mode,test,n,loops,valid,gpu_median_ms,gpu_p95_ms,hits,errors,thermal0,thermal1,peak_bytes,cancelled,drift,checks,control_before_ms,control_after_ms,missed_timestamps\n");
        let ms = |x: Option<f64>| x.map(|v| format!("{v:.9}")).unwrap_or_default();
        for r in &self.tests {
            csv.push_str(&format!(
                "{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}\n",
                self.run,
                self.mode.name(),
                r.test,
                r.n,
                r.loops,
                r.valid,
                ms(r.gpu_median_ms),
                ms(r.gpu_p95_ms),
                r.hits,
                r.errors,
                r.thermal0,
                r.thermal1,
                r.peak_bytes,
                self.status == "cancelled",
                r.drift,
                r.checks,
                ms(r.control_before_ms),
                ms(r.control_after_ms),
                r.missed_timestamps
            ))
        }
        let mut device = self.common();
        for (k, v) in [
            ("model", json!(self.model)),
            ("os", json!(self.os)),
            ("gpu", json!(self.gpu)),
            ("chip", json!("unverified")),
            ("app_libraries", self.app_libraries.clone()),
            ("thermal0", json!(self.thermal0)),
            ("thermal1", json!(self.thermal1)),
            ("peak_bytes", json!(self.peak_bytes)),
            ("initial_bytes", json!(self.initial_bytes)),
            ("retired_bytes", json!(self.retired_bytes)),
            (
                "memory_scope",
                json!("sampled MTLDevice.currentAllocatedSize, app-wide"),
            ),
            ("compile_ms", json!(self.compile_ms)),
            ("warmup_ms", json!(self.warmup_ms)),
            ("setup_ms", json!(self.setup_ms)),
            ("rt", json!(self.rt)),
            ("rt_reason", json!(self.rt_reason)),
            ("library_kind", json!("MSL source with METER_RT prefix")),
            ("version", json!(env!("CARGO_PKG_VERSION"))),
        ] {
            device[k] = v;
        }
        let mut checks = self.common();
        checks["reason"] = json!(self.reason);
        checks["errors"] = json!(self.errors);
        checks["valid"] = json!(self.valid());
        checks["drift"] = json!(self.drift());
        checks["drift_rule"]=json!("thermal change, incomplete pair or |after-before| > max(0.05 ms, 20% of before). No FPS adjustment");
        checks["resources"] = json!({"created":self.created,"live":self.live,"peak":self.peak_objects,
            "scope":"Rust owned queue, library, PSOs, buffers, textures and BLAS"});
        checks["submitted"] = json!(self.submitted);
        checks["completed"] = json!(self.completed);
        checks["injected"] = json!(self.injected);
        checks["tests"] = json!(self.tests);
        checks["samples"] = json!(self.samples);
        publish(&path, "meter.csv", csv.as_bytes())?;
        publish(&path, "device.json", &serde_json::to_vec_pretty(&device)?)?;
        publish(&path, "checks.json", &serde_json::to_vec_pretty(&checks)?)?;
        Ok(())
    }
}
pub fn directory(run: &str) -> io::Result<PathBuf> {
    Ok(
        PathBuf::from(std::env::var_os("HOME").ok_or_else(|| io::Error::other("missing HOME"))?)
            .join("Documents/SkyTrials")
            .join(run),
    )
}
fn publish(dir: &Path, name: &str, bytes: &[u8]) -> io::Result<()> {
    let tmp = dir.join(format!(".{name}.partial"));
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp)?;
    file.write_all(bytes)?;
    file.sync_all()?;
    drop(file);
    fs::rename(tmp, dir.join(name))
}
