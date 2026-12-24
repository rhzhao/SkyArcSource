//! Formation, navigation and flight of every aircraft except the player.
//! There is no hidden state. Bank and angle of attack are read back from the
//! pose each tick, so a snapshot alone is enough to continue the flight.
use super::*;
use glam::{Mat3, Vec2};
use sky_world::{kovik, relief};

const G: f32 = 9.81;
/// Enemy distance ahead of the player when a battle starts.
const AHEAD: f32 = 9000.;
/// Courses bend back toward this line. The map itself ends at 24576 m.
const EDGE: f32 = 23000.;
/// Above every ridge on the map. No terrain queries are needed from here up.
const CLEAR_SKY: f32 = 5000.;
const AWACS_ALTITUDE: f32 = 6500.;
const AWACS_SPEED: f32 = 165.;
/// Right, up and forward of the leader, by position in the team.
/// Two blue wingmen sit ahead of the player and inside the chase camera view.
const BLUE_SLOTS: [Vec3; 4] = [
    Vec3::ZERO,
    Vec3::new(60., 6., 110.),
    Vec3::new(-70., 3., 90.),
    Vec3::new(125., 12., -45.),
];
const RED_SLOTS: [Vec3; 4] = [
    Vec3::ZERO,
    Vec3::new(220., 30., -180.),
    Vec3::new(-240., 20., -200.),
    Vec3::new(40., 60., -420.),
];

/// Handling limits. Angles in radians, accelerations in m/s².
struct Airframe {
    turn_gain: f32,
    roll_gain: f32,
    roll_rate: f32,
    load: [f32; 2],
    load_lag: f32,
    bank: Option<f32>,
    push: [f32; 2],
    speed: [f32; 2],
    induced: f32,
}
const FIGHTER: Airframe = Airframe {
    turn_gain: 2.,
    roll_gain: 4.,
    roll_rate: 2.4,
    load: [-1., 7.5],
    load_lag: 0.22,
    bank: None,
    push: [-8., 11.],
    speed: [110., 450.],
    induced: 0.09,
};
const AWACS: Airframe = Airframe {
    turn_gain: 0.35,
    roll_gain: 0.8,
    roll_rate: 0.2,
    load: [0.4, 1.35],
    load_lag: 0.8,
    bank: Some(0.47),
    push: [-1.5, 2.5],
    speed: [120., 220.],
    induced: 0.,
};

fn unit(v: Vec3, or: Vec3) -> Vec3 {
    v.try_normalize().unwrap_or(or)
}
fn level(v: Vec3, or: Vec3) -> Vec3 {
    unit(Vec3::new(v.x, 0., v.z), or)
}
fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
fn course(p: &Pose) -> Vec3 {
    if p.v.length_squared() > 1. {
        p.v.normalize()
    } else {
        unit(p.forward(), Vec3::NEG_Z)
    }
}
fn flat(p: &Pose) -> Vec3 {
    level(p.v, level(p.forward(), Vec3::NEG_Z))
}
/// Angle of attack that carries one g at this airspeed.
fn alpha_per_g(speed: f32) -> f32 {
    (0.035 * (250. / speed).powi(2)).clamp(0.012, 0.09)
}
/// Attitude from flight direction, lift direction and angle of attack.
fn attitude(dir: Vec3, lift: Vec3, alpha: f32) -> Quat {
    let (s, c) = alpha.sin_cos();
    let nose = dir * c + lift * s;
    let up = lift * c - dir * s;
    Quat::from_mat3(&Mat3::from_cols(nose.cross(up), up, -nose)).normalize()
}
fn cruising(p: Vec3, heading: Vec3, speed: f32) -> Pose {
    Pose {
        p,
        q: attitude(heading, Vec3::Y, alpha_per_g(speed)),
        v: heading * speed,
    }
}

/// Height of land or water, and the clearance to keep above it.
fn bed(x: f32, z: f32) -> (f32, f32) {
    let ground = relief::surface(x.into(), z.into()) as f32;
    let water = sky_world::water(x.into(), z.into()) as f32;
    let inside = |v: f32, lo: i32, cells: usize| {
        (lo as f32 - 250. ..lo as f32 + 16. * cells as f32 + 250.).contains(&v)
    };
    let city = inside(x, kovik::X, kovik::W) && inside(z, kovik::Z, kovik::H);
    let margin = if city {
        260. // The tallest registered building is 160 m.
    } else if water > ground {
        35.
    } else {
        95.
    };
    (ground.max(water), margin)
}
fn safe_height(x: f32, z: f32) -> f32 {
    let (h, margin) = bed(x, z);
    h + margin
}

