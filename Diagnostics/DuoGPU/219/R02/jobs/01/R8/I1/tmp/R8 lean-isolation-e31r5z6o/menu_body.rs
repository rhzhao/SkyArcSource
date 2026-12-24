use super::{trial, Action, Client};


use plan::{Mode, Request};
use report::Report;
use std::{
    sync::{
        atomic::{AtomicU64, Ordering},
        Arc,
    },
    thread::JoinHandle,
};
use worker::Control;

const SHAS: [&str; 2] = crate::SHAS;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Button {
    Developer,
    Open,
    Quick,
    Full,
    Stop,
    Export,
    Back,
    Previous,
    Next,
}

#[derive(Default)]
pub(super) struct Page {
    pub developer: bool,
    pub busy: bool,
    pub export: bool,
    pub paging: bool,
    pub status: String,
    pub sub: String,
    pub metric: String,
    pub detail: String,
    pub footer: String,
}

// Only created for --meter menu. A dismissed or superseded request can
// never publish a late screenshot signal. A submitted drawable is not proof.
#[derive(Default)]
pub(super) struct Notice {
    state: Arc<AtomicU64>,
    retry_ticks: std::cell::Cell<u8>,
    // Main-thread only. Set exclusively for an otherwise idle screenshot draw.
    forced_redraw: std::cell::Cell<bool>,
}
impl Notice {
    // Low two bits: 0 ready to request, 1 attached, 2 confirmed, 3 backoff.
    // Bits 2..3 count failed attempts. Higher bits identify the foreground
    // generation. One CAS consumes an attempt and invalidates its callback.
    // MAX ends receipt attempts. The client can still redraw normally.
    const LIMIT: u64 = 3;
    fn failed(state: &AtomicU64, value: u64) {
        let attempts = ((value >> 2) & 3) + 1;
        let terminal = attempts >= Self::LIMIT;
        let next = if terminal {
            u64::MAX
        } else {
            (value & !3) + 4 + 3
        };
        if state
            .compare_exchange(value, next, Ordering::AcqRel, Ordering::Acquire)
            .is_ok()
            && terminal
        {
            eprintln!("Duo meter menu unconfirmed attempts={attempts} worker=false");
        }
    }
    fn defer(&self) {
        // A pressure notification by itself is not a draw attempt.
        let v = self.state.load(Ordering::Acquire);
        if v & 3 == 0 {
            let _ = self
                .state
                .compare_exchange(v, v | 3, Ordering::AcqRel, Ordering::Acquire);
        }
    }
    fn request(&self) -> bool {
        let value = self.state.load(Ordering::Acquire);
        match value & 3 {
            0 => true,
            3 if value != u64::MAX => {
                let ticks = self.retry_ticks.get();
                if ticks < 15 {
                    self.retry_ticks.set(ticks + 1);
                    return false;
                }
                self.retry_ticks.set(0);
                self.state
                    .compare_exchange(value, value & !3, Ordering::AcqRel, Ordering::Acquire)
                    .is_ok()
            }
            _ => false,
        }
    }
    fn invalidate(&self) {
        self.retry_ticks.set(0);
        let mut v = self.state.load(Ordering::Acquire);
        while v & 3 != 2 && v != u64::MAX {
            match self.state.compare_exchange_weak(
                v,
                // Exhaustion permanently closes this notice instead of reusing an old epoch.
                (v & !3).saturating_add(16),
                Ordering::AcqRel,
                Ordering::Acquire,
            ) {
                Ok(_) => break,
                Err(current) => v = current,
            }
        }
    }
    pub(super) fn unsubmitted(&self) {
        self.forced_redraw.set(false);
        let v = self.state.load(Ordering::Acquire);
        if v & 3 == 0 {
            Self::failed(&self.state, v);
        }
    }
    fn begin(&self) -> Option<u64> {
        self.forced_redraw.set(false);
        let v = self.state.load(Ordering::Acquire);
        // Backoff only limits *requests*. A naturally drawn, eligible HUD
        // can carry the receipt immediately, but under a fresh epoch.
        let epoch = match v & 3 {
            0 => v.checked_add(1)?,
            3 if v != u64::MAX => (v & !3) + 1,
            _ => return None,
        };
        self.state
            .compare_exchange(v, epoch, Ordering::AcqRel, Ordering::Acquire)
            .ok()?;
        self.retry_ticks.set(0);
        Some(epoch)
    }
    fn presented(state: &AtomicU64, epoch: u64, t: f64) -> bool {
        if epoch & 3 != 1 {
            return false;
        }
        if !t.is_finite() || t <= 0. {
            Self::failed(state, epoch);
            return false;
        }
        state
            .compare_exchange(epoch, epoch + 1, Ordering::AcqRel, Ordering::Acquire)
            .is_ok()
    }
}
impl Drop for Notice {
    fn drop(&mut self) {
        self.state.store(u64::MAX, Ordering::Release)
    }
}

