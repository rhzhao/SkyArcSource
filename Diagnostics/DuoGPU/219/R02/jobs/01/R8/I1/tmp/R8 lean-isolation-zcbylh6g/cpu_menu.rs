// Included only in the pure CPU harness. Windowing, font metrics, Metal and
// Trial are stand-ins. Test the shipped page geometry and menu state transitions.
use std::sync::Arc;
struct CountingAllocator;
thread_local! {
    static ALLOCS: std::cell::Cell<Option<usize>>=const {std::cell::Cell::new(None)};
}
unsafe impl std::alloc::GlobalAlloc for CountingAllocator {
    unsafe fn alloc(&self, layout: std::alloc::Layout) -> *mut u8 {
        ALLOCS.with(|n| {
            if let Some(x) = n.get() {
                n.set(Some(x + 1))
            }
        });
        unsafe { std::alloc::System.alloc(layout) }
    }
    unsafe fn dealloc(&self, p: *mut u8, layout: std::alloc::Layout) {
        unsafe { std::alloc::System.dealloc(p, layout) }
    }
}
#[global_allocator]
static COUNT: CountingAllocator = CountingAllocator;
#[derive(Default)]
struct Client {
    meter: Option<Box<meter::Panel>>,
    ui: Ui,
    hits: Vec<u8>,
    keys: Vec<u8>,
    active: bool,
    dirty: bool,
    refreshes: usize,
    redraw: bool,
    verify: bool,
    tour: Option<usize>,
    trial: Option<trial::Trial>,
    session: Option<()>,
    gpu: NoGpu,
    rt: bool,
}
#[derive(Default)]
struct Ui {
    loading: bool,
    meter: Option<Arc<meter::Page>>,
    mode: u8,
    quality: u8,
}
#[derive(Default)]
struct NoGpu {
    ready: bool,
    failed: bool,
    streaming: bool,
    lost_rt: bool,
    changed: bool,
    drains: usize,
}
impl NoGpu {
    fn ready(&self) -> bool {
        self.ready
    }
    fn drain(&mut self) {
        self.drains += 1;
    }
    fn poll(&mut self) -> bool {
        std::mem::take(&mut self.changed)
    }
    fn supports_rt(&self) -> bool {
        self.ready && !self.lost_rt
    }
    fn meter_streaming(&self) -> bool {
        self.streaming
    }
}
impl Client {
    fn release_controls(&mut self) {
        self.refreshes += 1;
    }
    fn message(&mut self, _: String) {}
    fn action(&mut self, a: Action) {
        assert!(matches!(a, Action::Start));
        assert!(self.meter.is_none() && self.ui.meter.is_none());
        self.session = Some(())
    }
}
mod trial {
    pub struct Trial;
    impl Trial {
        pub fn new(a: &[String]) -> Option<Self> {
            assert_eq!(a[2], "nora");
            Some(Self)
        }
    }
}
enum Action {
    Start,
    Meter(meter::Button),
}
mod worker {
    use super::{app::report::Report, plan::Request};
    use std::sync::{
        atomic::{AtomicUsize, Ordering},
        Arc,
    };
    use std::sync::{Condvar, Mutex, Weak};
    #[derive(Clone)]
    struct CommandBuffer(Arc<AtomicUsize>, Weak<Control>);
    impl CommandBuffer {
        fn wait_until_scheduled(&self) {
            let gate = self.1.upgrade().unwrap();
            assert!(gate.0.try_lock().is_ok(), "scheduling under Life mutex");
            self.0.fetch_or(1, Ordering::Relaxed);
        }
        fn wait_until_completed(&self) {
            self.0.fetch_or(2, Ordering::Relaxed);
        }
    }
    impl Drop for CommandBuffer {
        fn drop(&mut self) {
            if Arc::strong_count(&self.0) == 2 {
                self.0.fetch_or(4, Ordering::Relaxed);
            }
        }
    }
    #[test]
    fn stop_does_not_release_inflight_command() {
        for reason in ["memory", "background", "user", "closed"] {
            let gate = Arc::new(Control::default());
            let signal = Arc::new(AtomicUsize::new(0));
            gate.0.lock().unwrap().pending =
                Some(CommandBuffer(signal.clone(), Arc::downgrade(&gate)));
            gate.cancel(reason);
            assert!(gate.check().is_err());
            assert_eq!(gate.stopped(), Some(reason));
            let flag = usize::from(reason == "background");
            assert_eq!(signal.load(Ordering::Relaxed), flag);
            assert!(gate.0.lock().unwrap().pending.is_some());
            gate.drain_after_panic();
            assert_eq!(signal.load(Ordering::Relaxed), flag | 2 | 4);
            assert!(gate.0.lock().unwrap().pending.is_none());
        }
    }
    #[test]
    fn combined_causes_and_code_seven() {
        for first in ["auto-cancel", "memory", "user", "background"] {
            let gate = Arc::new(Control::default());
            let signal = Arc::new(AtomicUsize::new(0));
            gate.0.lock().unwrap().pending =
                Some(CommandBuffer(signal.clone(), Arc::downgrade(&gate)));
            gate.cancel(first);
            gate.cancel("background");
            gate.cancel("background");
            assert_eq!(gate.stopped(), Some(first));
            assert!(super::plan::background_abort(gate.backgrounded(), 7));
            assert!(!super::plan::background_abort(gate.backgrounded(), 1));
            assert_eq!(signal.load(Ordering::Relaxed), 1);
            gate.drain_after_panic();
            assert_eq!(signal.load(Ordering::Relaxed), 7);
            let mut r = super::fixture(super::Mode::Cancel);
            r.backgrounded = gate.backgrounded();
            r.metal_error = Some((5, 7, r.submitted));
            r.finish(Err("cancelled".into()), gate.close());
            assert_eq!(r.reason, first);
            assert_eq!(r.status, "cancelled");
            assert!(!r.handoff_safe());
        }
    }
    include!(concat!(env!("I1_MODULE"), "/gate_body.rs"));
    pub fn run(_: &Request, _: &Control, _: bool) -> Report {
        panic!("unexpected CPU worker dispatch")
    }
}
mod meter {
    use super::{app::report, plan, platform, worker};
    include!(concat!(env!("I1_MODULE"), "/menu_body.rs"));
    #[test]
    fn no_flight_allocation() {
        let mut c = Client {
            active: true,
            ..Default::default()
        };
        for flag in [
            "--duo nora",
            "--fly",
            "--map",
            "",
            "--duo photos",
            "--duo nora-stages",
        ] {
            let args = flag
                .split_whitespace()
                .map(str::to_owned)
                .collect::<Vec<_>>();
            super::ALLOCS.with(|n| n.set(Some(0)));
            assert!(!c.meter_launch(&args));
            assert!(!c.meter_tick());
            c.meter_stop("memory");
            assert!(c.meter.is_none() && c.ui.meter.is_none());
            assert_eq!(super::ALLOCS.with(|n| n.replace(None)), Some(0));
        }
        c.session = Some(());
        c.meter_action(Button::Developer);
        assert!(c.meter.is_none())
    }
    #[derive(Default)]
    struct FakeHud {
        pending: Option<()>,
    }
    #[derive(Default)]
    struct FakeDraw {
        scene: Option<()>,
        ui: FakeHud,
        map: bool,
    }
    impl Notice {
        fn attach(&self, drawable: &std::cell::Cell<Option<u64>>, _: [u32; 2]) {
            drawable.set(self.begin());
        }
    }
    impl FakeDraw {
        fn render(&self, client: &Client, session: Option<()>) -> Option<u64> {
            let meter_notice = client.meter.as_ref().and_then(|p| p.notice.as_ref());
            let result = std::cell::Cell::new(None);
            let drawable = &result;
            let out = [1200, 800];
            let v = self;
            include!(concat!(env!("I1_MODULE"), "/notice_hook.rs"));
            result.get()
        }
    }
    fn screenshot_client() -> Client {
        let mut c = Client {
            active: true,
            ..Default::default()
        };
        assert!(c.meter_launch(&["--duo", "meter", "--meter", "menu"].map(str::to_owned)));
        c
    }
    #[test]
    fn cold_shell_is_inert_first_real_draw_attaches_once() {
        let mut c = screenshot_client();
        let state = c
            .meter
            .as_ref()
            .unwrap()
            .notice
            .as_ref()
            .unwrap()
            .state
            .clone();
        let mut frame = FakeDraw::default();
        for i in 0..32 {
            frame.ui.pending = (i % 2 == 0).then_some(());
            c.meter_stop("memory");
            assert!(!c.meter_tick());
            assert!(frame.render(&c, None).is_none());
            assert_eq!(state.load(Ordering::Acquire), 0);
            c.dirty = false;
        }
        c.gpu.ready = true;
        c.dirty = true;
        frame.scene = Some(());
        frame.ui.pending = None;
        frame.map = true;
        assert!(frame.render(&c, None).is_none());
        frame.map = false;
        assert!(frame.render(&c, Some(())).is_none());
        assert_eq!(state.load(Ordering::Acquire), 0);
        assert!(!c.meter_tick() && c.dirty && !c.redraw);
        let epoch = frame.render(&c, None).unwrap();
        assert_eq!(epoch, 1);
        c.dirty = false;
        c.redraw = false;
        assert!(frame.render(&c, None).is_none());
        assert!(Notice::presented(&state, epoch, 2.5));
        assert!(!Notice::presented(&state, epoch, 3.0));
        for _ in 0..45 {
            assert!(!c.meter_tick() && !c.redraw && !c.dirty);
        }
        assert_eq!(c.gpu.drains, 0);
        assert!(c.meter.as_ref().unwrap().task.is_none());
    }
    #[test]
    fn natural_hud_retry_uses_new_epoch_without_forcing_a_frame() {
        let mut c = screenshot_client();
        c.gpu.ready = true;
        let mut frame = FakeDraw {
            scene: Some(()),
            ..Default::default()
        };
        let state = c
            .meter
            .as_ref()
            .unwrap()
            .notice
            .as_ref()
            .unwrap()
            .state
            .clone();
        let first = frame.render(&c, None).unwrap();
        assert!(!Notice::presented(&state, first, f64::NAN));
        c.dirty = false;
        frame.ui.pending = Some(());
        for _ in 0..5 {
            assert!(frame.render(&c, None).is_none());
            assert!(!c.meter_tick() && !c.redraw);
        }
        frame.ui.pending = None;
        let next = frame.render(&c, None).unwrap();
        assert_ne!(first, next);
        assert!(!Notice::presented(&state, first, 2.));
        c.meter_action(Button::Back);
        assert!(!Notice::presented(&state, next, 2.));
        assert!(frame.render(&c, None).is_none());
        for _ in 0..32 {
            assert!(!c.meter_tick() && !c.redraw);
        }
    }
    #[test]
    fn exhausted_epoch_never_wraps_to_a_previous_receipt() {
        let notice = Notice::default();
        notice.state.store(u64::MAX - 3, Ordering::Release);
        let last = notice.begin().unwrap();
        assert_eq!(last, u64::MAX - 2);
        notice.invalidate();
        assert_eq!(notice.state.load(Ordering::Acquire), u64::MAX);
        notice.invalidate();
        for epoch in [last, 1] {
            assert!(!Notice::presented(&notice.state, epoch, 2.));
        }
        for _ in 0..32 {
            assert!(!notice.request() && notice.begin().is_none());
        }
    }
    #[test]
    fn cancel_then_home_consumes_exactly_one_transition() {
        let mut c = screenshot_client();
        let old = c
            .meter
            .as_ref()
            .unwrap()
            .notice
            .as_ref()
            .unwrap()
            .state
            .clone();
        let epoch = FakeDraw {
            scene: Some(()),
            ..Default::default()
        }
        .render(&c, None)
        .unwrap();
        c.meter_action(Button::Quick);
        assert!(!Notice::presented(&old, epoch, 4.));
        for _ in 0..2 {
            c.meter_action(Button::Stop);
            c.meter_action(Button::Back);
            assert!(c.meter.as_ref().unwrap().task.is_some());
        }
        assert!(!c.meter_tick());
        let r = c.meter.as_ref().unwrap().report.as_ref().unwrap();
        assert!(r.retired() && r.status == "cancelled" && !r.handoff_safe());
        let previous = c.refreshes;
        c.dirty = false;
        c.redraw = true;
        c.meter_action(Button::Back);
        assert!(c.dirty && !c.redraw && c.meter.is_none() && c.ui.meter.is_none());
        c.dirty = false;
        for _ in 0..3 {
            c.meter_action(Button::Back);
            c.meter_action(Button::Stop);
            assert!(!c.meter_tick() && !c.redraw && !c.dirty && c.session.is_none());
        }
        assert_eq!(c.refreshes, previous + 1);
    }
    #[test]
    fn zero_menu_stops_once_without_a_workload() {
        let mut c = screenshot_client();
        c.gpu.ready = true;
        let frame = FakeDraw {
            scene: Some(()),
            ..Default::default()
        };
        let state = c
            .meter
            .as_ref()
            .unwrap()
            .notice
            .as_ref()
            .unwrap()
            .state
            .clone();
        let mut draws = 0;
        for _ in 0..400 {
            assert!(!c.meter_tick());
            if !c.dirty && !c.redraw {
                continue;
            }
            draws += 1;
            c.redraw = false;
            c.dirty = false;
            let epoch = frame.render(&c, None).unwrap();
            assert!(!Notice::presented(&state, epoch, 0.));
            assert!(!Notice::presented(&state, epoch, 0.));
            assert!(!Notice::presented(&state, epoch, 7.));
            assert!(draws <= 3);
        }
        assert_eq!(draws, 3);
        assert_eq!(state.load(Ordering::Acquire), u64::MAX);
        for _ in 0..360 {
            c.meter_stop("background");
            c.meter_stop("memory");
            assert!(!c.meter_tick() && !c.redraw && !c.dirty);
            assert_eq!(frame.render(&c, None), None);
        }
        let panel = c.meter.as_ref().unwrap();
        assert!(panel.report.is_none() && panel.task.is_none());
        assert_eq!(c.gpu.drains, 0);
        c.meter_action(Button::Back);
        assert!(c.meter.is_none() && c.dirty && !c.redraw);
    }
    #[test]
    fn dirty_and_pump_drawable_losses_keep_their_own_retry() {
        for pending in [false, true] {
            let mut c = screenshot_client();
            c.gpu.ready = true;
            let frame = FakeDraw {
                scene: Some(()),
                ..Default::default()
            };
            let state = c
                .meter
                .as_ref()
                .unwrap()
                .notice
                .as_ref()
                .unwrap()
                .state
                .clone();
            if pending {
                let epoch = frame.render(&c, None).unwrap();
                assert!(!Notice::presented(&state, epoch, 0.));
            }
            let attempts = state.load(Ordering::Acquire) & 12;
            for from_dirty in [true, false] {
                c.dirty = from_dirty;
                c.redraw = !from_dirty;
                assert!(!c.meter_tick() && c.dirty == from_dirty && c.redraw != from_dirty);
                // No drawable. The client clears dirty and requests an ordinary retry.
                c.dirty = false;
                c.redraw = true;
                for _ in 0..48 {
                    c.meter_stop("memory");
                    assert!(!c.meter_tick() && c.redraw && !c.dirty);
                    assert_eq!(state.load(Ordering::Acquire) & 12, attempts);
                }
            }
            c.redraw = false;
            let epoch = frame.render(&c, None).unwrap();
            assert!(Notice::presented(&state, epoch, 3.));
            for _ in 0..360 {
                assert!(!c.meter_tick() && !c.redraw);
            }
        }
    }
    #[test]
    fn forced_loss_and_new_foreground_dirty_coexist() {
        let mut c = screenshot_client();
        c.gpu.ready = true;
        c.dirty = false;
        assert!(!c.meter_tick() && c.redraw);
        for _ in 0..8 {
            c.meter_stop("memory");
        }
        c.meter_stop("background");
        c.dirty = true;
        assert!(!c.meter_tick() && !c.redraw && c.dirty);
        let state = c
            .meter
            .as_ref()
            .unwrap()
            .notice
            .as_ref()
            .unwrap()
            .state
            .clone();
        assert_eq!(state.load(Ordering::Acquire) & 12, 4);
        c.dirty = false;
        c.redraw = true;
        assert!(!c.meter_tick() && c.redraw);
        let frame = FakeDraw {
            scene: Some(()),
            ..Default::default()
        };
        let epoch = frame.render(&c, None).unwrap();
        c.redraw = false;
        assert!(Notice::presented(&state, epoch, 1.));
        for _ in 0..360 {
            assert!(!c.meter_tick() && !c.redraw);
        }
    }
    #[test]
    fn mixed_unsubmitted_and_zero_share_one_budget() {
        let mut c = screenshot_client();
        c.gpu.ready = true;
        c.dirty = false; // No natural draw. Exercise a screenshot-only request.
        let mut frame = FakeDraw {
            scene: Some(()),
            ..Default::default()
        };
        assert!(!c.meter_tick() && c.redraw);
        c.dirty = false;
        // Simulate a drawable acquisition failure, redraw remains set.
        for _ in 0..15 {
            assert!(!c.meter_tick() && !c.redraw);
        }
        assert!(!c.meter_tick() && c.redraw);
        c.redraw = false;
        frame.ui.pending = Some(());
        assert!(frame.render(&c, None).is_none());
        c.meter_stop("background");
        frame.ui.pending = None;
        let last = frame.render(&c, None).unwrap();
        let n = c.meter.as_ref().unwrap().notice.as_ref().unwrap();
        assert!(!Notice::presented(&n.state, last, -1.));
        assert!(!Notice::presented(&n.state, last, 4.));
        assert_eq!(n.state.load(Ordering::Acquire), u64::MAX);
        for _ in 0..360 {
            assert!(!c.meter_tick() && !c.redraw);
        }
    }
    #[test]
    fn natural_retries_pressure_and_simultaneous_duplicates() {
        let c = screenshot_client();
        let n = c.meter.as_ref().unwrap().notice.as_ref().unwrap();
        for _ in 0..64 {
            n.defer();
        }
        for t in [f64::INFINITY, f64::NAN] {
            let epoch = n.begin().unwrap();
            assert!(!Notice::presented(&n.state, epoch, t));
            assert!(!Notice::presented(&n.state, epoch, 1.));
        }
        n.invalidate();
        let epoch = n.begin().unwrap();
        std::thread::scope(|s| {
            for _ in 0..8 {
                let state = n.state.clone();
                s.spawn(move || assert!(!Notice::presented(&state, epoch, 0.)));
            }
        });
        assert_eq!(n.state.load(Ordering::Acquire), u64::MAX);
        for _ in 0..360 {
            assert!(!n.request() && n.begin().is_none());
        }
    }
    #[test]
    fn pressure_after_drawable_loss_cannot_renew_the_budget() {
        let mut c = screenshot_client();
        c.gpu.ready = true;
        c.dirty = false; // No natural draw. Exercise a screenshot-only request.
        let mut requests = 0;
        for _ in 0..400 {
            assert!(!c.meter_tick());
            if c.redraw {
                requests += 1;
                c.dirty = false;
                // Acquisition failed before attach and a warning arrived before the next tick.
                c.meter_stop("memory");
            }
        }
        assert_eq!(requests, 3);
        for _ in 0..360 {
            assert!(!c.meter_tick() && !c.redraw);
        }
    }
    #[test]
    fn two_zero_presentations_then_positive_only_once() {
        let notice = Notice::default();
        for _ in 0..2 {
            let epoch = notice.begin().unwrap();
            assert!(!Notice::presented(&notice.state, epoch, 0.));
            notice.invalidate();
        }
        let last = notice.begin().unwrap();
        assert!(Notice::presented(&notice.state, last, 1.));
        assert!(!Notice::presented(&notice.state, last, 0.));
        assert!(!Notice::presented(&notice.state, last, 1.));
        for _ in 0..360 {
            assert!(!notice.request() && notice.begin().is_none());
        }
    }
    #[test]
    fn screenshot_only_after_valid_fresh_presentation() {
        let mut c = Client {
            active: true,
            ..Default::default()
        };
        let args = ["--duo", "meter", "--meter", "menu"].map(str::to_owned);
        assert!(c.meter_launch(&args));
        let m = c.meter.as_ref().unwrap();
        assert!(m.task.is_none());
        let state = m.notice.as_ref().unwrap().state.clone();
        c.gpu.ready = true;
        assert!(!c.meter_tick() && c.dirty && !c.redraw);
        c.dirty = false;
        c.redraw = false;
        let begin = |c: &Client| c.meter.as_ref().unwrap().notice.as_ref().unwrap().begin();
        let first = begin(&c).unwrap();
        for _ in 0..60 {
            assert!(!c.meter_tick() && !c.redraw);
            assert!(begin(&c).is_none());
        }
        assert!(!Notice::presented(&state, first, 0.));
        for _ in 0..15 {
            assert!(!c.meter_tick() && !c.redraw);
        }
        assert!(!c.meter_tick() && c.redraw);
        c.redraw = false;
        let second = begin(&c).unwrap();
        c.meter_stop("background");
        assert!(!Notice::presented(&state, second, 8.));
        // A drawn 3D scene with a pending HUD backs off, even if draw returned true.
        c.meter
            .as_ref()
            .unwrap()
            .notice
            .as_ref()
            .unwrap()
            .unsubmitted();
        for _ in 0..15 {
            assert!(!c.meter_tick() && !c.redraw);
        }
        assert!(!c.meter_tick() && c.redraw);
        c.redraw = false;
        let fourth = begin(&c).unwrap();
        for _ in 0..32 {
            c.meter_stop("memory");
            assert!(!c.meter_tick() && !c.redraw && begin(&c).is_none());
        }
        assert!(Notice::presented(&state, fourth, 8.));
        assert!(!Notice::presented(&state, fourth, 9.));
        assert!(!c.meter_tick() && !c.redraw);
        assert_eq!(c.gpu.drains, 0);
        c.meter_action(Button::Back);
        assert!(c.meter.is_none());
        assert!(!Notice::presented(&state, fourth, 9.));
    }
    #[test]
    fn loading_block_and_manual_rt_off() {
        let mut c = Client {
            active: true,
            ..Default::default()
        };
        c.ui.loading = true;
        c.meter_action(Button::Developer);
        assert!(c.meter.is_none());
        c.ui.loading = false;
        c.gpu.ready = true;
        c.meter_action(Button::Developer);
        c.meter_action(Button::Open);
        c.meter_action(Button::Quick);
        c.dirty = false;
        assert!(!c.meter_tick());
        let r = c.meter.as_ref().unwrap().report.as_ref().unwrap();
        assert!(r.retired() && !r.expected() && r.submitted == 0 && r.created == 0);
        assert_eq!(c.ui.meter.as_ref().unwrap().status, "光线追踪已关闭");
    }
    #[test]
    fn stop_during_loading_and_return() {
        for button in [Button::Quick, Button::Full] {
            let mut c = Client {
                active: true,
                ..Default::default()
            };
            c.meter_action(Button::Developer);
            assert!(c.ui.meter.as_ref().unwrap().developer);
            c.meter_action(Button::Open);
            assert!(!c.ui.meter.as_ref().unwrap().developer);
            c.meter_action(button);
            assert!(c.ui.meter.as_ref().unwrap().busy);
            c.meter_action(Button::Back);
            assert!(c.meter.is_some());
            c.meter_action(Button::Stop);
            assert!(!c.meter_tick());
            let r = c.meter.as_ref().unwrap().report.as_ref().unwrap();
            assert_eq!(r.status, "cancelled");
            assert_eq!(r.submitted, 0);
            assert!(r.retired() && !r.recovery_safe());
            assert!(c.ui.meter.as_ref().unwrap().export);
            c.meter_action(Button::Back);
            assert!(c.meter.is_none() && c.ui.meter.is_none());
        }
    }
    #[test]
    fn terrain_settle_and_rt_preflight() {
        let mut c = Client {
            active: true,
            rt: true,
            ..Default::default()
        };
        c.ui.quality = 1;
        let args = [
            "--duo",
            "meter",
            "--meter",
            "cancel",
            "--meter-recover",
            "nora",
            "--run",
            "CPU-FIXTURE-RT",
        ]
        .map(str::to_owned);
        assert!(c.meter_launch(&args));
        c.dirty = false;
        c.gpu.ready = true;
        c.gpu.streaming = true;
        assert!(!c.meter_tick());
        assert_eq!(c.gpu.drains, 0);
        c.gpu.streaming = false;
        c.gpu.changed = true;
        assert!(!c.meter_tick());
        assert!(c.dirty);
        assert_eq!(c.gpu.drains, 1);
        c.dirty = false;
        c.gpu.lost_rt = true;
        assert!(!c.meter_tick());
        let r = c.meter.as_ref().unwrap().report.as_ref().unwrap();
        assert!(r.reason.starts_with("RT OFF") && r.retired() && r.saved && !r.recovery_safe());
        assert!(c.session.is_none());
    }
    #[test]
    fn exit_transfers_join_handle_before_blocked_worker_returns() {
        let mut m = Panel::default();
        m.start(Request {
            mode: Mode::Quick,
            run: "CPU-FIXTURE-exit".into(),
            automatic: false,
            lean_host:false, dvfs_guard: false,
            recovery: None,
        });
        let t = m.task.as_mut().unwrap();
        let gate = t.gate.clone();
        let (allow, go) = std::sync::mpsc::channel();
        let (done, ack) = std::sync::mpsc::channel();
        *platform::NOTIFY.lock().unwrap() = Some(done);
        let stop = gate.clone();
        t.worker = Some(std::thread::spawn(move || {
            go.recv().unwrap();
            drop(gate);
            super::fixture(Mode::Cancel)
        }));
        drop(m);
        assert_eq!(stop.stopped(), Some("closed"));
        assert!(ack.try_recv().is_err());
        allow.send(()).unwrap();
        ack.recv().unwrap();
        assert_eq!(Arc::strong_count(&stop), 1);
    }
    #[test]
    fn recovery_requires_release_and_no_external_stop() {
        for fault in 0..16 {
            let mut c = Client {
                active: true,
                ..Default::default()
            };
            let args = [
                "--duo",
                "meter",
                "--meter",
                "quick",
                "--meter-recover",
                "nora",
                "--run",
                "CPU-FIXTURE-quick",
            ]
            .map(str::to_owned);
            assert!(c.meter_launch(&args));
            c.gpu.ready = true;
            c.ui.quality = 1;
            c.rt = true;
            let mut r = super::fixture(Mode::Quick);
            r.saved = fault != 9;
            if fault == 10 {
                r.app_libraries["content"] = serde_json::json!("1111111111111111");
            }
            if fault == 11 {
                r.app_libraries["content"] = serde_json::json!("");
            }
            // An alleged parent chain never substitutes for the exact
            // library snapshot, an explicit request or a current seal.
            if fault == 13 || fault == 14 {
                r.app_libraries["cause"] = serde_json::json!({
                    "run":"CPU-FIXTURE-quick","gen":1,"encoded":2,"parent":1,
                    "completed":true,"presented":1.0,"confirmed":true
                });
                if fault == 14 {
                    r.seal_after = "stale".into();
                }
            }
            if fault == 15 {
                c.meter
                    .as_mut()
                    .unwrap()
                    .task
                    .as_mut()
                    .unwrap()
                    .req
                    .recovery = None;
            }
            if fault == 12 {
                r.dvfs_guard = true;
            }
            if fault == 4 {
                c.gpu.lost_rt = true;
            }
            if fault == 5 {
                r.seal_after = "stale".into();
            }
            if fault == 6 {
                c.gpu.streaming = true;
            }
            if fault == 7 {
                r.metadata_stable = false;
            }
            if fault == 8 {
                r.metal_error = Some((5, 1, 1));
            }
            if fault == 1 {
                r.live = 1
            }
            if fault == 2 {
                r.completed -= 1
            }
            let t = c.meter.as_mut().unwrap().task.as_mut().unwrap();
            t.worker = Some(std::thread::spawn(move || r));
            while !t.worker.as_ref().unwrap().is_finished() {
                std::thread::yield_now()
            }
            if fault == 3 {
                c.meter_stop("memory")
            }
            assert!(!c.meter_tick());
            assert_eq!(c.session.is_some(), fault == 0);
            assert_eq!(c.trial.is_some(), fault == 0);
            assert_eq!(c.meter.is_none(), fault == 0);
        }
    }
}
mod layout {
    use super::{
        meter::{Button::*, Page},
        Action,
    };
    #[derive(Clone, Copy)]
    struct R {
        x: f32,
        y: f32,
        w: f32,
        h: f32,
    }
    impl R {
        fn new(x: f32, y: f32, w: f32, h: f32) -> Self {
            Self { x, y, w, h }
        }
    }
    #[derive(Clone, Copy)]
    enum Wt {
        Medium,
        Bold,
        Regular,
    }
    enum Al {
        C,
        L,
    }
    enum Style {
        Plain,
        Primary,
        Disabled,
    }
    type Rgba = [f32; 4];
    const INK: Rgba = [0.; 4];
    const DIM: Rgba = INK;
    const ACCENT: Rgba = INK;
    const FAINT: Rgba = INK;
    const LINE: Rgba = INK;
    struct Canvas {
        w: f32,
        h: f32,
        k: f32,
        hits: Vec<(R, super::meter::Button)>,
    }
    impl Canvas {
        fn text(&self, _: &str, _: Wt, _: f32, _: f32, _: f32, _: Al, _: Rgba) {}
        fn round(&self, _: R, _: f32, _: Option<Rgba>, _: Option<(Rgba, f32)>) {}
        fn measure(&self, s: &str, _: Wt, z: f32) -> f32 {
            s.chars()
                .map(|c| if c.is_ascii() { 0.6 } else { 1. })
                .sum::<f32>()
                * self.k
                * z
        }
        fn button(&mut self, r: R, _: &str, _: f32, style: Style, a: Option<Action>) {
            if matches!(style, Style::Disabled) {
                return;
            }
            assert!(r.w >= 44. && r.h >= 44.);
            assert!(r.x >= 0. && r.y >= 0. && r.x + r.w <= self.w && r.y + r.h <= self.h);
            for (q, _) in &self.hits {
                assert!(
                    r.x >= q.x + q.w || q.x >= r.x + r.w || r.y >= q.y + q.h || q.y >= r.y + r.h
                )
            }
            if let Some(Action::Meter(b)) = a {
                self.hits.push((r, b))
            }
        }
    }
    include!("meter/panel.rs");
    #[test]
    fn hit_geometry() {
        for (w, h, insets) in [
            (951f32, 669., (28., 24., 28., 24.)),
            (852., 393., (52., 14., 52., 20.)),
            (393., 852., (18., 52., 18., 28.)),
        ] {
            let mut c = Canvas {
                w,
                h,
                k: (f32::min(h, w * 0.6) / 375.).clamp(1., 1.3),
                hits: vec![],
            };
            let (_, t, r, _) = insets;
            let k = c.k;
            let mut s = super::Ui::default();
            s.loading = true;
            include!(concat!(env!("I1_MODULE"), "/home_button.rs"));
            assert!(c.hits.is_empty());
            s.loading = false;
            include!(concat!(env!("I1_MODULE"), "/home_button.rs"));
            assert_eq!(c.hits[0].1, Developer);
            let home = c.hits[0].0;
            assert!(home.y >= t + 32.5 && home.x + home.w <= w - r);
            for (page, want) in [
                (
                    Page {
                        developer: true,
                        ..Default::default()
                    },
                    vec![Back, Open],
                ),
                (Page::default(), vec![Back, Quick, Full]),
                (
                    Page {
                        busy: true,
                        ..Default::default()
                    },
                    vec![Stop],
                ),
                (
                    Page {
                        export: true,
                        paging: true,
                        ..Default::default()
                    },
                    vec![Back, Previous, Next, Quick, Full, Export],
                ),
            ] {
                c.hits.clear();
                meter_page(&mut c, &page, insets);
                assert_eq!(c.hits.iter().map(|x| x.1).collect::<Vec<_>>(), want);
                for (r, _) in &c.hits {
                    assert!(
                        r.x >= insets.0
                            && r.y >= insets.1
                            && r.x + r.w <= w - insets.2
                            && r.y + r.h <= h - insets.3
                    );
                }
            }
        }
    }
}
mod ownership {
    use std::{cell::Cell, ops::Deref, rc::Rc};
    include!(concat!(env!("I1_MODULE"), "/ledger_body.rs"));
    #[test]
    fn release_on_all_exits() {
        for stop in [0, 1, 2] {
            let ledger = Rc::new(Ledger::default());
            let result = (|| {
                let _a = ledger.keep(1);
                let _b = ledger.keep(2);
                if stop == 1 {
                    return Err("cancel");
                }
                let _c = ledger.keep(3);
                if stop == 2 {
                    return Err("fault");
                }
                Ok(())
            })();
            assert_eq!(result.is_ok(), stop == 0);
            assert_eq!(ledger.live.get(), 0);
            assert_eq!(ledger.created.get(), if stop == 1 { 2 } else { 3 });
        }
    }
}
