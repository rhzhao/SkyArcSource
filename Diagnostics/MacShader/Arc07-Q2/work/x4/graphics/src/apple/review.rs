//! Fixed in-engine capture, through the real command encoders, without HUD.
use super::{
    pipeline::COLOR,
    render::View,
    scene::{Scene, Targets},
};
use crate::session::{Sample, Session};
use glam::{Mat4, Quat, Vec3};
use metal::*;
use objc::{msg_send, sel, sel_impl};
use std::{path::Path, time::Instant};
fn capture(d: &DeviceRef, q: &CommandQueueRef, s: &mut Scene, dir: &Path) {
    let targets = Targets::new(d, [1024, 640]).unwrap();
    let td = TextureDescriptor::new();
    td.set_width(1024);
    td.set_height(640);
    td.set_pixel_format(COLOR);
    td.set_storage_mode(MTLStorageMode::Shared);
    td.set_usage(MTLTextureUsage::ShaderRead);
    let read = d.new_texture(&td);
    let mut data = vec![0u8; 1024 * 640 * 4];
    let take = std::env::var("SKYARC_VIEWS")
        .unwrap_or_default()
        .split(',')
        .filter_map(|s| s.parse::<u8>().ok())
        .collect::<Vec<_>>();
    let rays = std::env::var_os("SKYARC_RASTER").is_none();
    let economy = std::env::var_os("SKYARC_ECO").is_some();
    if rays && !economy {
        assert!(s.supports_rt(), "hardware ray path required");
    }
    let flight = Session::new(0, true);
    let tw = std::env::var_os("SKYARC_TWILIGHT_REVIEW").is_some();
    for n in (1..=40u8).chain(45..=48) {
        if tw && n>7 { continue; }
        if !take.is_empty() && !take.contains(&n) {
            continue;
        }
        objc::rc::autoreleasepool(|| {
            let period = (n - 1) / 8 % 4;
            let mut v = View {
                eye: Vec3::ZERO,
                vp: Mat4::IDENTITY,
                pose: Sample::map(Vec3::ZERO, 1.),
                camera: 0,
                period,
                quality: if economy { 0 } else { 1 },
                preview: false,
                map: n <= 32 || n >= 45,
                rays: rays && !economy,
            };
            let mut session = None;
            if tw {
                let (p, yaw, pitch) = crate::period::twilight_camera(n);
                v.period = 2;
                v.pose.p = p;
                let rot = Quat::from_rotation_y(-yaw)*Quat::from_rotation_x(pitch);
                v.vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 1.6, 0.15)
                    * Mat4::from_quat(rot.conjugate());
            } else if v.map {
                let (poses, index, id) = if n >= 45 {
                    v.period = if n % 2 == 1 { 1 } else { 2 };
                    (
                        include_str!("../../../reports/apple163/extra.txt"),
                        n - 45,
                        n,
                    )
                } else {
                    let i = (n - 1) % 8;
                    (
                        include_str!("../../../reports/apple163/poses.txt"),
                        i,
                        i + 1,
                    )
                };
                let a = poses
                    .lines()
                    .nth(index as usize)
                    .unwrap()
                    .split_whitespace()
                    .map(|v| v.parse::<f32>().unwrap())
                    .collect::<Vec<_>>();
                assert_eq!(id, a[0] as u8);
                v.pose.p = Vec3::new(a[1], a[2], a[3]);
                let rot = Quat::from_rotation_y(-a[4].to_radians())
                    * Quat::from_rotation_x(a[5].to_radians());
                v.vp = Mat4::perspective_infinite_reverse_rh(60f32.to_radians(), 1.6, 0.15)
                    * Mat4::from_quat(rot.conjugate());
            } else {
                session = Some(&flight);
                v.pose = flight.sample();
                v.camera = if n % 2 == 1 { 0 } else { 7 };
                v.period = (n - 33) / 2;
                (v.eye, v.vp) = super::camera::flight(&v.pose, v.camera, glam::Vec2::ZERO, 1.6);
            }
            if let Ok(path) = std::env::var("SKYARC_FRAME_TIMES") {
                // Force identical, fully resident views, even in the map
                // editor. No drawable, upscaler, disk access or readback
                // inside a sample. Serialize so no GPU work is left over.
                use std::io::Write;
                let mut out = std::fs::OpenOptions::new()
                    .create(true)
                    .append(true)
                    .open(path)
                    .unwrap();
                let prime = q.new_command_buffer();
                s.encode(d, prime, &targets, &v, session, true);
                prime.commit();
                prime.wait_until_completed();
                assert_eq!(prime.status(), MTLCommandBufferStatus::Completed);
                record(n, 0, 0.);
                eprintln!("allocation[{n:02}] {} B", d.current_allocated_size());
                for idx in 1..=120 {
                    objc::rc::autoreleasepool(|| {
                        let now = Instant::now();
                        let cmd = q.new_command_buffer();
                        s.encode(d, cmd, &targets, &v, session, false);
                        let cpu_ms = now.elapsed().as_secs_f64() * 1000.;
                        cmd.commit();
                        cmd.wait_until_completed();
                        let ms = now.elapsed().as_secs_f64() * 1000.;
                        assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                        let gpu_ms = unsafe {
                            let start: f64 = msg_send![cmd, GPUStartTime];
                            let end: f64 = msg_send![cmd, GPUEndTime];
                            (end - start) * 1000.
                        };
                        record(n, idx, cpu_ms);
                        writeln!(out, "{n:02},{idx},{ms:.4},{gpu_ms:.4}").unwrap();
                    });
                }
                return;
            }
            let start = Instant::now();
            let cmd = q.new_command_buffer();
            s.encode(d, cmd, &targets, &v, session, true);
            let blit = cmd.new_blit_command_encoder();
            let o = MTLOrigin { x: 0, y: 0, z: 0 };
            blit.copy_from_texture(
                &targets.color,
                0,
                0,
                o,
                MTLSize {
                    width: 1024,
                    height: 640,
                    depth: 1,
                },
                &read,
                0,
                0,
                o,
            );
            blit.end_encoding();
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
            read.get_bytes(
                data.as_mut_ptr().cast(),
                4096,
                MTLRegion::new_2d(0, 0, 1024, 640),
                0,
            );
            for c in data.chunks_exact_mut(4) {
                c.swap(0, 2);
            }
            let gpu_ms = unsafe {
                let start: f64 = msg_send![cmd, GPUStartTime];
                let end: f64 = msg_send![cmd, GPUEndTime];
                (end - start) * 1000.
            };
            let mut png = png::Encoder::new(
                std::fs::File::create(dir.join(format!("{}{n:02}.png", if tw {"TW"} else {""}))).unwrap(),
                1024,
                640,
            );
            png.set_color(png::ColorType::Rgba);
            png.set_depth(png::BitDepth::Eight);
            png.write_header().unwrap().write_image_data(&data).unwrap();
            eprintln!("view {n:02} • RT={} period={} GPU+blit={gpu_ms:.3}ms total {:?} (including settle, copy + PNG)",v.rays,v.period,start.elapsed());
        });
    }
}
#[test]
#[ignore = "fixed-camera image review on Mac Metal"]
fn review_a1() {
    let dir = std::path::PathBuf::from(std::env::var("SKYARC_REVIEW").unwrap());
    std::fs::create_dir_all(&dir).unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        if std::env::var_os("SKYARC_FRAME_TIMES").is_some() {
            setup_passes(&d);
        }
        capture(&d, &q, &mut scene, &dir);
    });
}

