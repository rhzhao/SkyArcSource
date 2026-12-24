//! Free-fall bombs and guided ground missiles. One call moves one weapon by dt.
//!
//! The caller sets the release velocity: a bomb keeps that of the aircraft, a
//! missile leaves along the nose at aircraft speed + 240 m/s. The caller also
//! sweeps the segment between the old and new position for contact.
use glam::{Quat, Vec3};

const G: f32 = 9.80665;
/// Drag area over mass, Cd * A / m in m2/kg.
const BOMB_DRAG: f32 = 4e-5;
const MISSILE_DRAG: f32 = 2.6e-4;
/// Boost, then a sustainer which holds about 500 m/s near the ground. (until s, m/s2)
const MOTOR: [(f32, f32); 2] = [(2.5, 120.), (20., 40.)];
/// Sideways acceleration limit, m/s2. Turn radius is 1.2 km at 600 m/s.
const TURN: f32 = 300.;
/// Half angle of the seeker about the velocity.
const SEEKER: f32 = 75. * std::f32::consts::PI / 180.;

/// U.S. Standard Atmosphere 1976, kg/m3. Within about 1 % up to 20 km.
fn density(height: f32) -> f32 {
    if height < 11000. {
        1.225 * (1. - 2.25577e-5 * height.max(0.)).powf(4.25588)
    } else {
        0.36392 * ((11000. - height) / 6341.6).exp()
    }
}

/// Mean thrust over a step which starts at `age`.
fn thrust(age: f32, dt: f32) -> f32 {
    // min and max skip a NaN, which would fire the whole motor in one step.
    if !age.is_finite() {
        return 0.;
    }
    let mut start = 0.;
    let mut sum = 0.;
    for (end, accel) in MOTOR {
        sum += accel * ((age + dt).min(end) - age.max(start)).max(0.);
        start = end;
    }
    sum / dt
}