/// 1..=4 blue 5..=8 red, 9 blue and 10 red AWACS. Always retain slots.
pub fn formation(player: Pose) -> Vec<Plane> {
    let mut planes = vec![Plane {
        pose: player,
        ..Plane::default()
    }];
    let heading = flat(&player);
    let speed = player.v.length().clamp(200., 300.);
    let mut place = |id: Id, team: Team, origin: Vec3, heading: Vec3, offset: Vec3| {
        let mut p = origin + frame(heading, offset);
        p.y = p.y.max(safe_height(p.x, p.z));
        planes.push(Plane {
            id,
            team,
            pose: cruising(p, heading, speed),
            ..Plane::default()
        });
    };
    // A player still on the runway gets wingmen already in the air.
    let mut lead = player.p;
    if player.v.length() < 110. {
        lead.y += 450.;
    }
    for (id, slot) in (2..).zip(&BLUE_SLOTS[1..]) {
        place(id, Team::Blue, lead, heading, *slot);
    }
    // Straight ahead. Near the edge of the map, the closest bearing inside it.
    let ahead = [
        0.,
        0.5,
        -0.5,
        1.,
        -1.,
        1.6,
        -1.6,
        2.4,
        -2.4,
        std::f32::consts::PI,
    ]
    .map(|a| player.p + Quat::from_rotation_y(a) * heading * AHEAD)
    .into_iter()
    .find(|p| p.x.abs().max(p.z.abs()) < EDGE - 3000.)
    .unwrap_or(player.p - level(player.p, Vec3::Z) * AHEAD);
    let inbound = level(player.p - ahead, -heading);
    let origin = ahead + frame(inbound, Vec3::new(-350., 180., 0.));
    for (id, slot) in (5..).zip(&RED_SLOTS) {
        place(id, Team::Red, origin, inbound, *slot);
    }
    for (id, team) in [(9, Team::Blue), (10, Team::Red)] {
        let station = awacs_station(team);
        let p = Vec3::new(station.x, AWACS_ALTITUDE, station.y + AWACS_TRACK[1]);
        planes.push(Plane {
            id,
            team,
            role: Role::Awacs,
            pose: cruising(p, Vec3::X, AWACS_SPEED),
            gun: 0,
            ir: 0,
            fox: 0,
            ..Plane::default()
        });
    }
    planes
}
/// Right, up, forward offset along a level heading.
fn frame(heading: Vec3, offset: Vec3) -> Vec3 {
    heading.cross(Vec3::Y) * offset.x + Vec3::Y * offset.y + heading * offset.z
}

/// Advance only flying NPCs (including AWACS). Zero direction / no order = formation.
pub fn advance(planes: &mut [Plane], orders: &[Order], _time: f32, dt: f32) {
    if !dt.is_finite() || dt <= 0. {
        return;
    }
    // Everyone reacts to the same instant, independent of slot order.
    let before = planes.to_vec();
    for plane in planes
        .iter_mut()
        .filter(|p| p.id != PLAYER && p.status == Status::Flying)
    {
        let order = orders.iter().find(|o| {
            o.id == plane.id && o.direction.is_finite() && o.direction.length_squared() > 1e-4
        });
        let (want, speed) = match order {
            Some(o) => {
                let speed = if o.speed.is_finite() && o.speed > 0. {
                    o.speed
                } else {
                    250.
                };
                (o.direction.normalize(), speed)
            }
            None => navigate(plane, &before),
        };
        let dir = course(&plane.pose);
        let want = unit(want + separation(plane, &before), dir);
        let want = over_terrain(&plane.pose, inside_map(plane, want));
        let airframe = match plane.role {
            Role::Fighter => &FIGHTER,
            Role::Awacs => &AWACS,
        };
        plane.pose = fly(plane.pose, airframe, want, speed, dt);
    }
}

