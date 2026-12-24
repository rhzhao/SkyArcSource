//! Internal, opt-in pair runner. Not part of the Apple release feature set.
#![allow(unexpected_cfgs)]
use super::route::nora;
use crate::session::Session;
use glam::{Mat4, Vec3};
use objc::{class, msg_send, rc::autoreleasepool, sel, sel_impl};
use std::{
    fs::{self, File},
    io::Write,
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};

const SIZE: [u32; 2] = [1536, 1081];
const ASPECT: f32 = SIZE[0] as f32 / SIZE[1] as f32;
pub(crate) static CANCELLED: AtomicBool = AtomicBool::new(false);

fn thermal() -> isize {
    // NSProcessInfoThermalState: nominal, fair, serious, critical.
    unsafe {
        let process: *mut objc::runtime::Object = msg_send![class!(NSProcessInfo), processInfo];
        msg_send![process, thermalState]
    }
}
#[derive(Clone)]
pub(super) struct Trial {
    pub name: String,
    native: bool,
    period: u8,
}
impl Trial {
    pub(super) fn read() -> Option<Self> {
        let args: Vec<_> = std::env::args().collect();
        let i = args.iter().position(|a| a == "--tree-review")?;
        let name = args.get(i + 1).expect("requires label");
        let fields: Vec<_> = name.split('-').collect();
        assert!(
            fields.len() == 3
                && name.len() <= 40
                && fields[2].len() >= 2
                && fields[2].bytes().all(|c| c.is_ascii_alphanumeric())
        );
        Some(Self {
            name: name.clone(),
            native: match fields[0] {
                "A1" => true,
                "Dev" => false,
                _ => panic!("wrong renderer"),
            },
            period: match fields[1] {
                "day" => 0,
                "dusk" => 1,
                _ => panic!("wrong period"),
            },
        })
    }
    pub(super) fn run(self) {
        let dir = if cfg!(target_os = "ios") {
            PathBuf::from(std::env::var_os("HOME").unwrap()).join("Documents/SkyTrials")
        } else {
            PathBuf::from(std::env::var_os("TREE_OUT").expect("TREE_OUT"))
        }
        .join(&self.name);
        fs::create_dir_all(dir.parent().unwrap()).unwrap();
        fs::create_dir(&dir).expect("unique trial");
        eprintln!("Tree233 start {} Arc07 thermal={}", self.name, thermal());
        let mut samples = File::create(dir.join("flight.csv")).unwrap();
        writeln!(
            samples,
            "frame,time_s,wall_ms,gpu_ms,thermal,streaming,x,y,z,eye_x,eye_y,eye_z,library"
        )
        .unwrap();
        let mut shots = File::create(dir.join("photos.csv")).unwrap();
        writeln!(shots, "id,view,x,y,z,eye_x,eye_y,eye_z,vp").unwrap();
        let mut backend = autoreleasepool(|| {
            if self.native {
                Backend::Apple(Box::new(super::tree_run::Backend::new(SIZE, self.period)))
            } else {
                Backend::Dev(Box::new(crate::gpu::tree_run::Backend::new(
                    SIZE,
                    self.period,
                )))
            }
        });
        let mut session = Session::new(10, true);
        let mut render = |s: &Session, cam: (Vec3, Mat4), settle: bool| {
            assert!(!CANCELLED.load(Ordering::Acquire), "suspended");
            let (eye, vp) = cam;
            autoreleasepool(|| {
                let (wall, gpu, streaming, library) = match &mut backend {
                    Backend::Apple(a) => {
                        let (w, g) = a.render(s, eye, vp, settle);
                        (w, g, a.streaming(), a.library())
                    }
                    Backend::Dev(d) => {
                        let (w, g) = d.render(s, eye, vp, settle);
                        (w, g, d.streaming(), 0u8)
                    }
                };
                assert!(wall.is_finite() && wall > 0.);
                (wall, gpu, streaming, library)
            })
        };
        let start = nora::camera(nora::fly(&mut session, 7.8), ASPECT);
        for j in 0..8 {
            render(&session, start, j == 0);
        }
        eprintln!("Tree233 warm {} thermal={}", self.name, thermal());
        for frame in 0..=60 {
            let t = 7.8 + frame as f32 / 30.;
            let cam = nora::camera(nora::fly(&mut session, t), ASPECT);
            let (wall, gpu, pending, library) = render(&session, cam, false);
            let p = session.sample().p;
            let q = p + cam.0;
            writeln!(
                samples,
                "{frame},{t:.6},{wall:.6},{gpu:.6},{},{},{},{},{},{},{},{},{library}",
                thermal(),
                u8::from(pending),
                p.x,
                p.y,
                p.z,
                q.x,
                q.y,
                q.z
            )
            .unwrap();
        }
        samples.sync_all().unwrap();
        drop(render);
        eprintln!(
            "Tree233 timed {} frames=61 thermal={}",
            self.name,
            thermal()
        );
        // Replay the exact photo time separately. File compression and
        // readback cannot affect the timing window.
        let mut still = Session::new(10, true);
        let nora = nora::camera(nora::fly(&mut still, 8.8), ASPECT);
        let p = still.sample().p;
        let lookout = |from: Vec3, to: Vec3| {
            let eye = from - p;
            let proj = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), ASPECT, 0.55);
            (eye, proj * Mat4::look_at_rh(eye, to - p, Vec3::Y))
        };
        let park = Vec3::new(2591., 21.4, -2571.);
        let views = [
            ("nora", nora),
            ("park", lookout(park + Vec3::new(-82., 830., 310.), park)),
            (
                "near",
                lookout(
                    Vec3::new(2550., 116., -2476.),
                    Vec3::new(2602., 21.5, -2545.),
                ),
            ),
            (
                "handover",
                lookout(park + Vec3::new(-82., 420., 270.), park),
            ),
        ];
        let prefix = if cfg!(target_os = "ios") { 0 } else { 40 };
        for (index, (label, (eye, vp))) in views.into_iter().enumerate() {
            let id = prefix + 1 + u8::from(self.native) + 2 * self.period + 4 * index as u8;
            let q = p + eye;
            let pose = vp
                .to_cols_array()
                .map(|x| format!("{:08x}", x.to_bits()))
                .join("-");
            writeln!(
                shots,
                "{id:02},{label},{},{},{},{},{},{},{pose}",
                p.x, p.y, p.z, q.x, q.y, q.z
            )
            .unwrap();
            assert!(!CANCELLED.load(Ordering::Acquire), "suspended");
            let pixels = autoreleasepool(|| match &mut backend {
                Backend::Apple(a) => {
                    a.render(&still, eye, vp, true);
                    a.render(&still, eye, vp, true);
                    assert!(!a.streaming());
                    a.rgba()
                }
                Backend::Dev(d) => {
                    for _ in 0..2 {
                        assert!(d.render(&still, eye, vp, true).0.is_finite());
                    }
                    assert!(!d.streaming());
                    d.rgba()
                }
            });
            save(&dir.join(format!("{id:02}-{label}.png")), &pixels);
            eprintln!("Tree233 photo {id:02} {label}");
        }
        #[cfg(target_os = "macos")]
        if std::env::var_os("TREE_RETURN").is_some() {
            let far = lookout(
                Vec3::new(-8600., 900., -5600.),
                Vec3::new(-8400., 260., -6000.),
            );
            for cam in [far, views[1].1] {
                let (eye, vp) = cam;
                autoreleasepool(|| match &mut backend {
                    Backend::Apple(a) => {
                        a.render(&still, eye, vp, true);
                        a.render(&still, eye, vp, true);
                        assert!(!a.streaming());
                    }
                    Backend::Dev(a) => {
                        for _ in 0..2 {
                            assert!(a.render(&still, eye, vp, true).0.is_finite());
                        }
                        assert!(!a.streaming());
                    }
                })
            }
            let id = 61 + u8::from(self.native) + 2 * self.period;
            let pixels = autoreleasepool(|| match &mut backend {
                Backend::Apple(a) => a.rgba(),
                Backend::Dev(a) => a.rgba(),
            });
            save(&dir.join(format!("{id:02}-return.png")), &pixels);
        }
        shots.sync_all().unwrap();
        let proof = match &backend {
            Backend::Apple(a) => a.evidence(),
            Backend::Dev(d) => d.evidence(),
        };
        drop(backend);
        let record = format!(
            "{} Arc07 {}x{} flight=61 photos=4 thermal={} {proof}\n",
            self.name,
            SIZE[0],
            SIZE[1],
            thermal()
        );
        assert!(!CANCELLED.load(Ordering::Acquire), "suspended");
        let temp = dir.join("complete.part");
        let mut file = File::create_new(&temp).unwrap();
        file.write_all(record.as_bytes()).unwrap();
        file.sync_all().unwrap();
        drop(file);
        fs::rename(temp, dir.join("complete.txt")).unwrap();
        eprintln!("Tree233 complete {record}");
    }
}

enum Backend {
    Apple(Box<super::tree_run::Backend>),
    Dev(Box<crate::gpu::tree_run::Backend>),
}
fn save(path: &Path, pixels: &[u8]) {
    assert_eq!(pixels.len(), SIZE[0] as usize * SIZE[1] as usize * 4);
    let out = File::create_new(path).unwrap();
    let mut enc = png::Encoder::new(std::io::BufWriter::new(out), SIZE[0], SIZE[1]);
    enc.set_color(png::ColorType::Rgba);
    enc.set_depth(png::BitDepth::Eight);
    enc.set_compression(png::Compression::Fast);
    let mut writer = enc.write_header().unwrap();
    writer.write_image_data(pixels).unwrap();
    writer.finish().unwrap();
    File::open(path).unwrap().sync_all().unwrap();
}
