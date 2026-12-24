// Host-only test. The generated file splices in the actual V1 commit,
// cancel and capture branches from render.rs. There is no Metal backend.
#![allow(dead_code)]
extern crate self as sky_world;
mod kovik;

mod world {
    pub struct Vertex {
        pub p: [f32; 3],
        pub paint: [f32; 4],
        pub part: f32,
    }
    pub struct Center;
    impl Center {
        pub fn to_array(&self) -> [f32; 3] {
            [0.; 3]
        }
    }
    pub struct Tile {
        pub far: std::ops::Range<u32>,
        pub center: Center,
        pub id: usize,
        pub radius: f32,
        pub reach: f32,
    }
}
mod v219;
mod v3_close;
use v219::*;
struct Scene {
    experiment218: Counts,
    receipt219: Option<Receipt>,
    planar_encoded: bool,
}
impl Scene {
    fn uploaded(&self) -> (u32,u64) { (2,200) }
    fn cancel_uploads(&mut self, _: &Command) {
        assert!(self.receipt219.is_none());
    }
    fn invalidate_shadows(&mut self) {}
}
#[derive(PartialEq)]
enum MTLCommandBufferStatus {
    Completed,
    Error,
}
struct Command {
    error: bool,
    committed: std::cell::Cell<bool>,
}
impl Command {
    fn status(&self) -> MTLCommandBufferStatus {
        assert!(self.committed.get());
        if self.error {
            MTLCommandBufferStatus::Error
        } else {
            MTLCommandBufferStatus::Completed
        }
    }
    fn commit(&self) {
        assert!(!self.committed.replace(true));
    }
}
struct Layer(bool);
impl Layer {
    fn next_drawable(&self) -> Option<()> {
        self.0.then_some(())
    }
}
#[derive(Default)]
struct Probe {
    pending: Option<(f64, usize)>,
    submissions: Vec<(f64, usize)>,
}
impl Probe {
    fn committed(&mut self) {
                let Some((time, in_flight)) = self.pending.take() else {
            return;
        };

        self.submissions.push((time, in_flight));
    }
}
#[derive(Default)]
struct Trial {
    photos: bool,
    nora_stats: (u32,u64,bool),
    diagnostic: bool,
    failed: bool,
    cursor: usize,
    interrupted: bool,
    epoch: Option<()>,
    frames: Vec<()>,
    probe219: Option<Probe>,
    picture: bool,
}
impl Trial {
        pub fn interrupt(&mut self) {
        if self.epoch.is_some() {
            self.interrupted = true;
        }
    }

    fn observe(&mut self, alloc_failed: bool) {
        if self.photos && self.frames.len() == 210 {
            if alloc_failed {
                                eprintln!("Duo capture allocation failed");
                self.cursor += 1;
                self.interrupted = true;
                return;

            }
            self.picture = true;
        }
        self.frames.push(());
    }
        fn submitting(&mut self, pending: &std::collections::VecDeque<Command>) {
        if let Some(probe) = &mut self.probe219 {
            // An allocation failure exits observe before creating a row or handler.
            if self.frames.len() == probe.submissions.len() + 1 && probe.pending.is_none() {
                // The renderer retires this queue in order before checking IN_FLIGHT.
                // Callback scheduling is independent of command retirement.
                probe.pending = Some((42.0, pending.len() + 1));
            }
        }
    }