/// `aim` None is a bomb: gravity, drag and wind only. `aim` Some is a missile on a
/// fixed world point. Keep passing the same aim until impact, since None would give
/// it the drag of a bomb. While the point is outside the seeker cone there is no
/// thrust or steering and the missile falls. Nothing latches: guidance resumes if the
/// point comes back into the cone. `age` is the time since release before this step.
pub fn advance(p: &mut Vec3, v: &mut Vec3, aim: Option<Vec3>, age: f32, wind: Vec3, dt: f32) {
    if !dt.is_finite() || dt <= 0. {
        return;
    }
    let wind = if wind.is_finite() { wind } else { Vec3::ZERO };
    let before = *v;
    let guide = aim
        .and_then(|aim| (aim - *p).try_normalize())
        .map(|to| (to, before.normalize_or(to)))
        .filter(|(to, nose)| nose.angle_between(*to) < SEEKER);

    // Drag is implicit, so it can never reverse the motion through the air.
    let area = if aim.is_some() {
        MISSILE_DRAG
    } else {
        BOMB_DRAG
    };
    let air = before - wind;
    *v = wind + air / (1. + 0.5 * density(p.y) * area * air.length() * dt);
    v.y -= G * dt;

    if let Some((to, nose)) = guide {
        *v += nose * thrust(age, dt) * dt;
        let speed = v.length().max(1.);
        let nose = v.normalize_or(to);
        let (angle, limit) = (nose.angle_between(to), TURN / speed * dt);
        let dir = if angle <= limit {
            to
        } else {
            let axis = nose.cross(to).normalize_or(nose.any_orthonormal_vector());
            Quat::from_axis_angle(axis, limit) * nose
        };
        *v = dir * speed;
        // Straight along the new course, so that the segment runs through the aim.
        *p += *v * dt;
    } else {
        *p += (before + *v) * (0.5 * dt);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_world::battle;

    const DT: f32 = sky_aero::DT as f32;
    const FACTORY: u32 = 29;

    fn factory() -> &'static battle::Building {
        battle::buildings()
            .iter()
            .find(|b| b.id == FACTORY)
            .unwrap()
    }

    #[derive(Debug)]
    #[allow(dead_code)] // printed as evidence
    struct Impact {
        building: u32,
        p: Vec3,
        v: Vec3,
        age: f32,
    }
    /// Fly on the real map to the first contact, buildings and ground alike.
    fn fly(
        mut p: Vec3,
        mut v: Vec3,
        aim: Option<Vec3>,
        wind: Vec3,
        seconds: f32,
    ) -> Option<Impact> {
        for tick in 0..(seconds / DT) as u32 {
            let (a, age) = (p, tick as f32 * DT);
            advance(&mut p, &mut v, aim, age, wind, DT);
            assert!(p.is_finite() && v.is_finite());
            let hit = battle::hit(a, p);
            // Under 1 m apart, finer than the roof grid.
            let land = (0..=8)
                .map(|i| a.lerp(p, i as f32 / 8.))
                .find(|q| q.y <= sky_world::relief::floor(q.x.into(), q.z.into()) as f32);
            let land_t = land.map_or(f32::INFINITY, |q| a.distance(q) / a.distance(p));
            if let Some(h) = hit.filter(|h| h.t <= land_t) {
                return Some(Impact {
                    building: h.id,
                    p: h.point,
                    v,
                    age,
                });
            }
            if let Some(p) = land {
                return Some(Impact {
                    building: 0,
                    p,
                    v,
                    age,
                });
            }
        }
        None
    }
    /// Nothing but the factory on the straight line to its centre.
    fn sighted(from: Vec3) -> bool {
        let b = factory();
        let end = battle::hit(from, b.center).filter(|h| h.id == FACTORY);
        end.is_some_and(|h| {
            let n = (from.distance(h.point) / 3.).ceil() as u32;
            (0..n).all(|i| {
                let q = from.lerp(h.point, i as f32 / n as f32);
                q.y > sky_world::relief::floor(q.x.into(), q.z.into()) as f32
            })
        })
    }
    /// Offset of a bomb after falling `drop` metres from height `top`.
    fn fall(top: f32, drop: f32, mut v: Vec3, wind: Vec3) -> (Vec3, f32) {
        let (mut p, mut age) = (Vec3::Y * top, 0.);
        while p.y > top - drop {
            assert!(age < 120., "the bomb does not come down: {p} {v}");
            advance(&mut p, &mut v, None, age, wind, DT);
            age += DT;
        }
        (p - Vec3::Y * top, age)
    }

    #[test]
    fn air_matches_the_standard_tables() {
        for (height, expected) in [
            (0., 1.225),
            (5000., 0.73643),
            (11000., 0.36480),
            (20000., 0.088910),
        ] {
            assert!((density(height) / expected - 1.).abs() < 0.012, "{height}");
        }
    }

    #[test]
    fn bomb_falls_with_gravity_drag_and_wind() {
        let v = Vec3::NEG_Z * 220.;
        let (calm, age) = fall(1000., 1000., v, Vec3::ZERO);
        let vacuum = (2000. / G).sqrt();
        println!(
            "1000 m at 220 m/s: {:.0} m ahead in {age:.2} s, vacuum {:.0} m in {vacuum:.2} s",
            -calm.z,
            220. * vacuum
        );
        assert!(age > vacuum && age < vacuum * 1.05);
        assert!(-calm.z < 220. * vacuum && -calm.z > 200. * vacuum && calm.x == 0.);
        let (windy, _) = fall(1000., 1000., v, Vec3::X * 15.);
        assert!(windy.x > 1. && windy.x < 15. * age, "{windy}");
        // Step size does not change where it lands.
        let (mut p, mut q) = (Vec3::Y * 1000., v);
        for _ in 0..100 {
            advance(&mut p, &mut q, None, 0., Vec3::ZERO, 0.1);
        }
        let (mut a, mut b) = (Vec3::Y * 1000., v);
        for _ in 0..1200 {
            advance(&mut a, &mut b, None, 0., Vec3::ZERO, DT);
        }
        assert!(p.distance(a) < 2., "{p} {a}");
        for (height, speed) in [
            (300., 200.),
            (600., 220.),
            (1000., 250.),
            (2000., 250.),
            (4000., 280.),
        ] {
            let (d, t) = fall(height, height, Vec3::NEG_Z * speed, Vec3::ZERO);
            println!(
                "level release {height} m, {speed} m/s: {:.0} m ahead, {t:.1} s",
                -d.z
            );
        }
    }

    /// The run handed to the demo. Fixed numbers, so a change in ballistics shows here.
    #[test]
    fn documented_bomb_run_hits_factory_29() {
        let (release, v) = (Vec3::new(1029., 849., -1293.), Vec3::NEG_Z * 220.);
        let hit = fly(release, v, None, Vec3::new(6., 0., 3.), 60.).unwrap();
        println!("documented run: {hit:.2?}");
        assert_eq!(hit.building, FACTORY);
        assert!((hit.age - 12.9).abs() < 0.2, "{hit:?}");
        // On the flat roof, not the far wall.
        let b = factory();
        assert!((hit.p.y - b.center.y - b.half.y).abs() < 2., "{hit:?}");
    }

    #[test]
    fn bombs_fall_on_factory_29() {
        let b = factory();
        let roof = b.center.y + b.half.y;
        let wind = Vec3::new(6., 0., 3.);
        for k in 0..8 {
            let (s, c) = (k as f32 * std::f32::consts::TAU / 8.).sin_cos();
            let v = Vec3::new(s, 0., -c) * 220.;
            let top = roof + 800.;
            let (offset, _) = fall(top, 800., v, wind);
            let release = Vec3::new(b.center.x - offset.x, top, b.center.z - offset.z);
            let hit = fly(release, v, None, wind, 60.).unwrap();
            println!("heading {:3}: release {release:.0}, {hit:.1?}", k * 45);
            assert_eq!(hit.building, FACTORY);
        }
    }

    #[test]
    fn missiles_strike_factory_29_from_every_side() {
        let b = factory();
        let wind = Vec3::new(12., 0., -9.);
        for (range, height, speed) in [
            (1500., 400., 200.),
            (4000., 900., 250.),
            (7000., 1800., 400.),
        ] {
            let mut clear = 0;
            for k in 0..12 {
                let (s, c) = (k as f32 * std::f32::consts::TAU / 12.).sin_cos();
                let from = b.center + Vec3::new(s * range, height, -c * range);
                if !sighted(from) {
                    println!("{range} m, {:3}: a mountain hides the factory", k * 30);
                    continue;
                }
                clear += 1;
                // Launched 10 degrees off to the side of the target.
                let nose = Quat::from_rotation_y(0.175) * (b.center - from).normalize();
                let hit = fly(from, nose * (speed + 240.), Some(b.center), wind, 22.).unwrap();
                println!("{range} m, {:3}: {hit:.1?}", k * 30);
                assert_eq!(hit.building, FACTORY);
                assert!(hit.v.length() > 300. && hit.v.length() < 800.);
            }
            // The surrounding mountains only matter at long range.
            assert!(
                clear == 12 || range > 4000. && clear >= 6,
                "{range} m: {clear}"
            );
        }
    }

    #[test]
    fn missile_reaches_open_ground_and_does_not_circle_a_missed_point() {
        let aim = Vec3::new(1160., sky_world::query(1160., 7400.), 7400.);
        let from = aim + Vec3::new(900., 700., 3000.);
        let v = (aim - from).normalize() * 460.;
        let hit = fly(from, v, Some(aim), Vec3::X * 15., 22.).unwrap();
        assert!(hit.building == 0 && hit.p.distance(aim) < 5., "{hit:?}");

        // Too close to turn onto, or behind: it goes on, unpowered, and comes down.
        for to in [Vec3::new(400., -100., -300.), Vec3::Z * 1000.] {
            let (mut p, mut v) = (Vec3::Y * 1000., Vec3::NEG_Z * 500.);
            let aim = p + to;
            for tick in 0..(12. / DT) as u32 {
                advance(&mut p, &mut v, Some(aim), tick as f32 * DT, Vec3::ZERO, DT);
            }
            assert!(
                p.distance(aim) > 2000. && p.y < 700. && v.length() < 500.,
                "{p} {v}"
            );
        }
    }

    #[test]
    fn guidance_resumes_when_the_point_falls_back_into_the_cone() {
        // The point starts just outside. Gravity bends the course towards it.
        let aim = Vec3::NEG_Z * 2571.594;
        let (mut p, mut v) = (Vec3::Y * 9600., Vec3::NEG_Z * 250.);
        advance(&mut p, &mut v, Some(aim), 0., Vec3::ZERO, DT);
        assert!(v.length() < 250., "no thrust outside the cone: {v}");
        let before = v;
        advance(&mut p, &mut v, Some(aim), DT, Vec3::ZERO, DT);
        assert!(
            v.length() > before.length() + 0.5 && v.y < before.y - 1.,
            "{before} {v}"
        );
    }

    #[test]
    fn motor_burns_out_and_bad_input_is_harmless() {
        assert!((thrust(0., DT) - 120.).abs() < 0.01);
        assert!((thrust(2.45, 0.1) - 80.).abs() < 0.01);
        assert_eq!(thrust(20., DT), 0.);
        for age in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            assert_eq!(thrust(age, DT), 0.);
            let (mut p, mut v) = (Vec3::Y * 500., Vec3::NEG_Z * 300.);
            advance(
                &mut p,
                &mut v,
                Some(Vec3::NEG_Z * 4000.),
                age,
                Vec3::ZERO,
                DT,
            );
            assert!((v.length() - 300.).abs() < 1., "{age} {v}");
        }
        let start = (Vec3::Y * 500., Vec3::NEG_Z * 300.);
        for aim in [None, Some(start.0), Some(Vec3::NAN), Some(Vec3::ZERO)] {
            for v in [start.1, Vec3::ZERO] {
                let (mut p, mut q) = (start.0, v);
                advance(&mut p, &mut q, aim, 0., Vec3::NAN, DT);
                assert!(p.is_finite() && q.is_finite(), "{aim:?} {v}");
            }
        }
        let (mut p, mut v) = start;
        for dt in [0., -1., f32::NAN] {
            advance(&mut p, &mut v, None, 0., Vec3::ZERO, dt);
        }
        assert_eq!((p, v), start);
    }
}
