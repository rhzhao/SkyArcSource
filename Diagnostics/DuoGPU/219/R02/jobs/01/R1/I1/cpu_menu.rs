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
    meter: Option<Arc<meter::Page>>,
    mode: u8,
    quality: u8,
}
#[derive(Default)]
struct NoGpu {
    ready: bool,
    failed: bool,
}
impl NoGpu {
    fn ready(&self) -> bool {
        self.ready
    }
    fn drain(&mut self) {
        panic!("GPU access in menu-only test")
    }
}
impl Client {
    fn release_controls(&mut self) {}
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
    #[derive(Default)]
    pub struct Control(std::sync::Mutex<Option<&'static str>>);
    impl Control {
        pub fn stopped(&self) -> Option<&'static str> {
            *self.0.lock().unwrap()
        }
        pub fn cancel(&self, x: &'static str) {
            self.0.lock().unwrap().get_or_insert(x);
        }
    }
    pub fn run(_: &Request, _: &Control, _: bool) -> Report {
        panic!("unexpected CPU worker dispatch")
    }
}
mod meter {
    use super::{app::report, plan, worker};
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
        let state = m.notice.as_ref().unwrap().0.clone();
        c.gpu.ready = true;
        assert!(!c.meter_tick());
        assert!(c.redraw);
        assert!(!Notice::presented(&state, 0, 0.));
        assert!(!Notice::presented(&state, 0, f64::NAN));
        c.meter_stop("background");
        assert!(!Notice::presented(&state, 0, 8.));
        assert!(Notice::presented(&state, 2, 8.));
        assert!(!Notice::presented(&state, 2, 9.));
        c.redraw = false;
        assert!(!c.meter_tick());
        assert!(!c.redraw);
        c.meter_action(Button::Back);
        assert!(c.meter.is_none());
        assert!(!Notice::presented(&state, 2, 9.));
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
            assert!(c.ui.meter.as_ref().unwrap().export);
            c.meter_action(Button::Back);
            assert!(c.meter.is_none() && c.ui.meter.is_none());
        }
    }
    #[test]
    fn recovery_requires_release_and_no_external_stop() {
        for fault in 0..4 {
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
                "CPU-FIXTURE",
            ]
            .map(str::to_owned);
            assert!(c.meter_launch(&args));
            let mut r = super::fixture(Mode::Quick);
            r.saved = true;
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
