//! Publish one complete directory per run with an exclusive Darwin rename.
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
    pub run_thermal_drift: bool,
    pub drift_class: &'static str,
    pub gpu_duty: Option<f64>,
    pub max_gap_ms: Option<f64>,
    pub pre_warmup_gap_ms: Option<f64>,
    pub bracket_max_gap_ms: Option<f64>,
    pub post_warmup_cpu_ms: Option<f64>,
    pub settle_trigger_ms: Option<f64>,
    pub pstate_unsettled: bool,
    pub thermal_drift: bool,
    pub control_drift: bool,
    pub control_skipped: bool,
    pub drift_incomplete: bool,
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
            run_thermal_drift: false,
            drift_class: "incomplete",
            gpu_duty: None,
            max_gap_ms: None,
            pre_warmup_gap_ms: None,
            bracket_max_gap_ms: None,
            post_warmup_cpu_ms: None,
            settle_trigger_ms: None,
            pstate_unsettled: false,
            thermal_drift: false,
            control_drift: false,
            control_skipped: false,
            drift_incomplete: true,
            checks: 0,
            control_before_ms: None,
            control_after_ms: None,
            missed_timestamps: 0,
        }
    }
    pub fn summarize(&mut self, times: &[f64], before: &[f64], after: &[f64], cancelled: bool) {
        self.thermal1 = heat();
        self.valid = times.len();
        (self.gpu_median_ms, self.gpu_p95_ms) = stats(times);
        self.control_before_ms = stats(before).0;
        self.control_after_ms = stats(after).0;
        self.thermal_drift |= self.thermal0 != self.thermal1;
        self.drift_incomplete = before.len() != 3 || after.len() != 3;
        self.control_skipped = cancelled || self.drift_incomplete;
        self.control_drift = !self.control_skipped && drift(before, after);
        self.drift = self.thermal_drift || self.control_drift;
    }
}

fn thermal_changed(s: &Value, baseline: isize) -> bool {
    ["thermal0", "thermal1"]
        .iter()
        .any(|&k| s[k].as_i64().is_some_and(|t| t != baseline as i64))
}