struct Task {
    req: Request,
    recovery_blocked: std::cell::Cell<bool>,
    gate: Arc<Control>,
    worker: Option<JoinHandle<Report>>,
    resolved: bool,
}
impl Task {
    // Called on paths without a report from the worker. A panic cannot be
    // certified as zero submissions, even after draining a retained command.
    fn terminal(&self, error: &str, stop: Option<&'static str>, panic: bool) -> Report {
        if panic {
            self.gate.drain_after_panic();
        }
        let mut r = Report::new(&self.req);
        r.gpu = if panic {
            "worker interrupted"
        } else {
            "not started"
        }
        .into();
        r.retirement_unknown = panic;
        r.backgrounded = self.gate.backgrounded();
        if error.starts_with("RT OFF") {
            r.rt_reason = error.into();
        }
        r.finish(Err(error.into()), stop);
        r.log_retired();
        if self.req.automatic {
            r.export()
        }
        r
    }
    fn join(&mut self) -> Report {
        match self.worker.take().expect("meter handle").join() {
            Ok(r) => r,
            Err(_) => self.terminal("worker panic", None, true),
        }
    }
}
impl Drop for Task {
    fn drop(&mut self) {
        if self.resolved {
            return;
        }
        self.gate.cancel("closed");
        // Never join an unfinished thread on UIKit's exit path. The system
        // queue takes the sole join handle and owns it through file export.
        // No UI state or reference to Client is captured.
        let mut exit = Task {
            req: self.req.clone(),
            recovery_blocked: std::cell::Cell::new(true),
            gate: self.gate.clone(),
            worker: self.worker.take(),
            resolved: true,
        };
        eprintln!("Duo meter exit queued run={}", exit.req.run);
        platform::retire(move || {
            let r = if exit.worker.is_some() {
                exit.join()
            } else {
                exit.terminal("cancelled", exit.gate.stopped(), false)
            };
            r.log();
        });
    }
}

#[derive(Default)]
pub(super) struct Panel {
    developer: bool,
    task: Option<Task>,
    report: Option<Report>,
    index: usize,
    pub notice: Option<Notice>,
}
impl Panel {
    fn start(&mut self, req: Request) {
        self.notice = None;
        self.developer = false;
        self.index = 0;
        self.report = None;
        self.task = Some(Task {
            req,
            recovery_blocked: std::cell::Cell::new(false),
            gate: Arc::default(),
            worker: None,
            resolved: false,
        });
    }
    fn view(&self) -> Page {
        let mut p = Page {
            developer: self.developer,
            ..Default::default()
        };
        if let Some(t) = &self.task {
            p.busy = true;
            p.status = format!("正在运行  ·  {}", t.req.mode.name());
            p.sub = "测试期间保持前台，可随时停止".into();
            p.metric = if t.req.lean_host {
                "独立试验 · 结束后核验共享输入与运算结果".into()
            } else {
                "核对运算、访存与硬件求交".into()
            };
            p.detail = "停止后等待最后一次提交完成".into();
            p.footer = t.req.run.clone();
        } else if let Some(r) = &self.report {
            if r.reason.starts_with("RT OFF") {
                p.status = "光线追踪已关闭".into();
                p.sub = "本次未启动标尺".into();
                p.metric = "需要硬件光线追踪".into();
                p.detail = "请返回首页选择均衡或原生画质，并开启光追".into();
                p.footer = r.run.clone();
                return p;
            }
            let status = match r.status {
                "passed" => "已通过",
                "cancelled" => "已停止",
                _ => "校验失败",
            };
            p.status = format!("{status}  ·  有效 {}  ·  错误 {}", r.valid(), r.errors);
            if r.lean_host {
                p.status.insert_str(0, "试验 · ");
            }
            p.sub = if r.status != "passed" {
                r.reason.clone()
            } else if r.drift() {
                "检测到漂移，建议单独复测".into()
            } else {
                format!(
                    "热级 {} → {}  ·  峰值 {:.1} MiB",
                    r.thermal0,
                    r.thermal1,
                    r.peak_bytes as f64 / 1048576.
                )
            };
            if let Some(row) = r.tests.get(self.index) {
                p.metric = format!(
                    "{} / {}   {}  ×  {}",
                    self.index + 1,
                    r.tests.len(),
                    row.test,
                    row.n
                );
                p.detail = if let (Some(m), Some(q)) = (row.gpu_median_ms, row.gpu_p95_ms) {
                    format!("中位 {:.4}  ·  P95 {:.4} ms  ·  命中 {}", m, q, row.hits)
                } else {
                    format!(
                        "无有效计时  ·  核验 {} 次  ·  命中 {}",
                        row.checks, row.hits
                    )
                };
                p.paging = r.tests.len() > 1;
            }
            p.export = !r.saved;
            p.footer = if r.saved {
                format!("已导出  SkyTrials/{}", r.run)
            } else if !r.export_error.is_empty() {
                format!("导出失败  {}", r.export_error)
            } else {
                format!("本机保存到  SkyTrials/{}", r.run)
            };
        } else {
            p.status = "选择测试范围".into();
            p.sub = "运算、缓冲与纹理读取、硬件求交".into();
            p.metric = "快测  ·  基线与标准负载".into();
            p.detail = "完整  ·  加测工作集、射线方向和边界".into();
            p.footer = "结果保存在本机，仅用于检查性能漂移".into();
        }
        p
    }
}

