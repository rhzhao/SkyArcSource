// CPU-only stand-in for the renderer, E2's mock with the X parts added. Runs the REAL patched
// arc07_research231, xresolve231 and thermal231 text with the REAL route.rs/nora.rs.
// Proves control flow, order, logs and poses. Says nothing about Metal.
#![allow(dead_code, unused, non_upper_case_globals, non_snake_case)]
mod session {
    use glam::{Quat, Vec3};
    #[derive(Clone)] pub struct Frame { pub tick: u32, pub state: [f32; 32], pub extra: [f64; 16] }
    #[derive(Clone, Copy)] pub struct Sample { pub p: Vec3, pub q: Quat }
    pub struct Session { f: Frame, pub throttle_target: Option<f64>, pub weather: u8, pub visibility: u8 }
    impl Session {
        pub fn new(_: u8, _: bool) -> Self {
            Self { f: Frame { tick: 1, state: [0.; 32], extra: [0.; 16] }, throttle_target: None, weather: 0, visibility: 0 }
        }
        pub fn is_quad(&self) -> bool { false }
        pub fn is_arc49(&self) -> bool { false }
        pub fn cur(&self) -> &Frame { &self.f }
        pub fn scripted(&mut self, ticks: u32, mut pose: impl FnMut(&mut Frame)) {
            while self.f.tick < ticks { self.f.tick += 1; pose(&mut self.f); }
        }
        pub fn sample(&self) -> Sample {
            let s = &self.f.state;
            Sample { p: Vec3::new(s[0], s[1], s[2]), q: Quat::from_xyzw(s[9], s[10], s[11], s[12]) }
        }
    }
}
mod objc { pub mod rc { pub fn autoreleasepool<T>(f: impl FnOnce() -> T) -> T { f() } }
    pub mod runtime { pub struct Object; }
    macro_rules! class { ($x:ident) => { () } } pub(crate) use class; }
