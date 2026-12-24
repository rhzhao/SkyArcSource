//! Burning aircraft, crash and building blasts, standing fires.
//!
//! Everything except the smoke behind a moving wreck is a pure function of the
//! snapshot. Those trails need the path already flown, so a small per-thread
//! history advances once per snapshot time. Further views at the same time
//! (shadow, reflection) reuse it and see the same smoke.
//!
//! Smoke, dust and water colours are albedo. Glow colours are linear radiance.
use super::battle_fx::*;
use glam::{Vec3, Vec4};
use sky_battle::*;
use std::cell::RefCell;

/// Events stay in the snapshot for five seconds, so their visuals end before.
const EVENT_LIFE: f32 = 4.9;
/// Explosions up to this height above land or water are drawn here, others in flight_fx.
const GROUND_BAND: f32 = 6.;
/// Below this energy a hit is a gun round: sparks and a puff, no fireball.
const SMALL: f32 = 0.15;
const TRAIL_STEP: f32 = 0.08;
const TRAIL_LIFE: f32 = 13.;
/// Fires nearest to the eye drawn in full. The rest keep a thinner column.
const FULL_FIRES: usize = 24;

const SOOT: Vec3 = Vec3::new(0.032, 0.030, 0.029);
const GREY: Vec3 = Vec3::new(0.17, 0.17, 0.175);
const EARTH: Vec3 = Vec3::new(0.29, 0.235, 0.17);
const CONCRETE: Vec3 = Vec3::new(0.43, 0.41, 0.38);
const SPRAY: Vec3 = Vec3::new(0.74, 0.80, 0.84);

thread_local! {
    static TRAILS: RefCell<Trails> = RefCell::new(Trails::default());
}

/// Append this frame's fire visuals. Never clears `out`.
pub fn collect(s: &Snapshot, eye: Vec3, out: &mut Batch) {
    let first = out.sprites.len();
    let mut pen = Pen {
        out: &mut *out,
        eye,
    };
    TRAILS.with(|t| {
        let mut t = t.borrow_mut();
        t.update(s);
        t.draw(s, &mut pen);
    });
    for plane in s.planes.iter().filter(|p| p.status == Status::Falling) {
        flames_aft(&mut pen, wound(plane), plane.pose.v, 1., s.time, plane.id);
    }
    for part in s.debris.iter().filter(|d| d.age < 8.) {
        let gain = 0.5 * (1. - part.age / 8.);
        let id = part.owner * 8 + part.part as u32 + 100;
        flames_aft(&mut pen, part.pose.p, part.pose.v, gain, s.time, id);
    }
    fires(s, &mut pen);
    events(s, &mut pen);
    // Alpha blending needs far to near. Order against flight_fx is up to the renderer.
    out.sprites[first..].sort_by(|a, b| {
        b.p.distance_squared(eye)
            .total_cmp(&a.p.distance_squared(eye))
    });
}

// ---------------------------------------------------------------- drawing

