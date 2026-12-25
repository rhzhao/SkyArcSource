//! Camera sweeps against mirror_window.rs. CPU only, no picture is made or read.
//!
//! Camera, swell and the lookup of sea_fs are written again here from the shader text.
//! Of the code under test only `Window` is used: its rows, its reach and its answers.
//! Each path moves the camera in small steps across the places where the geometry is
//! decided by a narrow margin. In each frame the pixels that lie exactly at those
//! places are walked forward to the texels they read. Four things must hold:
//!   frame  plane coordinates agree with the camera, whatever the roll
//!   reach  every texel lies within the reach of its pixel's row
//!   over   a texel read across a screen edge lies within `over` of the other edge
//!   kept   a small box on the ray of a texel that is read is never left out
//! Ridges and the aircraft can only hide readers. They are ignored, which makes the
//! attack stronger. Each deliberate fault has to break at least one of the four.
use super::*;

/// Largest value of fbm(): 0.53 * (1 + 1/2 + 1/4 + 1/8 + 1/16).
const BROAD: f32 = 1.026_875;
/// Snapping moves a vertex by at most 1/256 pixel, for land and for sea.
const SNAP: f32 = 1. / 128.;

fn step(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// waves.wgsl: height and both slopes at a time in seconds.
fn swell(x: f32, z: f32, t: f32) -> [f32; 3] {
    let u = x * 0.009 - z * 0.018 + 0.114 * t;
    let v = x * 0.029 + z * 0.013 - 0.193 * t;
    let (px, pz) = (
        x + 7.2 * u.sin() + 2.3 * v.cos(),
        z + 4.8 * v.sin() - 5.3 * u.cos(),
    );
    const CARRIERS: [[f32; 4]; 8] = [
        [0.382, 0.070, 0.032, 0.],
        [0.222, 0.098, 0.027, 1.36],
        [0.153, 0.137, -0.024, 3.41],
        [0.091, 0.178, 0.115, 5.235],
        [0.041, -0.066, 0.132, 4.68],
        [0.037, 0.240, 0.042, 1.1],
        [0.026, 0.169, -0.133, 2.65],
        [0.018, 0.045, 0.203, 3.92],
    ];
    let mut h = [0.; 3];
    for [a, kx, kz, phase] in CARRIERS {
        let q = kx * px + kz * pz - (9.81 * kx.hypot(kz)).sqrt() * t + phase;
        let (s, c) = q.sin_cos();
        let d = a * c * (1. + 0.44 * s);
        h[0] += a * (s + 0.22 * (s * s - 0.5));
        h[1] += d * kx;
        h[2] += d * kz;
    }
    let a = 7.2 * h[1] * u.cos() + 5.3 * h[2] * u.sin();
    let b = 4.8 * h[2] * v.cos() - 2.3 * h[1] * v.sin();
    [h[0], h[1] + 0.009 * a + 0.029 * b, h[2] - 0.018 * a + 0.013 * b].map(|v| v * 2.49 / 1.11)
}

type Ground<'a> = &'a dyn Fn(f32, f32) -> f32;

#[derive(Clone, Copy)]
struct Pose {
    eye: Vec3,
    /// Degrees. Yaw 0 looks along -Z, pitch is down, `fov` is vertical.
    yaw: f32,
    pitch: f32,
    roll: f32,
    fov: f32,
}
struct Shot {
    view: View,
    eye: Vec3,
    right: Vec3,
    up: Vec3,
    ahead: Vec3,
    /// Level: along the horizon, up the picture without roll, and forward.
    side: Vec3,
    rise: Vec3,
    heading: Vec3,
    lens: Vec2,
}
impl Shot {
    fn new(pose: Pose, size: [u32; 2]) -> Self {
        let local = Vec3::new(2., 1., -3.);
        let origin = pose.eye - local;
        let eye = origin + local;
        let (sy, cy) = pose.yaw.to_radians().sin_cos();
        let (sp, cp) = pose.pitch.to_radians().sin_cos();
        let (sr, cr) = pose.roll.to_radians().sin_cos();
        let ahead = Vec3::new(sy * cp, -sp, -cy * cp);
        let side = Vec3::new(cy, 0., sy);
        let rise = side.cross(ahead);
        let up = rise * cr + side * sr;
        let aspect = size[0] as f32 / size[1] as f32;
        let vp = Mat4::perspective_infinite_reverse_rh(pose.fov.to_radians(), aspect, 0.55)
            * Mat4::look_at_rh(local, local + ahead, up);
        let mirror = Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let tall = (pose.fov.to_radians() * 0.5).tan();
        let view = View {
            time: TimeOfDay::Dusk,
            rays: true,
            map: false,
            quad: false,
            arc49: false,
            camera: 0,
            weather: 0,
            visibility: 0.,
            vp,
            local,
            origin,
            reflected: vp * mirror,
            size,
            cutoff: f32::INFINITY,
        };
        Self {
            view,
            eye,
            right: ahead.cross(up),
            up,
            ahead,
            side,
            rise,
            heading: Vec3::new(sy, 0., -cy),
            lens: Vec2::new(tall * aspect, tall),
        }
    }
    fn ray(&self, p: Vec2) -> Vec3 {
        self.ahead + self.right * (p.x * self.lens.x) + self.up * (p.y * self.lens.y)
    }
    /// Plane coordinates of a pixel, from the camera alone.
    fn plane(&self, p: Vec2) -> Vec2 {
        let d = self.ray(p);
        Vec2::new(d.dot(self.side), d.dot(self.rise))
    }
    /// The pixel at a plane coordinate.
    fn pixel(&self, at: Vec2) -> Vec2 {
        let d = self.side * at.x + self.rise * at.y;
        Vec2::new(d.dot(self.right), d.dot(self.up)) / self.lens
    }
    /// None behind the camera or off the screen.
    fn project(&self, q: Vec3) -> Option<Vec2> {
        let d = q - self.eye;
        let z = d.dot(self.ahead);
        let p = Vec2::new(d.dot(self.right), d.dot(self.up)) / (self.lens * z);
        (z > 1. && p.abs().max_element() < 1.).then_some(p)
    }
}

/// A point of the sea as sea_vs places it.
struct Sea {
    at: Vec3,
    dist: f32,
    /// v.y of sea_fs.
    steep: f32,
    /// s.local.z and s.n.xz.
    crest: f32,
    normal: Vec2,
    fade: f32,
}
/// Where the ray of this pixel meets the swell of time `t`. None above the horizon,
/// past the sea grid, or under the ground.
fn sea(shot: &Shot, p: Vec2, ground: Ground, t: f32) -> Option<Sea> {
    let d = shot.ray(p);
    if d.y > -2e-4 {
        return None;
    }
    let to = |y: f32| (y - shot.eye.y) / d.y;
    let at = |l: f32| {
        let q = shot.eye + d * l;
        let level = Vec2::new(d.x, d.z).length() * l;
        let fade = 1. - step(690., 1008., level);
        let w = swell(q.x, q.z, t).map(|v| v * fade);
        let deep = 0.15 + 0.85 * step(-0.8, 7., -ground(q.x, q.z));
        (q, w, w[0] * deep, fade, level)
    };
    // Above the surface at one end and below it at the other.
    let (mut a, mut b) = (to(3.), to(-3.));
    for _ in 0..22 {
        let m = 0.5 * (a + b);
        let (q, _, y, ..) = at(m);
        *(if q.y > y { &mut a } else { &mut b }) = m;
    }
    let l = 0.5 * (a + b);
    let (q, w, y, fade, level) = at(l);
    if level > 35_000. || ground(q.x, q.z) >= y {
        return None;
    }
    let dist = d.length() * l;
    Some(Sea { at: q, dist, steep: -d.y / d.length(), crest: w[0], normal: Vec2::new(-w[1], -w[2]), fade })
}

/// sea_fs from `chop` to the twelve texels, as NDC of texel centres. `[1]` is the texel
/// after repeat, `[0]` where the tap itself pointed. All gradients are `g`, at most 1.
fn taps(v: &View, p: Vec2, s: &Sea, g: Vec2, broad: f32, fetch: f32) -> [[Vec2; 2]; 12] {
    let dist = s.dist;
    let aerial = step(0.14, 0.42, s.steep) * step(150., 430., dist);
    let steady = 1. - 0.55 * step(1200., 5200., dist);
    let rough = if dist < 760. { g * (0.19 + 0.14) } else { Vec2::ZERO };
    let short = if dist < 154. { g * (0.091 + 0.054) } else { Vec2::ZERO };
    let slope = rough * (1. - step(145., 760., dist)) + short * (1. - step(16., 154., dist));
    let delta = s.normal * (1. - step(370., 2300., dist)) * (1. - 0.85 * aerial)
        + g * step(150., 1200., dist) * 0.055;
    let paw = if dist > 160. && dist < 8400. { g * (0.044 + 0.029) } else { Vec2::ZERO };
    let glint = step(160., 563., dist) * (1. - step(2100., 8400., dist));
    let slopes = (delta + slope * (0.61 + 0.23 * broad)) * (1. - 0.83 * step(55., 690., dist));
    let chop = slopes + paw * glint * (0.37 + 1.47 * fetch + 0.45 * broad);
    let (x, y) = (v.vp.row(0), v.vp.row(1));
    let warp = Vec2::new(chop.x * x.x + chop.y * x.z, chop.x * y.x + chop.y * y.z);
    let lookup = (p * Vec2::new(0.5, -0.5)
        + 0.5
        + warp * Vec2::new(0.079, 0.134) * steady
        + Vec2::new(0., s.crest * 0.009 * (1. - aerial)))
    .clamp(Vec2::splat(0.002), Vec2::splat(0.998));
    let part = if v.size[0] > 2000 { 3 } else { 2 };
    let dim = Vec2::from(v.size.map(|n| n.div_ceil(part) as f32));
    let smudge = Vec2::new(0.0005, 0.0018 + 0.0017 * broad);
    std::array::from_fn(|i| {
        let tap = (lookup + smudge * [0., 1., -1.][i / 4]) * dim - 0.5;
        let k = tap.floor() + Vec2::new((i % 2) as f32, (i / 2 % 2) as f32);
        [k, k - (k / dim).floor() * dim].map(|k| ((k + 0.5) / dim * 2. - 1.) * Vec2::new(1., -1.))
    })
}
/// All ripples at one extreme, `k` of 0..8. Half take the swell of this very time, half
/// the largest that `the_swell_of_any_time_stays_within_its_bounds` allows for.
fn extreme(s: &Sea, k: usize) -> (Sea, Vec2, f32, f32) {
    let sign = |bit: usize| if k & bit == 0 { 1. } else { -1. };
    let g = Vec2::new(sign(1), sign(2));
    let (crest, normal) = if k & 4 == 0 {
        (s.crest, s.normal)
    } else {
        let h = if g.x == g.y { 2.41 } else { -1.9 };
        (h * s.fade, Vec2::new(0.3, 0.17) * g * s.fade)
    };
    let fetch = if k % 3 == 0 { 0. } else { 1. };
    (Sea { crest, normal, ..*s }, g, if k % 4 == 3 { 0. } else { BROAD }, fetch)
}
/// A small box around the point that this texel's ray reaches at `past` times the
/// distance of the sea plane beyond it. None above the horizon.
fn box_on(shot: &Shot, texel: Vec2, past: f32) -> Option<[f32; 6]> {
    let d = shot.ray(texel);
    if d.y > -2e-4 {
        return None;
    }
    let q = shot.eye + d * (shot.eye.y / -d.y * (1. + past));
    let (h, r) = (-q.y, 0.2 + 1e-4 * (q - shot.eye).length());
    Some([q.x - r, h - r, q.z - r, q.x + r, h + r, q.z + r])
}

/// The filter's view of a ground that is drawn from its 16 m posts.
fn cover(ground: Ground) -> Cover {
    const P: usize = SIZE + 1;
    let (mut wet, mut peak) = (vec![0u32; P * P], vec![0.; SIZE * SIZE]);
    for j in 0..SIZE {
        let mut row = 0;
        for i in 0..SIZE {
            let (mut low, mut high) = (f32::INFINITY, f32::NEG_INFINITY);
            for k in 0..9 {
                let h = ground((2 * i + k % 3) as f32 * 16. - HALF, (2 * j + k / 3) as f32 * 16. - HALF);
                (low, high) = (low.min(h), high.max(h));
            }
            row += u32::from(low <= 5.);
            peak[j * SIZE + i] = high;
            wet[(j + 1) * P + i + 1] = wet[j * P + i + 1] + row;
        }
    }
    Cover { wet, peak, crest: |_, _| f32::NEG_INFINITY, around: Cell::new(NOWHERE) }
}
/// Height of triangles over posts `s` apart, split as the terrain is.
fn drawn(post: impl Fn(f32, f32) -> f32, s: f32, x: f32, z: f32) -> f32 {
    let (i, j) = ((x / s).floor() * s, (z / s).floor() * s);
    let (u, v) = ((x - i) / s, (z - j) / s);
    let (b, c) = (post(i + s, j), post(i, j + s));
    if u + v <= 1. {
        let a = post(i, j);
        a + u * (b - a) + v * (c - a)
    } else {
        let d = post(i + s, j + s);
        d + (1. - u) * (c - d) + (1. - v) * (b - d)
    }
}

/// Posts of the synthetic coasts.
const COASTS: [(&str, fn(f32, f32) -> f32); 5] = [
    ("open sea", |_, _| -30.),
    // 1 : 50, so that metres of water are a few centimetres deep.
    ("beach", |x, z| ((x + 0.3 * z - 350.) / 50.).clamp(-20., 9.)),
    // A thin ridge before a second bay, and land behind that.
    ("ridge", |_, z| match -z {
        d if d < 500. => -15.,
        d if d < 620. => 160. * (1. - (d - 560.).abs() / 60.) - 10.,
        d if d < 1800. => -12.,
        _ => 40.,
    }),
    // One post from deep water to 30 m, with coves of 48 m.
    ("cliff", |x, z| if z < -240. && (x / 240.).rem_euclid(1.) > 0.2 { 30. } else { -20. }),
    ("channel", |x, z| if (z + 700.).abs() < 40. || x > 2500. { -8. } else { 7. }),
];
const SIZES: [[u32; 2]; 3] = [[1536, 1081], [2853, 2007], [900, 1400]];
const STEPS: usize = 40;

/// `u` runs from 0 to 1. The comment names what the path crosses.
const PATHS: [(&str, fn(f32) -> Pose); 10] = [
    // 16 m above the sea, and 12 m above low land.
    ("height", |u| pose(102., 14. + 26. * u * u, 47., 0., 3., 0., 39.)),
    // Every distance threshold of sea_fs, at every steepness.
    ("climb", |u| pose(102., 20. * 75f32.powf(u), 47., 10., 8. + 20. * u, 0., 39.)),
    // The horizon leaves the picture. v.y passes 0.14 and 0.42.
    ("pitch", |u| pose(102., 240., 47., 0., -8. + 83. * u, 4., 39.)),
    ("yaw", |u| pose(102., 90., 47., 360. * u, 9., -7., 39.)),
    // Screen edges and corners turn through the horizon.
    ("roll", |u| pose(102., 240., 47., 5., 14., 360. * u, 39.)),
    // The near plane outgrows the ball that is clear of land.
    ("zoom", |u| pose(102., 432., 47., -5., 10., 0., 6. + 134. * u)),
    // Over the shore and on, 60 m a step.
    ("shore", |u| pose(102. + 300. * u, 230., 47. - 2400. * u, 0., 6., 12., 39.)),
    // Grazing.
    ("skim", |u| pose(102., 22., 47. - 400. * u, 0., 1.5, 0., 39.)),
    // The end of the examined square, 12288 m from the middle.
    ("border", |u| pose(11_000. + 1400. * u, 300., 47., 90., 4., 0., 39.)),
    // 16 km and the horizon.
    ("far sea", |u| pose(102., 17. + 60. * u, 47., 30., 0.4, 2., 20.)),
];
fn pose(x: f32, y: f32, z: f32, yaw: f32, pitch: f32, roll: f32, fov: f32) -> Pose {
    Pose { eye: Vec3::new(x, y, z), yaw, pitch, roll, fov }
}

/// Distances where a term of sea_vs, sea_fs or the filter begins or ends.
const RANGES: [f32; 19] = [
    16., 30., 55., 90., 154., 190., 430., 563., 690., 760., 1008., 1100., 1200., 2300., 5200.,
    8400., 12_288., 16_000., 30_000.,
];

/// Pixels just before and behind every place that decides something.
fn aims(shot: &Shot, w: &Window, ground: Ground) -> Vec<Vec2> {
    let mut out = Vec::new();
    let wide = shot.lens.length().atan();
    let along = |k: f32, r: f32| {
        let (s, c) = (k * wide).sin_cos();
        shot.eye + (shot.heading * c + shot.side * s) * r - Vec3::Y * shot.eye.y
    };
    // v.y = 0.14 and 0.42 as distances.
    let steep = [0.14f32, 0.42].map(|v| shot.eye.y * (1. / (v * v) - 1.).sqrt());
    for k in [-0.9, -0.4, 0., 0.45, 0.95] {
        for r in RANGES.into_iter().chain(steep) {
            out.extend([0.997f32, 1.003].iter().filter_map(|n| shot.project(along(k, r * n))));
        }
        // The first shores on this bearing.
        let (mut r, mut found) = (30f32, 0);
        let mut was: Option<bool> = None;
        while r < 9000. && found < 3 {
            let q = along(k, r);
            let dry = ground(q.x, q.z) > 0.;
            if was.is_some_and(|w| w != dry) {
                found += 1;
                out.extend([0.96f32, 0.985, 1.].iter().filter_map(|n| shot.project(along(k, r * n))));
            }
            was = Some(dry);
            r *= 1.03;
        }
    }
    for n in 0..9 {
        let u = n as f32 / 4. * 0.9998 - 0.9998;
        out.extend([
            Vec2::new(u, 0.9998),
            Vec2::new(u, -0.9998),
            Vec2::new(0.9998, u),
            Vec2::new(-0.9998, u),
        ]);
    }
    // Between two rows, the last one included.
    for row in w.rows[..w.len].iter().step_by(7).chain(w.rows[..w.len].last()) {
        for t in [row.t[0] + 1e-5, row.t[1] - 1e-5] {
            let p = shot.pixel(Vec2::new(0.1 * w.root.x, t));
            if p.abs().max_element() < 1. {
                out.push(p);
            }
        }
    }
    out
}

const ZONES: [(&str, f32); 5] =
    [("near", 150.), ("swell", 1100.), ("middle", 5200.), ("far", 16_000.), ("horizon", f32::INFINITY)];
#[derive(Default, Debug)]
struct Tally {
    frames: usize,
    refused: usize,
    pixels: usize,
    boxes: usize,
    left_out: usize,
    /// Texels, and the largest share of the reach that one used, for each of ZONES.
    zones: [(usize, f32); 5],
}
/// The first violation in this frame, if any.
fn examine(shot: &Shot, c: &Cover, ground: Ground, t: f32, fault: Fault, n: &mut Tally) -> Result<(), String> {
    n.frames += 1;
    // What the cover remembers about the last eye must not change the answer.
    let kept = c.above(shot.eye);
    c.around.set(NOWHERE);
    if kept != c.above(shot.eye) {
        return Err("above: an answer outlived its place".into());
    }
    let Some(mut w) = Window::with(c, &shot.view, false, fault) else {
        n.refused += 1;
        return Ok(());
    };
    for p in [Vec2::X, Vec2::Y, Vec2::ONE] {
        let (a, b) = (w.turn[0] * p.x + w.turn[1] * p.y, shot.plane(p));
        if (a - b).abs().max_element() > 1e-4 * (1. + b.length()) {
            return Err(format!("frame: {p} is at {b}, not at {a}"));
        }
    }
    // Houses that nobody attacks, to see that the filter does leave something out.
    for i in 0..12 {
        let q = shot.eye + shot.heading * (300. * 1.35f32.powi(i)) + shot.side * (i % 3 - 1) as f32 * 90.;
        n.left_out += usize::from(w.unread(&[q.x, 6., q.z, q.x + 30., 40., q.z + 30.]));
    }
    let snap = SNAP * 2. / Vec2::from(shot.view.size.map(|v| v as f32));
    for (i, p) in aims(shot, &w, ground).into_iter().enumerate() {
        // The pixel at `p` shows the sea that belongs `snap` beside it.
        let seen = p + snap * [Vec2::ONE, Vec2::NEG_ONE, Vec2::new(1., -1.), Vec2::new(-1., 1.)][i % 4];
        let Some(s) = sea(shot, seen, ground, t) else {
            continue;
        };
        n.pixels += 1;
        let at = shot.plane(seen);
        let Some(row) = w.rows[..w.len].iter().find(|r| at.y <= r.t[1] + 1e-6).copied() else {
            return Err(format!("reach: sea {} is in no row", s.at));
        };
        if at.y < row.t[0] - 1e-5 || s.at.y.abs() > row.wave {
            return Err(format!("reach: sea {} does not fit its row {:?}", s.at, row.t));
        }
        let zone = ZONES.iter().position(|z| s.dist < z.1).unwrap_or(4);
        for k in 0..8 {
            let (e, g, broad, fetch) = extreme(&s, k);
            let all = taps(&shot.view, p, &e, g, broad, fetch);
            for [tap, texel] in all {
                let share = ((shot.plane(tap) - at).abs() / row.reach.max(Vec2::splat(1e-9))).max_element();
                n.zones[zone].0 += 1;
                n.zones[zone].1 = n.zones[zone].1.max(share);
                if share > 1. {
                    return Err(format!("reach: pixel {p}, sea {}, texel {tap} uses {share}", s.at));
                }
                let deep = (Vec2::ONE - texel.abs()) * (tap - texel).abs().min(Vec2::ONE);
                if (deep - w.over).max_element() > 1e-5 {
                    return Err(format!("over: pixel {p}, texel {tap} comes back at {texel}"));
                }
            }
            // Two of the eight are followed on to a box.
            if (i + k) % 4 != 0 {
                continue;
            }
            let texel = all[(5 * i + k) % 12][1];
            if let Some(b) = box_on(shot, texel, [0.02, 0.4, 3.][(i + k / 4) % 3]) {
                n.boxes += 1;
                if w.unread(&b) {
                    return Err(format!("kept: pixel {p}, sea {}, texel {texel}, box {b:?}", s.at));
                }
            }
        }
    }
    Ok(())
}

/// Every path over every coast. Stops at the first violation.
fn sweep(fault: Fault) -> (Vec<(&'static str, Tally)>, Option<String>) {
    let covers = COASTS.map(|(_, post)| cover(&post));
    let mut out = Vec::new();
    for (path, at) in PATHS {
        let mut n = Tally::default();
        for (i, ((coast, post), c)) in COASTS.into_iter().zip(&covers).enumerate() {
            let ground = |x: f32, z: f32| drawn(post, 16., x, z);
            for k in 0..=STEPS {
                let pose = at(k as f32 / STEPS as f32);
                let size = SIZES[(i + k) % 3];
                // The sea moves on between two frames as well.
                let t = 17.3 * (k + 50 * i) as f32;
                if let Err(e) = examine(&Shot::new(pose, size), c, &ground, t, fault, &mut n) {
                    let Pose { eye, yaw, pitch, roll, fov } = pose;
                    let e = format!("{path}/{coast} step {k}, eye {eye}, yaw {yaw}, pitch {pitch}, roll {roll}, fov {fov}, {size:?}, t {t}: {e}");
                    out.push((path, n));
                    return (out, Some(e));
                }
            }
        }
        out.push((path, n));
    }
    (out, None)
}

#[test]
fn camera_sweeps_find_no_reader_of_a_page_left_out() {
    let (paths, wrong) = sweep(Fault::None);
    let mut zones = [(0, 0f32); 5];
    for (path, n) in &paths {
        eprintln!("{path}: {n:?}");
        for (a, b) in zones.iter_mut().zip(n.zones) {
            *a = (a.0 + b.0, a.1.max(b.1));
        }
    }
    for ((name, _), (n, worst)) in ZONES.iter().zip(zones) {
        eprintln!("{name}: {n} texels, the farthest uses {worst:.3} of its reach");
    }
    assert_eq!(wrong, None);
    // Without these the lines above have shown nothing.
    assert!(zones.iter().all(|z| z.0 > 1000), "a zone was not reached: {zones:?}");
    assert!(zones.iter().any(|z| z.1 > 0.5), "the bounds are too wide to test: {zones:?}");
    for (path, n) in &paths {
        assert!(n.frames == COASTS.len() * (STEPS + 1) && n.boxes > 500, "{path} {n:?}");
        assert!(n.frames > n.refused && n.left_out > 0, "{path} {n:?}");
        if matches!(*path, "height" | "zoom" | "border") {
            assert!(n.refused > 0, "{path} never left the examined range");
        }
    }
}

#[test]
fn the_sweeps_find_every_broken_bound() {
    for fault in [Fault::Land, Fault::Ripple, Fault::Pad, Fault::Wrap, Fault::Roll, Fault::Calm] {
        let wrong = sweep(fault).1;
        eprintln!("{fault:?}: {wrong:?}");
        assert!(wrong.is_some(), "{fault:?} went unnoticed");
    }
}

/// The bounds that `chop` and `CREST` take for all times, over an hour of real swell.
#[test]
fn the_swell_of_any_time_stays_within_its_bounds() {
    let mut most = [0f32; 3];
    // Steps without a common period, so that no phase is preferred.
    for i in 0..400_000 {
        let part = |k: f64| (f64::from(i) * k).fract() as f32;
        let (x, z) = (part(0.754_877_666) - 0.5, part(0.569_840_291) - 0.5);
        let h = swell(x * 24_000., z * 24_000., part(0.324_717_957) * 3600.);
        most = std::array::from_fn(|i| most[i].max(h[i].abs()));
    }
    eprintln!("largest height and slopes {most:?}");
    assert!(most[0] <= CREST && most[1] <= 0.41 && most[2] <= 0.23, "{most:?}");
    assert!(most[0] > 1.5 && most[1] > 0.15, "the swell went flat: {most:?}");
}

/// Flights over the shipped map: past the two reference views, and off its shores. The
/// sea counts as drawn where any level of the terrain lies below it, near or far.
#[test]
fn flights_along_the_shipped_coast_find_no_reader_either() {
    use sky_world::relief;
    let c = Cover::banks(relief::grid()).unwrap();
    let ground = |x: f32, z: f32| {
        // Past the survey there is only sea.
        if x.abs().max(z.abs()) > 24_000. {
            return -30.;
        }
        (relief::surface(x.into(), z.into()) as f32)
            .min(drawn(relief::post, 16., x, z))
            .min(drawn(relief::post, 32., x, z))
    };
    let mut starts =
        vec![Vec3::new(304.84, 918.59, -5464.04), Vec3::new(1683.43, 432.24, -2041.72)];
    for j in 0..12 {
        let z = -8240. + 1504. * j as f32;
        let mut found = 0;
        for i in 0..1125 {
            let x = -9000. + 16. * i as f32;
            let dry = |x: f32| relief::coarse(x.into(), z.into()) > 0.;
            if found < 2 && dry(x) != dry(x + 16.) {
                found += 1;
                starts.push(Vec3::new(x, [24., 60., 240.][starts.len() % 3], z));
            }
        }
    }
    let mut n = Tally::default();
    for (i, start) in starts.iter().enumerate() {
        for k in 0..12 {
            let yaw = 30. * k as f32 + 11. * i as f32;
            let (s, co) = yaw.to_radians().sin_cos();
            let pose = Pose {
                eye: *start + Vec3::new(s, 0., -co) * (60. * k as f32),
                yaw,
                pitch: [2., 8., 20., 40.][k % 4],
                roll: [0., 0., 30., -60., 170.][(i + k) % 5],
                fov: [39., 39., 12., 75.][(i + k / 4) % 4],
            };
            let t = 31.7 * (12 * i + k) as f32;
            if let Err(e) = examine(&Shot::new(pose, SIZES[k % 3]), &c, &ground, t, Fault::None, &mut n) {
                panic!("start {i} step {k}, eye {}, yaw {yaw}, pitch {}, roll {}, fov {}, t {t}: {e}", pose.eye, pose.pitch, pose.roll, pose.fov);
            }
        }
    }
    eprintln!("{} starts, {n:?}", starts.len());
    assert!(starts.len() > 6 && n.frames > n.refused && n.boxes > 1000 && n.left_out > 0);
}

#[test]
fn outside_the_examined_range_everything_is_drawn() {
    let c = cover(&|_, _| -30.);
    let ok = |p: Pose, size| Window::new(&c, &Shot::new(p, size).view, false).is_some();
    let base = pose(102., 432., 47., 20., 15., 10., 39.);
    assert!(ok(base, SIZES[0]));
    // A mirror too small for the texel bounds.
    assert!(!ok(base, [600, 400]));
    for (y, want) in [(15.9, false), (16.1, true)] {
        assert_eq!(ok(Pose { eye: Vec3::new(102., y, 47.), ..base }, SIZES[0]), want, "{y} m");
    }
    for (x, want) in [(HALF - 68., true), (HALF - 64., false)] {
        assert_eq!(ok(Pose { eye: Vec3::new(x, 432., 47.), ..base }, SIZES[0]), want, "x {x}");
    }
    // The corners of the near plane are 1.74 and 2.12 m from the eye. 1.9 m are clear.
    for (fov, want) in [(120., true), (130., false)] {
        assert_eq!(ok(Pose { fov, ..base }, SIZES[0]), want, "{fov} degrees");
    }
    // The mirror of another zoom.
    let mut v = Shot::new(base, SIZES[0]).view;
    v.reflected = Shot::new(Pose { fov: 38., ..base }, SIZES[0]).view.reflected;
    assert!(Window::new(&c, &v, false).is_none());
}

#[test]
fn another_sea_shader_or_multisampling_switches_it_off() {
    let scene = super::super::scene_source();
    assert_eq!(broken(&scene, 1), None);
    assert!(broken(&scene, 4).is_some());
    for (old, new) in [
        ("*vec2f(.079,.134)*steady", "*vec2f(.179,.134)*steady"),
        ("(2.49/1.11)", "(3.49/1.11)"),
        ("s.local.z*.009*(1.-aerial)", "s.local.z*.029*(1.-aerial)"),
        ("smoothstep(690.,1008.,dist)", "smoothstep(690.,2008.,dist)"),
        ("vec2f(.0005,.0018+.0017*broad)", "vec2f(.0005,.0118+.0017*broad)"),
        // A part that the filter takes for fixed begins to move.
        ("}else if v.part==6.{", "}else if v.part==6.||v.part==7.{"),
    ] {
        assert_eq!(scene.matches(old).count(), 1, "{old}");
        assert!(broken(&scene.replace(old, new), 1).is_some(), "{old}");
    }
    let more = format!("{scene}\nfn extra()->vec4f{{return textureSampleLevel(reflected,repeat_samp,vec2f(0.),0.);}}");
    assert!(broken(&more, 1).is_some());
}

/// Step 2 of the argument needs terrain without gaps. Tiles of 1024 m are drawn from one
/// of two meshes, by distance. Both must have the same edges along their common borders.
#[test]
fn near_and_far_terrain_share_every_border_edge() {
    use crate::world;
    use std::collections::BTreeSet;
    let bake = TimeOfDay::Dusk.bake();
    let (far, _) = world::terrain_for(bake);
    let mut all = 0;
    // City lakes and harbour, west shore, airport quay, mountain lakes.
    for (col, row) in [(0, -2), (2, -3), (1, -1), (1, 6), (-7, 3), (8, -8)] {
        let id = (row + 24) as usize * world::SIDE + (col + 24) as usize;
        let near = world::detailed_for(id, bake);
        let tile = far.tiles.iter().find(|t| t.id == id).expect("tile is drawn far away");
        let (x, z) = (col as f32 * 1024., row as f32 * 1024.);
        let edges = |m: &Mesh, ix: &[u32]| {
            let mut out = BTreeSet::new();
            for t in ix.chunks_exact(3) {
                for i in 0..3 {
                    let [a, b] = [t[i], t[(i + 1) % 3]].map(|k| m.vertices[k as usize].p);
                    let on = |axis: usize, v: f32| a[axis] == v && b[axis] == v;
                    // The near mesh leaves out cells that are deep under water.
                    if (on(0, x) || on(0, x + 1024.) || on(2, z) || on(2, z + 1024.)) && a[1].max(b[1]) > 0. {
                        let mut e = [a, b].map(|p| p.map(|v| (v + 0.).to_bits()));
                        e.sort_unstable();
                        out.insert(e);
                    }
                }
            }
            out
        };
        let a = edges(&near, &near.indices[..near.cut as usize]);
        let b = edges(&far, &far.indices[tile.far.start as usize..tile.far.end as usize]);
        assert!(a == b, "{col} {row}: {} edges near, {} far, {} shared", a.len(), b.len(), a.intersection(&b).count());
        all += a.len();
    }
    eprintln!("{all} border edges");
    assert!(all > 200);
}
