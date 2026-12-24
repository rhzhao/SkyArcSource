//! Unpowered motion after breakup. Keep one Falling per airframe or detached pivot.
use glam::{Quat, Vec3};
use sky_aero::{Aircraft, Launch, Profile};
use std::sync::LazyLock;

#[derive(Clone, Copy, Debug, Default)]
pub struct Falling {
    pub p: Vec3,
    pub q: Quat,
    pub v: Vec3,
    /// Body axes, radians per second. World position and velocity follow the pivot.
    pub spin: Vec3,
    pub age: f32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Body {
    LeftMissing,
    RightMissing,
    TailMissing,
    Burning,
    Fragment,
}

// The public atmosphere sampler belongs to Aircraft. Use the same dry, standard
// column as Arcade. Wind is supplied per step, humidity is absent from this API.
static STANDARD_AIR: LazyLock<Aircraft> = LazyLock::new(|| {
    let mut sampler = Aircraft::launch(Launch {
        xyz: [0., 1000., 0.],
        heading_deg: 0.,
        speed: 180.,
        ground_y: 0.,
        grounded: false,
        fuel_fraction: 0.5,
        temperature_delta: 0.,
    })
    .expect("valid standard atmosphere configuration");
    sampler.handling(Profile::Arcade);
    sampler
});

fn advance(s: &mut Falling, body: Body, wind: Vec3, dt: f32) {
    let air = s.v - wind;
    let speed = air.length();
    let dir = air.normalize_or_zero();
    let rho = STANDARD_AIR.density(s.p.y);
    let pressure = 0.5 * rho * speed * speed;
    let up = s.q * Vec3::Y;
    let forward = s.q * Vec3::NEG_Z;
    let face = up.dot(dir);
    let broadside = (1. - forward.dot(dir).powi(2)).max(0.);

    // Gameplay coefficients. Projected drag and remaining lift areas per kg,
    // and the damped body rate at a reference dynamic pressure of 20 kPa.
    let (drag, lift, rate) = match body {
        Body::LeftMissing | Body::RightMissing => {
            // +Z rotation lowers the left wing in the -Z-forward flight frame.
            let side = if body == Body::LeftMissing { 1. } else { -1. };
            (
                0.00045 + 0.0012 * broadside,
                0.00022,
                Vec3::new(-0.42, 0.3 * side, 3.3 * side),
            )
        }
        Body::TailMissing => (
            0.0004 + 0.0018 * broadside,
            0.0003,
            Vec3::new(-1.9, 0.5, 0.35),
        ),
        Body::Burning => (
            0.00035 + 0.0016 * broadside,
            0.00032,
            Vec3::new(-0.5, 0.12, 0.85),
        ),
        Body::Fragment => (0.003 + 0.015 * face.abs(), 0., Vec3::new(5.7, -1.4, 2.4)),
    };

    // Exact quadratic drag decay over dt at fixed density / attitude. Air drag
    // alone cannot reverse the relative velocity, even for a broadside panel.
    let slowed = air / (1. + 0.5 * rho * drag * speed * dt);
    let lift_dir = up - dir * face;
    let lift_accel = (pressure * lift).min(9.) * forward.dot(dir).max(0.);
    let v = wind + slowed + (lift_dir * lift_accel - Vec3::Y * 9.80665) * dt;
    let flow = (pressure / 20000.).sqrt().min(1.5);
    let spin = s.spin.lerp(rate * flow, 1. - (-2.6 * flow * dt).exp());
    s.p += (s.v + v) * (0.5 * dt);
    s.q = (s.q * Quat::from_scaled_axis((s.spin + spin) * (0.5 * dt))).normalize();
    s.v = v;
    s.spin = spin;
    s.age += dt;
}

fn floor(p: Vec3) -> f32 {
    let height = sky_world::query(p.x, p.z);
    // The map query can return NaN on failure. Keep sea level as a final stop.
    if height.is_finite() {
        height
    } else {
        0.
    }
}

// Sweep the pivot at the coastal terrain grid spacing, then refine the first
// crossing. Return the time fraction and retain the incoming velocity for FX.
fn contact(start: Vec3, end: Vec3) -> Option<f32> {
    let delta = end - start;
    let samples = (delta.x.hypot(delta.z) / 2.).ceil().max(1.) as u32;
    let mut lo = 0.;
    for i in 1..=samples {
        let mut hi = i as f32 / samples as f32;
        let p = start.lerp(end, hi);
        if p.y <= floor(p) {
            for _ in 0..12 {
                let mid = (lo + hi) * 0.5;
                let p = start.lerp(end, mid);
                if p.y <= floor(p) {
                    hi = mid;
                } else {
                    lo = mid;
                }
            }
            return Some(hi);
        }
        lo = hi;
    }
    None
}

/// Advance to first contact with ground/water. True retires the object.
/// Discard non-finite motion without publishing an impact at an invalid point.
pub fn step(state: &mut Falling, body: Body, wind: Vec3, dt: f32) -> bool {
    if !state.p.is_finite() || !state.v.is_finite() {
        return true;
    }
    if !dt.is_finite() || dt <= 0. {
        return false;
    }
    let surface = floor(state.p);
    if state.p.y <= surface {
        state.p.y = surface;
        return true;
    }
    let wind = if wind.is_finite() { wind } else { Vec3::ZERO };
    if !state.q.is_normalized() {
        state.q = if state.q.length_squared().is_normal() {
            state.q.normalize()
        } else {
            Quat::IDENTITY
        };
    }
    if !state.spin.is_finite() {
        state.spin = Vec3::ZERO;
    }
    if !state.age.is_finite() {
        state.age = 0.;
    }
    let ticks = (dt * sky_aero::HZ as f32).ceil().max(1.) as u32;
    let h = dt / ticks as f32;
    for _ in 0..ticks {
        let previous = *state;
        advance(state, body, wind, h);
        if !state.p.is_finite() || !state.v.is_finite() {
            return true;
        }
        if let Some(t) = contact(previous.p, state.p) {
            state.p = previous.p.lerp(state.p, t);
            state.p.y = floor(state.p);
            state.q = previous.q.slerp(state.q, t).normalize();
            state.v = previous.v.lerp(state.v, t);
            state.spin = previous.spin.lerp(state.spin, t);
            state.age = previous.age + h * t;
            return true;
        }
    }
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    const DT: f32 = sky_aero::DT as f32;

    #[test]
    fn standard_density_at_geometric_altitudes() {
        // U.S. Standard Atmosphere 1976, table 1, https://www.pdas.com/bigtables.html
        for (height, expected) in [
            (0., 1.225),
            (5000., 0.73643),
            (10000., 0.41351),
            (20000., 0.088910),
            (35000., 0.0084634),
            (45000., 0.0019663),
        ] {
            let density = STANDARD_AIR.density(height);
            assert!(
                (density / expected - 1.).abs() < 0.0001,
                "{height} m: {density}"
            );
        }
    }

    #[test]
    fn missing_wing_drops_and_wrecks_reach_the_surface() {
        for body in [
            Body::LeftMissing,
            Body::RightMissing,
            Body::TailMissing,
            Body::Burning,
            Body::Fragment,
        ] {
            let mut s = Falling {
                p: Vec3::new(137., 250., 9380.),
                v: Vec3::NEG_Z * 220.,
                ..Default::default()
            };
            let wind = Vec3::X * 8.;
            for _ in 0..60 {
                assert!(!step(&mut s, body, wind, DT));
            }
            let right = s.q * Vec3::X;
            match body {
                Body::LeftMissing => assert!(right.y > 0.3),
                Body::RightMissing => assert!(right.y < -0.3),
                Body::TailMissing => assert!((s.q * Vec3::NEG_Z).y < -0.15),
                Body::Burning => assert!(s.spin.length() > 0.2),
                Body::Fragment => assert!(s.v.x > 0. && s.v.z > -200. && s.spin.length() > 1.),
            }
            assert!((0..2400).any(|_| step(&mut s, body, wind, DT)), "{body:?}");
            assert!(s.q.is_normalized() && s.v.is_finite() && s.age > 0.5);
            assert_eq!(s.p.y, sky_world::query(s.p.x, s.p.z));
        }
    }

    #[test]
    fn contact_stops_inside_the_tick_on_sea_and_runway() {
        assert_eq!(
            sky_world::pavement(1160., 7400.),
            sky_world::Pavement::Strip
        );
        assert_eq!(sky_world::query(137., 9380.), 0.);
        for (x, z) in [(137., 9380.), (1160., 7400.)] {
            let y = sky_world::query(x, z);
            let mut s = Falling {
                p: Vec3::new(x, y + 0.25, z),
                v: Vec3::new(60., -100., 0.),
                ..Default::default()
            };
            assert!(step(&mut s, Body::Fragment, Vec3::ZERO, DT));
            assert_eq!(s.p.y, sky_world::query(s.p.x, s.p.z));
            assert!(s.p.x > x && s.p.x < x + 0.25);
            assert!(s.age > 0. && s.age < DT && s.v.y < 0.);
            let age = s.age;
            assert!(step(&mut s, Body::Fragment, Vec3::ZERO, DT));
            assert_eq!(s.age, age);
        }
    }

    #[test]
    fn invalid_motion_is_retired_before_terrain_sampling() {
        let mut s = Falling {
            p: Vec3::new(137., 250., 9380.),
            v: Vec3::NAN,
            ..Default::default()
        };
        assert!(step(&mut s, Body::Fragment, Vec3::ZERO, DT));
        s.v = Vec3::ZERO;
        s.p.y = f32::NAN;
        assert!(step(&mut s, Body::Burning, Vec3::ZERO, DT));
        assert_eq!(s.age, 0.);
    }
}
