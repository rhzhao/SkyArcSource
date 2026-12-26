//! Visible condensation for Arc 07 and Arc 49. The envelope and timing follow the Web
//! game's vapour.js / mistPulse.js, evaluated once per physics sample.
use crate::session::{attitude, point, Sample, Session};
use glam::Vec3;
use sky_sim::Frame;
use std::sync::OnceLock;
fn ramp(a: f32, b: f32, x: f32) -> f32 {
    let k = ((x - a) / (b - a)).clamp(0., 1.);
    k * k * (3. - 2. * k)
}
pub fn seed() -> &'static [u8] {
    static TABLE: OnceLock<Vec<u8>> = OnceLock::new();
    TABLE.get_or_init(|| {
        let mut rng = 723899_u32;
        (0..65536)
            .map(|_| {
                rng = rng.wrapping_mul(1664525).wrapping_add(1013904223);
                (rng >> 24) as u8
            })
            .collect()
    })
}
// Match common.wgsl's repeat addressing, including the second noise channel.
pub(crate) fn noise(p: Vec3) -> f32 {
    let table = seed();
    let i = p.floor();
    let f = p - i;
    let t = f * f * (3. - 2. * f);
    let x = i.x as i32 + 37 * i.z as i32;
    let y = i.y as i32 + 17 * i.z as i32;
    let at = |dx: i32, dy: i32| {
        table[(((y + dy) & 255) * 256 + ((x + dx) & 255)) as usize] as f32 / 255.
    };
    let row = |x, y| at(x, y) * (1. - t.x) + at(x + 1, y) * t.x;
    let plane = |x, y| row(x, y) * (1. - t.y) + row(x, y + 1) * t.y;
    plane(0, 0) * (1. - t.z) + plane(37, 17) * t.z
}
pub(crate) fn cloud(p: Vec3, t: f32) -> f32 {
    if p.y <= 1660. || p.y >= 3760. {
        return 0.;
    }
    let q = (p + Vec3::new(9.6 + (p.y - 2560.) * 0.0017, 0.25, -3.2) * t)
        * Vec3::new(0.00037, 0.00064, 0.00037)
        + Vec3::new(0., 42., 3.81);
    let b = noise(q * 10.1 - Vec3::Y * t * 0.009);
    let curl = noise(q * 23. + b);
    let h = (p.y - 1660.) / 2100.;
    let mass = 0.59 * noise(q) + 0.26 * noise(q * 2.16) + 0.125 * noise(q * 4.48);
    let d = mass + 0.085 * b + 0.051 * curl + 0.027 * noise(q * 53. - curl)
        - 0.576
        - 0.285 * ((p.y - 2660.) / 958.).powi(2);
    (d * 7.8).clamp(0., 1.) * ramp(0., 0.21, h) * (1. - ramp(0.69, 1., h))
}
#[derive(Default, Clone, Copy, Debug)]
pub struct Mist {
    pub strength: f32,
    pub shed: f32,
    pub breakup: f32,
    pub phase: f32,
    pub wing: f32,
    pub tip: f32,
    pub root: f32,
    pub wet: f32,
    pub seq: u32,
    pub distance: f32,
}
#[derive(Default)]
pub struct Pulse {
    last: Option<(f32, f32, Vec3)>,
    held: bool,
    wet_entry: bool,
    exit: Option<f32>,
    humidity: f32,
    start: f32,
    duration: f32,
    sample: Mist,
}
// A visual weather field, not a thermodynamic measurement. Coastal fog
// remains possible below cloud base. Inland dry pockets disperse the mist.
fn ambient_wetness(p: Vec3, weather: u8, water: f32) -> f32 {
    let field = noise(p * Vec3::new(0.00038, 0.00016, 0.00038));
    let dry = ramp(0.24, 0.77, field) * ramp(1100., 4200., p.x.abs());
    let clear = 0.79 - 0.60 * dry;
    let ambient = clear + (0.90 - clear) * (0.48 * weather.min(2) as f32);
    ambient + (1. - ambient) * water
}

