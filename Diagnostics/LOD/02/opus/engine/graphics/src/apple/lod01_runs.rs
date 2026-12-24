//! Offline Mac runs. Arc07 only, day, no window and no phone.
use super::{super::{lab218 as lab, pipeline::COLOR, render::View, review, route::nora, scene::{Scene, Targets}}, *};
use crate::session::Session;
use objc::{msg_send, sel, sel_impl};
use std::{env, fs, path::PathBuf, time::Instant};

const SIZE: [u32; 2] = [1536, 1081];

fn list(name: &str, default: &str) -> Vec<String> {
    env::var(name).unwrap_or_else(|_| default.into()).split(',').map(str::to_string).collect()
}
fn number(name: &str, default: usize) -> usize {
    env::var(name).map_or(default, |v| v.parse().unwrap())
}
/// A new folder every time. Earlier raw data is never overwritten.
fn folder() -> PathBuf {
    let dir = PathBuf::from(env::var("LOD_OUT").unwrap()).join(env::var("LOD_RUN").unwrap());
    fs::create_dir(&dir).unwrap();
    dir
}
struct Lab {
    d: Device,
    q: CommandQueue,
    t: Targets,
    flight: Session,
}
impl Lab {
    fn new() -> Self {
        lab::init(&["--experiment219".into(), "A".into()], true);
        assert_eq!(lab::arm(), lab::Arm::A);
        assert!(env::var_os("SKYARC_MOBILE_BUDGET").is_some(), "phone ray budget is the baseline");
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let t = Targets::new(&d, SIZE).unwrap();
        let flight = Session::new(10, true);
        assert!(!flight.is_quad() && !flight.is_arc49() && flight.weather == 0 && flight.visibility == 0);
        Self { d, q, t, flight }
    }
    fn scene(&self) -> Scene {
        let s = Scene::build(&self.d, &self.q, Default::default()).unwrap();
        assert!(s.supports_rt());
        s
    }
    fn view(&mut self, serial: usize) -> View {
        let pose = nora::fly(&mut self.flight, nora::frame_time(serial - 1));
        let (eye, vp) = nora::camera(pose, 2853. / 2007.);
        View { eye, vp, pose: self.flight.sample(), camera: 0, period: 0, quality: 1, preview: false, map: false, rays: true }
    }
    /// Encodes one frame, waits for it. CPU ms, GPU ms and maybe the pixels.
    fn frame(&self, s: &mut Scene, v: &View, read: bool) -> (f64, f64, Vec<u8>) {
        let mut out = (0., 0., vec![]);
        // Counts belong to one frame.
        STATE.with(|s| s.borrow_mut().tally = Default::default());
        objc::rc::autoreleasepool(|| {
            let now = Instant::now();
            let cmd = self.q.new_command_buffer();
            s.encode(&self.d, cmd, &self.t, v, Some(&self.flight), true);
            out.0 = now.elapsed().as_secs_f64() * 1e3;
            let [w, h] = SIZE.map(u64::from);
            let copy = read.then(|| {
                let b = shared(&self.d, w * h * 4).unwrap();
                let e = cmd.new_blit_command_encoder();
                assert_eq!(self.t.color.pixel_format(), COLOR);
                e.copy_from_texture_to_buffer(&self.t.color, 0, 0, MTLOrigin { x: 0, y: 0, z: 0 },
                    MTLSize { width: w, height: h, depth: 1 }, &b, 0, w * 4, w * h * 4, MTLBlitOption::empty());
                e.end_encoding();
                b
            });
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
            assert!(!s.streaming());
            let (a, b): (f64, f64) = unsafe { (msg_send![cmd, GPUStartTime], msg_send![cmd, GPUEndTime]) };
            assert!(a > 0. && b > a);
            out.1 = (b - a) * 1e3;
            if let Some(b) = copy {
                // SAFETY: the command retired, nobody writes the buffer.
                out.2 = unsafe { std::slice::from_raw_parts(b.contents().cast::<u8>(), (w * h * 4) as usize) }.to_vec();
            }
        });
        out
    }
}
fn png(path: PathBuf, bgra: &[u8]) {
    let rgb: Vec<u8> = bgra.chunks_exact(4).flat_map(|p| [p[2], p[1], p[0]]).collect();
    let mut e = png::Encoder::new(std::io::BufWriter::new(fs::File::create(path).unwrap()), SIZE[0], SIZE[1]);
    e.set_color(png::ColorType::Rgb);
    e.set_depth(png::BitDepth::Eight);
    e.write_header().unwrap().write_image_data(&rgb).unwrap();
}
/// Sub-pixel camera offset number `n` of `count`, centred, in pixels.
fn offset(n: usize) -> [f32; 2] {
    let radical = |mut i: usize, b: usize| {
        let (mut f, mut r) = (1., 0.);
        while i > 0 {
            f /= b as f32;
            r += f * (i % b) as f32;
            i /= b;
        }
        r
    };
    [radical(n + 1, 2) - 0.5, radical(n + 1, 3) - 0.5]
}
fn shifted(v: &View, n: usize) -> View {
    let [x, y] = offset(n);
    let mut v = View { ..*v };
    v.vp = Mat4::from_translation(Vec3::new(2. * x / SIZE[0] as f32, 2. * y / SIZE[1] as f32, 0.)) * v.vp;
    v
}