struct Pen<'a> {
    out: &'a mut Batch,
    eye: Vec3,
}
impl Pen<'_> {
    fn puff(&mut self, p: Vec3, radius: f32, rgb: Vec3, alpha: f32, glow: bool) {
        // Thin out what the camera is about to enter, so that following a
        // falling aircraft through its own smoke does not blank the screen.
        let clear = smooth(0.35 * radius + 1., 1.1 * radius + 6., p.distance(self.eye));
        let alpha = (alpha * clear).min(1.);
        if alpha > 0.004 && radius > 0. && p.is_finite() {
            self.out.sprites.push(Sprite {
                p,
                radius,
                color: rgb.extend(alpha),
                glow,
            });
        }
    }
    fn line(&mut self, a: Vec3, b: Vec3, width: f32, rgb: Vec3, alpha: f32, glow: bool) {
        let clear = smooth(1., 8., a.distance(self.eye).min(b.distance(self.eye)));
        let alpha = (alpha * clear).min(1.);
        if alpha > 0.004 && a.is_finite() && b.is_finite() && a.distance_squared(b) > 1e-6 {
            self.out.lines.push(Streak {
                a,
                b,
                width,
                color: Vec4::new(rgb.x, rgb.y, rgb.z, alpha),
                glow,
            });
        }
    }
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
/// Repeatable 0..1 noise for one particle and channel.
fn rnd(seed: u32, i: u32, channel: u32) -> f32 {
    let mut h = seed
        .wrapping_add(i.wrapping_mul(0x9E37_79B9))
        .wrapping_add(channel.wrapping_mul(0x85EB_CA6B));
    h = (h ^ (h >> 16)).wrapping_mul(0x7FEB_352D);
    h = (h ^ (h >> 15)).wrapping_mul(0x846C_A68B);
    ((h ^ (h >> 16)) >> 8) as f32 / 16_777_216.
}
/// Repeatable vector with components in -1..1.
fn jitter(seed: u32, i: u32) -> Vec3 {
    Vec3::new(rnd(seed, i, 11), rnd(seed, i, 12), rnd(seed, i, 13)) * 2. - Vec3::ONE
}
/// Unit direction above the horizon.
fn dome(seed: u32, i: u32) -> Vec3 {
    let (sin, cos) = (rnd(seed, i, 21) * std::f32::consts::TAU).sin_cos();
    let y = 0.08 + 0.92 * rnd(seed, i, 22);
    let r = (1. - y * y).max(0.).sqrt();
    Vec3::new(cos * r, y, sin * r)
}
/// Flame colour from dull red (0) to yellow-white (1).
fn flame(heat: f32) -> Vec3 {
    let h = heat.clamp(0., 1.);
    let (red, orange, hot) = (
        Vec3::new(0.7, 0.09, 0.015),
        Vec3::new(2.2, 0.70, 0.11),
        Vec3::new(3.2, 2.0, 0.78),
    );
    if h < 0.5 {
        red.lerp(orange, h * 2.)
    } else {
        orange.lerp(hot, h * 2. - 1.)
    }
}

// ----------------------------------------------------------- moving wrecks

/// World position of the broken end, or the engine bay of a whole airframe.
fn wound(p: &Plane) -> Vec3 {
    let local = match p.lost {
        Part::Body => Vec3::new(0., 0.3, 4.),
        Part::Port => Vec3::new(-1.9, 0.1, 1.),
        Part::Starboard => Vec3::new(1.9, 0.1, 1.),
        Part::Tail => Vec3::new(0., 0.3, 5.5),
    };
    p.pose.p + p.pose.q * local
}

fn flames_aft(pen: &mut Pen, root: Vec3, v: Vec3, gain: f32, time: f32, id: u32) {
    // Air drags the fire backwards. On a stopped wreck it simply rises.
    let aft = (-v / 60.).clamp_length_max(1.);
    let aft = (aft + Vec3::Y * (1. - aft.length())).normalize_or(Vec3::Y);
    let size = 0.45 + 0.55 * gain;
    for i in 0..10 {
        let period = 0.16 + 0.12 * rnd(id, i, 1);
        let turn = time / period + rnd(id, i, 2);
        let u = turn.fract();
        let seed = id.wrapping_mul(977).wrapping_add(turn as u32);
        let p = root + aft * (15. * size * u) + jitter(seed, i) * size * (0.35 + 1.1 * u);
        pen.puff(
            p,
            size * (1.3 + 1.7 * u),
            flame(1. - 0.85 * u),
            0.62 * gain * (1. - u),
            true,
        );
    }
    let flicker = 0.8 + 0.2 * (time * 41. + id as f32).sin();
    pen.line(
        root,
        root + aft * 9. * size,
        2.2 * size,
        flame(0.7),
        0.5 * gain * flicker,
        true,
    );
    pen.puff(root, 6.5 * size, flame(0.45), 0.16 * gain * flicker, true);
}