impl Pulse {
    pub fn step(&mut self, f: &Frame, weather: u8) -> Mist {
        let p = point(f);
        let time = f.tick as f32 / 120.;
        if f.state[27] > 0.5 {
            *self = Self::default();
            return self.sample;
        }
        let mach = f.state[16];
        let a = f.state[18].abs();
        let slip = f.state[19].abs();
        let load = f.state[17].abs();
        let speed = f.extra[6] as f32;
        let (dt, before, dist) = self
            .last
            .map_or((0., mach, 0.), |(t, m, v)| (time - t, m, p.distance(v)));
        let water = cloud(p, time);
        let humidity = ambient_wetness(p, weather, water);
        let wet = ramp(0.24, 0.93, humidity);
        let attached = wet
            * ramp(42., 98., speed)
            * (1. - ramp(0.53, 1.38, a))
            * (1. - ramp(0.25, 1.25, slip));
        let cone = attached * ramp(0.88, 0.982, mach) * (1. - ramp(1.018, 1.116, mach));
        let edge = if mach >= before { 0.989 } else { 1.009 };
        let crossed =
            dt > 0. && ((before < edge && mach >= edge) || (before > edge && mach <= edge));
        if !(0.955..=1.044).contains(&mach) {
            self.held = false
        }
        if humidity < 0.38 {
            self.wet_entry = true
        }
        if humidity < 0.91 && self.humidity >= 0.91 {
            self.exit = Some(time)
        }
        let bank = humidity >= 0.91
            && self.humidity < 0.91
            && (self.wet_entry || time - self.exit.unwrap_or(-1.) > 0.65);
        let event = (!self.held && (crossed || (dt == 0. && (mach - 1.).abs() < 0.01)))
            || (bank && (mach - 1.).abs() < 0.017);
        let s = &mut self.sample;
        if event && cone > 0.15 && (s.seq == 0 || time - self.start > 1.7) {
            self.start = time
                - if crossed {
                    dt * ((mach - edge) / (mach - before)).abs().min(1.)
                } else {
                    0.
                };
            s.seq += 1;
            self.held = true;
            let seed = p.dot(Vec3::new(0.00461, 0.00173, 0.00267)) + s.seq as f32 * 2.414;
            s.phase = seed % std::f32::consts::TAU;
            self.duration = 1.28 + 0.22 * (humidity - 0.79) + 0.075 * seed.sin()
                - 0.33 * ramp(0.03, 0.11, (mach - before).abs() / dt.max(1e-6));
        }
        if bank {
            self.wet_entry = false
        }
        self.humidity = humidity;
        self.last = Some((time, mach, p));
        let age = if s.seq == 0 {
            0.
        } else {
            (time - self.start) / self.duration
        };
        s.breakup = ramp(0.39, 0.98, age);
        s.strength = cone * ramp(0.015, 0.252, age) * (1. - s.breakup);
        s.shed = cone * ramp(0.21, 0.59, age) * (1. - ramp(0.65, 1.07, age));
        s.wing = attached
            * ramp(1.33, 5.1, load)
                .max(ramp(0.069, 0.247, a))
                .max(0.39 * water);
        let flow =
            ramp(39., 100., speed) * (1. - ramp(0.65, 1.42, a)) * (1. - ramp(0.28, 1.3, slip));
        let humid = flow * ramp(0.28, 0.87, humidity);
        s.wet = flow * ramp(0.005, 0.83, water);
        s.tip = s
            .wet
            .max(humid * ramp(0.048, 0.22, a).max(ramp(1.12, 4.8, load)));
        s.root = (0.58 * s.wet).max(humid * ramp(0.085, 0.29, a).max(ramp(2.25, 6., load)));
        s.distance += dist;
        *s
    }
}

