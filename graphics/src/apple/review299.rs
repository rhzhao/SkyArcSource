//! Opt-in Arc07 repros. The timing path never reads a texture. A separate
//! run captures full frames with exactly the same pose, time and daylight.
use super::{
    fx::Scaler,
    pipeline::{self, COLOR},
    render::{texture, View},
    review::SampledFrame,
    route::{nora, tour258 as tour},
    scene::{Scene, Targets},
};
use crate::session::Session;
use glam::{Mat4, Vec3};
use metal::*;
use objc::{msg_send, sel, sel_impl};
use std::{collections::VecDeque, env, fs, io::Write, path::PathBuf, time::Instant};

const INPUT: [u32; 2] = [1536, 1081];
const OUTPUT: [u32; 2] = [2853, 2007];
const ASPECT: f32 = 2853. / 2007.;

fn flight(s: &mut Session, t: f32, period: u8, nora_leg: bool) -> View {
    let (eye, vp) = if nora_leg {
        nora::camera(nora::fly(s, t), ASPECT)
    } else {
        tour::fly(s, t);
        tour::camera(&s.sample(), ASPECT)
    };
    let pose = s.sample();
    assert!(!pose.arc49);
    View {
        pose,
        camera: 0,
        eye,
        vp,
        period,
        quality: 1,
        preview: false,
        map: false,
        rays: true,
    }
}

include!("duorepro.rs");

fn road(s: &Session, id: u32, t: f32) -> View {
    // View from the side. The roadway and the old elevated route must be
    // in the same shot. Keep the aircraft safely behind the camera.
    let (at, look) = match id {
        5 => ([1678., 47., -965.], [1606., 35., -965.]),
        6 => ([1628., 28., -954.], [1606., 21.8, -926.]),
        7 => ([1590., 27., -966.], [1609., 21.8, -996.]),
        8 => ([1890., 44., -832.], [1856., 34., -798.]),
        19 => ([1584., 39., -945.], [1606.5, 36., -995.]),
        20 => ([1907., 42., -817.], [1856., 36., -798.]),
        21 => ([1638., 46., -649.], [1584., 29., -652.]),
        22 => ([1619., 38., -621.], [1589., 31., -621.]),
        _ => panic!("unknown road fixture"),
    };
    let at = Vec3::from_array(at);
    let look = Vec3::from_array(look);
    let eye = (look - at).normalize() * 60.;
    let mut pose = s.sample();
    pose.p = at - eye;
    pose.v = Vec3::ZERO;
    pose.time = t;
    let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), ASPECT, 0.55)
        * Mat4::look_at_rh(eye, look - pose.p, Vec3::Y);
    View {
        pose,
        camera: 0,
        eye,
        vp,
        period: 0,
        quality: 1,
        preview: false,
        map: false,
        rays: true,
    }
}

#[test]
#[ignore = "Mac Arc07 moving traffic and recorded flight captures"]
fn motion() {
    let dir = PathBuf::from(env::var_os("SKYARC_REVIEW").unwrap());
    fs::create_dir_all(&dir).unwrap();
    let cases = env::var("SKYARC_CASES").unwrap_or_else(|_| "1,2,3,4,5,6,7,8".into());
    let rate = match env::var("SKYARC_RATE").as_deref() {
        Ok("60") => 60,
        _ => 30,
    };
    let count = env::var("SKYARC_FRAMES")
        .ok()
        .map(|x| x.parse::<i32>().unwrap())
        .unwrap_or(4 * rate);
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt() && scene.flight294.is_some());
        let dim = INPUT;
        let targets = Targets::new(&d, dim).unwrap();
        for id in cases.split(',').map(|x| x.parse::<u32>().unwrap()) {
            let mut s = Session::new(10, true);
            let (period, start) = match id {
                1 => (0, 36.5),
                2 => (1, 44.5),
                3 => (2, 50.5),
                4 => (3, 86.5),
                5..=8 => (0, 0.),
                9 => (0, 30.5),
                10 => (2, 40.5),
                11 => (1, 80.),
                12 => (1, 6.8),
                13 => (2, 6.8),
                14 => (0, 6.8),
                15 => (3, 6.8),
                16|17 => (0, 0.),
                18 => (1, 0.),
                19 => (0, 463.4383),
                20 => (0, 20.38465),
                21 => (0, 235.44464),
                22 => (0, 0.),
                _ => panic!("unknown case"),
            };
            for j in -8..count {
                let sec = start + j as f32 / rate as f32;
                let v = if (16..=18).contains(&id) {
                    let bias=env::var("SKYARC_OFFSET").map_or(0.,|t| t.parse::<f32>().unwrap());
                    recorded(&s,id,sec+bias)
                } else if (5..=8).contains(&id) || (19..=22).contains(&id) {
                    road(&s, id, sec.max(0.))
                } else {
                    flight(&mut s, sec, period, id >= 12)
                };
                objc::rc::autoreleasepool(|| {
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &targets, &v, Some(&s), true);
                    assert!(
                        scene.selected_city,
                        "selector fallback: case {id} frame {j}"
                    );
                    let shot =
                        (j >= 0).then(|| SampledFrame::take(&d, cmd, &targets, &dir, id, j as u32));
                    cmd.commit();
                    cmd.wait_until_completed();
                    assert_eq!(
                        cmd.status(),
                        MTLCommandBufferStatus::Completed,
                        "case {id} frame {j}"
                    );
                    if let Some(shot) = shot {
                        shot.save()
                    }
                });
            }
            eprintln!(
                "Arc07 {id:02} time={start} frames={count} rate={rate} period={period} RT=true"
            );
        }
    });
}