#[derive(Clone, Copy)]
struct Sample {
    t: f32,
    p: Vec3,
    v: Vec3,
    /// 1 for an aircraft on fire, less for damage and small parts.
    smoke: f32,
    /// Not connected to the previous sample.
    cut: bool,
}
struct Trail {
    key: u32,
    samples: Vec<Sample>,
}
struct Trails {
    time: f32,
    /// Aircraft already seen in normal flight. Their smoke starts now, not earlier.
    seen: Vec<Id>,
    list: Vec<Trail>,
}
impl Default for Trails {
    fn default() -> Self {
        Self {
            time: f32::NEG_INFINITY,
            seen: vec![],
            list: vec![],
        }
    }
}
impl Trails {
    fn update(&mut self, s: &Snapshot) {
        if s.time == self.time {
            return;
        }
        // A restarted battle or a long jump has nothing to do with the old paths.
        if s.time < self.time || s.time - self.time > 3. {
            self.list.clear();
            self.seen.clear();
        }
        self.time = s.time;
        for p in &s.planes {
            let smoke = match p.status {
                Status::Falling => 1.,
                Status::Flying if p.hp < 0.5 => 0.3,
                _ => 0.,
            };
            if smoke > 0. {
                let since = if self.seen.contains(&p.id) {
                    s.time
                } else {
                    s.events
                        .iter()
                        .filter(|e| {
                            matches!(e.kind, EventKind::Breakup | EventKind::Destroyed)
                                && (e.target == p.id || e.source == p.id)
                        })
                        .map(|e| e.time)
                        .fold(f32::INFINITY, f32::min)
                };
                let since = if since.is_finite() {
                    since
                } else {
                    s.time - 4.
                };
                self.push(p.id * 8, s.time, wound(p), p.pose.v, smoke, since);
            }
            if p.status == Status::Flying && !self.seen.contains(&p.id) {
                self.seen.push(p.id);
            }
        }
        for d in &s.debris {
            let smoke = 0.55 * (1. - d.age / 12.);
            if smoke > 0. {
                let key = d.owner * 8 + 1 + d.part as u32;
                self.push(key, s.time, d.pose.p, d.pose.v, smoke, s.time - d.age);
            }
        }
        for t in &mut self.list {
            t.samples.retain(|x| s.time - x.t < TRAIL_LIFE + 1.);
        }
        self.list.retain(|t| !t.samples.is_empty());
    }

    fn push(&mut self, key: u32, t: f32, p: Vec3, v: Vec3, smoke: f32, since: f32) {
        let i = match self.list.iter().position(|x| x.key == key) {
            Some(i) => i,
            None => {
                // First seen already burning: estimate the last seconds as free fall.
                let mut samples = vec![];
                let n = ((t - since).clamp(0., 4.) / 0.1) as u32;
                for k in (1..=n).rev() {
                    let back = k as f32 * 0.1;
                    samples.push(Sample {
                        t: t - back,
                        p: p - v * back - Vec3::Y * (4.9 * back * back),
                        v: v + Vec3::Y * (9.8 * back),
                        smoke,
                        cut: k == n,
                    });
                }
                self.list.push(Trail { key, samples });
                self.list.len() - 1
            }
        };
        let samples = &mut self.list[i].samples;
        let mut cut = true;
        if let Some(last) = samples.last() {
            let dt = t - last.t;
            if dt < 0.05 {
                return;
            }
            let reach = v.length().max(last.v.length()) * dt * 1.5 + 30.;
            cut = p.distance(last.p) > reach;
        }
        samples.push(Sample {
            t,
            p,
            v,
            smoke,
            cut,
        });
    }

    fn draw(&self, s: &Snapshot, pen: &mut Pen) {
        for trail in &self.list {
            let mut previous: Option<Vec3> = None;
            for w in trail.samples.windows(2) {
                let (a, b) = (w[0], w[1]);
                if b.cut {
                    previous = None;
                    continue;
                }
                let dt = b.t - a.t;
                let (from, to) = (
                    (a.t / TRAIL_STEP).ceil() as i32,
                    (b.t / TRAIL_STEP).ceil() as i32,
                );
                for k in from..to {
                    // Emission times are fixed multiples, so a puff keeps its identity.
                    let born = k as f32 * TRAIL_STEP;
                    let u = ((born - a.t) / dt).clamp(0., 1.);
                    let (u2, u3) = (u * u, u * u * u);
                    let path = a.p * (2. * u3 - 3. * u2 + 1.)
                        + a.v * (dt * (u3 - 2. * u2 + u))
                        + b.p * (3. * u2 - 2. * u3)
                        + b.v * (dt * (u3 - u2));
                    let smoke = a.smoke + (b.smoke - a.smoke) * u;
                    let age = (s.time - born).max(0.);
                    let i = k as u32;
                    // Every other puff only fills the young, still narrow part.
                    let full = 3. + (TRAIL_LIFE - 3.) * smoke;
                    let life = if i & 1 == 0 { full } else { full * 0.45 };
                    let fade = 1. - smooth(0.35 * life, life, age);
                    let size = 0.45 + 0.55 * smoke;
                    let radius = size * (1.7 + 4.2 * age.powf(0.62));
                    let p = path + s.wind * age + Vec3::Y * (1.1 * age);
                    if age < 1.8 {
                        if let Some(q) = previous {
                            let alpha = 0.55 * smoke * (1. - age / 1.8);
                            pen.line(q, p, radius * 1.7, SOOT, alpha, false);
                        }
                        previous = Some(p);
                    } else {
                        previous = None;
                    }
                    let rgb = SOOT.lerp(GREY, (age / life).min(1.) * 0.7 + 0.3 * (1. - smoke));
                    let p = p + jitter(trail.key, i) * radius * 0.35;
                    pen.puff(p, radius, rgb, (0.25 + 0.5 * smoke) * fade, false);
                }
            }
        }
    }
}