// Every segment records both ends in world space. The foil can rotate away
// from old condensation; neither camera nor render FPS moves any old point.
pub const CAP: usize = 301 * 10;
pub fn segments(session: &Session, s: Sample) -> Vec<[f32; 12]> {
    let now = session.mist.back().unwrap().distance;
    let mut out = Vec::new();
    if session
        .mist
        .iter()
        .rev()
        .take(200)
        .all(|m| m.tip.max(m.shed).max(m.root) < 0.002)
    {
        return out;
    }
    let mut prev = [None; 10];
    for (idx, (f, m)) in session.frames.iter().zip(&session.mist).rev().enumerate() {
        let age = (s.time - f.tick as f32 / 120.).max(0.);
        let d = (now - m.distance).max(0.);
        if age > 1.65 || d > 171. || f.state[27] > 0.5 {
            break;
        }
        let lift = (f.state[17] * 0.9).tanh();
        let q = if idx == 0 { s.q } else { attitude(f) };
        let origin = if idx == 0 { Vec3::ZERO } else { point(f) - s.p };
        for (j, last) in prev.iter_mut().enumerate() {
            let side = if j % 2 == 0 { -1. } else { 1. };
            let lane = j / 2;
            let (limit, intensity, width, life) = match lane {
                0 => (
                    168.,
                    m.tip * 0.63,
                    0.12 + 0.008 * d + 0.2 * m.wet,
                    0.68 + 0.97 * m.wet,
                ),
                1 => (
                    120.,
                    m.tip * 0.38,
                    0.12 + 0.009 * d + 0.23 * m.wet,
                    0.68 + 0.97 * m.wet,
                ),
                2 => (
                    34.,
                    m.root
                        * (0.26 + 0.37 * m.wing)
                        * (0.74 + 0.26 * (m.distance * 0.43 + side).sin()),
                    0.18 + 0.039 * d,
                    0.26,
                ),
                _ => (97., m.shed * 0.27, 0.68 + 0.022 * d, 0.51),
            };
            if d > limit {
                continue;
            }
            let fade = (1. - ramp(0.05 * limit, limit, d)) * (1. - ramp(0.24 * life, life, age));
            let phase = if lane == 2 { 0.68 * d } else { 0.37 * d }
                + age * 3.1
                + 0.36 * (m.distance * 0.117 + side * 0.67).sin()
                + 0.14 * (m.distance * 0.61).sin();
            let radius = match lane {
                0 => 0.19 + 0.23 * m.wet,
                1 => 0.73 + 0.89 * m.wet,
                2 => 0.26 + 0.88 * m.wing * ramp(3., 18., d),
                _ => 0.26,
            } * ramp(0., if lane == 2 { 6. } else { 16. }, d);
            let (x, y, z) = match lane {
                2 => (
                    (2.081)
                        + (0.84 + 1.3 * m.wing) * (1. - (-d * 0.18).exp()),
                    0.107 + 0.28 * lift * ramp(0., 5., d),
                    -3.405,
                ),
                3 | 4 => {
                    let a = if lane == 3 { 0.38 } else { -0.76 }
                        + 0.19 * (m.phase + 0.088 * m.distance + side).sin();
                    let r = 6.3 + 1.9 * m.breakup + 0.016 * d;
                    (r * a.cos(), r * a.sin() * 0.76, 6.7)
                }
                _ => (
                    (7.38) - 0.88 * (1. - (-d * 0.042).exp()),
                    (-0.25) - lift * (age * 1.7 + 0.012 * d),
                    3.49,
                ),
            };
            let mut pos = origin
                + q * Vec3::new(
                    side * (x + radius * phase.cos()),
                    y + lift * radius * phase.sin(),
                    z,
                );
            pos.x += age * (0.68 + 0.42 * (0.14 * m.distance + side).sin());
            pos.y += age * 0.33 * (0.085 * m.distance - 0.4 * side).cos();
            let alpha = intensity * fade;
            if let Some((a, w, k, dist)) = *last {
                if alpha + k > 0.003 && pos.distance_squared(a) > 0.0001 {
                    out.push([
                        a.x, a.y, a.z, w, pos.x, pos.y, pos.z, width, k, alpha, dist, m.distance,
                    ]);
                }
            }
            *last = Some((pos, width, alpha, m.distance));
        }
    }
    out
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn inland_dry_air_and_clouds_separate() {
        let dry = (5..20)
            .map(|i| Vec3::new(i as f32 * 1000., 500., 1500.))
            .map(|p| ambient_wetness(p, 0, 0.))
            .fold(1f32, f32::min);
        assert!(dry < 0.38);
        let p = Vec3::new(6500., 500., 1500.);
        assert!(ambient_wetness(p, 2, 0.) > ambient_wetness(p, 0, 0.));
        assert_eq!(ambient_wetness(p, 0, 1.), 1.);
    }
    #[test]
    fn crossing_and_sustained_mach_are_distinct() {
        let mut s = Session::new(11, false);
        s.seek(250);
        let m = *s.mist.back().unwrap();
        assert!(m.strength > 0.84);
        let mut pulse = Pulse::default();
        for f in &s.frames {
            pulse.step(f, 0);
        }
        let mut f = s.frames.pop_back().unwrap();
        f.state[16] = 1.;
        for i in 0..400 {
            f.tick += 1;
            f.state[16] = if i % 2 == 0 { 1.012 } else { 0.987 };
            let z = pulse.step(&f, 0);
            assert_eq!(z.seq, 1);
            if i > 150 {
                assert_eq!(z.strength + z.shed, 0.);
            }
        }
        for v in [1.08, 1.02, 1.008] {
            f.tick += 1;
            f.state[16] = v;
            pulse.step(&f, 0);
        }
        assert_eq!(pulse.sample.seq, 2);
        f.tick += 1;
        f.state[27] = 1.;
        assert_eq!(pulse.step(&f, 0).seq, 0);
    }
    #[test]
    fn seek_pause_and_shed_are_deterministic() {
        let mut s = Session::new(11, false);
        s.seek(303);
        let m = *s.mist.back().unwrap();
        assert!(m.shed > 0.8 && m.strength < 0.6);
        let expected = segments(&s, s.sample());
        assert!(!expected.is_empty() && expected.len() <= CAP);
        s.seek(520);
        assert!(segments(&s, s.sample()).is_empty());
        s.seek(303);
        s.paused = true;
        s.update(std::time::Duration::from_millis(200), Default::default());
        assert_eq!(segments(&s, s.sample()), expected);
    }
    #[test]
    fn tips_attach_and_then_fade_after_release() {
        let mut s = Session::new(12, false);
        s.seek(260);
        let m = s.mist.back().unwrap();
        assert!(m.tip > 0.88 && m.wing > 0.83 && m.strength == 0.);
        let data = segments(&s, s.sample());
        assert!(!data.is_empty() && data.len() <= CAP);
        assert!(data.iter().flatten().all(|x| x.is_finite()));
        s.seek(620);
        assert!(s.mist.back().unwrap().tip < 0.05);
        assert_eq!(s.frames.len(), s.mist.len());
    }
}