/// Picture quality. The reference is the average of many sub-pixel shifted
/// frames with every shipped triangle, i.e. what the picture tries to show.
#[test]
#[ignore = "Arc07 Metal offline picture comparison"]
fn lod01_quality() {
    let mut lab = Lab::new();
    let dir = folder();
    let arms = list("LOD_ARMS", "today,full,0,0.5,1,2");
    let points = list("LOD_POINTS", "211,325,490,565");
    let (many, few) = (number("LOD_TRUTH", 64), number("LOD_SHIFTS", 16));
    let mut s = lab.scene();
    load(&lab.d);
    let mut csv = fs::File::create(dir.join("quality.csv")).unwrap();
    writeln!(csv, "serial,arm,shifts,rmse_to_truth,psnr_db,shift_std,single_rmse_to_today,main_tris,mirror_tris,main_clusters,mirror_clusters").unwrap();
    let decode: Vec<f64> = (0..256).map(|i| { let c = i as f64 / 255.; if c <= 0.04045 { c / 12.92 } else { ((c + 0.055) / 1.055).powf(2.4) } }).collect();
    let encode = |x: f64| 255. * if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1. / 2.4) - 0.055 };
    for p in points {
        let serial: usize = p.parse().unwrap();
        let v = lab.view(serial);
        set(Mode::Today);
        for _ in 0..3 { lab.frame(&mut s, &v, false); }
        let n = (SIZE[0] * SIZE[1]) as usize;
        let mut sum = vec![0f64; n * 3];
        set(Mode::Full);
        for k in 0..many {
            // Shifts of their own, none is shared with the arms below.
            let f = lab.frame(&mut s, &shifted(&v, 1000 + k), true).2;
            for (i, c) in f.chunks_exact(4).enumerate() { for j in 0..3 { sum[i * 3 + j] += decode[c[j] as usize]; } }
        }
        let truth: Vec<f64> = sum.iter().map(|x| encode(x / many as f64)).collect();
        let shown: Vec<u8> = truth.chunks_exact(3).flat_map(|c| [c[0].round() as u8, c[1].round() as u8, c[2].round() as u8, 255]).collect();
        png(dir.join(format!("{serial}-truth.png")), &shown);
        let mut today = vec![];
        for arm in &arms {
            set(Mode::parse(arm));
            let still = lab.frame(&mut s, &v, true).2;
            png(dir.join(format!("{serial}-{}.png", arm.replace('/', "_"))), &still);
            if today.is_empty() { today = still.clone(); }
            let rms = |a: &[u8], b: &dyn Fn(usize, usize) -> f64| (a.chunks_exact(4).enumerate()
                .map(|(i, c)| (0..3).map(|j| (f64::from(c[j]) - b(i, j)).powi(2)).sum::<f64>()).sum::<f64>() / (n * 3) as f64).sqrt();
            let near = rms(&still, &|i, j| f64::from(today[i * 4 + j]));
            let (mut a, mut b, mut err) = (vec![0f64; n * 3], vec![0f64; n * 3], 0.);
            for k in 0..few {
                let f = lab.frame(&mut s, &shifted(&v, k), true).2;
                err += rms(&f, &|i, j| truth[i * 3 + j]).powi(2);
                for (i, c) in f.chunks_exact(4).enumerate() { for j in 0..3 { let x = f64::from(c[j]); a[i * 3 + j] += x; b[i * 3 + j] += x * x; } }
            }
            let k = few as f64;
            // Extra output: mean over the shifts, without edge noise.
            let mean: Vec<u8> = a.chunks_exact(3).flat_map(|c| [0, 1, 2, 3].map(|j: usize| if j == 3 { 255 } else { (c[j] / k).round() as u8 })).collect();
            png(dir.join(format!("{serial}-{}-mean.png", arm.replace('/', "_"))), &mean);
            let var = a.iter().zip(&b).map(|(a, b)| (b / k - (a / k).powi(2)).max(0.)).sum::<f64>() / a.len() as f64;
            let e = (err / k).sqrt();
            let [m, r] = tally(s.lod01_mirrored());
            writeln!(csv, "{serial},{arm},{few},{e:.4},{:.3},{:.4},{near:.4},{},{},{},{}", 20. * (255. / e).log10(), var.sqrt(), m.triangles, r.triangles, m.clusters, r.clusters).unwrap();
        }
    }
}