// ---------------------------------------------------------- standing fires

/// Burning rate at `time`: catches in under a second, dies in the last quarter.
fn burning(f: &Fire, time: f32) -> f32 {
    let age = time - f.start;
    if age < 0. || f.life <= 0. || age >= f.life {
        return 0.;
    }
    smooth(-0.1, 0.8, age) * (1. - smooth(0.75 * f.life, f.life, age))
}

fn fires(s: &Snapshot, pen: &mut Pen) {
    let mut near: Vec<&Fire> = s.fires.iter().collect();
    let eye = pen.eye;
    near.sort_by(|a, b| {
        a.p.distance_squared(eye)
            .total_cmp(&b.p.distance_squared(eye))
    });
    for (rank, f) in near.into_iter().enumerate() {
        standing(pen, f, s.time, s.wind, 1., rank < FULL_FIRES);
    }
}

fn standing(pen: &mut Pen, f: &Fire, time: f32, wind: Vec3, gain: f32, full: bool) {
    let size = f.size.clamp(1., 40.);
    let seed = f.p.x.to_bits() ^ f.p.z.to_bits().rotate_left(13) ^ f.start.to_bits();
    let now = burning(f, time) * gain;
    if now > 0. {
        let tongues = if full { 12 } else { 4 };
        for i in 0..tongues {
            let period = 0.6 + 0.4 * rnd(seed, i, 1);
            let turn = time / period + rnd(seed, i, 2);
            let u = turn.fract();
            let tongue = seed.wrapping_add((turn as u32).wrapping_mul(131));
            let side = jitter(tongue, i) * Vec3::new(0.55, 0.12, 0.55) * size * (1. - 0.6 * u);
            let p = f.p + side + Vec3::Y * size * (0.1 + 1.5 * u) + wind * (0.35 * u * period);
            let alpha = 0.6 * now * smooth(0., 0.12, u) * (1. - u);
            pen.puff(
                p,
                size * (0.44 - 0.27 * u),
                flame(1. - 0.8 * u),
                alpha,
                true,
            );
        }
        let flicker = 0.85 + 0.15 * (time * 17. + seed as u8 as f32).sin();
        let core = f.p + Vec3::Y * size * 0.5;
        pen.puff(core, size * 1.7, flame(0.42), 0.17 * now * flicker, true);
        if full {
            for i in 20..25 {
                let u = (time * 0.7 + rnd(seed, i, 3)).fract();
                let p = f.p
                    + jitter(seed, i) * Vec3::new(0.5, 0., 0.5) * size
                    + (Vec3::Y * 7. + wind) * (u * 1.4);
                pen.line(p, p + Vec3::Y * 0.7, 0.14, flame(0.6), now * (1. - u), true);
            }
        }
    }
    // Each puff takes the strength the fire had when the puff left it. The
    // column therefore climbs from the ground and outlives the last flames.
    let life = 9. + 0.4 * size.min(17.);
    let step = life / if full { 24. } else { 8. };
    let climb = 4. + 0.9 * size.sqrt();
    let newest = ((time - f.start) / step).floor() as i32;
    let oldest = ((time - f.start - life) / step).ceil().max(0.) as i32;
    for k in oldest..=newest {
        let born = f.start + k as f32 * step;
        let strength = burning(f, born + 0.2) * gain;
        let age = time - born;
        let u = age / life;
        let i = k as u32;
        let p = f.p
            + Vec3::Y * (0.7 * size + climb * age)
            + wind * (age * (0.45 + 0.55 * u))
            + jitter(seed, i) * Vec3::new(1., 0.4, 1.) * (0.3 * size + 0.6 * age);
        let radius = 0.45 * size + 1.5 * age;
        let alpha = 0.66 * strength * smooth(0., 0.08, u) * (1. - smooth(0.5, 1., u));
        pen.puff(p, radius, SOOT.lerp(GREY, 0.75 * u), alpha, false);
    }
}