// Optional real stage timestamps. Only enabled in the serialized Mac
// benchmark. The retail path never creates or waits on a counter buffer.
// Vertex and fragment execution (including different passes) can overlap.
struct PassTimes {
    counters: CounterSampleBuffer,
    labels: Vec<String>,
    file: std::fs::File,
    ns_per_tick: f64,
}
thread_local! {
    static PASSES: std::cell::RefCell<Option<PassTimes>> = const { std::cell::RefCell::new(None) };
}

fn setup_passes(d: &DeviceRef) {
    let Some(path) = std::env::var_os("SKYARC_STAGE_TIMES") else {
        return;
    };
    assert!(d.supports_counter_sampling(MTLCounterSamplingPoint::AtStageBoundary));
    let sets = d.counter_sets();
    eprintln!(
        "GPU counter sets {:?}",
        sets.iter().map(|s| s.name()).collect::<Vec<_>>()
    );
    let desc = CounterSampleBufferDescriptor::new();
    desc.set_counter_set(
        sets.iter()
            .find(|s| s.name().to_ascii_lowercase().contains("timestamp"))
            .unwrap(),
    );
    desc.set_sample_count(32);
    desc.set_storage_mode(MTLStorageMode::Shared);
    let counters = d.new_counter_sample_buffer_with_descriptor(&desc).unwrap();
    let (mut cpu, mut lo, mut hi) = (0, 0, 0);
    d.sample_timestamps(&mut cpu, &mut lo);
    let start = Instant::now();
    std::thread::sleep(std::time::Duration::from_millis(40));
    d.sample_timestamps(&mut cpu, &mut hi);
    let ns_per_tick = start.elapsed().as_nanos() as f64 / (hi - lo) as f64;
    assert!(ns_per_tick.is_finite());
    eprintln!("GPU timestamp estimate {ns_per_tick:.5} ns/tick");
    PASSES.with(|s| {
        *s.borrow_mut() = Some(PassTimes {
            counters,
            labels: Vec::new(),
            file: std::fs::File::create(path).unwrap(),
            ns_per_tick,
        })
    });
}
pub(super) fn observe(pass: &RenderPassDescriptorRef, name: &str) {
    PASSES.with(|p| {
        let mut p = p.borrow_mut();
        let Some(s) = p.as_mut() else { return };
        let index = s.labels.len() as u64 * 4;
        assert!(index + 4 <= s.counters.sample_count());
        s.labels.push(name.to_owned());
        unsafe {
            let attachments: *mut objc::runtime::Object = msg_send![pass, sampleBufferAttachments];
            let a: *mut objc::runtime::Object =
                msg_send![attachments,objectAtIndexedSubscript:0u64];
            let _: () = msg_send![a,setSampleBuffer:&*s.counters];
            let _: () = msg_send![a,setStartOfVertexSampleIndex:index];
            let _: () = msg_send![a,setEndOfVertexSampleIndex:(index+1)];
            let _: () = msg_send![a,setStartOfFragmentSampleIndex:(index+2)];
            let _: () = msg_send![a,setEndOfFragmentSampleIndex:(index+3)];
        }
    });
}
fn record(n: u8, idx: usize, cpu_ms: f64) {
    use std::io::Write;
    PASSES.with(|p| {
        let mut p = p.borrow_mut();
        let Some(s) = p.as_mut() else { return };
        let times = s.counters.resolve_counter_range(NSRange {
            location: 0,
            length: s.labels.len() as u64 * 4,
        });
        for (label, ts) in s.labels.drain(..).zip(times.chunks_exact(4)) {
            if idx == 0 {
                continue;
            }
            let delta = |a, b| u64::saturating_sub(a, b) as f64 * s.ns_per_tick * 1e-6;
            assert!(!ts.contains(&u64::MAX), "{label} {ts:?}");
            writeln!(
                &mut s.file,
                "{n:02},{idx},{label},{:.5},{:.5},{:.5},{:.5},{cpu_ms:.5}",
                delta(ts[1], ts[0]),
                delta(ts[3], ts[2]),
                delta(ts[0], times[0]),
                delta(ts[2], times[0])
            )
            .unwrap();
        }
    });
}