/// Switching between levels: same camera, clusters chosen for a camera that
/// is `LOD_LAG` route frames older. Any difference is a visible pop.
#[test]
#[ignore = "Arc07 Metal offline level switch comparison"]
fn lod01_switch() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    load(&lab.d);
    let mut csv = fs::File::create(dir.join("switch.csv")).unwrap();
    writeln!(csv, "serial,arm,travel_m,rmse_switch,changed_over_8,rmse_motion").unwrap();
    for p in list("LOD_POINTS", "211,325,490,565") {
        let serial: usize = p.parse().unwrap();
        let old = lab.view(serial - 1);
        let v = lab.view(serial);
        let lag = (old.pose.p + old.eye) - (v.pose.p + v.eye);
        let rms = |a: &[u8], b: &[u8]| (a.iter().zip(b).map(|(a, b)| (f64::from(*a) - f64::from(*b)).powi(2)).sum::<f64>() / (a.len() as f64 * 0.75)).sqrt();
        for arm in list("LOD_ARMS", "0.5,1,2") {
            set(Mode::parse(&arm));
            for _ in 0..2 { lab.frame(&mut s, &v, false); }
            let a = lab.frame(&mut s, &v, true).2;
            STATE.with(|s| s.borrow_mut().lag = lag);
            let b = lab.frame(&mut s, &v, true).2;
            STATE.with(|s| s.borrow_mut().lag = Vec3::ZERO);
            let moved = lab.frame(&mut s, &shifted(&v, 0), true).2;
            let changed = a.chunks_exact(4).zip(b.chunks_exact(4)).filter(|(a, b)| (0..3).any(|k| a[k].abs_diff(b[k]) > 8)).count();
            writeln!(csv, "{serial},{arm},{:.3},{:.4},{:.6},{:.4}", lag.length(), rms(&a, &b), changed as f64 / (SIZE[0] * SIZE[1]) as f64, rms(&a, &moved)).unwrap();
        }
    }
}

/// GPU time. Arms alternate forward and backward (ABBA) in one process.
#[test]
#[ignore = "Arc07 Metal offline timing"]
fn lod01_time() {
    let mut lab = Lab::new();
    let dir = folder();
    // Optional ray structures, one scene each: "today" or an error in metres.
    let rays = list("LOD_RAYS", "today");
    let arms = list("LOD_ARMS", "today,0,0.5,1,2");
    let mut scenes: Vec<(String, Scene)> = rays.iter().map(|r| {
        RAYS.set((r != "today").then(|| r.parse().unwrap()));
        let s = lab.scene();
        eprintln!("ray structure {r}: {} triangles", s.lod01_rays());
        (r.clone(), s)
    }).collect();
    RAYS.set(None);
    if arms.iter().any(|a| matches!(Mode::parse(a), Mode::Lod(..) | Mode::Gpu(..))) { load(&lab.d); }
    review::setup_passes(&lab.d);
    let mut csv = fs::File::create(dir.join("time.csv")).unwrap();
    writeln!(csv, "index,serial,rays,ray_triangles,arm,rep,encode_ms,select_ms,gpu_ms,main_tris,mirror_tris").unwrap();
    let (reps, warm) = (number("LOD_REPS", 24), number("LOD_WARM", 3));
    let mut index = 0;
    for p in list("LOD_POINTS", "211,325,490,565") {
        let serial: usize = p.parse().unwrap();
        let v = lab.view(serial);
        let mut order: Vec<(usize, usize)> = (0..scenes.len()).flat_map(|r| (0..arms.len()).map(move |a| (r, a))).collect();
        for rep in 0..warm + reps {
            for &(r, a) in &order {
                // Clears the counts of the previous frame as well.
                set(Mode::parse(&arms[a]));
                let s = &mut scenes[r].1;
                let v = View { rays: arms[a] != "norays", ..v };
                let (cpu, gpu, _) = lab.frame(s, &v, false);
                let count = s.lod01_rays();
                let live = rep >= warm;
                index += usize::from(live);
                review::record(a as u8, if live { index } else { 0 }, cpu);
                if live {
                    let [m, k] = tally(scenes[r].1.lod01_mirrored());
                    writeln!(csv, "{index},{serial},{},{count},{},{},{cpu:.4},{:.4},{gpu:.5},{},{}", scenes[r].0, arms[a], rep - warm, m.ms + k.ms, m.triangles, k.triangles).unwrap();
                }
            }
            order.reverse();
        }
    }
}