// ------------------------------------------------------------------ events

fn floor(p: Vec3) -> f32 {
    sky_world::relief::floor(p.x as f64, p.z as f64) as f32
}
fn over_water(p: Vec3, floor: f32) -> bool {
    sky_world::water(p.x as f64, p.z as f64) as f32 >= floor - 0.02
}
/// The part of `Explosion` drawn here. flight_fx draws exactly the others.
fn is_ours(e: &Event) -> bool {
    e.building != 0 || e.p.y <= floor(e.p) + GROUND_BAND
}
/// Two reports of the same strike.
fn same_strike(a: &Event, b: &Event) -> bool {
    (a.time - b.time).abs() < 0.25 && a.p.distance(b.p) < 25.
}

fn events(s: &Snapshot, pen: &mut Pen) {
    for e in &s.events {
        let t = s.time - e.time;
        if !(0. ..EVENT_LIFE).contains(&t) || !e.p.is_finite() {
            continue;
        }
        let seed = e.time.to_bits() ^ e.p.x.to_bits().rotate_left(9) ^ e.p.z.to_bits();
        let mut energy = if e.energy > 0. { e.energy } else { 1. };
        // An aircraft going in burns bigger than a single warhead.
        let wreck = |id: Id| s.plane(id).is_some_and(|p| p.status != Status::Flying);
        let crash = e.building == 0
            && matches!(e.kind, EventKind::Impact | EventKind::Explosion)
            && (wreck(e.source) || wreck(e.target))
            && s.planes
                .iter()
                .any(|p| p.status != Status::Flying && p.pose.p.distance(e.p) < 60.);
        if crash {
            energy = energy.max(4.);
        }
        let scale = energy.cbrt().clamp(0.55, 2.2);
        let paired = || {
            s.events
                .iter()
                .any(|x| x.kind == EventKind::Explosion && same_strike(x, e) && is_ours(x))
        };
        match e.kind {
            EventKind::Explosion if is_ours(e) => {
                blast(pen, e.p, scale, t, s.wind, seed);
                if e.building == 0 {
                    surface(pen, e.p, scale, t, s.wind, seed);
                }
            }
            EventKind::Impact if energy < SMALL => strike(pen, e, t, seed, EARTH),
            // Usually an Explosion follows at the same place and already covers it.
            EventKind::Impact if !paired() => {
                blast(pen, e.p, scale, t, s.wind, seed);
                surface(pen, e.p, scale, t, s.wind, seed);
            }
            EventKind::BuildingHit if energy < SMALL => strike(pen, e, t, seed, CONCRETE),
            EventKind::BuildingHit => {
                if !paired() {
                    blast(pen, e.p, scale, t, s.wind, seed);
                }
                facade(pen, e, scale, t, s.wind, seed);
            }
            EventKind::Breakup => breakup(pen, e, t, s.wind, seed),
            EventKind::Fire => {
                // Only until, or in case, the persistent entry is missing.
                let listed = s
                    .fires
                    .iter()
                    .any(|f| f.p.distance(e.p) < 15. && (f.start - e.time).abs() < 1.);
                let airborne = [e.source, e.target]
                    .iter()
                    .any(|id| s.plane(*id).is_some_and(|p| p.status == Status::Falling))
                    && e.p.y > floor(e.p) + GROUND_BAND;
                if !listed && !airborne {
                    let fire = Fire {
                        p: e.p,
                        start: e.time,
                        life: 5.,
                        size: 5. * scale,
                        building: e.building,
                    };
                    let gain = 1. - smooth(3.6, EVENT_LIFE, t);
                    standing(pen, &fire, s.time, s.wind, gain, true);
                }
            }
            _ => {}
        }
    }
}

