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
    for n in (1..=40u8).chain(45..=48) {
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
            if v.map {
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
                std::fs::File::create(dir.join(format!("{n:02}.png"))).unwrap(),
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
    if counters {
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
                assert!(candidate.is_ascii_uppercase() || "123456789".contains(candidate));
                if "DFPUN1456789".contains(candidate) {assert!(period < 2);}
                let name = if false {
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
                        assert_eq!(u.sun[3], [1., 0.24, 0.12, 0.][period]);
                        assert_eq!(u.canopy_origin[3], if period == 2 { 31. } else { 0. });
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
                                if "DFPUN1456789".contains(tag) {assert!(u.sun[3]>0. && u.canopy_origin[3]==0. && u.optics[..2]==[1.,1.]);}
                                scene.isolation = tag as u8;
                                scene.invalidate_shadows();
                                scene.mist_test = if tag=='Q' {super::scene::MistTest::Clear} else {super::scene::MistTest::Normal};
                                if let Some(o) = other.as_mut().filter(|_| use_other) {
                                    scene.swap_experiment(o);
                                }
                                let warm: usize = 3;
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
                                        let read = (frames == 1 && idx == warm).then(|| {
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
// Mac lab only. Run inside review.rs so the fixed route and projections come
// from exactly the same source as the display tests. No GPU is required.
#[path = "detail.rs"]
mod detail;

#[test]
#[ignore]
fn detail_views() {
    use super::route;
    use crate::world::{self, lighting, NODES, SPAN};
    use detail::*;
    use std::io::Write;
    let base = std::path::PathBuf::from(std::env::var("X").unwrap());
    let mut report =
        std::io::BufWriter::new(std::fs::File::create(base.join("survey.csv")).unwrap());
    writeln!(report,"id,class,total,in_view,guarded,visual_screen,texture_screen,shadow_flat_screen,native_screen,ray_screen,reflection_screen,switched").unwrap();
    // Geometry-only sensitivities. These are NOT material bounds. No proxy
    // can be enabled by this probe. Shell deviations are explicit what-ifs.
    struct Part {
        c: Vec3,
        r: f32,
        dh: f32,
        pinned: bool,
    }
    let shells = {
        let mut m = world::map_settlements(true, lighting::Bake::Survey, Some(127));
        world::kovik::districts(&mut m, |_| {});
        world::lab_shells(&m)
            .into_iter()
            .map(|(c, r)| Part {
                c,
                r,
                dh: 0.25,
                pinned: r >= 65.,
            })
            .collect::<Vec<_>>()
    };
    let mut shore = Vec::new();
    let cells = std::fs::read_to_string(base.join("terrain/a-188-r1/out/cells.csv")).unwrap();
    let mut lines = cells.lines();
    let header = lines.next().unwrap().split(',').collect::<Vec<_>>();
    assert_eq!(
        (header[10], header[18], header[33], header[50]),
        ("dh_all81", "n_shade_max_deg", "tile_edges", "inland")
    );
    for line in lines {
        let fields = line.split(',').collect::<Vec<_>>();
        let val = |i: usize| fields[i].parse::<f32>().unwrap();
        if val(5) == 0. {
            continue;
        }
        let (x, z) = (val(3) + 8., val(4) + 8.);
        let dh = val(10).max(val(11));
        let y = sky_world::relief::surface(x as f64, z as f64) as f32;
        let pinned = dh > 0.001
            || val(18) > 1.
            || val(19) > 1.
            || (23..=28)
                .chain(30..=33)
                .chain(39..=50)
                .any(|i| val(i) != 0.);
        // The sphere is deliberately loose. Pinned samples are counted but
        // cannot be queued for decimation.
        shore.push(Part {
            c: Vec3::new(x, y, z),
            r: 32. + val(22),
            dh: dh + 0.0001,
            pinned,
        });
    }
    let h = lighting::heights();
    assert_eq!(h.len(), NODES * NODES);
    let mut high = Vec::new();
    // A deterministic interior 32 m patch per 128 m cell. Compare its
    // 16 m reference diagonals at all nine vertices. Exclude tile fans.
    for j in (2..NODES - 2).step_by(8) {
        for i in (2..NODES - 2).step_by(8) {
            let idx = j * NODES + i;
            let height = |u: usize, v: usize| h[idx + u + v * NODES];
            let y = height(1, 1);
            if y < 800. {
                continue;
            }
            let (a, b, c, d) = (height(0, 0), height(2, 0), height(0, 2), height(2, 2));
            let mut dh = 0f32;
            let mut spread = 0f32;
            for v in 0..3 {
                for u in 0..3 {
                    let (s, t) = (u as f32 / 2., v as f32 / 2.);
                    let coarse = if s + t <= 1. {
                        a + (b - a) * s + (c - a) * t
                    } else {
                        d + (c - d) * (1. - s) + (b - d) * (1. - t)
                    };
                    dh = dh.max((coarse - height(u, v)).abs());
                    spread = spread.max((y - height(u, v)).abs());
                }
            }
            let x = (i + 1) as f32 * 16. - SPAN;
            let z = (j + 1) as f32 * 16. - SPAN;
            let pinned = spread > 8. || y > a.max(b).max(c).max(d) || y < b.min(c).min(d).min(a);
            high.push(Part {
                c: Vec3::new(x, y, z),
                r: 23. + spread,
                dh: dh + 0.001,
                pinned,
            });
        }
    }
    assert!(!shells.is_empty() && !shore.is_empty() && !high.is_empty());
    for id in 1..=56usize {
        let leg = (id - 1) % 14;
        let sun_y = match (id - 1) / 14 {
            0 => lighting::light(true).y,
            1 => lighting::light(false).y,
            2 => Vec3::from_array(lighting::period::SUNSET_SUN).normalize().y,
            _ => 0.,
        };
        let samples = (0..8)
            .map(|frame| {
                let pose = route::at(leg, route::LEGS[leg].photo - (7 - frame) as f32 / 45.);
                let (eye, vp) = pose.camera(1536. / 1081.);
                let m = vp.transpose();
                let w = m.w_axis;
                let sides = [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
                    .map(|s| s / s.truncate().length());
                (pose.p, eye, vp, sides, m.y_axis.truncate().length() * 0.5)
            })
            .collect::<Vec<_>>();
        for (category, (kind, parts)) in [("shell", &shells), ("coast", &shore), ("high", &high)]
            .into_iter()
            .enumerate()
        {
            let mut counts = [0usize; 9];
            for (index, part) in parts.iter().enumerate() {
                let mut history: [State; 6] = std::array::from_fn(|_| State::default());
                for (frame, (p, eye, vp, sides, focal)) in samples.iter().enumerate() {
                    let q = (part.c - *p).extend(1.);
                    if sides.iter().any(|s| s.dot(q) < -part.r) {
                        continue;
                    }
                    let depth = (*vp * q).w - part.r;
                    if frame == 7 {
                        counts[0] += 1;
                        counts[1] += part.pinned as usize;
                    }
                    let offset = (part.c - *p - *eye).length() + part.r;
                    for (k, eff) in [
                        Effect::Visual,
                        Effect::Texture,
                        Effect::Shadow,
                        Effect::Visual,
                        Effect::Ray,
                        Effect::Reflection,
                    ]
                    .into_iter()
                    .enumerate()
                    {
                        // Shadow only models a flat receiver at the same
                        // distance. Actual off-screen receivers remain full.
                        let decision = history[k].decide(Evidence {
                            key: Key {
                                object: (category as u64) << 56 | index as u64,
                                view: id as u64,
                                effect: eff,
                                revision: 188,
                            },
                            frame: frame as u64,
                            near_m: depth,
                            focal_in: focal * 1081.,
                            focal_out: focal * 2007.,
                            off_axis: offset / depth,
                            footprint_px: 2. * part.r * focal * 1081. / depth,
                            error_m: Some(if k == 1 { 0.05 } else { part.dh }),
                            sun_y,
                            projection_gain: (k == 2).then_some(1.),
                            uncovered: 1.,
                            transmittance: 1.,
                            contrast: 1.,
                            protected: part.pinned,
                            hidden_proof: None,
                            seam_locked: kind == "coast" && part.pinned,
                            rt_revision: 188,
                            checked: true,
                            ready: false,
                            mode: if k == 3 {
                                Mode::Native
                            } else {
                                Mode::UpscaledFlight
                            },
                        });
                        if frame == 7 {
                            counts[k + 2] += decision.eligible as usize;
                            counts[8] += (decision.tier != Tier::Full) as usize;
                        }
                    }
                }
            }
            assert_eq!(&counts[5..], &[0, 0, 0, 0]);
            writeln!(
                report,
                "{id:02},{kind},{},{},{},{},{},{},{},{},{},{}",
                parts.len(),
                counts[0],
                counts[1],
                counts[2],
                counts[3],
                counts[4],
                counts[5],
                counts[6],
                counts[7],
                counts[8]
            )
            .unwrap();
        }
    }
    report.flush().unwrap()
}