struct Work {
    cmd: CommandBuffer,
    tick: i32,
    cpu: f64,
    stream: bool,
    uploads: u32,
    foliage: bool,
    planar: bool,
    library: u8,
    resident: u64,
    cut: bool,
    aircraft: Vec3,
}

/// Includes the scene, hardware rays, spatial upscale and the final Metal
/// composition into an offscreen target. Does not measure a window, HUD
/// painting, CPU input, drawable blocking, or physical presentation.
#[test]
#[ignore = "Mac Arc07 Metal throughput with real effects and no image readback"]
fn throughput() {
    let dir = PathBuf::from(env::var_os("SKYARC_REVIEW").unwrap());
    fs::create_dir_all(&dir).unwrap();
    let mut csv = std::io::BufWriter::new(fs::File::create(dir.join("cadence.csv")).unwrap());
    writeln!(csv,"period,tick,t,gpu_start_s,gpu_end_s,cpu_ms,streaming,uploads,foliage,planar,library,allocated_bytes,selected,x,y,z").unwrap();
    let periods = env::var("SKYARC_PERIODS").unwrap_or_else(|_| "0,1,2,3".into());
    let rate = match env::var("SKYARC_RATE").as_deref() {
        Ok("60") => 60,
        _ => 30,
    };
    let nora_leg = env::var_os("SKYARC_NORA").is_some();
    let duration = if nora_leg {
        nora::DURATION
    } else {
        tour::DURATION
    };
    let count = (duration * rate as f32) as i32;
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt() && scene.flight294.is_some());
        let targets = Targets::new(&d, INPUT).unwrap();
        let fx = Scaler::new(&d, INPUT, OUTPUT).expect("Duo MetalFX");
        let composition = pipeline::compose(&d).unwrap();
        let display = texture(&d, OUTPUT, COLOR, false).unwrap();
        let hud = texture(&d, [1, 1], MTLPixelFormat::BGRA8Unorm, true).unwrap();
        hud.replace_region(
            MTLRegion::new_2d(0, 0, 1, 1),
            0,
            [0u8; 4].as_ptr().cast(),
            4,
        );
        for period in periods.split(',').map(|x| x.parse::<u8>().unwrap()) {
            let mut s = Session::new(10, true);
            let mut in_flight = VecDeque::new();
            let mut finish = |x: Work| {
                x.cmd.wait_until_completed();
                assert_eq!(x.cmd.status(), MTLCommandBufferStatus::Completed);
                let cb = &*x.cmd;
                let (a, b): (f64, f64) =
                    unsafe { (msg_send![cb, GPUStartTime], msg_send![cb, GPUEndTime]) };
                assert!(
                    a > 0. && b > a && x.cut,
                    "invalid sample {period} {}",
                    x.tick
                );
                writeln!(
                    csv,
                    "{period},{},{:.6},{a:.9},{b:.9},{:.5},{},{},{},{},{},{},{},{:.3},{:.3},{:.3}",
                    x.tick,
                    x.tick as f64 / rate as f64,
                    x.cpu,
                    x.stream,
                    x.uploads,
                    x.foliage,
                    x.planar,
                    x.library,
                    x.resident,
                    x.cut,
                    x.aircraft.x,
                    x.aircraft.y,
                    x.aircraft.z
                )
                .unwrap();
            };
            for tick in -2 * rate..count {
                if in_flight.len() == 3 {
                    finish(in_flight.pop_front().unwrap());
                }
                let v = flight(&mut s, tick as f32 / rate as f32, period, nora_leg);
                objc::rc::autoreleasepool(|| {
                    let start = Instant::now();
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &targets, &v, Some(&s), false);
                    let base = fx.encode(cmd, &targets.color);
                    let pass = RenderPassDescriptor::new();
                    let out = pass.color_attachments().object_at(0).unwrap();
                    out.set_texture(Some(&display));
                    out.set_load_action(MTLLoadAction::DontCare);
                    out.set_store_action(MTLStoreAction::Store);
                    let e = cmd.new_render_command_encoder(pass);
                    e.set_render_pipeline_state(&composition);
                    e.set_fragment_texture(0, Some(base));
                    e.set_fragment_texture(1, Some(&hud));
                    e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
                    e.end_encoding();
                    cmd.commit();
                    in_flight.push_back(Work {
                        cmd: cmd.to_owned(),
                        tick,
                        cpu: start.elapsed().as_secs_f64() * 1000.,
                        stream: scene.streaming(),
                        uploads: scene.uploaded().0,
                        foliage: scene.rebuilt_foliage,
                        planar: scene.planar_encoded,
                        library: scene.experiment218.library,
                        resident: d.current_allocated_size(),
                        cut: scene.selected_city,
                        aircraft: v.pose.p,
                    });
                });
            }
            for item in in_flight.drain(..) {
                finish(item);
            }
            csv.flush().unwrap();
            eprintln!(
                "Arc07 on {} period={period} frames={count} rate={rate} RT+FX completed",
                d.name()
            );
        }
    });
}