/// Flash, fireball and the first dark cloud. About 25 m across at scale 1.
fn blast(pen: &mut Pen, p: Vec3, scale: f32, t: f32, wind: Vec3, seed: u32) {
    if t < 0.2 {
        let left = 1. - t / 0.2;
        pen.puff(p, 30. * scale, flame(0.9), 0.55 * left, true);
        pen.puff(p, 11. * scale, Vec3::new(4., 3.4, 2.5), left, true);
    }
    for i in 0..16 {
        let life = 1.1 + 0.9 * rnd(seed, i, 1);
        if t < life {
            let u = t / life;
            let reach = (3. + 9. * rnd(seed, i, 2)) * (1. - (-5. * t).exp());
            let q = p + (dome(seed, i) * reach + Vec3::Y * 4.5 * t) * scale;
            let radius = (2.4 + 5.2 * (1. - (-4. * t).exp())) * scale;
            pen.puff(q, radius, flame(1. - u), 0.6 * (1. - u * u), true);
        }
    }
    for i in 40..60 {
        let reach = (4. + 11. * rnd(seed, i, 2)) * (1. - (-3. * t).exp());
        let rise = 5.5 * t * (0.5 + rnd(seed, i, 3));
        let q = p + (dome(seed, i) * reach + Vec3::Y * rise) * scale + wind * (0.7 * t);
        let radius = (3.2 + 4.2 * t.sqrt()) * scale;
        let alpha = 0.72 * smooth(0.1, 0.7, t) * (1. - smooth(2.4, EVENT_LIFE, t));
        pen.puff(q, radius, SOOT.lerp(GREY, 0.12 * t), alpha, false);
    }
    chunks(pen, p, Vec3::Y * 0.3, scale, t, seed, 22, flame(0.65), true);
}

/// Short ballistic streaks. Hot sparks glow, masonry and earth do not.
#[allow(clippy::too_many_arguments)]
fn chunks(
    pen: &mut Pen,
    p: Vec3,
    bias: Vec3,
    scale: f32,
    t: f32,
    seed: u32,
    count: u32,
    rgb: Vec3,
    glow: bool,
) {
    for i in 100..100 + count {
        let life = if glow {
            0.7 + 1.1 * rnd(seed, i, 1)
        } else {
            2. + 2. * rnd(seed, i, 1)
        };
        if t >= life {
            continue;
        }
        let speed = (14. + 34. * rnd(seed, i, 2)) * scale.sqrt();
        let v = (dome(seed, i) + bias).normalize_or(Vec3::Y) * speed;
        let at = |t: f32| p + v * ((1. - (-0.6 * t).exp()) / 0.6) - Vec3::Y * (4.9 * t * t);
        let width = if glow { 0.28 } else { 0.55 } * scale;
        let tail = if glow { 0.07 } else { 0.035 };
        pen.line(
            at((t - tail).max(0.)),
            at(t + 0.004),
            width,
            rgb,
            1. - t / life,
            glow,
        );
    }
}

/// Earth thrown up around a ground burst, or a water column over sea and lakes.
fn surface(pen: &mut Pen, p: Vec3, scale: f32, t: f32, wind: Vec3, seed: u32) {
    let level = floor(p);
    let base = Vec3::new(p.x, level, p.z);
    let gone = 1. - smooth(2.2, EVENT_LIFE, t);
    let wet = over_water(p, level);
    if wet {
        for i in 200..222 {
            let up = (10. + 17. * rnd(seed, i, 1)) * scale.sqrt();
            let y = up * t - 4.9 * t * t;
            if y > 0. {
                let q = base + jitter(seed, i) * Vec3::new(1., 0., 1.) * scale * (2. + 3. * t);
                let radius = (1.5 + 2.4 * t) * scale;
                pen.puff(q + Vec3::Y * y, radius, SPRAY, 0.62 * gone, false);
            }
        }
    } else {
        chunks(
            pen,
            base,
            Vec3::Y * 0.6,
            scale,
            t,
            seed ^ 0x51,
            16,
            EARTH * 0.4,
            false,
        );
    }
    let rgb = if wet { SPRAY } else { EARTH };
    for i in 230..250 {
        let angle = (i as f32 + rnd(seed, i, 1)) * (std::f32::consts::TAU / 20.);
        let reach = (10. + 14. * rnd(seed, i, 2)) * (1. - (-1.9 * t).exp()) * scale;
        let q = base + Vec3::new(angle.cos(), 0., angle.sin()) * reach + wind * (0.5 * t);
        let radius = (2.2 + 3.1 * t.sqrt()) * scale;
        let alpha = 0.5 * smooth(0., 0.12, t) * gone;
        pen.puff(q + Vec3::Y * radius * 0.45, radius, rgb, alpha, false);
    }
}