fn set_tally(got: &[(u64, u64, Vec<u8>)]) {
    STATE.with(|s| {
        let mut s = s.borrow_mut();
        s.tally[0].triangles = got[0].0;
        s.tally[1].triangles = got[0].1;
    });
}
/// The compute choice must equal the CPU choice. The control renders the CPU
/// choice again: whatever differs there is noise of the frame itself.
#[test]
#[ignore = "Arc07 Metal offline GPU selection check"]
fn lod01_same() {
    let mut lab = Lab::new();
    let mut s = lab.scene();
    load(&lab.d);
    let mut bad = 0;
    for p in list("LOD_POINTS", "100,211,325,400,490,565,601,664") {
        let v = lab.view(p.parse().unwrap());
        for _ in 0..3 { set(Mode::Today); lab.frame(&mut s, &v, false); }
        for tau in list("LOD_ARMS", "0.5,1,2") {
            let mut got = vec![];
            for arm in [tau.clone(), tau.clone(), format!("g{tau}"), format!("g{tau}")] {
                set(Mode::parse(&arm));
                let f = lab.frame(&mut s, &v, true).2;
                let [m, k] = tally(s.lod01_mirrored());
                got.push((m.triangles, k.triangles, f));
            }
            let differ = |a: usize, b: usize| got[a].2.chunks_exact(4).zip(got[b].2.chunks_exact(4)).filter(|(a, b)| a != b).count();
            set_tally(&got);
            let same = [lists(false), lists(true)];
            eprintln!("SAME {p} tau {tau}: lists {same:?} cpu {} {} gpu {} {} pixels cpu-cpu {} cpu-gpu {} gpu-gpu {}", got[0].0, got[0].1, got[2].0, got[2].1, differ(0, 1), differ(1, 2), differ(2, 3));
            bad += usize::from(same != [true; 2]) + usize::from((got[1].0, got[1].1) != (got[2].0, got[2].1)) + differ(0, 1) + differ(1, 2) + differ(2, 3);
        }
    }
    assert_eq!(bad, 0);
}
/// A buffer that is too small loses clusters, but draws only whole ones.
#[test]
#[ignore = "Arc07 Metal offline overflow check"]
fn lod01_overflow() {
    let mut lab = Lab::new();
    let mut s = lab.scene();
    load(&lab.d);
    let v = lab.view(325);
    let gpu = STATE.with(|s| s.borrow().gpu.clone().unwrap());
    set(Mode::Gpu(1., 1.));
    let mut all = 0; // indices without a limit, 3 per triangle
    for limit in [15_000_000u32, 6_000_001, 3_000_001, 100_003, 5, 0] {
        gpu.limit.set(limit);
        lab.frame(&mut s, &v, false);
        let [a, b] = [gpu.draws_are_whole(false), gpu.draws_are_whole(true)];
        eprintln!("OVERFLOW limit {limit}: main {a:?} mirror {b:?}");
        assert!(a.0 && b.0 && a.1 <= limit && b.1 <= limit);
        all = all.max(a.1);
        // Clusters hold at most 384 indices, so little room is wasted.
        assert!(limit < 1000 || a.1 + 384 > limit.min(all));
    }
}

/// Diagnosis only: the same view with another static ray structure.
#[test]
#[ignore = "Arc07 Metal offline ray structure pictures"]
fn lod01_ray_pictures() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut loaded = false;
    for r in list("LOD_RAYS", "today,1") {
        RAYS.set((r != "today").then(|| r.parse().unwrap()));
        let mut s = lab.scene();
        RAYS.set(None);
        if !std::mem::replace(&mut loaded, true) { load(&lab.d); }
        for p in list("LOD_POINTS", "325") {
            let v = lab.view(p.parse().unwrap());
            for arm in list("LOD_ARMS", "today,1") {
                set(Mode::parse(&arm));
                for _ in 0..3 { lab.frame(&mut s, &v, false); }
                let v = View { rays: r != "none", ..v };
                png(dir.join(format!("{p}-{arm}_r{r}.png")), &lab.frame(&mut s, &v, true).2);
            }
        }
    }
}