    fn committed219(&mut self) {
        if let Some(probe) = &mut self.probe219 {
            probe.committed();
        }
    }
    fn diagnostic_finished(&mut self, cmd: &Command) {
        assert!(cmd.committed.get());
    }
    fn save_photo(&mut self, cmd: &Command) -> Result<(), &'static str> {
        if !std::mem::take(&mut self.picture) {
            return Ok(());
        }
        if cmd.status() != MTLCommandBufferStatus::Completed {
            Err("injected readback failure")
        } else {
            Ok(())
        }
    }
}
mod lab218 {
    pub enum Arm { A, VS, VO }
    pub fn arm() -> Arm {
        match std::env::var("ARM").unwrap().as_str() {
            "VS"=>Arm::VS, "VO"=>Arm::VO, _=>Arm::A
        }
    }
}
mod target {
    use super::Trial;
    struct Targets;
    impl Targets {
        fn new(_: &(),_: [u32;2])->Option<Self> { None }
    }
    #[derive(Default)]
    pub(super) struct Host { d: (),pub failed:bool }
    impl Host {
        pub(super) fn allocate(&mut self,mut trial:Option<&mut Trial>)->bool {
            let input=[8,8];
                        let Some(targets) = Targets::new(&self.d, input) else {
                eprintln!("Metal render target allocation failed {input:?}");
                // V1 target failure in fixed diagnostics.
                if matches!(super::lab218::arm(), super::lab218::Arm::VS | super::lab218::Arm::VO) {
                    if let Some(t) = trial.as_mut() { t.interrupt(); }
                }
                self.failed = true;
                return false;
            };

            drop(targets);
            true
        }
    }
}
struct Host {
    scene: Option<Scene>,
    layer: Layer,
    submitted: std::collections::VecDeque<Command>,
}
fn row(valid: bool, mode: Mode, empty: bool) -> Receipt {
    let mut frame = Frame::default();
    frame.check(0, 4, 0, &[], |_| false, None).unwrap();
    let tile = world::Tile {
        far: 0..3,
        id: 0,
        radius: 1.,
        reach: 2.,
        center: world::Center,
    };
    for page in 1..=22 {
        let width = if page == 3 { 2 } else { 4 };
        if page == 1 && !empty {
            frame
                .check(
                    page,
                    width,
                    page as u64,
                    std::slice::from_ref(&tile),
                    |_| true,
                    Some(&[0..3]),
                )
                .unwrap();
        } else {
            frame
                .check(page, width, page as u64, &[], |_| false, Some(&[]))
                .unwrap();
        }
    }
    let counts = Counts {
        batches: u32::from(!empty),
        selected: u64::from(!empty),
        rejected: if valid { u32::from(!empty && mode==Mode::Observe) } else { u32::MAX },
        triangles: u64::from(!empty && mode==Mode::Observe),
    };
    Receipt::new(frame, counts, mode)
}
impl Host {
    fn step(&mut self, cmd: &Command, mut trial: Option<&mut Trial>, case: &str) -> bool {
        let scene = self.scene.as_mut().unwrap();
        let plan_failed = case == "plan";
        scene.experiment218.rejected = if plan_failed { u32::MAX } else { 0 };
        let mode = if std::env::var("ARM").unwrap()=="VO" { Mode::Observe } else { Mode::Split };
        let empty = trial.as_ref().is_some_and(|t| t.frames.len()<39);
        scene.receipt219 = (!plan_failed).then(|| row(case != "badrow", mode, empty));
        let mut traffic219 = None;
        if let Some(t) = trial.as_mut() {
                            if scene.receipt219.is_some() {
                    traffic219 = Some(t.nora_stats);
                }
                let (n, bytes) = scene.uploaded();
                t.nora_stats.0 += n;
                t.nora_stats.1 += bytes;
                t.nora_stats.2 = scene.planar_encoded;

        }
                // V1-219: ownership ends with this command, including early returns.
        let mut receipt219 = self.scene.as_mut().and_then(|scene| {
            // Includes V, which never creates a receipt, and drawable loss.
            // I2 also exports this sentinel in route218.csv on submission.
            if scene.experiment218.rejected == u32::MAX {
                if let Some(t) = trial.as_mut() { t.interrupt(); }
            }
            scene.receipt219.take()
        });

                let Some(drawable) = self.layer.next_drawable() else {
            if let (Some(previous), Some(t)) = (traffic219, trial.as_mut()) {
                t.nora_stats = previous;
            }
            if let Some(scene) = &mut self.scene {
                scene.cancel_uploads(cmd);
                scene.invalidate_shadows();
            }
            return false;
        };

        let _ = drawable;
        if let Some(t) = trial.as_mut() {
            t.observe(case == "allocation");
        }
                // I2-219 submission
        if let Some(t) = trial.as_mut() {
            t.submitting(&self.submitted);
        }
        cmd.commit();
        // I2-220 postcommit
        if let Some(t) = trial.as_mut() {
            t.committed219();
        }

                if let Some(t) = trial.as_mut().filter(|t| t.diagnostic) {
            t.diagnostic_finished(cmd);
        }
        if let Some(t) = trial.as_mut().filter(|t| t.photos) {
            if let Err(e) = t.save_photo(cmd) {
                t.interrupt();
                receipt219 = None;
                eprintln!("Duo photo error {e}");
            }
        }
        // V1-219: after cmd.commit(), I2 postcommit and existing completion
        // checks. Queue only a tentative receipt. No serial or valid row is
        // published before the I2 flush and the completed callback join.
        if let (Some(receipt), Some(t)) = (receipt219, trial) {
            if (t.diagnostic && cmd.status() != MTLCommandBufferStatus::Completed)
                || !receipt.commit()
            {
                t.interrupt();
            }
        }

        true
    }
}
fn main() {
    let _waterline: fn(f32, f32) -> f32 = shore;
    let case = std::env::var("CASE").unwrap();
    if case=="zero" || case=="noop" {
        assert_eq!(finish(),case=="noop");
        assert!(!finish());
        return;
    }
    if case=="io" {
        v219::inject_io();
        return;
    }
    if case=="recheck" || case=="joint" {
        let dir = std::path::PathBuf::from(std::env::var_os("CASE_DIR").unwrap());
        let mut result = verify_final219(&dir,"nora-stages","VO");
        if case=="joint" {
            // The joined CPU path ends before any V3 proof publication.
            result=result.and_then(|_|{
                let meta=std::fs::read(dir.join("nora219.json")).unwrap();
                v3_close::join(&dir,&serde_json::from_slice(&meta).unwrap())
            });
        }
        assert_eq!(result.is_ok(),std::env::var("EXPECTED").unwrap()=="yes","{result:?}");
        return;
    }
    let mut trial = Trial {
        epoch: Some(()),
        probe219: Some(Probe::default()),
        photos: std::env::args().any(|s| s == "nora-photos"),
        diagnostic: std::env::args().any(|s| s == "nora-stages"),
        ..Default::default()
    };
    if case=="target" {
        let mut host=target::Host::default();
        assert!(!host.allocate(Some(&mut trial)));
        assert!(host.failed && trial.frames.is_empty());
        assert_eq!(trial.interrupted,std::env::var("ARM").unwrap()!="A");
        return;
    }
    let mut host = Host {
        scene: Some(Scene {
            receipt219: None,
            planar_encoded: false,
            experiment218: Default::default(),
        }),
        layer: Layer(false),
        submitted: Default::default(),
    };
    let mut attempt = |drawable: bool, error: bool, t: Option<&mut Trial>, why: &str| {
        host.layer = Layer(drawable);
        let cmd = Command {
            error,
            committed: std::cell::Cell::new(false),
        };
        assert_eq!(host.step(&cmd, t, why), drawable);
        assert_eq!(cmd.committed.get(), drawable);
        assert!(host.scene.as_ref().unwrap().receipt219.is_none());
    };
    if case == "plan" || case == "badrow" || case == "invalid" {
        attempt(case != "plan", false, Some(&mut trial), &case);
        assert!(
            trial.interrupted,
            "must interrupt even without V1 file or drawable"
        );
        return;
    }
    trial.nora_stats=(5,501,true);
    attempt(false, false, Some(&mut trial), "ok");
    assert_eq!(trial.nora_stats,(5,501,true));
    assert!(trial.frames.is_empty());
    attempt(true, false, None, "ok");
    let count = match case.as_str() {
        "early" => 689,
        "extra" => 691,
        "none" => 0,
        _ => 690,
    };
    let dir = std::path::PathBuf::from(std::env::var_os("CASE_DIR").unwrap());
    for i in 1..=count {
        if i == 211 || i == 690 {
            let before=(trial.nora_stats,trial.frames.len());
            attempt(false, false, Some(&mut trial), "ok");
            assert_eq!(before,(trial.nora_stats,trial.frames.len()));
        }
        let error = (case == "photo-error" && i == 211) || (case == "stage-error" && i == 690);
        attempt(true, error, Some(&mut trial), &case);
        if trial.interrupted {
            break;
        }
    }
    assert_eq!(
        trial.frames.len(),
        trial.probe219.as_ref().unwrap().submissions.len()
    );
    if case == "allocation" {
        assert_eq!(trial.frames.len(), 210);
    }
    assert_eq!(
        trial.interrupted,
        matches!(
            case.as_str(),
            "allocation" | "photo-error" | "stage-error" | "extra"
        )
    );
    if case != "foreign" {
        assert!(!dir.join("v1.frames.csv").exists());
    }
    assert_eq!(finish(), case == "ok" || case == "zero-display");
    if case=="ok" || case=="zero-display" {
        let mode=if trial.diagnostic {"nora-stages"} else {"nora-photos"};
        verify_final219(&dir,mode,&std::env::var("ARM").unwrap()).unwrap();
    }
    assert!(!finish());
}