/// Dust and masonry leaving the wall that was hit, back towards the shooter.
fn facade(pen: &mut Pen, e: &Event, scale: f32, t: f32, wind: Vec3, seed: u32) {
    let out = Vec3::new(-e.v.x, 0., -e.v.z).normalize_or(Vec3::Y);
    for i in 300..318 {
        let reach = (3. + 11. * rnd(seed, i, 1)) * (1. - (-2.4 * t).exp());
        let sink = 2.6 * t * rnd(seed, i, 2);
        let q = e.p
            + (out * reach + jitter(seed, i) * (1.5 + 4. * (1. - (-2. * t).exp()))) * scale
            + wind * (0.6 * t)
            - Vec3::Y * sink;
        let radius = (1.8 + 3.3 * t.sqrt()) * scale;
        let alpha = 0.58 * smooth(0., 0.15, t) * (1. - smooth(2., EVENT_LIFE, t));
        pen.puff(q, radius, CONCRETE, alpha, false);
    }
    chunks(
        pen,
        e.p,
        out * 1.4,
        scale,
        t,
        seed ^ 0xB1,
        18,
        CONCRETE * 0.55,
        false,
    );
}

/// A gun round on ground or masonry.
fn strike(pen: &mut Pen, e: &Event, t: f32, seed: u32, rgb: Vec3) {
    if t < 0.9 {
        let rgb = if e.building == 0 && over_water(e.p, floor(e.p)) {
            SPRAY
        } else {
            rgb
        };
        let u = t / 0.9;
        let p = e.p + Vec3::Y * (0.4 + 1.6 * u);
        pen.puff(p, 0.6 + 1.9 * u.sqrt(), rgb, 0.6 * (1. - u), false);
        if t < 0.12 {
            pen.puff(e.p, 0.9, flame(0.9), 0.8 * (1. - t / 0.12), true);
        }
        chunks(pen, e.p, Vec3::ZERO, 0.3, t, seed, 5, flame(0.7), true);
    }
}

/// A part torn off in flight: a burst that keeps some speed and stops in the air.
fn breakup(pen: &mut Pen, e: &Event, t: f32, wind: Vec3, seed: u32) {
    let p = e.p + e.v * (0.3 * (1. - (-1.8 * t).exp()) / 1.8) + wind * t;
    if t < 0.16 {
        pen.puff(p, 13., flame(0.85), 0.8 * (1. - t / 0.16), true);
    }
    for i in 400..414 {
        let away = jitter(seed, i) * 7. * (1. - (-3. * t).exp());
        let heat = 1. - t / (0.5 + 0.6 * rnd(seed, i, 1));
        if heat > 0. {
            pen.puff(p + away * 0.7, 1.6 + 3. * t, flame(heat), 0.6 * heat, true);
        }
        let alpha = 0.6 * smooth(0.05, 0.4, t) * (1. - smooth(1.6, 4.4, t));
        pen.puff(p + away, 1.8 + 3. * t.sqrt(), SOOT, alpha, false);
    }
    chunks(pen, p, e.v * 0.004, 0.8, t, seed, 14, flame(0.7), true);
}

#[cfg(test)]
mod tests {
    use super::*;

    /// First survey point on land or on water, with its surface height.
    fn site(wet: bool) -> Vec3 {
        for i in 0..64 {
            for j in 0..64 {
                let mut p = Vec3::new(i as f32 * 256. - 8000., 0., j as f32 * 256. - 8000.);
                p.y = floor(p);
                if over_water(p, p.y) == wet {
                    return p;
                }
            }
        }
        panic!("no such surface")
    }
    fn draw(s: &Snapshot) -> Batch {
        let mut out = Batch::default();
        collect(s, Vec3::new(0., 9000., 0.), &mut out);
        out
    }
    fn smoke(b: &Batch) -> usize {
        b.sprites.iter().filter(|x| !x.glow).count()
    }
    fn glow(b: &Batch) -> usize {
        b.sprites.iter().filter(|x| x.glow).count()
    }