/// Optional readback run. Encode the copy before the next frame can touch the
/// target, then read its own staging texture only once the command retires.
/// Do not pool results from this diagnostic with the timing-only run.
struct SampledFrame {
    texture: Texture,
    path: std::path::PathBuf,
}

impl SampledFrame {
    fn take(
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        targets: &Targets,
        folder: &Path,
        id: u32,
        frame: u32,
    ) -> Self {
        let [w, h] = targets.size.map(u64::from);
        let td = TextureDescriptor::new();
        td.set_width(w);
        td.set_height(h);
        td.set_pixel_format(COLOR);
        td.set_storage_mode(MTLStorageMode::Shared);
        td.set_usage(MTLTextureUsage::ShaderRead);
        let texture = d.new_texture(&td);
        let blit = cmd.new_blit_command_encoder();
        let o = MTLOrigin { x: 0, y: 0, z: 0 };
        blit.copy_from_texture(
            &targets.color,
            0,
            0,
            o,
            MTLSize {
                width: w,
                height: h,
                depth: 1,
            },
            &texture,
            0,
            0,
            o,
        );
        blit.end_encoding();
        Self {
            texture,
            path: folder.join(format!("{id:02}-{frame:04}.bgra")),
        }
    }

    fn save(self) {
        let (w, h) = (self.texture.width(), self.texture.height());
        let mut data = vec![0u8; (w * h * 4) as usize];
        self.texture.get_bytes(
            data.as_mut_ptr().cast(),
            w * 4,
            MTLRegion::new_2d(0, 0, w, h),
            0,
        );
        std::fs::write(self.path, data).unwrap();
    }
}

// Same renderers and motion trace as a normal flight. Keep three frames in
// flight, so the statistic below is completion spacing, not input latency.
// No timer queries or readbacks between encode and commit.
#[test]
#[ignore = "Mac Metal moving-camera throughput"]
fn moving_camera() {
    use std::{collections::VecDeque, io::Write, time::Duration};
    let dst = std::env::var("SKYARC_MOTION_CSV").unwrap();
    let readback = std::env::var_os("SKYARC_MOTION_READBACK").map(std::path::PathBuf::from);
    if let Some(folder) = &readback {
        std::fs::create_dir_all(folder).unwrap();
    }
    let frames: u32 = std::env::var("SKYARC_MOTION_FRAMES")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(360);
    let mut file = std::io::BufWriter::new(std::fs::File::create(dst).unwrap());
    writeln!(
        file,
        "case,frame,gpu_start_s,gpu_end_s,cpu_encode_ms,allocated_bytes,x,y,z"
    )
    .unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt());
        let t = Targets::new(&d, [1536, 960]).unwrap();
        for id in [3, 33, 34] {
            let mut flight = Session::new(0, true);
            let mut v = View {
                eye: Vec3::ZERO,
                vp: Mat4::IDENTITY,
                pose: flight.sample(),
                camera: if id == 34 { 7 } else { 0 },
                period: 0,
                quality: 1,
                preview: false,
                map: id == 3,
                rays: true,
            };
            type Submitted = (CommandBuffer, u32, f64, Vec3, Option<SampledFrame>);
            let mut live = VecDeque::new();
            let mut retire = |(cmd, i, cpu, pos, sample): Submitted| {
                cmd.wait_until_completed();
                assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                if let Some(sample) = sample {
                    sample.save();
                }
                let cb = &*cmd;
                let (a, b): (f64, f64) =
                    unsafe { (msg_send![cb, GPUStartTime], msg_send![cb, GPUEndTime]) };
                writeln!(
                    file,
                    "{id:02},{i},{a:.9},{b:.9},{cpu:.5},{},{:.4},{:.4},{:.4}",
                    d.current_allocated_size(),
                    pos.x,
                    pos.y,
                    pos.z
                )
                .unwrap();
            };
            for n in 0..=frames {
                if live.len() >= 3 {
                    retire(live.pop_front().unwrap());
                }
                objc::rc::autoreleasepool(|| {
                    if v.map {
                        // Full-quality orbit around the east bank. Deliberately
                        // stress the final image path, not interactive preview.
                        let theta = n as f32 * std::f32::consts::TAU / 240.;
                        v.pose = Sample::map(Vec3::new(2830., 151., -2930.), 1.);
                        let dir = Quat::from_rotation_y(-(10. + 24. * theta.sin()).to_radians())
                            * Quat::from_rotation_x(-18f32.to_radians());
                        v.vp = Mat4::perspective_infinite_reverse_rh(60f32.to_radians(), 1.6, 0.15)
                            * Mat4::from_quat(dir.conjugate());
                    } else {
                        if n > 0 {
                            flight.update(Duration::from_secs_f64(1. / 60.), Default::default());
                        }
                        v.pose = flight.sample();
                        (v.eye, v.vp) =
                            super::camera::flight(&v.pose, v.camera, glam::Vec2::ZERO, 1.6);
                    }
                    let now = Instant::now();
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &t, &v, (!v.map).then_some(&flight), n == 0);
                    let cpu = now.elapsed().as_secs_f64() * 1000.;
                    let sample = readback
                        .as_deref()
                        .filter(|_| n > 0 && n % 30 == 0)
                        .map(|folder| SampledFrame::take(&d, cmd, &t, folder, id, n));
                    cmd.commit();
                    live.push_back((cmd.to_owned(), n, cpu, v.pose.p, sample));
                });
                if n == 0 {
                    retire(live.pop_front().unwrap());
                }
            }
            for sample in live {
                retire(sample);
            }
        }
    });
}