impl Client {
    fn meter_refresh(&mut self) {
        self.ui.meter = self.meter.as_ref().map(|p| Arc::new(p.view()));
        self.hits.clear();
        self.release_controls();
        self.keys.clear();
        self.dirty = true;
    }
    pub(super) fn meter_stop(&self, reason: &'static str) {
        if let Some(m) = self.meter.as_ref() {
            if let Some(task) = &m.task {
                task.recovery_blocked.set(true);
                task.gate.cancel(reason);
            }
            if let Some(notice) = m.notice.as_ref() {
                match reason {
                    "background" => notice.invalidate(),
                    // Preserve an attached handler. Pressure must not issue
                    // a fresh frame or invalidate a valid pending receipt.
                    "memory" if self.gpu.ready() => {
                        // Leave a failed forced draw to the next tick. Deferring
                        // it here could hide the failure or charge it twice.
                        if !(notice.forced_redraw.get() && self.redraw) {
                            notice.defer();
                        }
                    }
                    _ => {}
                }
            }
        }
    }
    pub(super) fn meter_launch(&mut self, args: &[String]) -> bool {
        if !args.windows(2).any(|v| v[0] == "--duo" && v[1] == "meter") {
            return false;
        }
        if self.trial.is_some() {
            eprintln!("Duo meter rejected multiple modes");
            return false;
        }
        self.verify = false;
        self.tour = None;
        match plan::parse(args) {
            Ok(req) => {
                let mut m = Box::<Panel>::default();
                if req.mode == Mode::Menu {
                    m.notice = Some(Notice::default());
                } else {
                    m.start(req)
                }
                self.meter = Some(m);
                self.meter_refresh();
            }
            Err(e) => {
                eprintln!("Duo meter rejected {e}");
                self.message("GPU 标尺参数错误".into());
            }
        }
        true
    }
    pub(super) fn meter_action(&mut self, b: Button) {
        use Button::*;
        if self.session.is_some()
            || self.trial.is_some()
            || self.ui.mode != 0
            || self.verify
            || !self.active
        {
            return;
        }
        if b == Developer && self.ui.loading {
            return;
        }
        if b == Developer && self.meter.is_none() {
            // A diagnostic process can return to the home screen. The CLI
            // allow-list does not cover this manual route. Inspect argv only
            // on an actual tap, never in flight or in the frame loop.
            if std::env::args_os().any(|a| a == "--diag219" || a == "--map-cut219") {
                eprintln!("Duo meter rejected diagnostic launch");
                return;
            }
            self.meter = Some(Box::new(Panel {
                developer: true,
                ..Default::default()
            }));
            self.meter_refresh();
            return;
        }
        let Some(m) = self.meter.as_mut() else { return };
        if m.task.is_some() {
            if b == Stop {
                self.meter_stop("user")
            }
            return;
        }
        if b == Back {
            // Consume the panel once, after retirement. Discard any queued
            // screenshot request. The normal dirty home draw is sufficient.
            self.meter = None;
            self.redraw = false;
            self.meter_refresh();
            return;
        }
        match b {
            Open if m.developer => {
                m.developer = false;
            }
            Quick | Full if !m.developer => {
                m.start(Request {
                    mode: if b == Full { Mode::Full } else { Mode::Quick },
                    run: plan::unique(),
                    automatic: false,
                    dvfs_guard: false,
                    lean_host: false,
                    recovery: None,
                });
            }
            Export => {
                if let Some(r) = m.report.as_mut() {
                    r.export();
                    r.log()
                }
            }
            Previous | Next => {
                if let Some(r) = &m.report {
                    let n = r.tests.len().max(1);
                    m.index = (m.index + if b == Next { 1 } else { n - 1 }) % n;
                }
            }
            _ => return,
        }
        self.meter_refresh();
    }