    /// Shot down, trails smoke along the path really flown, hits the ground,
    /// then the site keeps burning after every event has expired.
    #[test]
    fn shot_down_aircraft_trails_smoke_then_burns_where_it_fell() {
        let land = site(false);
        let v = Vec3::new(120., -60., 0.);
        let at = |t: f32| land + v * (t - 5.);
        let mut s = Snapshot {
            planes: vec![Plane::default()],
            ..Snapshot::default()
        };
        s.planes[0].pose = Pose {
            p: at(0.),
            v,
            ..Pose::default()
        };
        assert!(
            draw(&s).sprites.is_empty(),
            "a healthy aircraft does not smoke"
        );
        for k in 1..=100 {
            s.time = k as f32 * 0.05;
            s.planes[0].status = Status::Falling;
            s.planes[0].pose.p = at(s.time);
            draw(&s);
        }
        let falling = draw(&s);
        assert!(glow(&falling) > 5 && smoke(&falling) > 40);
        // Two seconds back along the flight path there is still smoke.
        assert!(falling
            .sprites
            .iter()
            .any(|x| !x.glow && x.p.distance(at(3.)) < 30.));

        let hit = Event {
            p: land,
            target: PLAYER,
            time: s.time,
            ..Event::default()
        };
        s.planes[0].status = Status::Gone;
        s.events = vec![
            Event {
                kind: EventKind::Impact,
                ..hit
            },
            Event {
                kind: EventKind::Explosion,
                ..hit
            },
        ];
        s.fires = vec![Fire {
            p: land,
            start: s.time,
            life: 90.,
            size: 8.,
            building: 0,
        }];
        s.time += 0.1;
        let crash = draw(&s);
        assert!(glow(&crash) > 15);
        assert!(smoke(&crash) > 40, "the trail outlives the aircraft");

        s.events.clear();
        for _ in 0..12 {
            s.time += 2.;
            draw(&s);
        }
        let burning = draw(&s);
        assert!(glow(&burning) > 5 && smoke(&burning) > 10);
        assert!(
            burning.sprites.iter().any(|x| x.p.y > land.y + 40.),
            "smoke column"
        );
        for _ in 0..50 {
            s.time += 2.;
            draw(&s);
        }
        assert!(draw(&s).sprites.is_empty(), "burnt out");
    }

    /// Ground and building explosions are ours, the rest belongs to flight_fx.
    /// Output is appended and equal for every view of one snapshot.
    #[test]
    fn explosions_split_at_six_metres_and_views_agree() {
        let land = site(false);
        let show = |up: f32, building: u32| {
            let e = Event {
                kind: EventKind::Explosion,
                p: land + Vec3::Y * up,
                building,
                energy: 1.,
                time: 10.,
                ..Event::default()
            };
            Snapshot {
                time: 10.3,
                events: vec![e],
                ..Snapshot::default()
            }
        };
        assert!(!draw(&show(5., 0)).sprites.is_empty());
        assert!(draw(&show(7., 0)).sprites.is_empty());
        assert!(!draw(&show(80., 12)).sprites.is_empty());

        let s = show(0., 0);
        let once = draw(&s);
        let mut twice = draw(&s);
        collect(&s, Vec3::new(0., 9000., 0.), &mut twice);
        assert_eq!(twice.sprites.len(), 2 * once.sprites.len());
        assert_eq!(twice.lines.len(), 2 * once.lines.len());
        for (a, b) in once.sprites.iter().zip(&twice.sprites) {
            assert_eq!((a.p, a.radius, a.color), (b.p, b.radius, b.color));
        }

        // Same blast on water throws up white spray instead of earth.
        let mut sea = show(0., 0);
        sea.events[0].p = site(true);
        let has = |b: &Batch, c: Vec3| b.sprites.iter().any(|x| x.color.truncate() == c);
        let wet = draw(&sea);
        assert!(has(&wet, SPRAY) && !has(&wet, EARTH));
        assert!(has(&once, EARTH) && !has(&once, SPRAY));
    }
}
