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
        scene.use_reference();
        let t = Targets::new(&d, [1536, 1081]).unwrap();
        if counters {
            setup_passes(&d);
        }
        for period in 0..4 {
            let selected = ids
                .iter()
                .copied()
                .filter(|n| (n - 1) / 14 == period)
                .collect::<Vec<_>>();
            if selected.is_empty() {
                continue;
            }
            for candidate in variants.chars() {
                assert!("ANTCBHXZY".contains(candidate));
                let name = if "NT".contains(candidate) {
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

impl SampledFrame {
    fn take_mirror(
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        targets: &Targets,
        folder: &Path,
        id: u32,
        frame: u32,
    ) -> Self {
        let [w, h] = [768u32,541u32].map(u64::from);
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
            &targets.mirror,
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


}

#[test]
#[ignore="Mac offscreen verification of the isolated dock reflections at night"]
fn night_dock_020() {
    use super::{route,pipeline::Programs};
    use std::env;
    let dst = std::path::PathBuf::from(env::var_os("SKYARC_DOCK").unwrap());
    std::fs::create_dir(&dst).unwrap();
    let raw=dst.join("mirror");
    std::fs::create_dir(&raw).unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        scene.use_reference();
        let targets = Targets::new(&d, [1536, 1081]).unwrap();
        let n=include_str!(concat!(std::env!("OUT_DIR"), "/nocturnal.metal"));
        let tag="surface_2 + ((mirror * metal::float3(0.66, 0.75, 0.82)) * f_10)";
        assert_eq!(n.matches(tag).count(),1);
        let mut lib=Programs::experiment(&d,n).unwrap();
        let sea=|e:&str| Programs::experiment(&d,&n.replace(tag,e)).unwrap().sea;
        let mut black=sea("surface_2");
        let mut rgb=sea("mirror");
        let mut uv=sea("metal::float3(metal::fract(uv_32 * metal::float2(768.0,541.0)),1.0)");
        let mut xy=sea("metal::float3(uv_32,1.0)");
        let leg=6;
        let tm=route::LEGS[leg].photo;
        let (eye,vp)=route::at(leg,tm).camera(1536./1081.);
        for weather in 0..3 {
            let mut flight=Session::new(10,true);
            flight.set_weather(weather);
            route::fly(&mut flight,leg,tm);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
            for i in 0..10 {
                let index=weather as u32 * 10 + i;
                scene.full_mirror=matches!(i,2|5|8);
                let mut alt=match i {
                    3=>Some(&mut black),4|5=>Some(&mut rgb),6=>Some(&mut uv),7=>Some(&mut xy),_=>None
                };
                if let Some(pipe)=alt.as_mut() {std::mem::swap(&mut lib.sea,*pipe);}
                scene.swap_experiment(&mut lib);
                objc::rc::autoreleasepool(|| {
                    let cmd=q.new_command_buffer();
                    scene.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    assert!(!scene.streaming());
                    let c=SampledFrame::take(&d,cmd,&targets,&dst,49,index);
                    let m=SampledFrame::take_mirror(&d,cmd,&targets,&raw,49,index);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    c.save();m.save();
                });
                scene.swap_experiment(&mut lib);
                if let Some(pipe)=alt {std::mem::swap(&mut lib.sea,pipe);}
            }
        }
    });
}
// Ray observer 020
#[test]
#[ignore="Measure the selected ray independent of process-local Metal state"]
fn observe_ray_020() {
    use super::{route,pipeline::Programs};
    use std::{fs,io::Write};
    let out=std::path::PathBuf::from(std::env::var_os("SKYARC_DOCK").unwrap());
    let alt=fs::read_to_string(out.parent().unwrap().join("record.metal")).unwrap();
    fs::create_dir(&out).unwrap();
    let mut file=fs::File::create(out.join("rays.csv")).unwrap();
    writeln!(file,"weather,frame,x,y,part,k,px,py,pz,fp,rx,ry,rz,dist,nx,ny,nz,triangle,r,g,b,material,roomR,roomG,roomB,pad0,lampR,lampG,lampB,pad1,query_dist,range,weight,nv").unwrap();
    objc::rc::autoreleasepool(|| {
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        scene.use_reference();
        let targets=Targets::new(&d,[1536,1081]).unwrap();
        let mut normal=Programs::experiment(&d,include_str!(concat!(env!("OUT_DIR"),"/nocturnal.metal"))).unwrap();
        let mut observe=Programs::experiment(&d,&alt).unwrap();
        let leg=6;
        let tm=route::LEGS[leg].photo;
        let (eye,vp)=route::at(leg,tm).camera(1536./1081.);
        for weather in 0..3 {
            let mut flight=Session::new(10,true);
            flight.set_weather(weather);
            route::fly(&mut flight,leg,tm);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
            for i in 0..5 {
                let index=weather as u32 * 10+i;
                let p=scene.tap020.contents() as *mut u32;
                unsafe {p.write(0);}
                let lib=if i==2 || i==3 {&mut observe} else {&mut normal};
                scene.swap_experiment(lib);
                objc::rc::autoreleasepool(|| {
                    let cmd=q.new_command_buffer();
                    scene.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    assert!(!scene.streaming());
                    let c=SampledFrame::take(&d,cmd,&targets,&out,49,index);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    c.save();
                });
                scene.swap_experiment(lib);
                let n=unsafe {p.read()} as usize;
                assert!(n<=64);
                if i==2 || i==3 {assert!(n>0);}else{assert_eq!(n,0);}
                for j in 0..n {
                    let rec=unsafe{std::slice::from_raw_parts(p.add(4+j*32) as *const f32,32)};
                    write!(file,"{weather},{index}").unwrap();
                    for x in rec { write!(file,",{x}").unwrap(); }
                    writeln!(file).unwrap();
                }
            }
        }
    });
}
// Trim-020
#[test]
#[ignore="material 48 control behind night water only"]
fn check_trim_020() {
    use super::{route,pipeline::Programs};
    use std::fs;
    let out=std::path::PathBuf::from(std::env::var_os("SKYARC_DOCK").unwrap());
    let alt=fs::read_to_string(out.parent().unwrap().join("trim.metal")).unwrap();
    fs::create_dir(&out).unwrap();
    objc::rc::autoreleasepool(|| {
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        scene.use_reference();
        let targets=Targets::new(&d,[1536,1081]).unwrap();
        let mut normal=Programs::experiment(&d,include_str!(concat!(env!("OUT_DIR"),"/nocturnal.metal"))).unwrap();
        let mut observe=Programs::experiment(&d,&alt).unwrap();
        for leg in 0..14 {
            let tm=route::LEGS[leg].photo;
            let (eye,vp)=route::at(leg,tm).camera(1536./1081.);
            for weather in 0..3 {
                let mut flight=Session::new(10,true);
                flight.set_weather(weather);
                route::fly(&mut flight,leg,tm);
                let v=View{eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
                for i in 0..5 {
                    let index=weather as u32 * 10+i;
                    let lib=if i==2 || i==3 {&mut observe} else {&mut normal};
                    scene.swap_experiment(lib);
                    objc::rc::autoreleasepool(|| {
                        let cmd=q.new_command_buffer();
                        scene.encode(&d,cmd,&targets,&v,Some(&flight),true);
                        assert!(!scene.streaming());
                        let c=SampledFrame::take(&d,cmd,&targets,&out,43+leg as u32,index);
                        cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                        c.save();
                    });
                    scene.swap_experiment(lib);
                }
            }
        }
    });
}