    // True holds the already presented menu bitmap. While the private worker
    // runs, skip the normal scene pump, encoding and draw submission.
    pub(super) fn meter_tick(&mut self) -> bool {
        let Some(m) = self.meter.as_mut() else {
            return false;
        };
        let Some(t) = m.task.as_mut() else {
            if let Some(notice) = m.notice.as_ref().filter(|_| self.gpu.ready()) {
                // Only reclaim our own failed request. A resize, foreground
                // refresh or stream pump owns its retry until draw succeeds.
                if notice.forced_redraw.replace(false) && self.redraw {
                    notice.unsubmitted();
                    self.redraw = false;
                }
                // A natural frame can carry the receipt without changing
                // ownership of its redraw flag, even during backoff.
                if !self.dirty && !self.redraw && notice.request() {
                    notice.forced_redraw.set(true);
                    self.redraw = true;
                }
            }
            return false;
        };
        let report = if let Some(worker) = t.worker.as_ref() {
            if !worker.is_finished() {
                return true;
            }
            t.join()
        } else if let Some(reason) = t.gate.stopped() {
            t.terminal("cancelled", Some(reason), false)
        } else if self.gpu.failed {
            t.terminal("scene unavailable", None, false)
        } else {
            // Let the existing static-scene pump consume all terrain jobs.
            // Do not introduce another advance or force a preview frame.
            if self.dirty || self.redraw || !self.gpu.ready() || self.gpu.meter_streaming() {
                return false;
            }
            self.gpu.drain();
            if self.gpu.poll() {
                self.dirty = true;
                return false;
            }
            let rt = self.gpu.supports_rt() && self.rt && self.ui.quality != 0;
            eprintln!(
                "Duo meter isolated run={} streaming=false main_drained=true rt={rt}",
                t.req.run
            );
            if !rt {
                t.terminal("RT OFF: meter unavailable", None, false)
            } else {
                let gate = t.gate.clone();
                let req = t.req.clone();
                match std::thread::Builder::new()
                    .name("SkyArc GPU meter".into())
                    .spawn(move || worker::run(&req, &gate, rt))
                {
                    Ok(handle) => {
                        t.worker = Some(handle);
                        return true;
                    }
                    Err(e) => t.terminal(&e.to_string(), None, false),
                }
            }
        };
        t.resolved = true;
        report.log();
        // A matching library seal cannot identify a particular meter run.
        // Require the joined report to belong to this automatic request.
        let task_match = t.req.automatic
            && !t.req.dvfs_guard
            && !t.req.lean_host
            && t.req.mode == report.mode
            && t.req.run == report.run;
        let recovery = if t.req.recovery.is_some()
            && task_match
            && !t.recovery_blocked.get()
            && report.saved
            && report.handoff_safe()
            && self.active
            && self.rt
            && self.ui.quality != 0
            && self.gpu.supports_rt()
            && !self.gpu.meter_streaming()
        {
            t.req.recovery.take()
        } else {
            if t.req.recovery.is_some() {
                eprintln!("Duo meter recovery blocked run={} saved={} safe={} stop={} rt={} seal_match={} task_match={task_match}",
                    report.run, report.saved, report.handoff_safe(), t.recovery_blocked.get(),
                    self.gpu.supports_rt(), super::lab218::seal() == report.seal_after);
            }
            None
        };
        m.task = None;
        m.index = report
            .tests
            .iter()
            .position(|r| r.errors > 0)
            .or_else(|| report.tests.iter().position(|r| r.test == "alu"))
            .unwrap_or(0);
        m.report = Some(report);
        if let Some(args) = recovery {
            super::lab218::announce();
            if let Some(trial) = trial::Trial::new(&args) {
                self.meter = None;
                self.meter_refresh();
                self.trial = Some(trial);
                self.action(Action::Start);
                eprintln!("Duo meter recovery nora run={} meter_active=false", args[4]);
                return false;
            }
            eprintln!("Duo meter recovery rejected run={}", args[4]);
        }
        self.meter_refresh();
        false
    }
}