/// Flight poses from the phone, at the exact same internal resolution. A
/// readback frame is never included in the median of the timed samples.
#[test]
#[ignore = "serial Metal comparison with the Duo flight route"]
fn duo_pulse() {
    use super::route;
    use std::io::Write;
    let dir = std::path::PathBuf::from(std::env::var("SKYARC_DUO_REVIEW").unwrap());
    std::fs::create_dir_all(&dir).unwrap();
    let mut out = std::fs::File::create(dir.join("profile.csv")).unwrap();
    writeln!(out, "id,ms,wing,strength,shed,breakup,gpu_ms").unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt());
        scene.full_mirror = std::env::var_os("SKYARC_FULL_MIRROR").is_some();
        scene.mist_test = match std::env::var("SKYARC_MIST_TEST").as_deref() {
            Ok("direct") => super::scene::MistTest::Direct,
            Ok("clear") => super::scene::MistTest::Clear,
            _ => super::scene::MistTest::Normal,
        };
        let t = Targets::new(&d, [1536, 1081]).unwrap();
        let cases = std::env::var("SKYARC_DUO_VIEWS").unwrap_or_else(|_| "14,42".into());
        for id in cases.split(',').map(|x| x.parse::<usize>().unwrap()) {
            let leg = (id - 1) % 14;
            let mut flight = Session::new(10, true);
            let samples: Vec<f32> = if leg == 13 {
                vec![
                    7.55, 7.8, 7.85, 7.96, 8.07, 8.2, 8.33, 8.55, 8.73, 8.86, 9.1,
                ]
            } else {
                vec![route::LEGS[leg].photo]
            };
            for local in samples {
                route::fly(&mut flight, leg, local);
                let (eye, vp) = route::at(leg, local).camera(1536. / 1081.);
                let v = View {
                    eye,
                    vp,
                    pose: flight.sample(),
                    camera: 0,
                    period: ((id - 1) / 14) as u8,
                    quality: 1,
                    preview: false,
                    map: false,
                    rays: true,
                };
                let ms = (local * 1000.).round() as u32;
                let mut times = Vec::new();
                for i in 0..=6 {
                    objc::rc::autoreleasepool(|| {
                        let cmd = q.new_command_buffer();
                        scene.encode(&d, cmd, &t, &v, Some(&flight), true);
                        let read =
                            (i == 0).then(|| SampledFrame::take(&d, cmd, &t, &dir, id as u32, ms));
                        cmd.commit();
                        cmd.wait_until_completed();
                        assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                        if let Some(image) = read {
                            image.save()
                        } else {
                            unsafe {
                                let start: f64 = msg_send![cmd, GPUStartTime];
                                let stop: f64 = msg_send![cmd, GPUEndTime];
                                times.push((stop - start) * 1e3);
                            }
                        }
                    });
                }
                let fog = flight.mist.back().unwrap();
                times.sort_by(f64::total_cmp);
                writeln!(
                    out,
                    "{id:02},{ms},{:.4},{:.4},{:.4},{:.4},{:.4}",
                    fog.wing,
                    fog.strength,
                    fog.shed,
                    fog.breakup,
                    (times[2] + times[3]) * 0.5
                )
                .unwrap();
            }
        }
    });
}