/// Wanted direction and speed when nobody has given an order.
fn navigate(me: &Plane, planes: &[Plane]) -> (Vec3, f32) {
    let p = me.pose.p;
    if me.role == Role::Awacs {
        let mut want = racetrack(p, awacs_station(me.team), Vec2::X, AWACS_TRACK);
        want.y = ((AWACS_ALTITUDE - p.y) / 2000.).clamp(-0.1, 0.1);
        return (want, AWACS_SPEED);
    }
    let leader = planes
        .iter()
        .filter(|q| q.team == me.team && q.role == Role::Fighter && q.status == Status::Flying)
        .min_by_key(|q| q.id)
        .filter(|q| q.id != me.id);
    let Some(leader) = leader else {
        // Patrol the bay, keeping whatever altitude band the fight began in.
        let mut want = racetrack(p, Vec2::new(0., 9500.), Vec2::Y, [1500., 2800.]);
        want.y = if p.y < 600. {
            ((600. - p.y) / 1500.).clamp(0., 0.2)
        } else {
            ((1800. - p.y) / 1500.).clamp(-0.2, 0.)
        };
        return (want, 240.);
    };
    let (station, speed) = keep_station(me, leader);
    // Nobody can hold formation on a taxiing or landing leader. Circle overhead.
    let moving = smooth(110., 160., leader.pose.v.length());
    if moving >= 1. {
        return (station, speed);
    }
    let l = leader.pose.p;
    let mut circle = racetrack(p, Vec2::new(l.x, l.z), Vec2::Y, [0., 2500.]);
    let height = (l.y + 350. + 60. * me.id as f32).max(safe_height(p.x, p.z));
    circle.y = ((height - p.y) / 900.).clamp(-0.3, 0.3);
    (
        unit(circle.lerp(station, moving), circle),
        200. + (speed - 200.) * moving,
    )
}
fn slot(plane: &Plane) -> Vec3 {
    let slots = match plane.team {
        Team::Blue => &BLUE_SLOTS,
        Team::Red => &RED_SLOTS,
    };
    slots[(plane.id.max(1) - 1) as usize % 4]
}
fn keep_station(me: &Plane, leader: &Plane) -> (Vec3, f32) {
    let heading = flat(&leader.pose);
    let mut goal = leader.pose.p + frame(heading, slot(me) - slot(leader));
    goal.y = goal.y.max(safe_height(goal.x, goal.z));
    let gap = goal - me.pose.p;
    // Match the leader and close the gap. From far away, fly straight at it.
    let v = leader.pose.v + (gap * 0.35).clamp_length_max(130.);
    let far = smooth(300., 1200., gap.length());
    let want = unit(unit(v, heading).lerp(unit(gap, heading), far), heading);
    let speed = v.length().max(260. * far).clamp(150., 380.);
    // Slow to corner speed for a large turn, otherwise the radius never closes.
    let off = want.angle_between(course(&me.pose));
    let speed = speed + (speed.min(220.) - speed) * smooth(0.5, 1.2, off);
    (want, speed)
}

/// Half length of the straight legs, and turn radius.
const AWACS_TRACK: [f32; 2] = [4000., 5200.];
fn awacs_station(team: Team) -> Vec2 {
    // Fixed on the map, 28 km apart. The bay and city lie between them.
    match team {
        Team::Blue => Vec2::new(0., 14000.),
        Team::Red => Vec2::new(0., -14000.),
    }
}
/// Level direction that joins and then follows an oval around `centre` (x, z).
fn racetrack(p: Vec3, centre: Vec2, axis: Vec2, [half, radius]: [f32; 2]) -> Vec3 {
    let q = Vec2::new(p.x, p.z) - centre;
    let d = q - axis * q.dot(axis).clamp(-half, half);
    let out = d.try_normalize().unwrap_or(Vec2::new(axis.y, -axis.x));
    let inward = ((d.length() - radius) / 1500.).clamp(-1., 1.);
    let v = Vec2::new(out.y, -out.x) * (1. - inward * inward).sqrt() - out * inward;
    Vec3::new(v.x, 0., v.y)
}

