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
use v219::*;
struct Scene {
    receipt219: Option<Receipt>,
}
impl Scene {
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
struct Trial {
    photos: bool,
    diagnostic: bool,
    failed: bool,
}
impl Trial {
    fn interrupt(&mut self) {
        self.failed = true;
    }
    fn diagnostic_finished(&mut self, cmd: &Command) {
        assert!(cmd.committed.get());
    }
    fn save_photo(&mut self, cmd: &Command) -> Result<(), &'static str> {
        if cmd.status() != MTLCommandBufferStatus::Completed {
            Err("injected readback failure")
        } else {
            Ok(())
        }
    }
}
struct Host {
    scene: Option<Scene>,
    layer: Layer,
}
impl Host {
    fn step(&mut self, cmd: &Command, mut trial: Option<&mut Trial>, valid: bool) -> bool {
        let mut frame = Frame::default();
        frame.check(0, 4, 0, &[], |_| false, None).unwrap();
        for p in 1..=22 {
            frame
                .check(
                    p,
                    if p == 3 { 2 } else { 4 },
                    p as u64,
                    &[],
                    |_| false,
                    Some(&[]),
                )
                .unwrap();
        }
        let counts = Counts {
            rejected: if valid { 0 } else { u32::MAX },
            ..Counts::default()
        };
        self.scene.as_mut().unwrap().receipt219 = Some(Receipt::new(frame, counts, Mode::Split));
        // V1-219: ownership ends with this command, including early returns.
        let mut receipt219 = self.scene.as_mut().and_then(|scene| scene.receipt219.take());

        let Some(drawable) = self.layer.next_drawable() else {
            if let Some(scene) = &mut self.scene {
                scene.cancel_uploads(cmd);
                scene.invalidate_shadows();
            }
            return false;
        };

        let _ = drawable;
        cmd.commit();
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
        // checks. Never create a serial for an unsubmitted or paused frame.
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
    let _waterline: fn(f32,f32)->f32 = shore;
    let mut host = Host {
        scene: Some(Scene { receipt219: None }),
        layer: Layer(false),
    };
    let mut trial = Trial::default();
    let mut attempt = |drawable: bool, error: bool, t: Option<&mut Trial>, valid: bool| {
        host.layer = Layer(drawable);
        let cmd = Command {
            error,
            committed: std::cell::Cell::new(false),
        };
        assert_eq!(host.step(&cmd, t, valid), drawable);
        assert_eq!(cmd.committed.get(), drawable);
        assert!(host.scene.as_ref().unwrap().receipt219.is_none());
    };
    if std::env::var_os("INVALID").is_some() {
        attempt(true, false, Some(&mut trial), true);
        assert!(trial.failed);
        return;
    }
    attempt(false, false, Some(&mut trial), true);
    attempt(true, false, None, true);
    attempt(true, false, Some(&mut trial), true);
    assert!(!trial.failed);
    attempt(false, false, Some(&mut trial), true);
    attempt(true, false, Some(&mut trial), true);
    assert!(!trial.failed);
    trial.diagnostic = true;
    attempt(true, true, Some(&mut trial), true);
    assert!(trial.failed);
    let mut photo = Trial {
        photos: true,
        ..Default::default()
    };
    attempt(true, true, Some(&mut photo), true);
    assert!(photo.failed);
    let mut invalid = Trial::default();
    attempt(true, false, Some(&mut invalid), false);
    assert!(invalid.failed);
}