// Included inside the CPU-only meter module. The real process argv goes through
// the manual entry. Fake joins return a full synthetic report, without Metal.
#[test]
fn r8_entry_boundary() {
    let args: Vec<String> = std::env::args().skip_while(|s| s != "--").skip(1).collect();
    let expect = std::env::var("I1_EXPECT_ENTRY").unwrap() == "yes";
    let diag = std::env::var("I1_DIAG_INPUT").unwrap() == "yes";
    assert!(!args.is_empty());
    let mut home = Client {
        active: true,
        ..Default::default()
    };
    home.gpu.ready = true;
    assert!(!home.meter_launch(&args));
    home.meter_action(Button::Developer);
    home.meter_action(Button::Open);
    home.meter_action(Button::Quick);
    assert_eq!(
        home.meter.as_ref().is_some_and(|m| m.task.is_some()),
        expect
    );
    if expect {
        home.meter_action(Button::Stop);
        assert!(!home.meter_tick());
        assert!(home
            .meter
            .as_ref()
            .unwrap()
            .report
            .as_ref()
            .unwrap()
            .retired());
    } else {
        assert_eq!(home.refreshes, 0);
        assert!(!home.dirty && !home.redraw && home.meter.is_none() && home.ui.meter.is_none());
    }
    assert!(home.trial.is_none() && home.session.is_none() && home.gpu.drains == 0);
    if diag {
        for mode in ["quick", "full", "cancel", "fail", "menu"] {
            let mut launch = Client {
                active: true,
                ..Default::default()
            };
            let mut cli = ["--duo", "meter", "--meter", mode, "--run", "Mixed"]
                .map(str::to_string)
                .to_vec();
            if mode != "menu" {
                cli.extend(["--meter-recover", "nora"].map(str::to_string));
            }
            cli.extend(args.clone());
            assert!(launch.meter_launch(&cli));
            assert!(launch.meter.is_none() && launch.trial.is_none() && launch.session.is_none());
            assert!(!launch.meter_tick() && launch.gpu.drains == 0);
        }
    }
}

#[test]
fn r8_recovery_owner() {
    let parent = std::env::var("I1_PARENT").unwrap() == "yes";
    for mode in [Mode::Quick, Mode::Full, Mode::Cancel, Mode::Fail] {
        for fault in [
            "none",
            "run",
            "mode",
            "manual",
            "guard",
            #[cfg(i1_lean)]
            "lean",
            "lost",
            "gpu",
            "old",
            "unrequested",
            "chain",
        ] {
            let mut c = Client {
                active: true,
                rt: true,
                ..Default::default()
            };
            c.gpu.ready = true;
            c.ui.quality = 1;
            let mut r = super::fixture(mode);
            r.saved = true;
            assert!(r.handoff_safe());
            let label = r.run.clone();
            let requested = if fault == "mode" {
                if mode == Mode::Full {
                    Mode::Quick
                } else {
                    Mode::Full
                }
            } else {
                mode
            };
            let args = [
                "--duo",
                "meter",
                "--meter",
                requested.name(),
                "--run",
                &label,
                "--meter-recover",
                "nora",
            ]
            .map(str::to_owned);
            assert!(c.meter_launch(&args));
            let task = c.meter.as_mut().unwrap().task.as_mut().unwrap();
            match fault {
                "run" => r.run.push_str("-stale"),
                "manual" => task.req.automatic = false,
                "guard" => task.req.dvfs_guard = true,
                #[cfg(i1_lean)]
                "lean" => task.req.lean_host = true,
                "lost" => r.missing_callback = Some((4, 0, 1)),
                "gpu" => r.metal_error = Some((5, 7, 1)),
                "old" => r.seal_after = "stale".into(),
                "unrequested" => r.recovery_requested = false,
                "chain" => {
                    r.app_libraries["entry"] = serde_json::json!({
                        "kind":"cold-map","gen":17,"program":52,"committed":true,
                        "gpu":"completed","presented":0.0,"confirmed":true
                    })
                }
                _ => {}
            }
            task.worker = Some(std::thread::spawn(move || r));
            while !task.worker.as_ref().unwrap().is_finished() {
                std::thread::yield_now()
            }
            assert!(!c.meter_tick());
            let accept = fault == "none"
                || (parent && matches!(fault, "run" | "mode" | "manual" | "guard" | "lean"));
            assert_eq!(c.session.is_some(), accept, "{mode:?} {fault}");
            assert_eq!(c.trial.is_some(), accept);
            assert_eq!(c.meter.is_none(), accept);
            if !accept {
                let panel = c.meter.as_ref().unwrap();
                assert!(panel.task.is_none());
                let retained = panel.report.as_ref().unwrap();
                assert!(retained.saved && retained.mode == mode);
                assert_eq!(
                    retained.run,
                    if fault == "run" {
                        format!("{label}-stale")
                    } else {
                        label
                    }
                );
            }
        }
    }
}
