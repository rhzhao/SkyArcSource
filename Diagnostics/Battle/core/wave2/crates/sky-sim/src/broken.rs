//! Unpowered motion after breakup. Keep one Falling per airframe or detached pivot.
use glam::{Quat, Vec3};
use sky_aero::{Aircraft, Launch, Profile};
use sky_world::battle::{hit_live, Ward};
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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Contact {
    Air,
    Ground,
    Water,
    Building(u32),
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
fn terrain(start: Vec3, end: Vec3) -> Option<f32> {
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

fn surface_at(p: Vec3) -> Contact {
    // The pivot is already on the contact surface. Match sea::contact even
    // for rivers and elevated lakes where y != 0.
    if f64::from(p.y) <= sky_world::water(p.x.into(), p.z.into()) + 0.001 {
        Contact::Water
    } else {
        Contact::Ground
    }
}

fn sweep(start: Vec3, end: Vec3, wards: Option<&[Ward]>) -> Option<(f32, Vec3, Contact)> {
    let building = wards.and_then(|w| hit_live(start, end, w));
    // Search only up to the first wall/roof. Terrain wins a tie, including
    // where a building's footing extends under the bank or waterline.
    let limit = building.map_or(end, |b| b.point);
    if let Some(u) = terrain(start, limit) {
        let mut p = start.lerp(limit, u);
        p.y = floor(p);
        return Some((u * building.map_or(1., |b| b.t), p, surface_at(p)));
    }
    building.map(|b| (b.t, b.point, Contact::Building(b.id)))
}

/// Advance to first contact with ground/water. True retires the object.
/// Discard non-finite motion without publishing an impact at an invalid point.
pub fn step(state: &mut Falling, body: Body, wind: Vec3, dt: f32) -> bool {
    let contact = integrate(state, body, wind, dt, None);
    contact != Contact::Air || !state.p.is_finite() || !state.v.is_finite()
}

/// Advance one independent airframe or fragment against the current world.
/// Retire on contact, using the clipped state and incoming velocity for FX.
/// Water never ignites. Invalid position or velocity also returns Air. Before
/// keeping an object or spawning effects, the caller must discard any state
/// with a non-finite p, q or v.
pub fn step_live(state: &mut Falling, body: Body, wind: Vec3, dt: f32, wards: &[Ward]) -> Contact {
    integrate(state, body, wind, dt, Some(wards))
}

fn integrate(
    state: &mut Falling,
    body: Body,
    wind: Vec3,
    dt: f32,
    wards: Option<&[Ward]>,
) -> Contact {
    if !state.p.is_finite() || !state.v.is_finite() {
        return Contact::Air;
    }
    if !dt.is_finite() || dt <= 0. {
        return Contact::Air;
    }
    let surface = floor(state.p);
    if state.p.y <= surface {
        state.p.y = surface;
        return surface_at(state.p);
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
            return Contact::Air;
        }
        if let Some((t, p, contact)) = sweep(previous.p, state.p, wards) {
            state.p = p;
            state.q = previous.q.slerp(state.q, t).normalize();
            state.v = previous.v.lerp(state.v, t);
            state.spin = previous.spin.lerp(state.spin, t);
            state.age = previous.age + h * t;
            return contact;
        }
    }
    Contact::Air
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
    fn live_wing_and_wreck_reach_the_factory_wall_independently() {
        use sky_world::battle::{buildings, hit, parts, Part};
        let factory = buildings().iter().find(|b| b.id == 29).unwrap();
        let wall = hit(factory.center - 50. * Vec3::X, factory.center).unwrap();
        assert_eq!(wall.id, 29);
        let mut wreck = Falling {
            p: wall.point - 0.6 * Vec3::X,
            v: Vec3::X * 160.,
            spin: Vec3::Z,
            ..Default::default()
        };
        let mut wing = Falling {
            p: wreck.p + parts::pivot(Part::Port),
            v: wreck.v + Vec3::new(-8., 2., 6.),
            ..wreck
        };
        let mut legacy = wreck;
        assert!(!step(&mut legacy, Body::LeftMissing, Vec3::ZERO, DT));
        assert!(legacy.p.x > wall.point.x);
        assert_eq!(
            step_live(&mut wreck, Body::LeftMissing, Vec3::ZERO, DT, &[]),
            Contact::Building(29)
        );
        assert!(wreck.p.distance(wall.point) < 0.002);
        assert!(wreck.age > 0. && wreck.age < DT && wreck.v.x > legacy.v.x);
        assert!(wreck.q.is_normalized() && wreck.q.z > 0. && wreck.q.z < legacy.q.z);
        assert_eq!(
            step_live(&mut wing, Body::Fragment, Vec3::ZERO, DT, &[]),
            Contact::Air
        );
        assert_eq!(
            step_live(&mut wing, Body::Fragment, Vec3::ZERO, DT * 8., &[]),
            Contact::Building(29)
        );
        assert!(wing.age > DT && wing.age < DT * 9.);
        assert!(wing.p.distance(wreck.p) > 1.);
    }

    #[test]
    fn live_sweep_stops_at_roof_before_ground_and_ground_before_footing() {
        use sky_world::battle::{buildings, hit};
        let c = buildings().iter().find(|b| b.id == 29).unwrap().center;
        let a = c + Vec3::Y * 100.;
        let b = c - Vec3::Y * 100.;
        let (t, p, kind) = sweep(a, b, Some(&[])).unwrap();
        assert_eq!(kind, Contact::Building(29));
        assert!(p.y > c.y && t < terrain(a, b).unwrap());

        let wall = hit(c - 50. * Vec3::X, c).unwrap();
        let mut a = wall.point - Vec3::X;
        a.y = floor(a) + 0.05;
        let b = a + Vec3::new(2., -1., 0.);
        let footing = hit(a, b).unwrap();
        let (t, p, kind) = sweep(a, b, Some(&[])).unwrap();
        assert_eq!(kind, Contact::Ground);
        assert!(t < footing.t && p.x < footing.point.x);
        assert_eq!(p.y, floor(p));
        assert!((a.lerp(b, t).x - p.x).abs() < 0.001);
    }

    #[test]
    fn live_wing_passes_the_demolished_factory_roof_and_hits_rubble() {
        use sky_world::battle::{buildings, hit};
        let factory = buildings().iter().find(|b| b.id == 29).unwrap();
        let c = factory.center;
        let roof = hit(c + Vec3::Y * 100., c).unwrap();
        assert_eq!(roof.id, 29);
        let drop = Falling {
            p: roof.point + Vec3::Y * 0.5,
            v: -Vec3::Y * 120.,
            ..Default::default()
        };
        let mut intact = drop;
        assert_eq!(
            step_live(&mut intact, Body::Fragment, Vec3::ZERO, DT, &[]),
            Contact::Building(29)
        );
        assert!(intact.p.distance(roof.point) < 0.001 && intact.age < DT);

        let wards = [Ward {
            id: 29,
            damage: 1.,
            collapse: 1.,
            seed: 0,
        }];
        let mut wing = drop;
        assert_eq!(
            step_live(&mut wing, Body::Fragment, Vec3::ZERO, DT, &wards),
            Contact::Air
        );
        assert!(wing.p.y < roof.point.y && wing.age == DT);
        let rubble = hit_live(drop.p, c - Vec3::Y * factory.half.y, &wards).unwrap();
        assert_eq!(rubble.id, 29);
        assert_eq!(
            step_live(&mut wing, Body::Fragment, Vec3::ZERO, 1., &wards),
            Contact::Building(29)
        );
        assert!(wing.p.y < c.y && wing.p.y > floor(wing.p));
        assert!(wing.p.distance(rubble.point) < 0.001 && wing.age > DT);
        println!(
            "Factory 29 roof {:.3} m, rubble {:.3} m",
            intact.p.y, wing.p.y
        );
    }

    #[test]
    fn live_sea_and_elevated_lake_are_water_but_runway_is_ground() {
        for (x, z, expected) in [
            (137., 9380., Contact::Water),
            (2464., -3328., Contact::Water),
            (1160., 7400., Contact::Ground),
        ] {
            let mut wing = Falling {
                p: Vec3::new(x, sky_world::query(x, z) + 0.25, z),
                v: -Vec3::Y * 100.,
                ..Default::default()
            };
            let drop = |w: &mut Falling| step_live(w, Body::Fragment, Vec3::ZERO, DT, &[]);
            assert_eq!(drop(&mut wing), expected);
            assert_eq!(wing.p.y, sky_world::query(x, z));
            assert!(wing.age > 0. && wing.age < DT);
            let age = wing.age;
            assert_eq!(drop(&mut wing), expected);
            assert_eq!(wing.age, age);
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
        assert_eq!(
            step_live(&mut s, Body::Fragment, Vec3::ZERO, DT, &[]),
            Contact::Air
        );
        s.v = Vec3::ZERO;
        s.p.y = f32::NAN;
        assert!(step(&mut s, Body::Burning, Vec3::ZERO, DT));
        assert_eq!(s.age, 0.);
    }
}