/// Offline Metal comparisons only. No experimental source is linked into the client.
#[test]
#[ignore = "Mac GPU, requires the frozen Metal variants"]
fn shader_cycle() {
    use super::{pipeline::Programs, route};
    use std::{env, fs, io::Write, path::PathBuf};
    assert!(super::mobile_profile());
    let root = PathBuf::from(env::var_os("SKYARC_VARIANTS").unwrap());
    let dst = PathBuf::from(env::var_os("SKYARC_TRIAL_DIR").unwrap());
    let mode = env::var("SKYARC_TRIAL_MODE").unwrap();
    assert!(matches!(
        mode.as_str(),
        "time" | "stages" | "image" | "motion"
    ));
    let counters = mode == "stages";
    assert_eq!(counters, env::var_os("SKYARC_STAGE_TIMES").is_some());
    let cases = env::var("SKYARC_DUO_VIEWS").unwrap();
    let mut ids = cases
        .split(',')
        .map(|x| x.parse::<usize>().unwrap())
        .collect::<Vec<_>>();
    assert!(ids.iter().all(|n| (1..=56).contains(n)));
    ids.sort();
    ids.dedup();
    let variants = env::var("SKYARC_CANDIDATES").unwrap();
    assert!(!variants.is_empty());
    if mode != "time" {
        assert_eq!(
            variants.len(),
            1,
            "one sweep per process to match terrain history"
        );
    }
    let daylight = env::var_os("SKYARC_D_BASE").is_some();
    // Compare the former opaque lookup to the current resolver, using the
    // shipping specialization for this period on both sides of every pair.
    let paired = env::var_os("SKYARC_REFLECTION_PAIR").is_some();
    if paired {
        assert!(!daylight && mode == "time");
        assert!(variants.chars().all(|c| "NT".contains(c)));
    }
    if daylight {
        assert!(ids.iter().all(|&n| n <= 28));
        assert!(variants.chars().all(|c| "ABC".contains(c)));
        let compiled = include_str!(concat!(std::env!("OUT_DIR"), "/daylight.metal"));
        let base = fs::read_to_string(root.join("D.metal")).unwrap();
        let candidate = fs::read_to_string(root.join("B.metal")).unwrap();
        assert!(base == compiled || candidate == compiled);
        assert_eq!(candidate, base.replace("    float _e3 = g.sun.w;\n    return _e3 <= 0.0;",
                                           "    return false;"));
    }
    let reps = if mode == "time" { 4 } else { 1 };
    let frames = if mode == "time" {
        12
    } else if counters {
        8
    } else {
        1
    };
    assert_eq!(
        fs::read_to_string(root.join("A.metal")).unwrap(),
        include_str!(concat!(std::env!("OUT_DIR"), "/hardware.metal"))
    );
    fs::create_dir(&dst).unwrap();
    let mut raw = std::io::BufWriter::new(fs::File::create(dst.join("raw.csv")).unwrap());
    writeln!(
        raw,
        "id,pair,rep,slot,variant,frame,thermal,gpu_ms,cpu_ms,bytes"
    )
    .unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        eprintln!("Device: {}", d.name());
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt());
        if env::var_os("SKYARC_SHIP_MOTION").is_some() {
            assert!(!daylight && !paired && variants == "A" && mode == "motion");
        } else {
            scene.use_reference();
        }
        if daylight {
            let src = fs::read_to_string(root.join("D.metal")).unwrap();
            let mut d_base = Programs::experiment(&d, &src).unwrap();
            scene.swap_experiment(&mut d_base);
        }
        let t = Targets::new(&d, [1536, 1081]).unwrap();
        if counters {
            setup_passes(&d);
        }
        let mut previous = None;
        for period in 0..4 {
            let selected = ids
                .iter()
                .copied()
                .filter(|n| (n - 1) / 14 == period)
                .collect::<Vec<_>>();
            if selected.is_empty() {
                continue;
            }
            if paired {
                let src = fs::read_to_string(root.join(format!("T{period}.metal"))).unwrap();
                assert!(!src.contains("intersection_query<"));
                let actual = fs::read_to_string(root.join(format!("N{period}.metal"))).unwrap();
                let expected = match period {
                    0 | 1 => include_str!(concat!(std::env!("OUT_DIR"), "/daylight.metal")),
                    2 => include_str!(concat!(std::env!("OUT_DIR"), "/hardware.metal")),
                    _ => include_str!(concat!(std::env!("OUT_DIR"), "/nocturnal.metal")),
                };
                assert_eq!(actual, expected);
                if let Some(mut original) = previous.take() {
                    scene.swap_experiment(&mut original);
                }
                let mut old = Programs::experiment(&d, &src).unwrap();
                scene.swap_experiment(&mut old);
                previous = Some(old);
            }
            for candidate in variants.chars() {
                assert!("ANTCBHXZY".contains(candidate));
                let name = if daylight && candidate == 'A' {
                    "D".to_string()
                } else if "NT".contains(candidate) {
                    format!("{candidate}{period}")
                } else {
                    candidate.to_string()
                };
                let mut other = (candidate != 'A' || mode == "time").then(|| {
                    let src = fs::read_to_string(root.join(format!("{name}.metal"))).unwrap();
                    let start = Instant::now();
                    let program =
                        objc::rc::autoreleasepool(|| Programs::experiment(&d, &src).unwrap());
                    eprintln!(
                        "period={period} variant={name} pipeline={:?} allocated={}",
                        start.elapsed(),
                        d.current_allocated_size()
                    );
                    program
                });
                let folder = dst.join(candidate.to_string());
                if mode == "image" || mode == "motion" {
                    fs::create_dir_all(&folder).unwrap();
                }
                for &id in &selected {
                    let leg = (id - 1) % 14;
                    let mut flight = Session::new(10, true);
                    let photo = route::LEGS[leg].photo;
                    let samples = if mode == "motion" {
                        (0..16).map(|i| photo + (i as f32 - 8.) / 30.).collect()
                    } else if mode == "image" && leg == 13 {
                        vec![
                            7.55, 7.8, 7.85, 7.96, 8.07, 8.2, 8.33, 8.55, 8.73, 8.86, 9.1,
                        ]
                    } else {
                        vec![photo]
                    };
                    for local in samples {
                        route::fly(&mut flight, leg, local);
                        let (eye, vp) = route::at(leg, local).camera(1536. / 1081.);
                        let v = View {
                            eye,
                            vp,
                            pose: flight.sample(),
                            camera: 0,
                            period: period as u8,
                            quality: 1,
                            preview: false,
                            map: false,
                            rays: true,
                        };
                        let time = [
                            crate::period::TimeOfDay::Day,
                            crate::period::TimeOfDay::Dusk,
                            crate::period::TimeOfDay::Sunset,
                            crate::period::TimeOfDay::Night,
                        ][period];
                        let u =
                            super::frame::make(vp, eye, &v.pose, Some(&flight), t.size, time, 1, 0);
                        assert_eq!(u.optics[..2], [1., 1.]);
                        assert_eq!(u.sun[3], [1., 0.24, 0., 0.][period]);
                        assert_eq!(u.canopy_origin[3], if period == 2 { 23. } else { 0. });
                        for rep in 0..reps {
                            let order: &[bool] = if mode != "time" {
                                &[true]
                            } else if rep % 2 == 0 {
                                &[false, true, true, false]
                            } else {
                                &[true, false, false, true]
                            };
                            for (slot, &use_other) in order.iter().enumerate() {
                                let tag = if use_other { candidate } else { 'A' };
                                if let Some(o) = other.as_mut().filter(|_| use_other) {
                                    scene.swap_experiment(o);
                                }
                                let warm: usize = if frames == 1 { 0 } else { 3 };
                                for idx in 0..(warm + frames) {
                                    objc::rc::autoreleasepool(|| {
                                        let now = Instant::now();
                                        let cmd = q.new_command_buffer();
                                        scene.encode(
                                            &d,
                                            cmd,
                                            &t,
                                            &v,
                                            Some(&flight),
                                            idx == 0 && rep == 0 && slot == 0,
                                        );
                                        let cpu = now.elapsed().as_secs_f64() * 1e3;
                                        assert!(!scene.streaming(), "unsettled terrain at {id}");
                                        let read = (frames == 1).then(|| {
                                            SampledFrame::take(
                                                &d,
                                                cmd,
                                                &t,
                                                &folder,
                                                id as u32,
                                                (local * 1000.).round() as u32,
                                            )
                                        });
                                        cmd.commit();
                                        cmd.wait_until_completed();
                                        assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                                        if counters {
                                            record(id as u8, (idx + 1).saturating_sub(warm), cpu);
                                        }
                                        if let Some(sample) = read {
                                            sample.save();
                                            return;
                                        }
                                        if idx < warm {
                                            return;
                                        }
                                        unsafe {
                                            let start: f64 = msg_send![cmd, GPUStartTime];
                                            let end: f64 = msg_send![cmd, GPUEndTime];
                                            let info: *mut objc::runtime::Object =
                                                msg_send![objc::class!(NSProcessInfo), processInfo];
                                            let heat: isize = msg_send![info, thermalState];
                                            let gpu = (end - start) * 1e3;
                                            assert!(gpu > 0.);
                                            writeln!(raw,"{id:02},A{candidate},{rep},{slot},{tag},{idx},{heat},{gpu:.6},{cpu:.6},{}",d.current_allocated_size()).unwrap();
                                        }
                                    });
                                }
                                if let Some(o) = other.as_mut().filter(|_| use_other) {
                                    scene.swap_experiment(o);
                                }
                            }
                        }
                    }
                    raw.flush().unwrap();
                }
            }
        }
    });
}

