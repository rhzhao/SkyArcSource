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
#[path = "checks305.rs"]
mod checks305;
fn coast305(s: &mut Session, t: f32, period: u8) -> View {
    super::route::coast305::fly(s, t);
    let pose = s.sample();
    assert!(!pose.arc49);
    let (eye, vp) = tour::camera(&pose, ASPECT);
    View { pose, eye, vp, period, camera: 0, quality: 1, preview: false, map: false, rays: true }
}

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
        21 | 23 => ([1638., 46., -649.], [1584., 29., -652.]),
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
    use std::process::{Command, Stdio};
    // Only the diagnostic readback harness uses a video encoder. A single
    // source feeds both output modes. No extra simulation or history step.
    let output = env::var("SKYARC_DEV_OUTPUT").unwrap_or_else(|_| "original".into());
    let wants_t2 = super::t2::requested();
    assert!(
        wants_t2
            || matches!(
                output.as_str(),
                "original" | "pair" | "fx" | "native" | "linear" | "mid"
            )
    );
    let cinemas = output != "original";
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
        let dim = match output.as_str() {
            "native" => OUTPUT,
            "mid" => [2048, 1441],
            _ => INPUT,
        };
        let mut targets = Targets::new(&d, dim).unwrap();
        let with_fx = wants_t2
            || matches!(output.as_str(), "fx" | "pair" | "mid")
            || (!cinemas && env::var_os("SKYARC_CAPTURE_FX").is_some());
        let fx = with_fx.then(|| Scaler::new(&d, dim, OUTPUT)).flatten();
        assert!(
            !with_fx || wants_t2 || fx.is_some(),
            "MetalFX required for the output view"
        );
        if wants_t2 && scene.t2_ready() {
            targets.install_t2(&d, OUTPUT);
        }
        eprintln!(
            "Arc07 mode={output} upstream={dim:?} output={OUTPUT:?} fx={} offset={:?}",
            fx.is_some(),
            env::var("SKYARC_OFFSET")
        );
        let composition = pipeline::compose(&d).unwrap();
        let display = texture(&d, OUTPUT, COLOR, false).unwrap();
        let hud = texture(&d, [1, 1], MTLPixelFormat::BGRA8Unorm, true).unwrap();
        hud.replace_region(
            MTLRegion::new_2d(0, 0, 1, 1),
            0,
            [0u8; 4].as_ptr().cast(),
            4,
        );
        let layers = match output.as_str() {
            "original" => vec![],
            "pair" => vec!["fx", "linear", "input"],
            _ if wants_t2 && targets.t2.is_none() && fx.is_none() => vec!["linear-fallback"],
            _ if wants_t2 && targets.t2.is_none() => vec!["fx-fallback"],
            other => vec![other],
        };
        for layer in &layers {
            fs::create_dir_all(dir.join(*layer)).unwrap();
        }
        for id in cases.split(',').map(|x| x.parse::<u32>().unwrap()) {
            if let Some(t) = &targets.t2 {
                t.restart();
            }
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
                16 | 17 => (0, 0.),
                18 | 24 => (1, 0.),
                25 => (0, 0.),
                26 => (2, 0.),
                27 => (3, 0.),
                28..=31 => ((id - 28) as u8, 18.5),
                32..=35 => ((id - 32) as u8, 0.),
                19 => (0, 463.4383),
                20 => (0, 20.38465),
                21 => (0, 235.44464),
                22 => (0, 0.),
                23 => (0, 231.58),
                _ => panic!("unknown case"),
            };
            #[cfg(feature = "facade-history")]
            let before = scene.windows.applied;
            let mut movies: Vec<_> = layers
                .iter()
                .map(|&name| {
                    let [w, h] = if name == "input" { dim } else { OUTPUT };
                    let size = format!("{w}x{h}");
                    let path = dir.join(name).join(format!("{id:02}.mp4"));
                    let child = Command::new(env::var_os("SKYARC_VIDEO_ENCODER").unwrap())
                        .args([
                            "-nostdin",
                            "-n",
                            "-loglevel",
                            "error",
                            "-f",
                            "rawvideo",
                            "-pixel_format",
                            "bgra",
                            "-video_size",
                            &size,
                            "-framerate",
                            &rate.to_string(),
                            "-i",
                            "pipe:0",
                            "-an",
                            "-c:v",
                            "libx264",
                            "-preset",
                            "veryfast",
                            "-threads",
                            "3",
                            "-crf",
                            "8",
                            "-pix_fmt",
                            "yuv444p",
                            "-movflags",
                            "+faststart",
                        ])
                        .arg(path)
                        .stdin(Stdio::piped())
                        .spawn()
                        .unwrap();
                    (name, child)
                })
                .collect();
            let mut trace = Vec::<u8>::new();
            writeln!(
                trace,
                "case,frame,period,time,eye_x,eye_y,eye_z,view_projection,library,planar"
            )
            .unwrap();
            let pre = if id >= 28 { 2 * rate } else { 8 };
            let settle = env::var_os("SKYARC_NO_SETTLE").is_none();
            for j in -pre..count {
                let sec = start + j as f32 / rate as f32;
                let v = if id >= 28 {
                    let bias = env::var("SKYARC_OFFSET").map_or(0., |t| t.parse::<f32>().unwrap());
                    if id >= 32 {
                        assert!(bias.is_finite() && bias >= 0., "coast requires a nonnegative offset");
                        coast305(&mut s, sec + bias, period)
                    } else {
                        flight(&mut s, sec + bias, period, false)
                    }
                } else if id == 24 {
                    let mut v = recorded(&s, 18, 2.);
                    v.pose.time += sec;
                    v
                } else if (25..=27).contains(&id) {
                    let bias = env::var("SKYARC_OFFSET").map_or(0., |t| t.parse::<f32>().unwrap());
                    let mut v = recorded(&s, 18, sec + bias);
                    v.period = period;
                    v
                } else if (16..=18).contains(&id) {
                    let bias = env::var("SKYARC_OFFSET").map_or(0., |t| t.parse::<f32>().unwrap());
                    recorded(&s, id, sec + bias)
                } else if (5..=8).contains(&id) || (19..=23).contains(&id) {
                    // Keep the real simulation time and actor poses identical
                    // to W5. Only the private history clock may start below 0.
                    if sec < 0. {
                        if let Some(t) = &targets.t2 {
                            t.pre_roll(sec);
                        }
                    }
                    road(&s, id, sec.max(0.))
                } else {
                    flight(&mut s, sec, period, id >= 12)
                };
                objc::rc::autoreleasepool(|| {
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &targets, &v, Some(&s), settle);
                    assert!(
                        scene.selected_city,
                        "selector fallback: case {id} frame {j}"
                    );
                    let source = scene.t2_output(cmd, &targets, fx.as_ref());
                    let shot = (!cinemas && j >= 0)
                        .then(|| SampledFrame::take_texture(&d, cmd, source, &dir, id, j as u32));
                    let mut shots = vec![];
                    if cinemas && j >= 0 {
                        let eye = v.pose.p + v.eye;
                        writeln!(
                            trace,
                            "{id},{j},{period},{:.7},{:.7},{:.7},{:.7},\"{:?}\",{},{}",
                            v.pose.time,
                            eye.x,
                            eye.y,
                            eye.z,
                            v.vp.to_cols_array(),
                            scene.experiment218.library,
                            scene.planar_encoded
                        )
                        .unwrap();
                        for &layer in &layers {
                            if matches!(layer, "input" | "linear") {
                                assert!(targets
                                    .t2
                                    .as_ref()
                                    .is_none_or(|t| t.ordinary_color_valid()));
                            }
                            if layer == "input" {
                                shots.push(SampledFrame::take_texture(
                                    &d,
                                    cmd,
                                    &targets.color,
                                    &dir.join(layer),
                                    id,
                                    j as u32,
                                ));
                                continue;
                            }
                            let base = if layer == "linear" {
                                &*targets.color
                            } else {
                                source
                            };
                            let pass = RenderPassDescriptor::new();
                            let out = pass.color_attachments().object_at(0).unwrap();
                            out.set_texture(Some(&display));
                            out.set_load_action(MTLLoadAction::DontCare);
                            out.set_store_action(MTLStoreAction::Store);
                            let e = cmd.new_render_command_encoder(pass);
                            e.set_render_pipeline_state(targets.t2_composite(base, &composition));
                            e.set_fragment_texture(0, Some(base));
                            e.set_fragment_texture(1, Some(&hud));
                            e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
                            e.end_encoding();
                            shots.push(SampledFrame::take_texture(
                                &d,
                                cmd,
                                &display,
                                &dir.join(layer),
                                id,
                                j as u32,
                            ));
                        }
                    }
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
                    if cinemas && j >= 0 {
                        assert_eq!(shots.len(), movies.len());
                        for ((name, child), shot) in movies.iter_mut().zip(shots) {
                            let data = shot.bytes();
                            child.stdin.as_mut().unwrap().write_all(&data).unwrap();
                            if j == count / 2 && env::var_os("SKYARC_MOVIE_ONLY").is_none() {
                                fs::write(
                                    dir.join(*name).join(format!("{id:02}-{j:04}.bgra")),
                                    data,
                                )
                                .unwrap();
                            }
                        }
                    }
                });
            }
            if let Some(t) = &targets.t2 {
                t.report(&format!("case={id:02}"));
            }
            for (_, child) in movies.iter_mut() {
                drop(child.stdin.take());
            }
            for (name, child) in movies.iter_mut() {
                assert!(child.wait().unwrap().success(), "{name} failed");
            }
            if cinemas {
                fs::write(dir.join(format!("camera-{id:02}.csv")), trace).unwrap();
            }
            #[cfg(feature = "facade-history")]
            if targets.t2.is_none() && super::windows::configured_weight().is_some() {
                eprintln!(
                    "Arc07 history {id:02} submitted={}",
                    scene.windows.applied - before
                );
                assert!(scene.windows.applied - before >= count as usize - 1);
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
    submitted_s: f64,
    stream: bool,
    uploads: u32,
    foliage: bool,
    planar: bool,
    library: u8,
    resident: u64,
    cut: bool,
    aircraft: Vec3,
    clear: bool,
}

