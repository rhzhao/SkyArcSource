//! Offline Mac runs. Arc07 only, day, no window and no phone.
use super::{super::{lab218 as lab, pipeline::COLOR, render::View, review, route::nora, scene::{Scene, Targets}}, *};
use crate::session::Session;
use objc::{msg_send, sel, sel_impl};
use std::{env, fs, path::PathBuf, time::Instant};

const SIZE: [u32; 2] = [1536, 1081];

pub(super) fn list(name: &str, default: &str) -> Vec<String> {
    env::var(name).unwrap_or_else(|_| default.into()).split(',').map(str::to_string).collect()
}
pub(super) fn number(name: &str, default: usize) -> usize {
    env::var(name).map_or(default, |v| v.parse().unwrap())
}
/// A new folder every time. Earlier raw data is never overwritten.
pub(super) fn folder() -> PathBuf {
    let dir = PathBuf::from(env::var("LOD_OUT").unwrap()).join(env::var("LOD_RUN").unwrap());
    fs::create_dir(&dir).unwrap();
    dir
}
/// Time of day, weather and seat, written like "dusk+rain" or "cockpit".
#[derive(Clone, Copy, Default)]
struct Cond {
    period: u8,
    weather: u8,
    fog: u8,
    camera: u8,
}
impl Cond {
    fn parse(s: &str) -> Self {
        let mut c = Self::default();
        for w in s.split('+') {
            match w {
                "day" => {}
                "dusk" => c.period = 1,
                "sunset" => c.period = 2,
                "night" => c.period = 3,
                "drizzle" => c.weather = 1,
                "rain" => c.weather = 2,
                "haze" => c.fog = 1,
                "fog" => c.fog = 3,
                "cockpit" => c.camera = 7,
                _ => panic!("condition {w}"),
            }
        }
        c
    }
}
pub(super) struct Lab {
    cond: Cond,
    pub d: Device,
    q: CommandQueue,
    t: Targets,
    flight: Session,
}
impl Lab {
    pub(super) fn new() -> Self {
        lab::init(&["--experiment219".into(), "A".into()], true);
        assert_eq!(lab::arm(), lab::Arm::A);
        assert!(env::var_os("SKYARC_MOBILE_BUDGET").is_some(), "phone ray budget is the baseline");
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let t = Targets::new(&d, SIZE).unwrap();
        let flight = Session::new(10, true);
        assert!(!flight.is_quad() && !flight.is_arc49() && flight.weather == 0 && flight.visibility == 0);
        Self { cond: Cond::default(), d, q, t, flight }
    }
    /// Restarts the flight. Weather acts on it from the first tick.
    pub(super) fn enter(&mut self, name: &str) {
        self.cond = Cond::parse(name);
        self.flight = Session::new(10, true);
        self.flight.set_weather(self.cond.weather);
        self.flight.visibility = self.cond.fog;
        assert!(!self.flight.is_quad() && !self.flight.is_arc49());
    }
    pub(super) fn scene(&self) -> Scene {
        let mut s = Scene::build(&self.d, &self.q, Default::default()).unwrap();
        assert!(s.supports_rt());
        s.lod01_wait();
        s
    }
    pub(super) fn view(&mut self, serial: usize) -> View {
        self.view_at(nora::frame_time(serial - 1))
    }
    pub(super) fn view_at(&mut self, t: f32) -> View {
        let route = nora::fly(&mut self.flight, t);
        let pose = self.flight.sample();
        let Cond { period, camera, .. } = self.cond;
        let (eye, vp) = if camera == 7 {
            super::super::camera::flight(&pose, 7, glam::Vec2::ZERO, 2853. / 2007.)
        } else {
            nora::camera(route, 2853. / 2007.)
        };
        View { eye, vp, pose, camera, period, quality: 1, preview: false, map: false, rays: true, detail: DETAIL.get() }
    }
    /// Encodes one frame, waits for it. CPU ms, GPU ms and maybe the pixels.
    pub(super) fn frame(&self, s: &mut Scene, v: &View, read: bool) -> (f64, f64, Vec<u8>) {
        let v = &View { detail: DETAIL.get(), rays: v.rays && env::var_os("LOD_NORAYS").is_none(), ..*v };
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
pub(super) fn png(path: PathBuf, bgra: &[u8]) {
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
            turn(arm);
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
            let var = a.iter().zip(&b).map(|(a, b)| (b / k - (a / k).powi(2)).max(0.)).sum::<f64>() / a.len() as f64;
            let e = (err / k).sqrt();
            let [m, r] = drawn(&s);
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
            turn(&arm);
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
    writeln!(csv, "index,serial,rays,ray_triangles,arm,rep,encode_ms,select_ms,gpu_ms,main_tris,mirror_tris,main_draws,mirror_draws").unwrap();
    let (reps, warm) = (number("LOD_REPS", 24), number("LOD_WARM", 3));
    let mut index = 0;
    for p in list("LOD_POINTS", "211,325,490,565") {
        let serial: usize = p.parse().unwrap();
        let v = lab.view(serial);
        let mut order: Vec<(usize, usize)> = (0..scenes.len()).flat_map(|r| (0..arms.len()).map(move |a| (r, a))).collect();
        for rep in 0..warm + reps {
            for &(r, a) in &order {
                // Clears the counts of the previous frame as well.
                turn(&arms[a]);
                let s = &mut scenes[r].1;
                let v = View { rays: arms[a] != "norays", detail: DETAIL.get(), ..v };
                let (cpu, gpu, _) = lab.frame(s, &v, false);
                let count = s.lod01_rays();
                let live = rep >= warm;
                index += usize::from(live);
                review::record(a as u8, if live { index } else { 0 }, cpu);
                if live {
                    let [m, k] = drawn(&scenes[r].1);
                    writeln!(csv, "{index},{serial},{},{count},{},{},{cpu:.4},{:.4},{gpu:.5},{},{},{},{}", scenes[r].0, arms[a], rep - warm, m.ms + k.ms, m.triangles, k.triangles, m.clusters, k.clusters).unwrap();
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
                turn(&arm);
                let f = lab.frame(&mut s, &v, true).2;
                let [m, k] = drawn(&s);
                got.push((m.triangles, k.triangles, f));
            }
            let differ = |a: usize, b: usize| got[a].2.chunks_exact(4).zip(got[b].2.chunks_exact(4)).filter(|(a, b)| a != b).count();
            set_tally(&got);
            let same = [lists(false), lists(true)];
            eprintln!("SAME {p} tau {tau}: lists {same:?} cpu {} {} gpu {} {} pixels cpu-cpu {} cpu-gpu {} gpu-gpu {}", got[0].0, got[0].1, got[2].0, got[2].1, differ(0, 1), differ(1, 2), differ(2, 3));
            bad += usize::from(same != [true; 2]) + usize::from((got[1].0, got[1].1) != (got[2].0, got[2].1));
            // The same frame drawn twice on the same path may differ in a
            // handful of pixels, so pictures are only held to that.
            bad += usize::from(differ(1, 2) > 64);
        }
    }
    assert_eq!(bad, 0);
}
/// A buffer that is too small makes the picture coarser, never incomplete.
/// Only an absurdly small one loses clusters, and draws only whole ones.
#[test]
#[ignore = "Arc07 Metal offline overflow check"]
fn lod01_overflow() {
    let mut lab = Lab::new();
    let mut s = lab.scene();
    load(&lab.d);
    let v = lab.view(325);
    let gpu = STATE.with(|s| s.borrow().gpu.clone().unwrap());
    set(Mode::Gpu(1., 1., false));
    let mut compared = 0;
    for limit in [15_000_000u32, 6_000_001, 5_000_001, 4_000_001, 3_000_001, 100_003, 5, 0] {
        gpu.limit.set(limit);
        set(Mode::Gpu(1., 1., false));
        lab.frame(&mut s, &v, false);
        let drawn = tally(true).map(|t| t.triangles as u32 * 3);
        for (k, mirror) in [false, true].into_iter().enumerate() {
            let (whole, count) = gpu.draws_are_whole(mirror);
            let (relaxed, wanted) = gpu.fit(mirror);
            eprintln!("OVERFLOW limit {limit} {}: drawn {count} of {wanted}, tolerance x{relaxed:.3}", ["main", "mirror"][k]);
            assert!(whole && count <= limit);
            assert_eq!(relaxed > 1., wanted > limit);
            if limit < 1_000_000 {
                // Clusters hold at most 384 indices, so little room is wasted.
                assert!(limit < 1000 || count + 384 > limit);
                continue;
            }
            assert_eq!(count, drawn[k], "nothing is missing");
            let mine = gpu.chosen(mirror, count);
            // The same as asking for that tolerance in the first place, but
            // for clusters right on the edge, and one step less was too much.
            gpu.limit.set(15_000_000);
            let mut ask = |t: f32| { set(Mode::Gpu(t, t, false)); lab.frame(&mut s, &v, false); gpu.fit(mirror).1 };
            assert!(relaxed == 1. || ask(relaxed / 1.0499) > limit);
            let n = ask(relaxed);
            assert!(n.abs_diff(count) <= count / 1000, "{n} {count}");
            if n == count {
                assert!(gpu.chosen(mirror, count) == mine);
                compared += usize::from(relaxed > 1.);
            }
            gpu.limit.set(limit);
            set(Mode::Gpu(1., 1., false));
            lab.frame(&mut s, &v, false);
        }
    }
    assert!(compared > 0, "no list was compared");
    // Shapes follow the tolerance that was used, not the one asked for.
    let mut picture = |limit: u32, t: f32| {
        gpu.limit.set(limit);
        set(Mode::Gpu(t, t, true));
        let shot = lab.frame(&mut s, &v, true).2;
        (shot, gpu.fit(false).0)
    };
    let (small, relaxed) = picture(6_000_001, 1.);
    assert!(relaxed > 1.);
    let (direct, _) = picture(15_000_000, relaxed);
    let (plain, _) = picture(15_000_000, 1.);
    // The mirror had room and kept its own tolerance, so compare with both.
    let far = |a: &[u8], b: &[u8]| a.iter().zip(b).filter(|(a, b)| a.abs_diff(**b) > 2).count();
    let (near, other) = (far(&small, &direct), far(&small, &plain));
    eprintln!("OVERFLOW shapes: {near} bytes from the same tolerance, {other} from the one asked for");
    assert!(near * 100 < other);
    // The source itself does not fit either, and still nothing is missing.
    set(Mode::Gpu(0., 0., false));
    lab.frame(&mut s, &v, false);
    let (whole, count) = gpu.draws_are_whole(false);
    let (_, wanted) = gpu.fit(false);
    eprintln!("OVERFLOW source: drawn {count} of {wanted}");
    assert!(whole && wanted > 15_000_000 && count == tally(true)[0].triangles as u32 * 3);
}
/// How smooth is the change between levels? The picture's camera stands
/// still while the camera that chooses the levels moves `LOD_TRAVEL` metres
/// along the route in `LOD_STEPS` equal steps. Every difference between two
/// neighbouring pictures is a change of level seen by a pilot.
#[test]
#[ignore = "Arc07 Metal offline smoothness of level changes"]
fn lod01_glide() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    load(&lab.d);
    let (steps, travel) = (number("LOD_STEPS", 24), number("LOD_TRAVEL", 12) as f32);
    let mut csv = fs::File::create(dir.join("glide.csv")).unwrap();
    writeln!(csv, "serial,arm,steps,travel_m,mean_changed,worst_changed,mean_rmse,worst_rmse,worst_block,total_rmse").unwrap();
    for p in list("LOD_POINTS", "211,325,490,565") {
        let serial: usize = p.parse().unwrap();
        let old = lab.view(serial - 1);
        let v = lab.view(serial);
        let back = ((old.pose.p + old.eye) - (v.pose.p + v.eye)).normalize();
        for arm in list("LOD_ARMS", "g1,m1") {
            // Or the tolerance moves instead of the camera: "0.5/1".
            let sweep = env::var("LOD_SWEEP").ok().map(|s| s.split_once('/').map(|(a, b)| (a.parse::<f32>().unwrap(), b.parse::<f32>().unwrap())).unwrap());
            let mut shot = |k: usize| {
                let part = k as f32 / steps as f32;
                set(match (sweep, Mode::parse(&arm)) {
                    (Some((a, b)), Mode::Gpu(_, _, w)) => { let t = a * (b / a).powf(part); Mode::Gpu(t, t, w) }
                    (_, m) => m,
                });
                STATE.with(|s| s.borrow_mut().lag = if sweep.is_some() { Vec3::ZERO } else { back * (travel * (1. - part)) });
                // What an antialiased picture would show: sub-pixel shifts averaged.
                let many = number("LOD_SOFT", 0);
                if many == 0 { return lab.frame(&mut s, &v, true).2; }
                let mut sum = vec![0u32; (SIZE[0] * SIZE[1] * 4) as usize];
                for n in 0..many {
                    for (a, b) in sum.iter_mut().zip(lab.frame(&mut s, &shifted(&v, n), true).2) { *a += u32::from(b); }
                }
                sum.into_iter().map(|a| ((a + many as u32 / 2) / many as u32) as u8).collect()
            };
            shot(0);
            shot(0);
            let first = shot(0);
            let mut last = first.clone();
            let (mut changed, mut rms, mut block) = (vec![], vec![], 0f64);
            let diff = |a: &[u8], b: &[u8]| {
                let mut n = 0u64;
                let mut sum = 0u64;
                let mut blocks = vec![0u64; (SIZE[0] / 16 + 1) as usize * (SIZE[1] / 16 + 1) as usize];
                for (i, (a, b)) in a.chunks_exact(4).zip(b.chunks_exact(4)).enumerate() {
                    if a == b { continue }
                    let d: u64 = (0..3).map(|k| u64::from(a[k].abs_diff(b[k])).pow(2)).sum();
                    n += u64::from((0..3).any(|k| a[k].abs_diff(b[k]) > 8));
                    sum += d;
                    let (x, y) = (i as u32 % SIZE[0] / 16, i as u32 / SIZE[0] / 16);
                    blocks[(y * (SIZE[0] / 16 + 1) + x) as usize] += d;
                }
                let px = (SIZE[0] * SIZE[1]) as f64;
                let k = (0..blocks.len()).max_by_key(|&k| blocks[k]).unwrap();
                (n as f64 / px, (sum as f64 / px / 3.).sqrt(), (blocks[k] as f64 / 768.).sqrt(), k)
            };
            for k in 1..=steps {
                let now = shot(k);
                let (c, r, b, at) = diff(&last, &now);
                changed.push(c);
                rms.push(r);
                if b > block {
                    block = b;
                    // The largest single jump: before, after, first, side by side.
                    let w = SIZE[0] as usize;
                    let (x, y) = (at % (w / 16 + 1) * 16, at / (w / 16 + 1) * 16);
                    let (x, y) = (x.saturating_sub(24).min(w - 64), y.saturating_sub(24).min(SIZE[1] as usize - 64));
                    let mut out = vec![];
                    for y in y..y + 64 { for f in [&last, &now, &first] { for x in x..x + 64 { for c in [2, 1, 0] { out.push(f[(y * w + x) * 4 + c]); } } } }
                    let mut e = png::Encoder::new(std::io::BufWriter::new(fs::File::create(dir.join(format!("{serial}-{arm}-jump.png"))).unwrap()), 192, 64);
                    e.set_color(png::ColorType::Rgb);
                    e.set_depth(png::BitDepth::Eight);
                    e.write_header().unwrap().write_image_data(&out).unwrap();
                    eprintln!("JUMP {serial} {arm} step {k} at {x},{y}: {b:.1}");
                }
                last = now;
            }
            STATE.with(|s| s.borrow_mut().lag = Vec3::ZERO);
            let mean = |x: &[f64]| x.iter().sum::<f64>() / x.len() as f64;
            let worst = |x: &[f64]| x.iter().copied().fold(0., f64::max);
            writeln!(csv, "{serial},{arm},{steps},{travel},{:.7},{:.7},{:.4},{:.4},{block:.3},{:.4}", mean(&changed), worst(&changed), mean(&rms), worst(&rms), diff(&first, &last).1).unwrap();
        }
    }
}

/// Flight as it is flown: consecutive 60 Hz frames, each compared with its
/// own supersampled reference. `still` is the distance from the reference,
/// `flicker` how much that distance changes from one frame to the next, i.e.
/// everything that moves in the picture but should not.
#[test]
#[ignore = "Arc07 Metal offline flight stability"]
fn lod01_flight() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    load(&lab.d);
    let (count, many) = (number("LOD_FRAMES", 8), number("LOD_TRUTH", 12));
    let soft = number("LOD_SOFT", 0) == 1;
    let arms = list("LOD_ARMS", "today,g1,m1");
    let mut csv = fs::File::create(dir.join("flight.csv")).unwrap();
    writeln!(csv, "cond,serial,arm,frames,still,flicker,flicker_worst,main_tris,mirror_tris").unwrap();
    let decode: Vec<f32> = (0..256).map(|i| { let c = i as f32 / 255.; if c <= 0.04045 { c / 12.92 } else { ((c + 0.055) / 1.055).powf(2.4) } }).collect();
    let encode = |x: f32| 255. * if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1. / 2.4) - 0.055 };
    let n = (SIZE[0] * SIZE[1]) as usize * 3;
    let rows: Vec<usize> = (0..18).collect();
    let part = |k: usize| k * n / 3 / 18 * 3..if k == 17 { n } else { (k + 1) * n / 3 / 18 * 3 };
    let root = |x: f64| (x / n as f64).sqrt();
    for cond in list("LOD_COND", "day") {
        for p in list("LOD_POINTS", "211,325,490,565") {
            let serial: usize = p.parse().unwrap();
            lab.enter(&cond);
            let mut last: Vec<Vec<f32>> = vec![vec![]; arms.len()];
            let mut still = vec![0f64; arms.len()];
            let mut flick = vec![vec![]; arms.len()];
            let mut tris = vec![[0u64; 2]; arms.len()];
            for f in 0..count {
                let v = lab.view_at(nora::frame_time(serial - 1) + f as f32 / 60.);
                if f == 0 {
                    set(Mode::Today);
                    for _ in 0..3 { lab.frame(&mut s, &v, false); }
                }
                let average = |mode: Mode, s: &mut Scene| {
                    let mut sum = vec![0f32; n];
                    set(mode);
                    for k in 0..many {
                        let shot = lab.frame(s, &shifted(&v, 1000 + k), true).2;
                        let out = std::sync::Mutex::new(sum.chunks_mut(n / 18 + 1).enumerate());
                        parallel(&rows, 18, |_| loop {
                            let Some((c, part)) = out.lock().unwrap().next() else { break };
                            for (i, x) in part.iter_mut().enumerate() {
                                let at = c * (n / 18 + 1) + i;
                                *x += decode[shot[at / 3 * 4 + at % 3] as usize];
                            }
                        });
                    }
                    sum
                };
                let sum = average(Mode::Full, &mut s);
                for (a, arm) in arms.iter().enumerate() {
                    turn(arm);
                    let shot = lab.frame(&mut s, &v, true).2;
                    if f == 0 { png(dir.join(format!("{cond}-{serial}-{arm}.png")), &shot); }
                    // Same sub-pixel shifts as the reference: aliasing cancels
                    // and only the difference in geometry remains.
                    let smooth = soft.then(|| average(Mode::parse(arm), &mut s));
                    let [m, k] = drawn(&s);
                    tris[a] = [m.triangles, k.triangles];
                    let bits = parallel(&rows, 18, |&r| {
                        let e: Vec<f32> = part(r).map(|at| {
                            let mine = smooth.as_ref().map_or_else(|| f32::from(shot[at / 3 * 4 + at % 3]), |s| encode(s[at] / many as f32));
                            mine - encode(sum[at] / many as f32)
                        }).collect();
                        let q: f64 = e.iter().map(|e| f64::from(e * e)).sum();
                        let d: f64 = if last[a].is_empty() { 0. } else { part(r).zip(&e).map(|(at, e)| f64::from(e - last[a][at]).powi(2)).sum() };
                        (e, q, d)
                    });
                    still[a] += root(bits.iter().map(|b| b.1).sum());
                    if f > 0 { flick[a].push(root(bits.iter().map(|b| b.2).sum())); }
                    last[a] = bits.into_iter().flat_map(|b| b.0).collect();
                }
                if f == 0 {
                    let shown: Vec<u8> = sum.chunks_exact(3).flat_map(|c| [c[0], c[1], c[2], 0.].map(|x| encode(x / many as f32).round() as u8)).collect();
                    png(dir.join(format!("{cond}-{serial}-truth.png")), &shown);
                }
            }
            for (a, arm) in arms.iter().enumerate() {
                let m = flick[a].iter().sum::<f64>() / flick[a].len() as f64;
                writeln!(csv, "{cond},{serial},{arm},{count},{:.4},{m:.4},{:.4},{},{}", still[a] / count as f64, flick[a].iter().copied().fold(0., f64::max), tris[a][0], tris[a][1]).unwrap();
            }
        }
    }
}