impl Row {
    fn diagnose(&mut self, base: isize, samples: &[Value], controls: &[Value]) {
        let mut group: Vec<_> = samples
            .iter()
            .chain(controls)
            .filter(|s| {
                s["block"] == self.test && s["block_n"] == self.n && s["role"] != "reference_warmup"
            })
            .collect();
        group.sort_by_key(|s| s["command"].as_u64());
        self.run_thermal_drift = self.thermal0 != base
            || self.thermal1 != base
            || group.iter().any(|s| thermal_changed(s, base));
        self.max_gap_ms = group
            .iter()
            .filter_map(|s| s["gpu_gap_ms"].as_f64())
            .reduce(f64::max);
        self.pre_warmup_gap_ms = group
            .first()
            .filter(|s| s["role"] == "warmup")
            .and_then(|s| s["gpu_gap_ms"].as_f64());
        // Only gaps whose two endpoints lie inside the control bracket count.
        // Exclude preparation, warmup, settle probes and the gap into before[0].
        self.bracket_max_gap_ms = (|| {
            if self.drift_incomplete {
                return None;
            }
            let first = group
                .iter()
                .position(|s| s["role"] == "before" && s["ordinal"] == 0)?;
            let last = group
                .iter()
                .rposition(|s| s["role"] == "after" && s["ordinal"] == 2)?;
            if first >= last {
                return None;
            }
            group[first + 1..=last]
                .iter()
                .try_fold(0.0_f64, |max, s| Some(max.max(s["gpu_gap_ms"].as_f64()?)))
        })();
        // Never bridge missing/overlapping stamps, or infer a duty cycle
        // from endpoints when a command in between was not observed.
        self.gpu_duty = (|| {
            if self.drift_incomplete {
                return None;
            }
            let first = group.first()?["gpu_start"].as_f64()?;
            let last = group.last()?["gpu_end"].as_f64()?;
            if first <= 0. || last <= first {
                return None;
            }
            let mut sum = 0.;
            for (i, s) in group.iter().enumerate() {
                if i > 0 && s["gpu_gap_ms"].is_null() {
                    return None;
                }
                sum += s["gpu_ms"].as_f64()?;
            }
            let duty = sum / ((last - first) * 1000.);
            (0.0..=1.0000001).contains(&duty).then_some(duty.min(1.))
        })();
        let times: Vec<_> = group
            .iter()
            .filter(|s| s["valid"] == true && s["role"] == "sample")
            .filter_map(|s| s["gpu_ms"].as_f64())
            .collect();
        self.drift_class = super::plan::drift_class(
            self.run_thermal_drift || self.thermal_drift,
            self.control_skipped,
            self.control_drift,
            self.control_before_ms,
            self.control_after_ms,
            self.bracket_max_gap_ms,
            if self.missed_timestamps == 0 {
                &times
            } else {
                &[]
            },
        );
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
    pub seal_before: String,
    pub seal_after: String,
    pub metadata_stable: bool,
    pub metal_error: Option<(isize, isize, u64)>,
    pub retirement_unknown: bool,
    pub thermal0: isize,
    pub thermal1: isize,
    pub footprint_before: Option<u64>,
    pub footprint_after: Option<u64>,
    pub initial_bytes: u64,
    pub peak_bytes: u64,
    pub retired_bytes: u64,
    pub compile_ms: f64,
    pub warmup_ms: f64,
    pub setup_ms: f64,
    pub samples: Vec<Value>,
    pub settle_samples: Vec<Value>,
    pub dvfs_guard: bool,
    pub lean_host: bool,
    pub deferred_verified: bool,
    pub deferred_verify_ms: Option<f64>,
    pub fixture_audit: Value,
    pub backgrounded: bool,
    pub missing_callback: Option<(isize, isize, u64)>,
    pub receipt_grace_commands: Vec<u64>,
    pub recovery_requested: bool,
    last_stamp: Option<(u64, f64)>,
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
// During early cancellation the loader may still be publishing its six
// library picks, resources and content. Sample a stable interval only. Each
// of those slots is write-once. Never wait for an incomplete scene to load.
fn observed_libraries() -> (Value, String) {
    let mut before = super::super::lab218::seal();
    for _ in 0..10 {
        let observed: Value =
            serde_json::from_str(&super::super::lab218::meta_json()).unwrap_or(Value::Null);
        let after = super::super::lab218::seal();
        if before == after && observed["seal"] == before {
            return (observed, before);
        }
        before = after;
    }
    // A malformed or continuously changing provider cannot certify a run.
    (Value::Null, String::new())
}

impl Report {
    pub fn new(req: &Request) -> Self {
        let (build, os, model) = platform::identity();
        let thermal0 = heat();
        let (app_libraries, seal_before) = observed_libraries();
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
            app_libraries,
            seal_before,
            seal_after: String::new(),
            metadata_stable: false,
            metal_error: None,
            retirement_unknown: false,
            thermal0,
            thermal1: thermal0,
            footprint_before: platform::footprint(),
            footprint_after: None,
            initial_bytes: 0,
            peak_bytes: 0,
            retired_bytes: 0,
            compile_ms: 0.,
            warmup_ms: 0.,
            setup_ms: 0.,
            samples: vec![],
            settle_samples: vec![],
            dvfs_guard: req.dvfs_guard,
            lean_host: req.lean_host,
            deferred_verified: false,
            deferred_verify_ms: None,
            fixture_audit: Value::Null,
            backgrounded: false,
            missing_callback: None,
            receipt_grace_commands: Vec::new(),
            recovery_requested: req.recovery.is_some(),
            last_stamp: None,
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
    pub fn missing_receipt(&mut self, status: isize, code: isize, gpu_error: bool) {
        let record = (status, code, self.submitted);
        self.missing_callback = Some(record);
        if gpu_error {
            self.metal_error = Some(record);
        }
    }
    pub fn record_sample(&mut self, mut sample: Value) {
        let start = sample["gpu_start"].as_f64().unwrap_or(0.);
        let end = sample["gpu_end"].as_f64().unwrap_or(0.);
        let stamp_valid = start > 0. && end >= start && !sample["gpu_ms"].is_null();
        let gap = self.last_stamp.and_then(|(cmd, prev)| {
            (stamp_valid && cmd + 1 == self.submitted && start >= prev)
                .then_some((start - prev) * 1000.)
        });
        self.last_stamp = stamp_valid.then_some((self.submitted, end));
        sample["command"] = json!(self.submitted);
        sample["gpu_gap_ms"] = json!(gap);
        if sample["role"] == "dvfs_settle" {
            self.settle_samples.push(sample);
        } else {
            self.samples.push(sample);
        }
    }
    pub fn drift(&self) -> bool {
        self.thermal0 != self.thermal1
            || self.tests.iter().any(|r| {
                r.drift
                    || r.run_thermal_drift
                    || r.thermal0 != self.thermal0
                    || r.thermal1 != self.thermal0
            })
            || self
                .samples
                .iter()
                .chain(&self.settle_samples)
                .any(|s| thermal_changed(s, self.thermal0))
    }
    fn drift_reasons(&self) -> Vec<String> {
        let mut reasons = vec![];
        if self.thermal0 != self.thermal1 {
            reasons.push("thermal:run".into());
        }
        if self
            .samples
            .iter()
            .any(|s| s["role"] == "reference_warmup" && thermal_changed(s, self.thermal0))
        {
            reasons.push("thermal:reference_warmup".into());
        }
        for r in &self.tests {
            if r.run_thermal_drift || r.thermal0 != self.thermal0 || r.thermal1 != self.thermal0 {
                reasons.push(format!("thermal:run:{}:{}", r.test, r.n));
            }
            if r.thermal_drift {
                reasons.push(format!("thermal:{}:{}", r.test, r.n));
            }
            if r.control_drift {
                reasons.push(format!("writes:{}:{}", r.test, r.n));
            }
        }
        reasons
    }
    pub fn content_bound(&self) -> bool {
        self.submitted > 0
            && !self.retirement_unknown
            && self.app_libraries["seal_version"] == 2
            && self.app_libraries["content"].as_str().is_some_and(|s| {
                s.len() == 16
                    && s.bytes()
                        .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
            })
    }
    pub fn handoff_safe(&self) -> bool {
        self.recovery_requested
            && !self.dvfs_guard
            && !self.lean_host
            && self.content_bound()
            && self.recovery_safe()
            && self.seal_after == super::super::lab218::seal()
            && serde_json::from_str::<Value>(&super::super::lab218::meta_json())
                .is_ok_and(|current| current == self.app_libraries)
    }
    pub fn retired(&self) -> bool {
        !self.retirement_unknown && self.live == 0 && self.submitted == self.completed
    }
    pub fn recovery_safe(&self) -> bool {
        self.expected()
            && self.retired()
            && self.submitted > 0
            && self.rt
            && self.metal_error.is_none()
            && self.metadata_stable
            && self.seal_before == self.seal_after
            && self.app_libraries["requested"] == "A"
            && self.app_libraries["actual"] == "A"
            && self.app_libraries["partial"] == ""
    }
    pub fn log_retired(&self) {
        eprintln!("Duo meter retired run={} created={} live={} submitted={} completed={} initial_bytes={} peak_bytes={} retired_bytes={} confirmed={} seal_before={} seal_after={} stable={} metal_error={:?}",
            self.run,self.created,self.live,self.submitted,self.completed,self.initial_bytes,self.peak_bytes,self.retired_bytes,
            self.retired(),self.seal_before,self.seal_after,self.metadata_stable,self.metal_error);
    }
    pub fn finish(&mut self, result: Result<(), String>, stop: Option<&'static str>) {
        self.status = "failed";
        // Discard provisional counts on any incomplete audit, retaining the
        // raw stamps and individual receipts for diagnosis.
        if self.lean_host && !self.deferred_verified {
            for sample in &mut self.samples {
                sample["valid"] = json!(false);
            }
            for row in &mut self.tests {
                row.valid = 0;
                row.gpu_median_ms = None;
                row.gpu_p95_ms = None;
            }
        }
        self.footprint_after = platform::footprint();
        self.thermal1 = heat();
        self.seal_after = super::super::lab218::seal();
        for row in &mut self.tests {
            row.diagnose(self.thermal0, &self.samples, &self.settle_samples);
        }
        self.metadata_stable = self.submitted > 0
            && !self.retirement_unknown
            && (!self.recovery_requested || self.content_bound())
            && !self.seal_before.is_empty()
            && self.seal_before == self.seal_after
            && self.app_libraries["seal"] == self.seal_before
            && self.app_libraries["resources"]
                .as_str()
                .is_some_and(|s| !s.is_empty())
            && serde_json::from_str::<Value>(&super::super::lab218::meta_json())
                .is_ok_and(|after| after == self.app_libraries);
        let failure = result.err().filter(|r| r != "cancelled" || stop.is_none());
        if self.retirement_unknown {
            self.reason = "worker panic: retirement unconfirmed".into();
            self.errors += 1;
        } else if self.live != 0 {
            self.reason = "meter resource leak".into();
            self.errors += 1;
        } else if self.completed != self.submitted {
            self.reason = if self.missing_callback.is_some() {
                "missing Metal completion callback"
            } else {
                "callback count mismatch"
            }
            .into();
            self.errors += 1;
        } else if self.submitted > 0 && !self.metadata_stable {
            self.reason = "invalid or changed app library / resource snapshot".into();
            self.errors += 1;
        } else if let Some(e) = failure {
            self.reason = e;
            self.errors = self.errors.max(1);
        } else if let Some(e) = stop {
            self.reason = e.into();
            self.status = "cancelled";
        } else if self.lean_host
            && (!self.deferred_verified || self.dvfs_guard || self.recovery_requested)
        {
            self.reason = "uncertified isolated audit".into();
            self.errors = self.errors.max(1);
        } else if self.errors != 0
            || !self.rt
            || self.valid() == 0
            || self.tests.iter().any(|r| r.drift_incomplete)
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
        if !self.rt
            || self.backgrounded
            || self.metal_error.is_some()
            || self.missing_callback.is_some()
        {
            return false;
        }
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
        if self.lean_host {
            eprintln!(
                "Duo meter lean run={} deferred_verified={} verify_ms={:?} audit={}",
                self.run, self.deferred_verified, self.deferred_verify_ms, self.fixture_audit
            );
        }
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
        if path.try_exists()? {
            return Err(io::Error::new(
                io::ErrorKind::AlreadyExists,
                "meter run exists",
            ));
        }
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
            ("phys_footprint_before", json!(self.footprint_before)),
            ("phys_footprint_after", json!(self.footprint_after)) ,
            ("retired_bytes", json!(self.retired_bytes)),
            (
                "memory_scope",
                json!("sampled MTLDevice.currentAllocatedSize, app-wide"),
            ),
            ("compile_ms", json!(self.compile_ms)),
            ("warmup_ms", json!(self.warmup_ms)),
            ("warmup_scope", json!("reference_warmup + warmup commit-to-completion and callback wall time, no CPU poison or inspection")),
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
        checks["drift_version"] = json!(3);
        checks["gap_version"] = json!(2);
        // A caught panic may have lost the ledger. Never certify it as a
        // known zero-submission run, even though this fallback report starts at 0.
        checks["pre_submit"] = json!(self.submitted == 0 && !self.retirement_unknown);
        checks["retirement_unknown"] = json!(self.retirement_unknown);
        checks["receipt_grace_commands"] = json!(self.receipt_grace_commands);
        checks["dvfs_guard"] = json!(self.dvfs_guard);
        if self.lean_host {
            checks["lean_host"] = json!(true);
            checks["deferred_verified"] = json!(self.deferred_verified);
            checks["deferred_verify_ms"] = json!(self.deferred_verify_ms);
            checks["fixture_audit"] = self.fixture_audit.clone();
        }
        checks["settle_samples"] = json!(self.settle_samples);
        checks["backgrounded"] = json!(self.backgrounded);
        checks["missing_callback"] = json!(self
            .missing_callback
            .map(|(status, code, command)| json!({"status":status,"code":code,"command":command})));
        checks["recovery_requested"] = json!(self.recovery_requested);
        checks["content_bound"] = json!(self.content_bound());
        checks["drift_rule"]=json!("thermal change or complete 3+3 pair with |after-before| > max(0.05 ms, 20% of before). No FPS adjustment");
        checks["drift_reasons"] = json!(self.drift_reasons());
        checks["drift_incomplete"] =
            json!(self.tests.is_empty() || self.tests.iter().any(|r| r.drift_incomplete));
        checks["retired"] = json!(self.retired());
        checks["recovery_seal"] = json!({
            "seal":[self.seal_before,self.seal_after],
            "content":self.app_libraries["content"],"seal_version":self.app_libraries["seal_version"],
            "thermal":[self.thermal0,self.thermal1],
            "metal_allocated_bytes":[self.initial_bytes,self.retired_bytes],
            "process_phys_footprint_bytes":[self.footprint_before,self.footprint_after],
            "submitted":self.submitted,"completed":self.completed,"live":self.live,
            "retired":self.retired(),"metadata_stable":self.metadata_stable
        });
        checks["live"] = json!(self.live);
        checks["seal_before"] = json!(self.seal_before);
        checks["seal_after"] = json!(self.seal_after);
        checks["metadata_stable"] = json!(self.metadata_stable);
        checks["recovery_safe"] = json!(self.recovery_safe());
        checks["metal_error"] = json!(self
            .metal_error
            .map(|(status, code, command)| json!({"status":status,"code":code,"command":command})));
        checks["resources"] = json!({"created":self.created,"live":self.live,"peak":self.peak_objects,
            "scope":"Rust owned queue, library, PSOs, buffers, textures and BLAS"});
        checks["submitted"] = json!(self.submitted);
        checks["completed"] = json!(self.completed);
        checks["injected"] = json!(self.injected);
        checks["tests"] = json!(self.tests);
        checks["samples"] = json!(self.samples);
        stage(&path, |dir| {
            publish(dir, "meter.csv", csv.as_bytes())?;
            publish(dir, "device.json", &serde_json::to_vec_pretty(&device)?)?;
            publish(dir, "checks.json", &serde_json::to_vec_pretty(&checks)?)
        })
    }
}
pub fn directory(run: &str) -> io::Result<PathBuf> {
    Ok(
        PathBuf::from(std::env::var_os("HOME").ok_or_else(|| io::Error::other("missing HOME"))?)
            .join("Documents/SkyTrials")
            .join(run),
    )
}
fn stage(path: &Path, write: impl FnOnce(&Path) -> io::Result<()>) -> io::Result<()> {
    use std::{
        ffi::CString,
        os::unix::ffi::OsStrExt,
        sync::atomic::{AtomicU64, Ordering},
    };
    static COUNTER: AtomicU64 = AtomicU64::new(0);
    // Same APFS parent, unique private staging name. Never reopen or remove a
    // directory belonging to an older run, even after an interrupted process.
    let dir = loop {
        let id = COUNTER.fetch_add(1, Ordering::Relaxed);
        let candidate = path.with_file_name(format!(".i1-{}-{id}", std::process::id()));
        match fs::create_dir(&candidate) {
            Ok(()) => break candidate,
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
            Err(e) => return Err(e),
        }
    };
    let result = write(&dir).and_then(|()| {
        extern "C" {
            fn renamex_np(
                from: *const std::ffi::c_char,
                to: *const std::ffi::c_char,
                flags: u32,
            ) -> i32;
        }
        const RENAME_EXCL: u32 = 0x00000004; // Darwin sys/stdio.h, iOS 10+
        let from = CString::new(dir.as_os_str().as_bytes())?;
        let to = CString::new(path.as_os_str().as_bytes())?;
        // SAFETY: both C strings are owned, NUL terminated and live across
        // this call. EXCL atomically rejects an existing directory or symlink.
        if unsafe { renamex_np(from.as_ptr(), to.as_ptr(), RENAME_EXCL) } == 0 {
            Ok(())
        } else {
            Err(io::Error::last_os_error())
        }
    });
    if result.is_err() {
        for name in ["meter.csv", "device.json", "checks.json"] {
            let _ = fs::remove_file(dir.join(name));
        }
        let _ = fs::remove_dir(&dir);
    }
    result
}
fn publish(dir: &Path, name: &str, bytes: &[u8]) -> io::Result<()> {
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join(name))?;
    file.write_all(bytes)?;
    file.sync_all()
}
