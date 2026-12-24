//! iOS internal menu only. Nothing is started or allocated on a normal flight.
mod plan;
mod platform;
mod report;
mod verify;
mod worker;
use super::{trial, Action, Client};
use block2::RcBlock;
use objc::{msg_send, runtime::Object, sel, sel_impl};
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

const SHAS: [&str; 2] = include!("meter/sha.in");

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
pub(super) struct Notice(Arc<AtomicU64>);
impl Notice {
    fn waiting(&self) -> bool {
        self.0.load(Ordering::Acquire) % 2 == 0
    }
    fn presented(state: &AtomicU64, epoch: u64, t: f64) -> bool {
        epoch % 2 == 0
            && t.is_finite()
            && t > 0.
            && state
                .compare_exchange(epoch, epoch + 1, Ordering::AcqRel, Ordering::Acquire)
                .is_ok()
    }
    pub(super) fn attach(&self, drawable: &metal::MetalDrawableRef, out: [u32; 2]) {
        let epoch = self.0.load(Ordering::Acquire);
        if epoch % 2 != 0 {
            return;
        }
        let state = self.0.clone();
        let handler = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let t: f64 = unsafe { msg_send![obj, presentedTime] };
            if Notice::presented(&state, epoch, t) {
                eprintln!(
                    "Duo meter menu ready presented={t:.9} width={} height={} worker=false",
                    out[0], out[1]
                );
            }
        });
        unsafe {
            let ptr: *mut Object = std::ptr::from_ref(&*handler).cast_mut().cast();
            let _: () = msg_send![drawable,addPresentedHandler:ptr];
        }
    }
}
impl Drop for Notice {
    fn drop(&mut self) {
        self.0.store(u64::MAX, Ordering::Release)
    }
}

struct Task {
    req: Request,
    recovery_blocked: std::cell::Cell<bool>,
    gate: Arc<Control>,
    worker: Option<JoinHandle<Report>>,
}
impl Drop for Task {
    fn drop(&mut self) {
        self.gate.cancel("closed")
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
            p.metric = "核对运算、访存与硬件求交".into();
            p.detail = "停止后等待最后一次提交完成".into();
            p.footer = t.req.run.clone();
        } else if let Some(r) = &self.report {
            let status = match r.status {
                "passed" => "已通过",
                "cancelled" => "已停止",
                _ => "校验失败",
            };
            p.status = format!("{status}  ·  有效 {}  ·  错误 {}", r.valid(), r.errors);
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
            if reason == "background" {
                if let Some(notice) = m.notice.as_ref() {
                    // Even epochs are waiting. Odd epochs already presented.
                    // Invalidate only the prior epoch's outstanding callbacks.
                    notice.0.fetch_add(2, Ordering::AcqRel);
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
        if b == Developer && self.meter.is_none() {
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
        match b {
            Back => {
                self.meter = None;
            }
            Open if m.developer => {
                m.developer = false;
            }
            Quick | Full if !m.developer => {
                m.start(Request {
                    mode: if b == Full { Mode::Full } else { Mode::Quick },
                    run: plan::unique(),
                    automatic: false,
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
            if m.notice.as_ref().is_some_and(Notice::waiting) && self.gpu.ready() {
                self.redraw = true
            }
            return false;
        };
        let result = if let Some(worker) = t.worker.as_ref() {
            if !worker.is_finished() {
                return true;
            }
            t.worker
                .take()
                .expect("finished meter")
                .join()
                .map_err(|_| "worker panic".to_string())
        } else if let Some(reason) = t.gate.stopped() {
            // A stop during scene loading must not wait for or start a GPU job.
            let mut r = Report::new(&t.req);
            r.gpu = "not started".into();
            r.finish(Err("cancelled".into()), Some(reason));
            if t.req.automatic {
                r.export()
            }
            Ok(r)
        } else if self.gpu.failed {
            Err("scene unavailable".to_string())
        } else {
            if self.dirty || self.redraw || !self.gpu.ready() {
                return false;
            }
            // Menu only. Retire its last draw once before isolating the meter.
            self.gpu.drain();
            let rt = self.rt && self.ui.quality != 0;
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
                Err(e) => Err(e.to_string()),
            }
        };
        let report = result.unwrap_or_else(|e| {
            let mut r = Report::new(&t.req);
            r.finish(Err(e), None);
            if t.req.automatic {
                r.export()
            }
            r
        });
        report.log();
        let recovery = if !t.recovery_blocked.get()
            && report.saved
            && report.expected()
            && report.live == 0
            && report.submitted == report.completed
        {
            t.req.recovery.take()
        } else {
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