/// An arm that may steer its own tolerance: "a2.0" keeps the main view near
/// two million triangles, "A2.0" does the same with gradual changes.
struct Arm {
    name: String,
    auto: Option<(sky_lod::footprint::Governor, bool)>,
}
impl Arm {
    fn new(name: &str) -> Self {
        let auto = name.starts_with(['a', 'A']).then(|| {
            let target: f32 = name[1..].parse().unwrap();
            (sky_lod::footprint::Governor::new(target * 1e6, [0.5, 2.]), name.starts_with('A'))
        });
        Self { name: name.into(), auto }
    }
    /// Sets the mode for the next frame, returns the tolerance.
    fn ready(&self) -> f32 {
        let mode = self.auto.map_or_else(|| Mode::parse(&self.name), |(g, m)| Mode::Gpu(g.tolerance, g.tolerance, m));
        set(mode);
        DETAIL.set(detail(&self.name));
        match mode { Mode::Gpu(t, _, _) | Mode::Lod(t, _) => t, _ => 0. }
    }
    /// What was asked for, not what fitted into the buffer: otherwise it
    /// would ask for more and more.
    fn learn(&mut self) {
        if let Some((g, _)) = &mut self.auto {
            g.update(STATE.with(|s| s.borrow().gpu.as_ref().unwrap().fit(false).1) as u64 / 3);
        }
    }
}
/// The whole Nora route without a cut, 60 frames per second of flight, in
/// every condition. All arms draw every frame. Every arm comes equally often in
/// every place.
#[test]
#[ignore = "Arc07 Metal offline whole flight"]
fn lod01_tour() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    if list("LOD_ARMS", "g1").iter().any(|a| a.starts_with(['g', 'm', 'a', 'A'])) { load(&lab.d); }
    let mut csv = fs::File::create(dir.join("tour.csv")).unwrap();
    writeln!(csv, "cond,frame,arm,tolerance,encode_ms,gpu_ms,main_tris,mirror_tris").unwrap();
    let step = number("LOD_STEP", 1);
    for cond in list("LOD_COND", "day") {
        lab.enter(&cond);
        let mut arms: Vec<Arm> = list("LOD_ARMS", "today,g1,A2.5").iter().map(|a| Arm::new(a)).collect();
        // The client forgets when the setting changes, and here it does with
        // every arm. In a flight one automatic frame follows another.
        let mut learnt = 0;
        for f in (0..(nora::DURATION * 60.) as usize).step_by(step) {
            let v = lab.view_at(f as f32 / 60.);
            // Tree shadows and streaming follow the flight. Whoever draws a
            // new place first would pay for all, so nobody does.
            turn("today");
            lab.frame(&mut s, &v, false);
            for k in 0..arms.len() {
                let (n, turn) = (arms.len(), f / step);
                let a = (if turn / n % 2 == 0 { k } else { n - 1 - k } + turn) % n;
                let tolerance = arms[a].ready();
                if arms[a].name == "dauto" { s.distant.learnt.set(learnt); }
                let (cpu, gpu, _) = lab.frame(&mut s, &v, false);
                if arms[a].name == "dauto" { learnt = s.distant.learnt.get(); }
                let [m, r] = drawn(&s);
                arms[a].learn();
                let tolerance = if arms[a].name.starts_with('d') { s.distant.tolerance() } else { tolerance };
                writeln!(csv, "{cond},{f},{},{tolerance:.4},{cpu:.3},{gpu:.4},{},{}", arms[a].name, m.triangles, r.triangles).unwrap();
            }
        }
    }
}
/// What the last frame drew, whichever path it took.
fn drawn(s: &Scene) -> [Tally; 2] {
    let mut all = tally(s.lod01_mirrored());
    for (t, d) in all.iter_mut().zip(s.distant.tally()) {
        t.triangles += u64::from(d.triangles);
        t.clusters += u64::from(d.draws);
        t.ms += f64::from(d.micros) / 1e3;
    }
    all
}
/// Looks for the worst places of the whole flight: every `LOD_STEP` frames
/// each arm is averaged over the same sub-pixel shifts as the reference, so
/// only real differences remain. The worst 48 by 48 block that is worse than
/// today's is written with its crops: reference, today, arm.
#[test]
#[ignore = "Arc07 Metal offline survey of the whole flight"]
fn lod01_survey() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    load(&lab.d);
    let mut csv = fs::File::create(dir.join("survey.csv")).unwrap();
    writeln!(csv, "cond,frame,arm,rmse_today,rmse,block_x,block_y,block_today,block,main_tris,mirror_tris").unwrap();
    let (step, many) = (number("LOD_STEP", 42), number("LOD_TRUTH", 12));
    let [w, h] = SIZE.map(|x| x as usize);
    let decode: Vec<f32> = (0..256).map(|i| { let c = i as f32 / 255.; if c <= 0.04045 { c / 12.92 } else { ((c + 0.055) / 1.055).powf(2.4) } }).collect();
    let encode = |x: f32| 255. * if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1. / 2.4) - 0.055 };
    let arms = list("LOD_ARMS", "g1");
    for cond in list("LOD_COND", "day") {
        lab.enter(&cond);
        for f in (number("LOD_FIRST", 0)..(nora::DURATION * 60.) as usize).step_by(step) {
            let v = lab.view_at(f as f32 / 60.);
            if env::var("LOD_PRINT").is_ok() { eprintln!("VIEW {f} {:?} {:?} {:?}", v.pose.p.to_array(), v.eye.to_array(), v.vp.to_cols_array()); continue; }
            turn("today");
            for _ in 0..2 { lab.frame(&mut s, &v, false); }
            let mut average = |arm: &str| {
                turn(arm);
                let shots: Vec<Vec<u8>> = (0..many).map(|k| lab.frame(&mut s, &shifted(&v, 1000 + k), true).2).collect();
                let count = drawn(&s);
                let rows: Vec<usize> = (0..h).collect();
                let line = |&y: &usize| -> Vec<f32> {
                    (0..w * 3).map(|i| encode(shots.iter().map(|s| decode[s[(y * w + i / 3) * 4 + i % 3] as usize]).sum::<f32>() / many as f32)).collect()
                };
                (parallel(&rows, 12, line).concat(), count)
            };
            let truth = average("full").0;
            let today = average("today").0;
            for arm in &arms {
                let (mine, [m, r]) = average(arm);
                let (bw, bh) = (w / 48, h / 48);
                let score = |a: &[f32]| {
                    let mut b = vec![0f64; bw * bh];
                    let mut all = 0f64;
                    for (i, (x, t)) in a.iter().zip(&truth).enumerate() {
                        let d = f64::from(x - t).powi(2);
                        all += d;
                        let (x, y) = (i / 3 % w / 48, i / 3 / w / 48);
                        if x < bw && y < bh { b[y * bw + x] += d; }
                    }
                    ((all / a.len() as f64).sqrt(), b.iter().map(|b| (b / (48. * 48. * 3.)).sqrt()).collect::<Vec<f64>>())
                };
                let ((ra, ba), (rb, bb)) = (score(&today), score(&mine));
                let k = (0..bb.len()).max_by(|&i, &j| (bb[i] - ba[i]).total_cmp(&(bb[j] - ba[j]))).unwrap();
                let (x, y) = (k % bw * 48, k / bw * 48);
                writeln!(csv, "{cond},{f},{arm},{ra:.4},{rb:.4},{x},{y},{:.3},{:.3},{},{}", ba[k], bb[k], m.triangles, r.triangles).unwrap();
                // Twice the size of the block around it, pictures in a row.
                let (x0, y0) = (x.saturating_sub(24).min(w - 96), y.saturating_sub(24).min(h - 96));
                let mut out = vec![];
                for y in y0..y0 + 96 {
                    for a in [&truth, &today, &mine] {
                        for x in x0..x0 + 96 { for c in [2, 1, 0] { out.push(a[(y * w + x) * 3 + c].round() as u8); } }
                    }
                }
                let mut e = png::Encoder::new(std::io::BufWriter::new(fs::File::create(dir.join(format!("{cond}-{f:04}-{arm}.png"))).unwrap()), 288, 96);
                e.set_color(png::ColorType::Rgb);
                e.set_depth(png::BitDepth::Eight);
                e.write_header().unwrap().write_image_data(&out).unwrap();
            }
        }
    }
}