/// Includes the scene, hardware rays, spatial upscale and the final Metal
/// composition into an offscreen target. Does not measure a window, HUD
/// painting, CPU input, drawable blocking, or physical presentation.
#[test]
#[ignore = "Mac Arc07 Metal throughput with real effects and no image readback"]
fn throughput() {
    let dir = PathBuf::from(env::var_os("SKYARC_REVIEW").unwrap());
    fs::create_dir_all(&dir).unwrap();
    // Disk stalls must not block submission while sampling. Keep one
    // in-memory log, including a monotonic host submission timestamp.
    let mut cadence = "cadence.csv";
    let mut csv = Vec::<u8>::with_capacity(5 * 1024 * 1024);
    writeln!(csv,"period,tick,t,gpu_start_s,gpu_end_s,cpu_ms,streaming,uploads,foliage,planar,library,allocated_bytes,selected,x,y,z,host_submit_s,clear").unwrap();
    let periods = env::var("SKYARC_PERIODS").unwrap_or_else(|_| "0,1,2,3".into());
    let rate = match env::var("SKYARC_RATE").as_deref() {
        Ok("60") => 60,
        _ => 30,
    };
    let nora_leg = env::var_os("SKYARC_NORA").is_some();
    let coast = env::var_os("SKYARC_APPROACH").is_some();
    assert!(!coast || !nora_leg);
    let duration = if coast {
        12.
    } else if nora_leg {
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
        let mut targets = Targets::new(&d, INPUT).unwrap();
        let fx = Scaler::new(&d, INPUT, OUTPUT);
        if super::t2::requested() {
            if scene.t2_ready() {
                targets.install_t2(&d, OUTPUT);
            }
            if targets.t2.is_none() {
                cadence = if fx.is_some() {
                    "cadence-fx-fallback.csv"
                } else {
                    "cadence-linear-fallback.csv"
                };
            }
        } else {
            assert!(fx.is_some(), "Duo MetalFX");
        }
        let composition = pipeline::compose(&d).unwrap();
        let display = texture(&d, OUTPUT, COLOR, false).unwrap();
        let hud = texture(&d, [1, 1], MTLPixelFormat::BGRA8Unorm, true).unwrap();
        hud.replace_region(
            MTLRegion::new_2d(0, 0, 1, 1),
            0,
            [0u8; 4].as_ptr().cast(),
            4,
        );
        let serial = env::var_os("SKYARC_STAGES").is_some();
        if serial {super::stages::begin(&d, &dir).unwrap();}
        let origin = Instant::now();
        for period in periods.split(',').map(|x| x.parse::<u8>().unwrap()) {
            if let Some(t) = &targets.t2 {
                t.restart();
            }
            #[cfg(feature = "facade-history")]
            let before = scene.windows.applied;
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
                    "{period},{},{:.6},{a:.9},{b:.9},{:.5},{},{},{},{},{},{},{},{:.3},{:.3},{:.3},{:.9},{}",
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
                    x.aircraft.z,
                    x.submitted_s,
                    x.clear
                )
                .unwrap();
            };
            for tick in -2 * rate..count {
                if in_flight.len() == 3 {
                    finish(in_flight.pop_front().unwrap());
                }
                let sec = tick as f32 / rate as f32;
                if serial {super::stages::clear();}
                let v = if coast { coast305(&mut s, sec, period) } else {
                    flight(&mut s, sec, period, nora_leg)
                };
                objc::rc::autoreleasepool(|| {
                    let start = Instant::now();
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &targets, &v, Some(&s), false);
                    let base = scene.t2_output(cmd, &targets, fx.as_ref());
                    let pass = RenderPassDescriptor::new();
                    let out = pass.color_attachments().object_at(0).unwrap();
                    out.set_texture(Some(&display));
                    out.set_load_action(MTLLoadAction::DontCare);
                    out.set_store_action(MTLStoreAction::Store);
                    if serial {super::stages::attach(pass, "Composite");}
                    let e = cmd.new_render_command_encoder(pass);
                    e.set_render_pipeline_state(targets.t2_composite(base, &composition));
                    e.set_fragment_texture(0, Some(base));
                    e.set_fragment_texture(1, Some(&hud));
                    e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
                    e.end_encoding();
                    cmd.commit();
                    if serial {
                        cmd.wait_until_completed();
                        if tick>=0 {super::stages::finish(period as usize, tick as usize+1);}
                    }
                    in_flight.push_back(Work {
                        cmd: cmd.to_owned(),
                        tick,
                        cpu: start.elapsed().as_secs_f64() * 1000.,
                        submitted_s: origin.elapsed().as_secs_f64(),
                        stream: scene.streaming(),
                        uploads: scene.uploaded().0,
                        foliage: scene.rebuilt_foliage,
                        planar: scene.planar_encoded,
                        library: scene.experiment218.library,
                        resident: d.current_allocated_size(),
                        cut: scene.selected_city,
                        aircraft: v.pose.p,
                        clear: scene.clear_pair,
                    });
                });
            }
            for item in in_flight.drain(..) {
                finish(item);
            }
            if let Some(t) = &targets.t2 {
                t.report(&format!("period={period}"));
            }
            #[cfg(feature = "facade-history")]
            if targets.t2.is_none() && super::windows::configured_weight().is_some() {
                let n = scene.windows.applied - before;
                eprintln!("Arc07 history period={period} continued={n} (including warmup)");
                assert!(n >= count as usize - 1);
            }
            eprintln!(
                "Arc07 on {} period={period} frames={count} rate={rate} RT+FX completed",
                d.name()
            );
        }
    });
    super::stages::reset();
    fs::write(dir.join(cadence), csv).unwrap();
}