include!("review_conditions.rs");
include!("../../../bench/render024/roll_review.rs");

include!("../../../bench/render024/edges.rs");

fn thermal231()->isize {
    unsafe{
        let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo), processInfo];
        msg_send![info, thermalState]
    }
}

// Non-shipping macOS integration test only. Calls the engine's own Scene::encode.
#[test]
#[ignore = "Arc07 Metal offline, no app window or phone"]
fn arc07_research231() {
    use super::{route::nora,lab218 as lab};
    use std::{env,io::Write,fs};
    let name=env::var("SKYARC_TEST_ID").unwrap();
    assert!(!name.is_empty() && name.len()<72 && name.bytes().all(|x|x.is_ascii_alphanumeric() || b"-_".contains(&x)));
    let dir=std::path::PathBuf::from(env::var("SKYARC_TEST_ROOT").unwrap()).join(name);
    fs::create_dir(&dir).unwrap();
    let points=env::var("SKYARC_POINTS").unwrap_or_else(|_|String::from("325,565"));
    let pts:Vec<usize>=points.split(',').map(|x|x.parse().unwrap()).collect();
    assert!(!pts.is_empty() && pts.iter().all(|i|(1..=690).contains(i)) && pts.windows(2).all(|w|w[0]<w[1]));
    let reps:usize=env::var("SKYARC_REPS").map(|x|x.parse::<usize>().unwrap()).unwrap_or(1);
    let warm:usize=env::var("SKYARC_WARM").map(|x|x.parse::<usize>().unwrap()).unwrap_or(0);
    let capture=match env::var("SKYARC_READ").unwrap().as_str(){"0"=>false,"1"=>true,_=>panic!("read flag")};
    assert!(!super::mobile_profile());
    let sequence=match env::var("MAC_SEQUENCE").as_deref() {
        Err(env::VarError::NotPresent)|Ok("0")=>false,Ok("1")=>true,_=>panic!("sequence flag"),
    };
    assert!(!sequence || sequence_ok(&pts,warm,reps),"sequence: consecutive points, warm=0, reps=1");
    assert!(capture || sequence || warm >= 2,"timing needs SKYARC_WARM of at least 2");
    let head=sequence.then(||pts[0]);
    eprintln!("MAC_Q2 target={} desktop=true pid={} read={} warm={} reps={}",std::env::consts::OS,std::process::id(),capture,warm,reps);
    let period:u8=match env::var("SKYARC_PERIOD").as_deref(){Ok("0")=>0,Ok("1")=>1,v=>panic!("SKYARC_PERIOD refused: {v:?}")};
    assert!((1..=32).contains(&reps) && warm<=8 && period<=1);
    let taps=match env::var("SKYARC_TAP").unwrap().as_str() {"yes"=>true,"no"=>false,_=>panic!("tap must be yes or no")};
    assert!(!taps || capture);
    let kind=env::var("SKYARC_XFULL").expect("explicit diagnostic required");
    assert!(matches!(kind.as_str(),"F"|"B"|"C"|"D"|"N"));
    let arm=super::pipeline::xresolve231(&kind,env::var("SKYARC_X_RESOLVE").ok().as_deref())
        .unwrap_or_else(|e|panic!("{e}"));
    let mut actual=fs::File::create(dir.join("switch.csv")).unwrap();
    writeln!(actual,"serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha").unwrap();
    if taps {for name in ["main","planar"]{fs::create_dir(dir.join(name)).unwrap();}}
    let mut log=fs::File::create(dir.join("observed.csv")).unwrap();
    writeln!(log,"serial,t,rep,role,library,origin,sha,rt,planar,uploads,charged,eye_x,eye_y,eye_z,px,py,pz,cpu_ms,gpu_start,gpu_end,gpu_ms,heat,allocated,heat_before,read_blits").unwrap();
    let mode=env::var("SKYARC_LAB_GATE").unwrap();assert_eq!(mode,"F");
    let mut enc=std::io::BufWriter::new(fs::File::create(dir.join("draws.csv")).unwrap());
    writeln!(enc,"serial,rep,page,first_index,end_index,index_bytes,alternate").unwrap();
    let mut active=fs::File::create(dir.join("routes.csv")).unwrap();
    writeln!(active,"serial,rep,role,mode,library,shader,pages,active_draws,switches").unwrap();
    let args=vec!["--experiment219".to_string(),"F".to_string()];
    lab::init(&args,true);
    assert_eq!(lab::arm(),lab::Arm::F);
    objc::rc::autoreleasepool(||{
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut s=Scene::build(&d,&q,Default::default()).expect("RT scene");
        assert!(s.supports_rt());
        let mut targets=Targets::new(&d,[1536,1081]).unwrap();
        targets.setup_full(&d,&s,period,&kind,arm);
        let mut count=0u32;
        let mut settled=0u32; // X frames of the sequence preheat, always 0 otherwise
        assert_eq!(targets.size,[1536,1081]);
        let mut flight=Session::new(10,true);
        assert!(!flight.is_quad()&&!flight.is_arc49()&&flight.weather==0&&flight.visibility==0);
        eprintln!("Arc07 {:?} {}",d.name(),lab::summary());
        fs::write(dir.join("platform.txt"),format!("{}\nArc07\n{}\n{}\n",d.name(),lab::summary(),lab::meta_json())).unwrap();
        for serial in pts {
            let t=nora::frame_time(serial-1);
            let pose=nora::fly(&mut flight,t);
            let (eye,vp)=nora::camera(pose,2853./2007.);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period,quality:1,preview:false,map:false,rays:true};
            // Sequence only: settle the first pose. Reported on stderr, never in the CSV files.
            for pre in 0..(if head==Some(serial) {4} else {0}) {
                objc::rc::autoreleasepool(||{
                    super::scene::arm231(&mode,false);
                    let cmd=q.new_command_buffer();
                    s.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    let state=super::scene::retire231();
                    assert_eq!((state.frames,state.pages),(1,22));
                    assert!(s.planar_encoded && !s.streaming());
                    record(0,0,0.); // drain stage samples, a no-op unless counters are enabled
                    let (uploads,bytes)=s.uploaded();
                    eprintln!("MAC_SEQ_WARM,{serial},{pre},{uploads},{bytes}");
                    // The X pass counts these frames too, so they need the same proof.
                    let proof=targets.full_evidence(period,&kind,arm);
                    if kind!="F"{count+=1;} assert_eq!(proof.applied,count);
                    settled=count;
                    eprintln!("MAC_SEQ_X,{serial},{pre},{kind},{count},{},{},{}",proof.arm,proof.store_sha,proof.resolve_sha);
                });
            }
            for rep in 0..(warm+reps) {
                objc::rc::autoreleasepool(||{
                    let heat_before=thermal231();
                    super::scene::arm231(&mode,true);
                    let begin=Instant::now();
                    let cmd=q.new_command_buffer();
                    s.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    let elapsed=begin.elapsed().as_secs_f64()*1000.;
                    let read=(capture && rep>=warm).then(||SampledFrame::take(&d,cmd,&targets,&dir,serial as u32,rep as u32));
                    assert_eq!(mode,"F");
                    assert!(s.planar_encoded);
                    let taps=(taps && rep>=warm).then(|| targets.inputs231().map(|(tag,t)| SampledFrame::pre231(&d,cmd,t,tag,&dir,serial as u32,rep as u32)));
                    let role=if rep<warm {"warm"} else if capture {"read"} else {"time"};
                    let blits=usize::from(read.is_some())+taps.as_ref().map_or(0,|v|v.len());
                    assert_eq!(role=="read",blits>0);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    let (start,end):(f64,f64)=unsafe{(msg_send![cmd,GPUStartTime],msg_send![cmd,GPUEndTime])};
                    assert!(start>0. && end>start);
                    let id=s.experiment218.library;
                    let state=super::scene::retire231();
                    let proof=targets.full_evidence(period,&kind,arm);
                    let applied=proof.applied;
                    if kind!="F"{count+=1;} assert_eq!(applied,count);
                    let applied=applied-settled; // frames in this file, as in a fixed run
                    let source:&str=if kind=="F"{lab::lib_sha(id)}else{proof.store_sha};
                    writeln!(actual,"{serial},{rep},{role},{kind},{},{},{},{applied},{source},{},{}",matches!(kind.as_str(),"C"|"D"|"N"),matches!(kind.as_str(),"D"|"N"),matches!(kind.as_str(),"C"|"D"),proof.arm,proof.resolve_sha).unwrap();
                    assert_eq!(state.frames,1);
                    if state.profile!=0 {assert_eq!(state.profile,id);}
                    let key=if state.profile==0 {lab::lib_sha(id)} else {state.source};
                    writeln!(active,"{serial},{rep},{role},{mode},{id},{key},{},{},{}",state.pages,state.uses,state.switches).unwrap();
                    // A continuous route may look away from every facade page. A fixed point may not.
                    assert!(sequence || !state.trace.is_empty());
                    for (page,lo,hi,bytes,alt) in state.trace{
                        writeln!(enc,"{serial},{rep},{page},{lo},{hi},{bytes},{}",u8::from(alt)).unwrap();
                    }
                    assert_eq!(id,2+period);
                    assert_eq!(lab::actual_for(id),"F");
                    assert!(s.supports_rt()&&!s.streaming()&&!s.experiment218.hidden_sea);
                    let (uploads,bytes)=s.uploaded();
                    let heat=thermal231();
                    let alloc=d.current_allocated_size();
                    let p=v.pose.p;
                    writeln!(log,"{serial},{t:.7},{rep},{role},{id},{},{},true,{},{uploads},{bytes},{},{},{},{},{},{},{elapsed:.6},{start:.9},{end:.9},{:.6},{heat},{alloc},{heat_before},{blits}",lab::lib_origin(id),lab::lib_sha(id),s.planar_encoded,eye.x,eye.y,eye.z,p.x,p.y,p.z,1000.*(end-start)).unwrap();
                    // The offending row is already on disk when this stops the run.
                    if role=="time" {
                        assert!((sequence || uploads==0 && bytes==0) && blits==0,
                            "timed frame not steady: serial={serial} rep={rep} uploads={uploads} bytes={bytes} blits={blits}");
                    }
                    if sequence {
                        let tick=flight.cur().tick as usize;
                        assert_eq!(tick,2+4*(serial-1),"Nora clock");
                        assert!(v.pose.p.distance(pose.p)<0.001,"Nora pose");
                        // Terrain residency has hysteresis, so it can depend on the starting point.
                        let tiles=s.photo_tiles225();
                        let key=tiles.iter().fold(0xcbf29ce484222325u64,|h,&i|(h^i as u64).wrapping_mul(0x100000001b3));
                        eprintln!("MAC_SEQ,{serial},{tick},{},{key:016x}",tiles.len());
                    }
                    if let Some(r)=read {r.save();}
                    if let Some(values)=taps { for tap in values {tap.save();} }
                });
            }
        }
    });
}