/// How much of what is drawn is hidden behind something nearer? The finished
/// depth of the same frame is the best any occlusion test could know, so this
/// is the upper limit of what such a test could save.
#[test]
#[ignore = "Arc07 Metal offline occlusion potential"]
fn lod01_hidden() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    load(&lab.d);
    KEEP_DEPTH.store(true, Relaxed);
    let mut csv = fs::File::create(dir.join("hidden.csv")).unwrap();
    writeln!(csv, "frame,arm,main_tris,hidden_tris,share").unwrap();
    let [w, h] = SIZE.map(|x| x as usize);
    for f in (0..(nora::DURATION * 60.) as usize).step_by(number("LOD_STEP", 60)) {
        let v = lab.view_at(f as f32 / 60.);
        for arm in list("LOD_ARMS", "1") {
            turn(&arm);
            for _ in 0..2 { lab.frame(&mut s, &v, false); }
            let b = shared(&lab.d, (w * h * 4) as u64).unwrap();
            objc::rc::autoreleasepool(|| {
                let cmd = lab.q.new_command_buffer();
                let e = cmd.new_blit_command_encoder();
                e.copy_from_texture_to_buffer(&lab.t.depth, 0, 0, MTLOrigin { x: 0, y: 0, z: 0 }, MTLSize { width: w as u64, height: h as u64, depth: 1 }, &b, 0, w as u64 * 4, (w * h * 4) as u64, MTLBlitOption::empty());
                e.end_encoding();
                cmd.commit();
                cmd.wait_until_completed();
            });
            // SAFETY: the copy retired. Reversed depth: near / distance.
            let depth = unsafe { std::slice::from_raw_parts(b.contents().cast::<f32>(), w * h) };
            let list = CHOSEN.take();
            assert!(!list.is_empty() && depth.iter().any(|d| *d > 0.));
            let (mut all, mut hidden) = (0u64, 0u64);
            for (b, count) in list {
                all += u64::from(count);
                let q = v.vp * (Vec3::from(b.c) - v.pose.p).extend(1.);
                if q.w <= b.r + 0.6 { continue }
                // Generous: the sphere's extent at its near side.
                let r = b.r / (q.w - b.r) * v.vp.row(1).truncate().length() * 0.5 * h as f32 + 1.;
                let (x, y) = ((q.x / q.w * 0.5 + 0.5) * w as f32, (0.5 - q.y / q.w * 0.5) * h as f32);
                let (x0, x1) = ((x - r).max(0.) as usize, ((x + r).max(0.) as usize + 1).min(w));
                let (y0, y1) = ((y - r).max(0.) as usize, ((y + r).max(0.) as usize + 1).min(h));
                let near = 0.55 / (q.w - b.r);
                if x0 >= x1 || y0 >= y1 || (y0..y1).all(|y| depth[y * w + x0..y * w + x1].iter().all(|d| *d > near)) {
                    hidden += u64::from(count);
                }
            }
            writeln!(csv, "{f},{arm},{all},{hidden},{:.3}", hidden as f64 / all as f64).unwrap();
        }
    }
}
/// Pictures to look at: single frames exactly as the game shows them, and
/// with `LOD_SOFT` = n also the average of n sub-pixel shifts. The arm
/// "truth" is that average with every shipped triangle.
#[test]
#[ignore = "Arc07 Metal offline pictures"]
fn lod01_shots() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    if list("LOD_ARMS", "g1").iter().any(|a| a.starts_with(['g', 'm', '0', '1'])) { load(&lab.d); }
    let soft = number("LOD_SOFT", 0);
    let decode: Vec<f32> = (0..256).map(|i| { let c = i as f32 / 255.; if c <= 0.04045 { c / 12.92 } else { ((c + 0.055) / 1.055).powf(2.4) } }).collect();
    let encode = |x: f32| (255. * if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1. / 2.4) - 0.055 }).round() as u8;
    for cond in list("LOD_COND", "day") {
        lab.enter(&cond);
        for f in list("LOD_FRAMES", "0") {
            let f: usize = f.parse().unwrap();
            let v = lab.view_at(f as f32 / 60.);
            turn("today");
            for _ in 0..3 { lab.frame(&mut s, &v, false); }
            for arm in list("LOD_ARMS", "today,g1") {
                let truth = arm == "truth";
                if truth { turn("full") } else { turn(&arm) }
                let name = |end: &str| dir.join(format!("{cond}-{f:04}-{arm}{end}.png"));
                if !truth {
                    png(name(""), &lab.frame(&mut s, &v, true).2);
                }
                if soft == 0 { continue }
                let mut sum = vec![0f32; (SIZE[0] * SIZE[1]) as usize * 3];
                for k in 0..soft {
                    let shot = lab.frame(&mut s, &shifted(&v, 1000 + k), true).2;
                    for (a, c) in sum.chunks_exact_mut(3).zip(shot.chunks_exact(4)) { for j in 0..3 { a[j] += decode[c[j] as usize]; } }
                }
                let mean: Vec<u8> = sum.chunks_exact(3).flat_map(|c| { let e = |j: usize| encode(c[j] / soft as f32); [e(0), e(1), e(2), 255] }).collect();
                png(name("-soft"), &mean);
            }
        }
    }
}