/// Push away from any friendly aircraft that would pass too close within three
/// seconds. Enemies are left out, their position may not be on any scope.
fn separation(me: &Plane, planes: &[Plane]) -> Vec3 {
    let dir = course(&me.pose);
    let mut push = Vec3::ZERO;
    for other in planes
        .iter()
        .filter(|q| q.id != me.id && q.team == me.team && q.status != Status::Gone)
    {
        let radius = if me.role == Role::Awacs || other.role == Role::Awacs {
            500.
        } else {
            60.
        };
        let r = me.pose.p - other.pose.p;
        let v = me.pose.v - other.pose.v;
        let t = (-r.dot(v) / v.length_squared().max(1e-3)).clamp(0., 3.);
        let miss = r + v * t;
        let gap = miss.length();
        if gap < radius {
            // Exactly head-on both break right, which separates them.
            let side = unit(
                miss - dir * miss.dot(dir),
                unit(dir.cross(Vec3::Y), Vec3::X),
            );
            push += side * (1. - gap / radius) * 0.8;
        }
    }
    push
}
/// Bend a course along the edge of the map early enough for the turn to fit.
fn inside_map(me: &Plane, want: Vec3) -> Vec3 {
    let speed = me.pose.v.length();
    // Distance used by a 90 degree turn, including the time to roll into it.
    let room = match me.role {
        Role::Fighter => 1.3 * speed * speed / 55. + 2. * speed,
        Role::Awacs => 6000.,
    };
    let reach = Vec2::new(want.x, want.z).length();
    let p = me.pose.p;
    // Largest outward share of the course still allowed at this distance.
    let limit = |p: f32| ((EDGE - p.abs()) / room).clamp(-1., 1.) * reach;
    // Work in outward coordinates. What one axis loses goes to the other,
    // otherwise normalizing would restore the outward course.
    let out = Vec2::new(p.x.signum(), p.z.signum());
    let (max, mut w) = (
        Vec2::new(limit(p.x), limit(p.z)),
        Vec2::new(want.x, want.z) * out,
    );
    let rest = |v: f32| (reach * reach - v * v).max(0.).sqrt();
    // Keep turning the way the course already leans. Only from a dead
    // straight approach pick a side, toward the middle of the map.
    let lean = |w: f32, v: f32| {
        let side = [w, v].into_iter().find(|s| s.abs() > 0.05);
        side.unwrap_or(-1.).signum()
    };
    let dir = course(&me.pose);
    if w.x > max.x {
        w = Vec2::new(max.x, lean(dir.z * out.y, w.y) * rest(max.x));
    }
    if w.y > max.y {
        w = Vec2::new(rest(max.y), max.y);
        if w.x > max.x {
            w.x = -w.x;
        }
    }
    let w = w * out;
    Vec3::new(w.x, want.y, w.y)
}
/// Raise (or, facing a wall, sidestep) a course that would meet the ground.
/// Applies to AI orders as well.
fn over_terrain(pose: &Pose, want: Vec3) -> Vec3 {
    let p = pose.p;
    if p.y > CLEAR_SKY {
        return want;
    }
    let speed = pose.v.length().max(FIGHTER.speed[0]);
    let dir = course(pose);
    let ahead = level(dir, level(want, Vec3::NEG_Z));
    let mut side = level(want, ahead);
    let room = |h: Vec3, d: f32| p.y - safe_height(p.x + h.x * d, p.z + h.z * d);
    // Steepest climb needed to clear the sampled points. Ground far below
    // still leaves time for a pull-up, so descents are only loosely limited.
    let climb = |h: Vec3, times: &[f32]| {
        times.iter().fold(-9f32, |worst, t| {
            let k = -room(h, speed * t) / (speed * t);
            worst.max(if k > 0. { k } else { 4. * k })
        })
    };
    // Steepest dive that a 3.5 g pull-up can still round out, allowing 0.7 s
    // for the roll and the pull to take effect.
    let near = [0f32, 1., 2.5]
        .iter()
        .fold(f32::MAX, |m, t| m.min(room(ahead, speed * t)));
    let dive = if near > 0. {
        let height = (near - 0.7 * (-dir.y * speed).max(0.)).max(0.);
        let c = (1. - height * 35. / (speed * speed)).clamp(0.05, 1.);
        -(1. - c * c).sqrt() / c
    } else {
        -near / (speed * 1.5)
    };
    // Look along the nose, and along the curve toward the wanted course.
    let mut hill = climb(ahead, &[1.5, 3., 5., 8., 12.]);
    let bearing = ahead.cross(side).y.atan2(ahead.dot(side));
    let mut at = Vec3::ZERO;
    for i in 1..=8 {
        let t = 1.5 * i as f32;
        let swing = (0.27 * (t - 0.75)).min(bearing.abs()) * bearing.signum();
        at += Quat::from_rotation_y(swing) * ahead * (1.5 * speed);
        let k = -room(at, 1.) / (speed * t);
        hill = hill.max(if k > 0. { k } else { 4. * k });
    }
    let wall = hill > 0.9;
    let asked = want.y / Vec2::new(want.x, want.z).length().max(1e-4);
    let slope = dive.max(hill);
    if asked >= slope && !wall {
        return want;
    }
    if wall {
        let right = ahead.cross(Vec3::Y);
        let [a, b] = [1., -1.].map(|s| (ahead * 0.6 + right * 0.8 * s).normalize());
        let times = [2., 4., 7.];
        side = if climb(a, &times) <= climb(b, &times) {
            a
        } else {
            b
        };
    }
    let slope = slope.max(asked).clamp(-20., 2.5);
    Vec3::new(side.x, slope, side.z).normalize()
}