impl SampledFrame {
    fn pre231(
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        target: &TextureRef, tag:&str,
        folder: &Path,
        id: u32,
        frame: u32,
    ) -> Self {
        let (w,h)=(target.width(),target.height());
        assert_eq!(target.pixel_format(),COLOR);
        assert_eq!((w,h), if tag=="main" {(1536,1081)} else {(768,541)});
        let td = TextureDescriptor::new();
        td.set_width(w);
        td.set_height(h);
        td.set_pixel_format(COLOR);
        td.set_storage_mode(MTLStorageMode::Shared);
        td.set_usage(MTLTextureUsage::ShaderRead);
        let texture = d.new_texture(&td);
        let blit = cmd.new_blit_command_encoder();
        let o = MTLOrigin { x: 0, y: 0, z: 0 };
        blit.copy_from_texture(
            target,
            0,
            0,
            o,
            MTLSize {
                width: w,
                height: h,
                depth: 1,
            },
            &texture,
            0,
            0,
            o,
        );
        blit.end_encoding();
        Self {
            texture,
            path: folder.join(format!("{tag}/{id:02}-{frame:04}.bgra")),
        }
    }

}

fn sequence_ok(points:&[usize],warm:usize,reps:usize)->bool {
    warm==0 && reps==1 && points.len()>=2 && points.windows(2).all(|w|w[0].checked_add(1)==Some(w[1]))
}
#[test]
fn sequence_gate(){
    assert!(sequence_ok(&[211,212,213],0,1) && sequence_ok(&(1..=690).collect::<Vec<_>>(),0,1));
    for bad in [&[][..],&[211],&[211,213],&[212,211],&[211,211],&[211,212,214],&[usize::MAX,0]] {
        assert!(!sequence_ok(bad,0,1),"{bad:?}");
    }
    for (warm,reps) in [(1,1),(4,1),(0,0),(0,2)] {assert!(!sequence_ok(&[211,212],warm,reps));}
}