macro_rules! msg_send {
    ($c:expr, GPUStartTime) => { $c.0 as f64 + 1. };
    ($c:expr, GPUEndTime) => { $c.0 as f64 + 1.5 };
    ($c:expr, processInfo) => { { $c; std::ptr::null_mut::<crate::objc::runtime::Object>() } };
    ($c:expr, thermalState) => { { let _ = $c; 0isize } };
}
mod apple {
    #[path = "/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/work/x2/graphics/src/apple/route.rs"] pub mod route;
    pub fn mobile_profile() -> bool { false }
    pub mod lab218 {
        #[derive(Debug, PartialEq)] pub enum Arm { F }
        pub fn init(_: &[String], _: bool) {} pub fn arm() -> Arm { Arm::F }
        pub fn summary() -> &'static str { "MOCK" } pub fn meta_json() -> &'static str { "{}" }
        pub fn lib_sha(_: u8) -> &'static str { "MOCKSHA" } pub fn lib_origin(_: u8) -> &'static str { "F" }
        pub fn actual_for(_: u8) -> &'static str { "F" }
    }
    pub mod pipeline {
        // Real text of the resolve gate.
        include!("/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/E1/x2/tmp/cputest/xresolve.rs");
    }
    pub mod scene {
        use super::review::*; use std::cell::RefCell;
        #[derive(Default)] pub struct Lab { pub frames: usize, pub pages: usize, pub profile: u8, pub switches: usize, pub uses: usize,
            pub source: &'static str, pub trace: Vec<(usize, u32, u32, u32, bool)> }
        thread_local! { pub static LAB: RefCell<Option<(bool, Lab)>> = const { RefCell::new(None) }; }
        pub fn arm231(mode: &str, capture: bool) { assert_eq!(mode, "F");
            LAB.with(|l| { let mut l = l.borrow_mut(); assert!(l.is_none()); *l = Some((capture, Lab::default())) }) }
        pub fn retire231() -> Lab { LAB.with(|l| l.borrow_mut().take().unwrap().1) }
    }
    pub mod review {
        use super::scene::{self, LAB}; use crate::{objc, session::{Sample, Session}};
        use glam::{Mat4, Vec3}; use std::{cell::Cell, path::Path, time::Instant};
        #[derive(PartialEq, Debug)] pub enum MTLCommandBufferStatus { Completed }
        pub struct Cmd(pub usize);
        impl Cmd { pub fn commit(&self) {} pub fn wait_until_completed(&self) {}
            pub fn status(&self) -> MTLCommandBufferStatus { MTLCommandBufferStatus::Completed } }
        pub struct Queue(Cell<usize>);
        impl Queue { pub fn new_command_buffer(&self) -> &'static Cmd { self.0.set(self.0.get() + 1); Box::leak(Box::new(Cmd(self.0.get()))) } }
        pub struct Device;
        impl Device { pub fn system_default() -> Option<Self> { Some(Self) } pub fn name(&self) -> &str { "MOCK CPU" }
            pub fn new_command_queue(&self) -> Queue { Queue(Cell::new(0)) } pub fn current_allocated_size(&self) -> u64 { 7 } }
        pub struct Targets { pub size: [u32; 2], x: Option<(String, &'static str, u8)>, count: Cell<u32> }
        pub struct Evidence { pub applied: u32, pub store_sha: &'static str, pub arm: &'static str, pub resolve_sha: &'static str }
        const SHA: [[&str; 3]; 2] = [["67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7", "106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467", "844fd5b6a5796952a77627aed78868f8d753b2ff3d1f3f4573a604eecff7a054"], ["860514fe761a92d566cec9a9d9f073e54153a6dd3558f67a1b24080ec43cb174", "ae48c95752b02630b6f5eabf811c0b6aa5cd2e8bc7e099f872c5b89dd08e071b", "a9dd9a7a022bf893e7b143cc25f267b2602d2f2277b744413f01950d715e9f1d"]];
        fn resolve(period: u8, arm: &str) -> &'static str {
            let slot = match arm { "none" => return "none", "base" => 0, "r1" => 1, "r2" => 2, _ => panic!("arm") }; SHA[period as usize][slot] }
        impl Targets {
            pub fn new(_: &Device, size: [u32; 2]) -> Option<Self> { Some(Self { size, x: None, count: Cell::new(0) }) }
            pub fn setup_full(&mut self, _: &Device, _: &Scene, period: u8, kind: &str, arm: &'static str) {
                if kind == "F" { assert_eq!(arm, "none"); return }
                self.x = Some((kind.into(), arm, period)); let store = SHA[period as usize][0];
                eprintln!("xresolve kind={kind} resolve={arm} sha={} store={store} period={}", if arm == "none" { store } else { resolve(period, arm) }, ["daylight", "clear_dusk"][period as usize]); }
            pub fn full_evidence(&self, period: u8, kind: &str, arm: &str) -> Evidence {
                let Some((k, a, p)) = &self.x else { assert_eq!(kind, "F"); return Evidence { applied: 0, store_sha: "none", arm: "none", resolve_sha: "none" } };
                assert_eq!((k.as_str(), *a, *p), (kind, arm, period));
                Evidence { applied: self.count.get(), store_sha: SHA[period as usize][0], arm: *a, resolve_sha: resolve(period, a) } }
            pub fn inputs231(&self) -> [(&'static str, &u8); 2] { [("main", &0), ("planar", &0)] }
        }
        pub struct View { pub eye: Vec3, pub vp: Mat4, pub pose: Sample, pub camera: u8, pub period: u8, pub quality: u8,
            pub preview: bool, pub map: bool, pub rays: bool }
        #[derive(Default)] pub struct Stats { pub library: u8, pub hidden_sea: bool }
        pub struct Scene { pub experiment218: Stats, pub planar_encoded: bool, active: Vec<usize>, up: (u32, u64) }
        impl Scene {
            pub fn build(_: &Device, _: &Queue, _: ()) -> Result<Self, String> {
                Ok(Self { experiment218: Stats::default(), planar_encoded: true, active: vec![], up: (0, 0) }) }
            pub fn supports_rt(&self) -> bool { true } pub fn streaming(&self) -> bool { false }
            pub fn uploaded(&self) -> (u32, u64) { self.up }
            pub fn photo_tiles225(&self) -> Vec<usize> { self.active.clone() }
            // A toy strip of tiles with the same enter/leave idea as Stream::step.
            pub fn encode(&mut self, _: &Device, c: &Cmd, t: &Targets, v: &View, _: Option<&Session>, settle: bool) {
                assert!(settle); if let Some(x) = &t.x { assert_eq!(v.period, x.2); t.count.set(t.count.get() + 1); } let x = v.pose.p.x; let near = |i: usize, r: f32| ((i as f32 * 100. - 2000.) - x).abs() < r;
                let old = std::mem::take(&mut self.active);
                self.active = (0..80).filter(|&i| near(i, 300.) || (near(i, 760.) && old.contains(&i))).collect();
                let new = self.active.iter().filter(|i| !old.contains(i)).count(); self.up = (new as u32, new as u64 * 10);
                self.experiment218 = Stats { library: 2 + v.period, hidden_sea: false };
                LAB.with(|l| { let mut l = l.borrow_mut(); let (cap, l) = l.as_mut().expect("unarmed encode");
                    l.frames += 1; l.pages = 22;
                    // MOCK_EMPTY=n: submission n sees no facade page. Preheats are not captured, like the host.
                    let empty = std::env::var("MOCK_EMPTY").is_ok_and(|n| n.parse() == Ok(c.0));
                    if *cap && !empty { l.trace.push((1, 0, 3, 4, false)); }
                    println!("ENCODE,{},{x},{cap}", c.0); });
            }
        }
        // Sparse files of the real size.
        pub struct SampledFrame(std::path::PathBuf);
        impl SampledFrame { pub fn take(_: &Device, _: &Cmd, _: &Targets, d: &Path, id: u32, rep: u32) -> Self {
                Self(d.join(format!("{id:02}-{rep:04}.bgra"))) }
            pub fn pre231(_: &Device, _: &Cmd, _: &u8, tag: &str, d: &Path, id: u32, rep: u32) -> Self {
                Self(d.join(format!("{tag}/{id:02}-{rep:04}.bgra"))) }
            pub fn save(self) { let planar = self.0.parent().unwrap().ends_with("planar");
                std::fs::File::create(self.0).unwrap().set_len(if planar { 768 * 541 * 4 } else { 1536 * 1081 * 4 }).unwrap() } }
        fn record(_: u8, _: usize, _: f64) {}
        include!("/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/E1/x2/tmp/cputest/bad0.body");
        pub fn go() { arc07_research231() }
    }
}
fn main() { apple::review::go() }