/// Bank to turn. Lift acts along the aircraft's own up axis and grows with
/// angle of attack. Roll and pull take time, so the nose leads the flight path.
fn fly(pose: Pose, k: &Airframe, want: Vec3, speed: f32, dt: f32) -> Pose {
    let v = pose.v.length().max(k.speed[0]);
    let dir = course(&pose);
    let body_up = pose.q * Vec3::Y;
    let side = dir.any_orthonormal_vector();
    let lift = unit(body_up - dir * body_up.dot(dir), side);
    let alpha = (-dir.dot(body_up)).atan2(dir.dot(pose.forward()));

    let want = level_reversal(dir, lift, want);
    let up = unit(Vec3::Y - dir * dir.y, lift);
    let right = dir.cross(up);
    let limit = k.load[1] * G * 0.92;

    // Wanted acceleration, split into the vertical plane and sideways. Near
    // level the climb angle comes first, with up to 60% of the lift, so a hard
    // turn low over the sea does not sink. The turn always keeps the rest.
    // Steep manoeuvres take the shortest arc.
    let ahead = want.dot(dir);
    let across = want - dir * ahead;
    let pull = (v * k.turn_gain * across.length().atan2(ahead)).min(limit);
    let arc = across.try_normalize().map_or(Vec3::ZERO, |a| a * pull);
    let climb = want.y.clamp(-1., 1.).asin() - dir.y.clamp(-1., 1.).asin();
    let rise = (v * k.turn_gain * climb).clamp(-0.6 * limit, 0.6 * limit);
    let heading = right.dot(want).atan2(flat(&pose).dot(want));
    let spare = (limit * limit - rise * rise).max(0.).sqrt();
    let turn = (v * k.turn_gain * heading).clamp(-spare, spare);
    let steep = smooth(0.7, 0.95, dir.y.abs().max(want.y.abs()));
    let rise = rise + (arc.dot(up) - rise) * steep;
    let mut across = turn + (arc.dot(right) - turn) * steep;

    let rise = rise + G * (1. - dir.y * dir.y).max(0.).sqrt();
    // Small descents push over wings level. Only a large one rolls inverted.
    let upright = match k.bank {
        Some(bank) => {
            let r = rise.max(0.7 * G);
            across = across.clamp(-r * bank.tan(), r * bank.tan());
            r
        }
        None => {
            let floor = 0.3 * G;
            rise.max(floor + (-k.load[1] * G - floor) * smooth(0.45, 0.95, -climb))
        }
    };
    let goal = unit(up * upright + right * across, lift);
    let roll = lift.cross(goal).dot(dir).atan2(lift.dot(goal));
    let rate = (k.roll_gain * roll).clamp(-k.roll_rate, k.roll_rate);
    let lift = Quat::from_axis_angle(dir, rate * dt) * lift;

    let per_g = alpha_per_g(v);
    let load = (up * rise + right * across).dot(lift) / G;
    let target = (load.clamp(k.load[0], k.load[1]) * per_g).clamp(-0.12, 0.4);
    let step = (target - alpha) * (1. - (-dt / k.load_lag).exp());
    let alpha = alpha + step.clamp(-0.9 * dt, 0.9 * dt);
    let load = alpha / per_g;

    let accel = lift * (load * G) - (Vec3::Y - dir * dir.y) * G;
    let next = unit(dir + accel * (dt / v), dir);
    let resist = G * dir.y + k.induced * load * load;
    let push = (0.8 * (speed.clamp(k.speed[0], k.speed[1]) - v))
        .clamp(k.push[0] - resist, k.push[1] - resist);
    let velocity = next * (v + push * dt).clamp(k.speed[0], k.speed[1]);
    let lift = unit(lift - next * lift.dot(next), lift);
    Pose {
        p: pose.p + (dir * v + velocity) * (0.5 * dt),
        q: attitude(next, lift, alpha),
        v: velocity,
    }
}
/// The shortest arc to a course behind the aircraft goes over the top.
/// Turn round in the horizontal plane, toward the side already banked.
fn level_reversal(dir: Vec3, lift: Vec3, want: Vec3) -> Vec3 {
    let (h, w) = (Vec3::new(dir.x, 0., dir.z), Vec3::new(want.x, 0., want.z));
    if h.length() < 0.3 || w.length() < 0.3 {
        return want;
    }
    let (h, reach) = (h.normalize(), w.length());
    let left = Vec3::Y.cross(h);
    let angle = w.dot(left).atan2(w.dot(h));
    if angle.abs() < 1.75 {
        return want;
    }
    let sign = if angle.abs() > 2.9 {
        if lift.dot(left) >= 0. {
            1.
        } else {
            -1.
        }
    } else {
        angle.signum()
    };
    let (s, c) = 1.4f32.sin_cos();
    ((h * c + left * (s * sign)) * reach + Vec3::Y * want.y).normalize()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The default start: skimming the bay toward -Z.
    fn skimming() -> Pose {
        Pose {
            p: Vec3::new(137., 8.6, 9380.),
            q: Quat::IDENTITY,
            v: Vec3::NEG_Z * 242.,
        }
    }
    fn above_ground(p: Vec3) -> f32 {
        p.y - relief::floor(p.x.into(), p.z.into()) as f32
    }
    /// Nothing may jump, snap, slip sideways or leave the flight envelope.
    fn check_motion(a: &Plane, b: &Plane, dt: f32) {
        let (p, q) = (&a.pose, &b.pose);
        assert!(q.p.is_finite() && q.v.is_finite() && q.q.is_normalized());
        assert!(
            (q.p - p.p - (p.v + q.v) * 0.5 * dt).length() < 0.02,
            "{b:?}"
        );
        assert!(p.q.angle_between(q.q) < 3.4 * dt + 2e-3, "{b:?}");
        assert!((q.v - p.v).length() < 9.2 * G * dt + 0.02, "{b:?}");
        let slip = course(q).dot(q.q * Vec3::X);
        assert!(slip.abs() < 0.01, "{slip} {b:?}");
        assert!(q.forward().dot(course(q)) > 0.9, "{b:?}");
    }
    fn bank(p: &Pose) -> f32 {
        (p.q * Vec3::Y).y.clamp(-1., 1.).acos()
    }

    #[test]
    fn eight_fighters_and_two_awacs_start_apart_and_face_to_face() {
        let player = skimming();
        let s = formation(player);
        assert_eq!(
            s.iter().map(|p| p.id).collect::<Vec<_>>(),
            Vec::from_iter(1..=10)
        );
        for p in &s {
            let red = (5..=8).contains(&p.id) || p.id == 10;
            assert_eq!(p.team == Team::Red, red);
            assert_eq!(p.role == Role::Awacs, p.id > 8);
            assert_eq!((p.status, p.hp), (Status::Flying, 1.));
            assert!(p.id == PLAYER || above_ground(p.pose.p) > 30.);
        }
        assert_eq!(
            (s[0].pose.p, s[0].pose.q, s[0].pose.v),
            (player.p, player.q, player.v)
        );
        for red in &s[4..8] {
            let d = red.pose.p - player.p;
            assert!((8000. ..10000.).contains(&d.length()), "{d}");
            assert!(d.normalize().dot(player.forward()) > 0.98);
            assert!(course(&red.pose).dot(player.forward()) < -0.98);
            assert!(d.y.abs() < 500.);
        }
        // At least two wingmen are inside a 35 degree half angle from the chase camera.
        let eye = player.p + Vec3::new(0., 6., 30.);
        let seen = s[1..4]
            .iter()
            .filter(|w| (w.pose.p - eye).normalize().dot(Vec3::NEG_Z) > 0.82)
            .count();
        assert!(seen >= 2);
        for (i, a) in s.iter().enumerate() {
            for b in &s[..i] {
                assert!(a.pose.p.distance(b.pose.p) > 60.);
            }
        }
        // Starts at the edge of the map, and on the runway, are also valid.
        for (p, v) in [
            (Vec3::new(-22000., 2500., -21000.), Vec3::NEG_Z * 200.),
            (Vec3::new(1160., 25.84, 7610.), Vec3::ZERO),
        ] {
            for plane in &formation(Pose {
                p,
                v,
                q: Quat::IDENTITY,
            })[1..]
            {
                assert!(plane.pose.p.x.abs().max(plane.pose.p.z.abs()) < EDGE);
                assert!(above_ground(plane.pose.p) > 30.);
                assert!(plane.pose.v.length() > 150.);
            }
        }
    }

    /// Fly the player along a prescribed level path and check everybody.
    /// Returns the steepest wingman bank, then the widest and the final gap.
    fn escort(mut player: Pose, seconds: i32, turn: impl Fn(f32) -> f32) -> (f32, f32, f32) {
        let mut planes = formation(player);
        let (mut steepest, mut widest) = (0f32, 0f32);
        for tick in 0..120 * seconds {
            let time = tick as f32 * DT;
            player.v = Quat::from_rotation_y(-turn(time) * DT) * player.v;
            player.p += player.v * DT;
            player.q = Quat::from_rotation_arc(Vec3::NEG_Z, player.v.normalize());
            planes[0].pose = player;
            let before = planes.clone();
            advance(&mut planes, &[], time, DT);
            assert_eq!(planes[0].pose.p, player.p);
            for (a, b) in before.iter().zip(&planes).skip(1) {
                check_motion(a, b, DT);
                assert!(above_ground(b.pose.p) > 15., "{time} {b:?}");
            }
            for w in &planes[1..4] {
                steepest = steepest.max(bank(&w.pose));
                let gap = w.pose.p.distance(player.p);
                widest = widest.max(gap);
                assert!(gap > 30., "{time} {gap} {w:?}");
            }
        }
        let last = planes[1..4]
            .iter()
            .map(|w| w.pose.p.distance(player.p))
            .fold(0., f32::max);
        (steepest, widest, last)
    }

    #[test]
    fn everyone_crosses_the_bay_and_wingmen_follow_a_turning_player() {
        // The default start, 8.6 m above the sea.
        let (bank, gap, _) = escort(skimming(), 30, |_| 0.);
        assert!(bank < 0.6 && gap < 200., "{bank} {gap}");
        // Straight, a right turn through 180 degrees, straight again.
        let player = Pose {
            p: Vec3::new(137., 1800., 9380.),
            ..skimming()
        };
        let (bank, gap, _) = escort(
            player,
            45,
            |t| if (5. ..31.2).contains(&t) { 0.12 } else { 0. },
        );
        assert!(bank > 0.8, "wingmen must bank to turn, got {bank}");
        assert!(gap < 450., "{gap}");
        // Outturned by the player for 20 s at about 7 g, then catching up.
        let (_, gap, last) = escort(player, 60, |t| if t < 20. { 0.3 } else { 0. });
        assert!(gap < 2500. && last < 450., "{gap} {last}");
    }

    #[test]
    fn hard_turns_low_over_the_bay_do_not_sink() {
        let mut planes = formation(skimming());
        for tick in 0..120 * 40 {
            // Opposite headings every five seconds.
            let side = if tick / 600 % 2 == 0 { 1. } else { -1. };
            let orders = [2, 3, 4].map(|id| Order {
                id,
                direction: Vec3::new(side, -0.2, 0.05),
                speed: 260.,
                ..Order::default()
            });
            let before = planes.clone();
            advance(&mut planes, &orders, 0., DT);
            for (a, b) in before[1..4].iter().zip(&planes[1..4]) {
                check_motion(a, b, DT);
                assert!(above_ground(b.pose.p) > 10., "{tick} {b:?}");
            }
        }
    }

    #[test]
    fn first_draft_ridge_collision_stays_fixed() {
        // Aircraft 3 met this ridge at tick 1171 of the arbitrary orders test
        // before terrain was sampled along the curve of the turn.
        let mut one = [Plane {
            id: 3,
            pose: Pose {
                p: Vec3::new(-6711.708, 2956.402, -3173.0889),
                q: Quat::from_xyzw(0.063120835, 0.463341, -0.031525366, 0.88336694),
                v: Vec3::new(-157.63843, 38.48095, -108.8433),
            },
            ..Plane::default()
        }];
        let order = |tick| Order {
            id: 3,
            direction: if tick < 840 {
                Vec3::new(-0.77194893, -0.029765308, 0.5456575)
            } else {
                Vec3::new(0.3832829, 0.16405623, -0.71063066)
            },
            speed: if tick < 840 { 195.21747 } else { 277.74503 },
            ..Order::default()
        };
        for tick in 812..1260 {
            advance(&mut one, &[order(tick)], 0., DT);
            assert!(above_ground(one[0].pose.p) > 20., "{tick} {:?}", one[0]);
        }
    }

    #[test]
    fn fast_aircraft_turn_back_before_every_edge_and_corner() {
        let mut deepest = 0f32;
        for (p, d) in [
            (Vec3::new(19000., 4500., 3000.), Vec3::X),
            (Vec3::new(3000., 4500., -19000.), Vec3::NEG_Z),
            (Vec3::new(-19000., 4500., 0.), Vec3::new(-1., 0., 0.01)),
            (Vec3::new(18000., 4500., 18000.), Vec3::new(1., 0., 1.)),
        ] {
            let d = d.normalize();
            let mut one = [Plane {
                id: 5,
                team: Team::Red,
                pose: cruising(p, d, 360.),
                ..Plane::default()
            }];
            let order = [Order {
                id: 5,
                direction: d,
                speed: 360.,
                ..Order::default()
            }];
            for _ in 0..120 * 60 {
                advance(&mut one, &order, 0., DT);
                let p = one[0].pose.p;
                deepest = deepest.max(p.x.abs().max(p.z.abs()));
            }
        }
        assert!(deepest < 24000., "{deepest}");
    }

    #[test]
    fn unseen_enemies_do_not_change_a_course() {
        let me = Plane {
            id: 2,
            pose: cruising(Vec3::new(0., 3000., 6000.), Vec3::NEG_Z, 240.),
            ..Plane::default()
        };
        let mut other = Plane {
            id: 5,
            team: Team::Red,
            pose: cruising(Vec3::new(5., 3000., 5700.), Vec3::Z, 240.),
            ..Plane::default()
        };
        assert_eq!(separation(&me, &[me, other]), Vec3::ZERO);
        other.team = Team::Blue;
        assert!(separation(&me, &[me, other]).length() > 0.1);
    }

    #[test]
    fn arbitrary_orders_in_the_mountains_never_hit_the_ground_or_leave_the_map() {
        let mut planes = formation(Pose {
            p: Vec3::new(-6000., 2600., -2000.),
            ..skimming()
        });
        let mut seed = 7u32;
        let mut orders = Vec::new();
        for tick in 0..120 * 300 {
            if tick % 420 == 0 {
                let mut random = || {
                    seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
                    (seed >> 8) as f32 / (1 << 23) as f32 - 1.
                };
                orders = (2..=8)
                    .map(|id| Order {
                        id,
                        direction: Vec3::new(random(), 0.7 * random() - 0.2, random()),
                        speed: 270. + 90. * random(),
                        ..Order::default()
                    })
                    .collect();
            }
            let before = planes.clone();
            advance(&mut planes, &orders, 0., DT);
            for (a, b) in before[1..8].iter().zip(&planes[1..8]) {
                check_motion(a, b, DT);
                let height = above_ground(b.pose.p);
                assert!(height > 0., "{tick} {b:?}");
                assert!(b.pose.p.x.abs().max(b.pose.p.z.abs()) < 24500.);
            }
        }
    }

    #[test]
    fn an_order_rolls_then_turns_and_terrain_overrides_a_dive() {
        let start = |id| Plane {
            id,
            pose: cruising(Vec3::new(0., 2500., 6000.), Vec3::NEG_Z, 240.),
            ..Plane::default()
        };
        let order = |id, direction| {
            [Order {
                id,
                direction,
                speed: 300.,
                ..Order::default()
            }]
        };
        let mut one = [start(2)];
        for tick in 0..120 * 12 {
            let before = one;
            advance(&mut one, &order(2, Vec3::X), 0., DT);
            check_motion(&before[0], &one[0], DT);
            if tick == 12 {
                // Rolling has begun, but the flight path has hardly moved.
                assert!(bank(&one[0].pose) > 0.1);
                assert!(course(&one[0].pose).dot(Vec3::NEG_Z) > 0.999);
            }
            if tick == 240 {
                assert!(bank(&one[0].pose) > 1.);
            }
        }
        assert!(course(&one[0].pose).dot(Vec3::X) > 0.99);
        assert!(bank(&one[0].pose) < 0.15);
        for down in [Vec3::NEG_Y, Vec3::new(0.5, -0.8, 0.3).normalize()] {
            let mut one = [start(3)];
            for _ in 0..120 * 40 {
                advance(&mut one, &order(3, down), 0., DT);
                assert!(above_ground(one[0].pose.p) > 10., "{:?}", one[0]);
            }
        }
    }

    #[test]
    fn awacs_cruises_its_track_and_wrecks_or_the_player_are_never_moved() {
        let mut planes = formation(skimming());
        planes[2].status = Status::Falling;
        planes[6].status = Status::Gone;
        let start = planes.clone();
        let mut steepest = 0f32;
        // One lap takes about five minutes.
        for i in 0..320 * 30 {
            advance(&mut planes, &[], i as f32 / 30., 1. / 30.);
            for a in &planes[8..] {
                assert!((a.pose.p.y - AWACS_ALTITUDE).abs() < 150., "{a:?}");
                assert!(a.pose.p.x.abs() < 11000. && a.pose.p.z.abs() < 21000.);
                steepest = steepest.max(bank(&a.pose));
            }
        }
        assert!((0.2..0.55).contains(&steepest), "{steepest}");
        for i in [0, 2, 6] {
            assert_eq!(planes[i].pose.p, start[i].pose.p);
            assert_eq!(planes[i].status, start[i].status);
        }
        assert_eq!(planes.len(), 10);
        // The others are still flying, inside the map.
        for i in [1, 3, 4, 5, 7] {
            let p = &planes[i].pose;
            assert!(
                above_ground(p.p) > 15. && p.v.length() > 100.,
                "{:?}",
                planes[i]
            );
            assert!(p.p.x.abs().max(p.p.z.abs()) < EDGE);
        }
    }
}
