//! Burning aircraft, crash and building blasts, standing fires.
//!
//! Smoke outlives its source: a trail needs the path already flown, and a
//! column still hangs over a fire that has left the snapshot. A small
//! per-thread history keeps both. It belongs to one `Snapshot::generation` and
//! advances once per snapshot time, so further views at the same time (such as
//! the reflection) see the same smoke. All else is a pure function of the snapshot.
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
    static PAST: RefCell<Past> = RefCell::new(Past::default());
}

/// Append this frame's fire visuals. Never clears `out`.
pub fn collect(s: &Snapshot, eye: Vec3, out: &mut Batch) {
    let first = out.sprites.len();
    let mut pen = Pen {
        out: &mut *out,
        eye,
    };
    let burning = PAST.with(|past| {
        let mut past = past.borrow_mut();
        past.update(s);
        past.draw(s, &mut pen);
        past.fires(s)
    });
    for plane in s.planes.iter().filter(|p| p.status == Status::Falling) {
        flames_aft(&mut pen, wound(plane), plane.pose.v, 1., s.time, plane.id);
    }
    for part in s.debris.iter().filter(|d| d.age < 8.) {
        let gain = 0.5 * (1. - part.age / 8.);
        let id = part.owner * 8 + part.part as u32 + 100;
        flames_aft(&mut pen, part.pose.p, part.pose.v, gain, s.time, id);
    }
    fires(s, &burning, &mut pen);
    events(s, &burning, &mut pen);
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
struct Past {
    generation: u64,
    time: f32,
    /// Aircraft already seen in normal flight.
    seen: Vec<Id>,
    list: Vec<Trail>,
    /// Fires of the last snapshot and those whose smoke has not cleared yet.
    fires: Vec<Fire>,
}
impl Default for Past {
    fn default() -> Self {
        Self {
            generation: 0,
            time: f32::NEG_INFINITY,
            seen: vec![],
            list: vec![],
            fires: vec![],
        }
    }
}
impl Past {
    fn update(&mut self, s: &Snapshot) {
        // Nothing survives a new match, not even at the same clock reading.
        if s.generation != self.generation || s.time < self.time {
            *self = Self {
                generation: s.generation,
                ..Self::default()
            };
        }
        if s.time == self.time {
            return;
        }
        let last = self.time;
        self.time = s.time;
        for p in &s.planes {
            let falling = p.status == Status::Falling;
            let smoke = match p.status {
                Status::Falling => 1.,
                Status::Flying if p.hp < 0.5 => 0.3,
                _ => 0.,
            };
            let seen = self.seen.contains(&p.id);
            if smoke > 0. {
                // The smoke starts with the damage. Without a report of it, after
                // the last healthy sight, or a few seconds ago when never seen.
                let since = s
                    .events
                    .iter()
                    .filter(|e| {
                        e.target == p.id
                            && match e.kind {
                                EventKind::Breakup | EventKind::Destroyed => falling,
                                EventKind::Hit => !falling,
                                _ => false,
                            }
                    })
                    .map(|e| e.time)
                    .max_by(f32::total_cmp)
                    .unwrap_or(if seen { last } else { s.time - 4. });
                let drop = if falling { 4.9 } else { 0. };
                self.push(p.id * 8, s.time, wound(p), p.pose.v, smoke, since, drop);
            }
            if p.status == Status::Flying && !seen {
                self.seen.push(p.id);
            }
        }
        for d in &s.debris {
            let smoke = 0.55 * (1. - d.age / 12.);
            if smoke > 0. {
                let key = d.owner * 8 + 1 + d.part as u32;
                self.push(key, s.time, d.pose.p, d.pose.v, smoke, s.time - d.age, 4.9);
            }
        }
        for t in &mut self.list {
            t.samples.retain(|x| s.time - x.t < TRAIL_LIFE + 1.);
        }
        self.list.retain(|t| !t.samples.is_empty());

        for old in &mut self.fires {
            if !s.fires.iter().any(|f| same_fire(f, old)) {
                // Out, by burning down or by being removed. Only its smoke goes on.
                old.life = old.life.min(s.time - old.start);
            }
        }
        for f in &s.fires {
            match self.fires.iter_mut().find(|old| same_fire(f, old)) {
                Some(old) => *old = *f,
                None => self.fires.push(*f),
            }
        }
        self.fires
            .retain(|f| s.time < f.start + f.life + smoke_life(f.size));
    }

    /// Burning now, followed by those that only smoke.
    fn fires(&self, s: &Snapshot) -> Vec<Fire> {
        let mut all = s.fires.clone();
        all.extend(
            self.fires
                .iter()
                .filter(|old| !s.fires.iter().any(|f| same_fire(f, old))),
        );
        all
    }

    /// `drop` is half the downward acceleration assumed before the first sample.
    #[allow(clippy::too_many_arguments)]
    fn push(&mut self, key: u32, t: f32, p: Vec3, v: Vec3, smoke: f32, since: f32, drop: f32) {
        let i = match self.list.iter().position(|x| x.key == key) {
            Some(i) => i,
            None => {
                // First seen already burning: estimate the last seconds, but
                // nothing from before the damage or the start of the match.
                let mut samples = vec![];
                let n = ((t - since.max(0.)).clamp(0., 4.) / 0.1) as u32;
                for k in (1..=n).rev() {
                    let back = k as f32 * 0.1;
                    samples.push(Sample {
                        t: t - back,
                        p: p - v * back - Vec3::Y * (drop * back * back),
                        v: v + Vec3::Y * (2. * drop * back),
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
            cut = dt > 3. || p.distance(last.p) > reach;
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

/// The engine may extend `life` and `size` of a fire, never the rest.
fn same_fire(a: &Fire, b: &Fire) -> bool {
    a.p == b.p && a.start == b.start && a.building == b.building
}
/// 0.25 for a smouldering bullet hole, 1 from about a room on fire upwards.
fn spread(size: f32) -> f32 {
    (size / 6.).clamp(0.25, 1.)
}
/// Time one puff takes to dissolve.
fn smoke_life(size: f32) -> f32 {
    (9. + 0.4 * size.clamp(1., 17.)) * (0.4 + 0.6 * spread(size))
}

fn fires(s: &Snapshot, burning: &[Fire], pen: &mut Pen) {
    let mut near: Vec<&Fire> = burning.iter().collect();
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
    let life = smoke_life(size);
    let spread = spread(size);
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
            + jitter(seed, i) * Vec3::new(1., 0.4, 1.) * (0.3 * size + 0.6 * spread * age);
        let radius = 0.45 * size + 1.5 * spread * age;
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
/// Two reports of one strike. The engine and the weapons copy place, time,
/// source and building from the hit into its Explosion.
fn same_strike(a: &Event, b: &Event) -> bool {
    a.source == b.source
        && a.building == b.building
        && (a.time - b.time).abs() < 0.02
        && a.p.distance_squared(b.p) < 1.
}
/// A fuselage going in: reported by the engine with the aircraft as its own
/// source and target. Ordnance never hits its owner.
fn is_crash(s: &Snapshot, e: &Event) -> bool {
    e.source == e.target
        && e.part == Part::Body
        && s.plane(e.source).is_some_and(|p| p.status == Status::Gone)
}

fn events(s: &Snapshot, burning: &[Fire], pen: &mut Pen) {
    for e in &s.events {
        let t = s.time - e.time;
        if !(0. ..EVENT_LIFE).contains(&t) || !e.p.is_finite() {
            continue;
        }
        let seed = e.time.to_bits() ^ e.p.x.to_bits().rotate_left(9) ^ e.p.z.to_bits();
        let mut energy = if e.energy > 0. { e.energy } else { 1. };
        // It burns bigger than a single warhead.
        if is_crash(s, e) {
            energy = energy.max(4.);
        }
        let scale = energy.cbrt().clamp(0.55, 2.2);
        let paired = || {
            s.events
                .iter()
                .any(|x| x.kind == EventKind::Explosion && same_strike(x, e))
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
            EventKind::Impact if e.building == 0 && !paired() => {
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
                // Only in case there is no persistent entry. One that burnt out
                // within the life of this event must not light up again.
                let listed = burning
                    .iter()
                    .any(|f| f.p.distance(e.p) < 15. && (f.start - e.time).abs() < 1.);
                let airborne = e.building == 0
                    && [e.source, e.target]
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
            source: PLAYER,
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
        assert!(
            crash.sprites.iter().any(|x| x.glow && x.radius > 40.),
            "an aircraft burns bigger than a warhead"
        );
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
        assert!(!draw(&show(6., 0)).sprites.is_empty(), "limit is ours");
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

    /// The history follows `generation`, not the clock. Within one match the
    /// smoke stays after the aircraft is gone, equal in every view.
    #[test]
    fn a_new_match_never_shows_the_smoke_of_the_last_one() {
        for (n, start) in [2., 2.1, 1., 60.].into_iter().enumerate() {
            let mut a = Snapshot {
                generation: 10 + 2 * n as u64,
                planes: vec![Plane::default()],
                ..Snapshot::default()
            };
            a.planes[0].pose.p = Vec3::new(0., 900., 400.);
            a.planes[0].pose.v = Vec3::new(0., 0., -15.);
            draw(&a);
            a.planes[0].status = Status::Falling;
            a.time = 1.;
            draw(&a);
            a.planes[0].status = Status::Gone;
            a.fires = vec![Fire {
                p: Vec3::new(0., 10., 400.),
                start: 1.,
                life: 0.8,
                size: 8.,
                building: 0,
            }];
            a.time = 1.5;
            draw(&a);
            a.fires.clear();
            a.time = 2.;
            let first = draw(&a);
            assert!(smoke(&first) > 3, "smoke outlives aircraft and fire");
            let again = draw(&a);
            assert_eq!(first.sprites.len(), again.sprites.len());
            for (x, y) in first.sprites.iter().zip(&again.sprites) {
                assert_eq!((x.p, x.radius, x.color), (y.p, y.radius, y.color));
            }

            let mut b = Snapshot {
                generation: a.generation + 1,
                time: start,
                planes: vec![Plane::default()],
                ..Snapshot::default()
            };
            b.planes[0].pose.p = Vec3::new(2000., 900., 0.);
            for _ in 0..3 {
                assert!(draw(&b).sprites.is_empty(), "old smoke at {start}");
                b.time += 0.1;
            }
        }
    }

    /// Unknown history is estimated, but never from before the match.
    #[test]
    fn first_sight_of_a_wreck_invents_no_smoke_before_the_start() {
        let mut s = Snapshot {
            generation: 1,
            planes: vec![Plane::default()],
            ..Snapshot::default()
        };
        let v = Vec3::new(0., 0., -200.);
        s.planes[0].status = Status::Falling;
        s.planes[0].pose.v = v;
        s.planes[0].pose.p = Vec3::new(0., 900., 0.);
        let start = draw(&s);
        assert!(glow(&start) > 5 && smoke(&start) == 0);

        // Reach of the smoke behind the aircraft, along the line of flight.
        let mut reach = |generation: u64, time: f32| {
            (s.generation, s.time) = (generation, time);
            draw(&s)
                .sprites
                .iter()
                .filter(|x| !x.glow)
                .map(|x| x.p.z)
                .fold(0., f32::max)
        };
        assert!(reach(2, 0.3) < 0.3 * 200. + 15.);
        let late = reach(3, 60.);
        assert!(late > 400. && late < 4. * 200. + 30.);
    }

    /// One strike flashes once. A neighbour hit at the same time keeps its own.
    #[test]
    fn a_neighbouring_explosion_does_not_hide_a_strike() {
        let p = site(false) + Vec3::Y * 30.;
        let hit = |building: u32, x: f32| Event {
            kind: EventKind::BuildingHit,
            p: p + Vec3::X * x,
            v: Vec3::X * -300.,
            source: 2,
            building,
            energy: 1.,
            time: 10.,
            ..Event::default()
        };
        let burst = |e: Event| Event {
            kind: EventKind::Explosion,
            ..e
        };
        let flashes = |events: Vec<Event>| {
            let s = Snapshot {
                time: 10.1,
                events,
                ..Snapshot::default()
            };
            draw(&s).sprites.iter().filter(|x| x.color.x == 4.).count()
        };
        let (a, b) = (hit(1, 0.), hit(2, 15.));
        assert_eq!(flashes(vec![b, burst(b)]), 1);
        assert_eq!(flashes(vec![a, b, burst(b)]), 2);
        assert_eq!(flashes(vec![a, burst(a), b, burst(b)]), 2);
    }

    /// The engine drops a fire at the end of its life. The column thins out,
    /// and the Fire event that is still listed does not light it again.
    #[test]
    fn a_removed_fire_leaves_smoke_and_stays_out() {
        let p = site(false) + Vec3::Y * 30.;
        let mut s = Snapshot::default();
        let fire = Fire {
            p,
            start: 1.,
            life: 3.,
            size: 0.95,
            building: 7,
        };
        s.events = vec![Event {
            kind: EventKind::Fire,
            p,
            building: 7,
            energy: 0.055,
            time: 1.,
            ..Event::default()
        }];
        let mut left = vec![];
        for k in 10..140 {
            s.time = k as f32 * 0.1;
            s.fires = vec![fire];
            s.fires.retain(|f| s.time - f.start < f.life);
            s.events.retain(|e| s.time - e.time <= 5.);
            let b = draw(&s);
            if k == 25 {
                assert!(glow(&b) > 5 && smoke(&b) > 3);
            }
            if s.fires.is_empty() {
                assert_eq!(glow(&b), 0, "alight again at {}", s.time);
                left.push(smoke(&b));
            }
        }
        assert!(left[0] > 5, "no smoke after the fire");
        assert!(left.windows(2).all(|w| w[1] <= w[0]), "{left:?}");
        assert_eq!(left.last(), Some(&0));
    }
}