/// Consecutive frames. How many pixels does each arm draw unlike the first
/// arm, and how many blink: jump away and back within three frames?
#[test]
#[ignore = "Arc07 Metal offline blinking"]
fn lod01_blink() {
    let mut lab = Lab::new();
    let dir = folder();
    let mut s = lab.scene();
    let arms = list("LOD_ARMS", "d1c,d1,today,full");
    let many = number("LOD_MANY", 24);
    let mut csv = fs::File::create(dir.join("blink.csv")).unwrap();
    writeln!(csv, "cond,first,arm,frame,unlike8,unlike24,blink").unwrap();
    for cond in list("LOD_COND", "day") {
        lab.enter(&cond);
        for first in list("LOD_FRAMES", "60,240,420,600,780") {
            let first: usize = first.parse().unwrap();
            let mut seen: Vec<Vec<Vec<u8>>> = vec![vec![]; arms.len()];
            for k in 0..many + 2 {
                let v = lab.view_at((first + k) as f32 / 60.);
                for (a, arm) in arms.iter().enumerate() {
                    turn(arm);
                    let shot = lab.frame(&mut s, &v, true).2;
                    seen[a].push(shot);
                    if seen[a].len() > 3 { seen[a].remove(0); }
                }
                if k < 2 { continue; }
                for (a, arm) in arms.iter().enumerate() {
                    let unlike = |x: &[u8], y: &[u8]| (0..3).map(|c| x[c].abs_diff(y[c])).max().unwrap();
                    let (mut n8, mut n24, mut blink) = (0, 0, 0);
                    let [p, q, r] = [&seen[a][0], &seen[a][1], &seen[a][2]];
                    for (i, z) in q.chunks_exact(4).enumerate() {
                        let d = unlike(z, &seen[0][1][i * 4..]);
                        n8 += u32::from(d > 8);
                        n24 += u32::from(d > 24);
                        let (x, y) = (&p[i * 4..], &r[i * 4..]);
                        blink += u32::from(unlike(z, x).min(unlike(z, y)) > 32 && unlike(x, y) < 12);
                    }
                    writeln!(csv, "{cond},{first},{arm},{},{n8},{n24},{blink}", first + k - 1).unwrap();
                }
            }
        }
    }
}

/// The digest of every source mesh, as the phone writes it into its records.
#[test]
#[ignore = "Arc07 Metal offline digest"]
fn lod01_digest() {
    let mut lab = Lab::new();
    lab.scene();
    super::super::lab218::freeze_content();
    eprintln!("CONTENT {}", super::super::lab218::content());
}
