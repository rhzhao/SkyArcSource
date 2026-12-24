use super::*;
use sky_sim::ordnance;
use sky_world::{battle, relief};
use std::collections::HashMap;

const G: f32 = 9.81;
const MUZZLE: f32 = 1000.;
const GUN_INTERVAL: f32 = 1. / 40.;
const GUN_ENERGY: f32 = 0.055;
/// Launch and seeker half angles off the nose.
const CONE: f32 = 60. * std::f32::consts::PI / 180.;
const SEEKER: f32 = 75. * std::f32::consts::PI / 180.;
const FUZE: f32 = 12.;
/// Warhead of a ground missile and of a bomb. 1.5 fells an ordinary building.
const WARHEAD: f32 = 1.5;
const BOMB: f32 = 2.;
/// A bomb bursting on open ground still hurts walls this close, less with distance.
const SPLASH: f32 = 16.;
/// Added to the speed of the aircraft when a ground missile leaves the rail.
const KICK: f32 = 240.;
/// Without a point a ground missile makes for one this far along the nose.
const AHEAD: f32 = 30_000.;
/// Seconds a ground missile or a bomb may fly.
const GUIDED: f32 = 40.;
const FALL: f32 = 90.;
/// No bomb leaves the rack closer to the ground, or on the runway.
const SAFE: f32 = 15.;
/// Highest value the terrain survey can store.
const PEAK: f32 = 3840.;

/// Playfield flight model of one air-to-air missile. Bombs and ground missiles fly
/// by sky_sim::ordnance instead.
struct Motor {
    boost: f32,
    thrust: f32,
    top: f32,
    drag: f32,
    turn: f32,
    ttl: f32,
    energy: f32,
}
fn motor(kind: Kind) -> Motor {
    match kind {
        Kind::Infrared => Motor {
            boost: 4.,
            thrust: 160.,
            top: 850.,
            drag: 20.,
            turn: 350.,
            ttl: 13.,
            energy: 0.85,
        },
        _ => Motor {
            boost: 8.,
            thrust: 120.,
            top: 1100.,
            drag: 12.,
            turn: 300.,
            ttl: 34.,
            energy: 1.1,
        },
    }
}
fn homing(kind: Kind) -> bool {
    matches!(kind, Kind::Radar | Kind::Infrared)
}

/// Per aircraft timers. Ammunition lives in Plane.
struct Deck {
    gun: f32,
    missile: f32,
    flare: f32,
}
impl Default for Deck {
    fn default() -> Self {
        Self {
            gun: -1.,
            missile: 0.,
            flare: 0.,
        }
    }
}
#[derive(Default)]
pub struct Arsenal {
    decks: HashMap<Id, Deck>,
    count: Id,
}
impl Arsenal {
    /// Caller validates selection via Scope and sets locked. No direct writes to plane status or hp.
    /// Decrement ammo, move shots, append timestamped Launch, Hit, BuildingHit, Explosion and Decoy events.
    /// Hit energy in hp (health 1). For terrain collision append Impact. BuildingHit carries stable id.
    ///
    /// Launch: every missile and flare, and the first round of each gun burst.
    /// Decoy: a missile left its target. source = flare owner, target = missile id.
    /// Planes must already hold this tick's pose.
    pub fn advance(&mut self, s: &mut Snapshot, orders: &[Order], rules: &Rules, dt: f32) {
        for deck in self.decks.values_mut() {
            deck.gun -= dt;
            deck.missile -= dt;
            deck.flare -= dt;
        }
        // Flares answer missiles already in flight, whatever the order of commands.
        let inbound = s.shots.len();
        for order in orders {
            self.fire(s, order, rules, inbound, dt);
        }
        let flares: Vec<_> = s
            .shots
            .iter()
            .filter(|x| x.kind == Kind::Flare)
            .map(|x| (x.id, x.p, x.v))
            .collect();
        let Snapshot {
            shots,
            planes,
            events,
            wind,
            time,
            wards,
            ..
        } = s;
        let (wind, time) = (*wind, *time);
        shots.retain_mut(|shot| advance_shot(shot, planes, &flares, wards, events, wind, time, dt));
    }

    /// Plane and shot ids share Projectile.target, so shots start above every plane slot.
    fn id(&mut self) -> Id {
        self.count += 1;
        1000 + self.count
    }

    fn fire(&mut self, s: &mut Snapshot, order: &Order, rules: &Rules, inbound: usize, dt: f32) {
        let Some(k) = s.planes.iter().position(|p| p.id == order.id) else {
            return;
        };
        let me = s.planes[k];
        if me.status != Status::Flying {
            return;
        }
        let command = &order.command;
        let target = me.locked.and_then(|id| s.plane(id)).copied();
        let armed = me.role == Role::Fighter;

        if (command.flare || command.launch == Some(Kind::Flare)) && me.flares > 0 {
            let deck = self.decks.entry(me.id).or_default();
            if deck.flare <= 0. {
                deck.flare = 0.2;
                let id = self.id();
                s.planes[k].flares -= 1;
                let side = if id % 2 == 0 { 1. } else { -1. };
                let v = me.pose.v * 0.8 + me.pose.q * Vec3::new(18. * side, -22., 0.);
                let flare = Projectile {
                    id,
                    ttl: 4.,
                    ..shot(&me, Kind::Flare, Vec3::new(1.2 * side, -0.8, 5.), v)
                };
                launch_event(s, &flare);
                s.shots.push(flare);
                decoy(s, inbound, &me, id);
            }
        }

        if let Some(kind @ (Kind::Radar | Kind::Infrared | Kind::Ground | Kind::Bomb)) = command.launch {
            let ready = self.decks.entry(me.id).or_default().missile <= 0.;
            let stock = match kind {
                Kind::Radar => me.fox > 0,
                Kind::Infrared => me.ir > 0,
                Kind::Bomb => me.bombs > 0,
                _ => me.ag > 0,
            };
            let (near, far) = match kind {
                Kind::Radar => (rules.radar_min, rules.radar_max),
                _ => (rules.ir_min, rules.ir_max),
            };
            // An air-to-air shot without a lock flies straight. A locked one
            // stays on the rail until the target is inside the envelope.
            let valid = !homing(kind)
                || me.locked.is_none()
                || target.is_some_and(|t| {
                    let to = t.pose.p - me.pose.p;
                    t.status == Status::Flying
                        && t.team != me.team
                        && (near..=far).contains(&to.length())
                        && me.pose.forward().angle_between(to) < CONE
                });
            let clear = kind != Kind::Bomb || !below(me.pose.p - Vec3::Y * SAFE);
            if armed && ready && stock && valid && clear {
                self.decks.entry(me.id).or_default().missile =
                    if kind == Kind::Ground { 2. } else { 0.6 };
                match kind {
                    Kind::Radar => s.planes[k].fox -= 1,
                    Kind::Infrared => s.planes[k].ir -= 1,
                    Kind::Bomb => s.planes[k].bombs -= 1,
                    _ => s.planes[k].ag -= 1,
                }
                let id = self.id();
                let side = if id % 2 == 0 { 1. } else { -1. };
                let speed = me.pose.v.length();
                let v = match kind {
                    Kind::Bomb => me.pose.v,
                    Kind::Ground => me.pose.forward() * (speed + KICK),
                    _ => me.pose.forward() * (speed + 40.),
                };
                // ordnance takes None for a bomb and Some for a missile, so a bomb
                // never keeps the point of its command and a missile always has one.
                let aim = (kind == Kind::Ground).then(|| {
                    let given = command.aim.filter(|a| a.is_finite());
                    given.unwrap_or(me.pose.p + me.pose.forward() * AHEAD)
                });
                let missile = Projectile {
                    id,
                    target: if homing(kind) { me.locked } else { None },
                    aim,
                    ttl: match kind {
                        Kind::Bomb => FALL,
                        Kind::Ground => GUIDED,
                        _ => motor(kind).ttl,
                    },
                    ..shot(&me, kind, Vec3::new(2.5 * side, -1.5, 0.), v)
                };
                launch_event(s, &missile);
                s.shots.push(missile);
            }
        }

        if (command.gun || command.launch == Some(Kind::Gun)) && armed && me.gun > 0 {
            let deck = self.decks.entry(me.id).or_default();
            if deck.gun <= 1e-4 {
                let burst = deck.gun < -0.25;
                // Carry the remainder within a burst for an even rate of fire.
                deck.gun = GUN_INTERVAL + if deck.gun < -dt { 0. } else { deck.gun };
                let id = self.id();
                s.planes[k].gun -= 1;
                let dir = gun_line(&me, target.as_ref(), rules.gun_range);
                let spread = Vec3::new(chance(id, 1) - 0.5, chance(id, 2) - 0.5, 0.) * 0.005;
                let v = me.pose.v + (dir + me.pose.q * spread).normalize() * MUZZLE;
                let round = Projectile {
                    id,
                    ttl: rules.gun_range / v.length(),
                    ..shot(&me, Kind::Gun, Vec3::new(0.9, 0.2, -7.), v)
                };
                if burst {
                    launch_event(s, &round);
                }
                s.shots.push(round);
            }
        }
    }
}

fn shot(me: &Plane, kind: Kind, mount: Vec3, v: Vec3) -> Projectile {
    let p = me.pose.p + me.pose.q * mount;
    Projectile {
        owner: me.id,
        team: me.team,
        kind,
        p,
        v,
        trail_start: p,
        ..Projectile::default()
    }
}
fn launch_event(s: &mut Snapshot, shot: &Projectile) {
    s.events.push(Event {
        kind: EventKind::Launch,
        p: shot.p,
        v: shot.v,
        source: shot.owner,
        target: shot.target.unwrap_or(0),
        weapon: shot.kind,
        time: s.time,
        ..Event::default()
    });
}
/// Repeatable pseudo random value in 0..1.
fn chance(a: u32, b: u32) -> f32 {
    let mut h = a.wrapping_mul(0x9e37_79b9) ^ b.wrapping_mul(0x85eb_ca6b);
    h = (h ^ (h >> 16)).wrapping_mul(0x45d9_f3b5);
    h = (h ^ (h >> 15)).wrapping_mul(0x2c1b_3c6d);
    ((h ^ (h >> 16)) >> 8) as f32 / (1u32 << 24) as f32
}
/// Each flare gets one roll against every missile chasing its owner. Only the
/// first `inbound` shots count, the rest were launched on this same tick.
fn decoy(s: &mut Snapshot, inbound: usize, me: &Plane, flare: Id) {
    for shot in &mut s.shots[..inbound] {
        let (reach, odds) = match shot.kind {
            Kind::Infrared => (4000., 0.45),
            Kind::Radar => (6000., 0.2),
            _ => continue,
        };
        if shot.target == Some(me.id)
            && shot.p.distance(me.pose.p) < reach
            && chance(shot.id, flare) < odds
        {
            shot.target = Some(flare);
            s.events.push(Event {
                kind: EventKind::Decoy,
                p: shot.p,
                v: shot.v,
                source: me.id,
                target: shot.id,
                weapon: shot.kind,
                time: s.time,
                ..Event::default()
            });
        }
    }
}
/// Point to fly to for a constant-velocity target, relative to the shooter.
fn lead(to: Vec3, v: Vec3, speed: f32) -> Vec3 {
    let mut t = to.length() / speed;
    for _ in 0..3 {
        t = ((to + v * t).length() / speed).min(30.);
    }
    to + v * t
}
/// Along the nose, or onto a locked target close to it. The limit exceeds the
/// angle of attack, since a pursuing nose rides above the line to the target.
fn gun_line(me: &Plane, target: Option<&Plane>, range: f32) -> Vec3 {
    let nose = me.pose.forward();
    let Some(t) = target.filter(|t| t.status == Status::Flying && t.team != me.team) else {
        return nose;
    };
    let to = t.pose.p - me.pose.p;
    if to.length() > range {
        return nose;
    }
    let ahead = lead(to, t.pose.v - me.pose.v, MUZZLE);
    let drop = 0.5 * G * (ahead.length() / MUZZLE).powi(2);
    let dir = (ahead + Vec3::Y * drop).normalize_or(nose);
    if dir.angle_between(nose) < 0.12 {
        dir
    } else {
        nose
    }
}

/// Fuselage, wing and tail of Arc 07 from arc09.mesh, or the AWACS liner.
fn shapes(role: Role) -> &'static [(Vec3, Vec3)] {
    const FIGHTER: [(Vec3, Vec3); 3] = [
        (Vec3::new(0., 0.2, -1.4), Vec3::new(2., 1., 9.)),
        (Vec3::new(0., 0.1, 2.), Vec3::new(8., 0.8, 2.2)),
        (Vec3::new(0., 1.3, 5.8), Vec3::new(4.7, 2., 1.9)),
    ];
    const LINER: [(Vec3, Vec3); 2] = [
        (Vec3::new(0., 3.5, 0.), Vec3::new(2.6, 5., 18.7)),
        (Vec3::new(0., 2.5, 1.), Vec3::new(18.8, 1.5, 6.)),
    ];
    match role {
        Role::Fighter => &FIGHTER,
        Role::Awacs => &LINER,
    }
}
/// Spot the seeker favours. Wings come up often so that they get shot off.
fn aim_spot(plane: &Plane, missile: Id) -> Vec3 {
    let r = chance(missile, 7);
    let side = if r < 0.4 { -1. } else { 1. };
    match (plane.role, r < 0.8) {
        (Role::Fighter, true) => Vec3::new(7.2 * side, 0.1, 2.),
        (Role::Fighter, false) => Vec3::new(0., 1., 5.),
        (Role::Awacs, true) => Vec3::new(12. * side, 2.5, 1.),
        (Role::Awacs, false) => Vec3::new(0., 3.5, 10.),
    }
}
/// First entry of segment a..b into the padded shape: fraction and nearest skin point.
fn strike(role: Role, a: Vec3, b: Vec3, pad: f32) -> Option<(f32, Vec3)> {
    let d = b - a;
    let mut first: Option<(f32, Vec3)> = None;
    for &(center, half) in shapes(role) {
        let (o, h) = (a - center, half + Vec3::splat(pad));
        let (mut enter, mut leave) = (0f32, 1f32);
        for i in 0..3 {
            if d[i].abs() < 1e-6 {
                if o[i].abs() > h[i] {
                    leave = -1.;
                }
            } else {
                let (u, v) = ((-h[i] - o[i]) / d[i], (h[i] - o[i]) / d[i]);
                enter = enter.max(u.min(v));
                leave = leave.min(u.max(v));
            }
        }
        if enter <= leave && first.map_or(true, |(t, _)| enter < t) {
            first = Some((enter, center + (o + d * enter).clamp(-half, half)));
        }
    }
    first
}
fn below(p: Vec3) -> bool {
    p.y < PEAK && p.y <= relief::floor(p.x.into(), p.z.into()) as f32
}
/// Fraction of a..b where it first meets land or water. Samples every 3 m, finer
/// than the 16 m survey, so a ridge between two clear ends still counts.
pub(crate) fn terrain(a: Vec3, b: Vec3) -> Option<f32> {
    if below(a) {
        return Some(0.);
    }
    let n = (a.distance(b) / 3.).ceil().max(1.);
    let mut lo = 0.;
    for i in 1..=n as usize {
        let mut hi = i as f32 / n;
        if below(a.lerp(b, hi)) {
            for _ in 0..6 {
                let mid = 0.5 * (lo + hi);
                if below(a.lerp(b, mid)) {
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

enum Struck {
    Plane(Plane, Vec3),
    Building(BuildingId),
    Ground,
    Flare,
}
fn steer(shot: &mut Projectile, planes: &[Plane], flares: &[(Id, Vec3, Vec3)], turn: f32, dt: f32) {
    let speed = shot.v.length().max(1.);
    let nose = shot.v / speed;
    let mut want = None;
    if let Some(id) = shot.target {
        let seen = planes
            .iter()
            .find(|p| p.id == id && p.status == Status::Flying)
            .map(|p| (p.pose.p + p.pose.q * aim_spot(p, shot.id), p.pose.v))
            .or_else(|| flares.iter().find(|f| f.0 == id).map(|f| (f.1, f.2)));
        match seen {
            Some((p, v)) if nose.angle_between(p - shot.p) < SEEKER => {
                want = Some(lead(p - shot.p, v, speed));
            }
            _ => shot.target = None, // no second look
        }
    }
    let Some(want) = want.and_then(|w| w.try_normalize()) else {
        return;
    };
    let (angle, limit) = (nose.angle_between(want), turn / speed * dt);
    let dir = if angle <= limit {
        want
    } else {
        let axis = nose
            .cross(want)
            .try_normalize()
            .unwrap_or_else(|| nose.any_orthonormal_vector());
        Quat::from_axis_angle(axis, limit) * nose
    };
    shot.v = dir.normalize() * speed;
}
/// Move one shot. False removes it.
fn advance_shot(
    shot: &mut Projectile,
    planes: &[Plane],
    flares: &[(Id, Vec3, Vec3)],
    wards: &[Ward],
    events: &mut Vec<Event>,
    wind: Vec3,
    time: f32,
    dt: f32,
) -> bool {
    let age = shot.age; // before this step
    shot.age += dt;
    if shot.age > shot.ttl {
        return false;
    }
    let a = shot.p;
    let mut end = None;
    let (energy, trail, pad) = match shot.kind {
        Kind::Gun => {
            shot.v.y -= G * dt;
            (GUN_ENERGY, 30., 0.5)
        }
        Kind::Flare => {
            shot.v = wind + (shot.v - wind) * (-1.2 * dt).exp();
            shot.v.y -= 8. * dt;
            (0., 25., 0.)
        }
        kind @ (Kind::Bomb | Kind::Ground) => {
            let mut p = a;
            ordnance::advance(&mut p, &mut shot.v, shot.aim, age, wind, dt);
            end = Some(p);
            match kind {
                Kind::Bomb => (BOMB, 0., 0.5),
                _ => (WARHEAD, 700., 1.5),
            }
        }
        kind => {
            let m = motor(kind);
            let speed = shot.v.length();
            let next = if shot.age < m.boost {
                (speed + m.thrust * dt).min(m.top.max(speed))
            } else {
                (speed - m.drag * dt).max(speed.min(250.))
            };
            shot.v *= next / speed.max(1.);
            steer(shot, planes, flares, m.turn, dt);
            (m.energy, 700., 1.5)
        }
    };
    let b = end.unwrap_or(a + shot.v * dt);

    // Earliest contact on this step wins. t is the segment fraction.
    let mut contact: Option<(f32, Struck, f32)> = None;
    let mut offer = |t: f32, what: Struck, scale: f32| {
        if contact.as_ref().map_or(true, |c| t < c.0) {
            contact = Some((t, what, scale));
        }
    };
    if let Some(t) = terrain(a, b) {
        offer(t, Struck::Ground, 1.);
    }
    if shot.kind != Kind::Flare {
        if let Some(hit) = battle::hit_live(a, b, wards) {
            offer(hit.t, Struck::Building(hit.id), 1.);
        }
        for plane in planes {
            if plane.team == shot.team || plane.status != Status::Flying {
                continue;
            }
            // Aircraft have already moved, so sweep relative to their own motion.
            let (from, to) = (plane.pose.p - plane.pose.v * dt, plane.pose.p);
            if (b - to).length_squared() > 200. * 200. {
                continue;
            }
            let inv = plane.pose.q.conjugate();
            let (la, lb) = (inv * (a - from), inv * (b - to));
            if let Some((t, local)) = strike(plane.role, la, lb, pad) {
                offer(t, Struck::Plane(*plane, local), 1.);
            }
            if homing(shot.kind) && shot.target == Some(plane.id) {
                // Proximity fuze at closest approach to the chosen spot.
                let spot = aim_spot(plane, shot.id);
                let d = lb - la;
                let t = -(la - spot).dot(d) / d.length_squared().max(1e-6);
                let miss = (la + d * t).distance(spot);
                if (0. ..=1.).contains(&t) && miss < FUZE {
                    offer(t, Struck::Plane(*plane, spot), 1. - 0.5 * miss / FUZE);
                }
            }
        }
        if let Some(f) = flares.iter().find(|f| shot.target == Some(f.0)) {
            if b.distance(f.1) < 12. {
                offer(1., Struck::Flare, 1.);
            }
        }
    }

    let Some((t, what, scale)) = contact else {
        shot.p = b;
        shot.trail_start = b + (shot.trail_start - b).clamp_length_max(trail);
        return true;
    };
    if shot.kind == Kind::Flare {
        return false;
    }
    let mut event = Event {
        p: a.lerp(b, t),
        v: shot.v,
        source: shot.owner,
        weapon: shot.kind,
        energy: energy * scale,
        time,
        ..Event::default()
    };
    let (mut drift, mut open) = (Vec3::ZERO, false);
    match what {
        Struck::Plane(plane, local) => {
            event.kind = EventKind::Hit;
            event.target = plane.id;
            event.part = battle::parts::classify(local);
            // Skin point in the plane's current pose, so the engine can recover local.
            event.p = plane.pose.p + plane.pose.q * local;
            drift = plane.pose.v;
            events.push(event);
        }
        Struck::Building(id) => {
            event.kind = EventKind::BuildingHit;
            event.building = id;
            events.push(event);
        }
        Struck::Ground => {
            event.kind = EventKind::Impact;
            events.push(event);
            open = shot.kind == Kind::Bomb;
        }
        Struck::Flare => {}
    }
    if shot.kind != Kind::Gun {
        events.push(Event {
            kind: EventKind::Explosion,
            v: drift,
            ..event
        });
    }
    if open {
        for (building, p, distance) in strike::splash(event.p, SPLASH, wards) {
            events.push(Event {
                kind: EventKind::BuildingHit,
                p,
                building,
                energy: BOMB * (1. - 0.8 * distance / SPLASH),
                ..event
            });
        }
    }
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Two planes heading -Z at 4.5 km, above all terrain. Red flies `gap` metres ahead.
    fn range(gap: f32) -> Snapshot {
        let plane = |id, team, z| Plane {
            id,
            team,
            pose: Pose {
                p: Vec3::new(0., 4500., z),
                q: Quat::IDENTITY,
                v: Vec3::new(0., 0., -250.),
            },
            ..Plane::default()
        };
        Snapshot {
            planes: vec![plane(1, Team::Blue, 0.), plane(5, Team::Red, -gap)],
            ..Snapshot::default()
        }
    }
    fn run(
        s: &mut Snapshot,
        seconds: f32,
        mut command: impl FnMut(usize, &Snapshot) -> [Command; 2],
    ) {
        let (mut arsenal, rules) = (Arsenal::default(), Rules::default());
        for tick in 0..(seconds / DT) as usize {
            s.time += DT;
            for p in &mut s.planes {
                p.pose.p += p.pose.v * DT;
            }
            let [blue, red] = command(tick, &*s);
            let order = |id, command| Order {
                id,
                command,
                ..Order::default()
            };
            arsenal.advance(s, &[order(1, blue), order(5, red)], &rules, DT);
        }
    }
    fn count(s: &Snapshot, kind: EventKind) -> usize {
        s.events.iter().filter(|e| e.kind == kind).count()
    }
    fn launch(tick: usize, kind: Kind) -> Command {
        Command {
            launch: (tick == 0).then_some(kind),
            ..Command::default()
        }
    }

    #[test]
    fn locked_missiles_hit_and_unlocked_ones_do_not_track() {
        for (kind, gap, seconds) in [(Kind::Radar, 9000., 25.), (Kind::Infrared, 2500., 12.)] {
            let mut s = range(gap);
            // Off the launch axis, so a straight flight cannot hit by luck.
            s.planes[1].pose.p.x = 0.2 * gap;
            let mut free = s.clone();
            s.planes[0].locked = Some(5);
            run(&mut s, seconds, |t, _| {
                [launch(t, kind), Command::default()]
            });
            let hit = s
                .events
                .iter()
                .find(|e| e.kind == EventKind::Hit)
                .expect("hit");
            assert_eq!((hit.source, hit.target, hit.weapon), (1, 5, kind));
            assert!(hit.energy > 0.4 && hit.time > 0.);
            assert_eq!(
                (count(&s, EventKind::Hit), count(&s, EventKind::Explosion)),
                (1, 1)
            );
            assert_eq!(s.planes[1].hp, 1., "damage belongs to the engine");

            run(&mut free, seconds, |t, _| {
                [launch(t, kind), Command::default()]
            });
            assert_eq!(
                (
                    count(&free, EventKind::Launch),
                    count(&free, EventKind::Hit)
                ),
                (1, 0)
            );
        }
    }

    #[test]
    fn flares_draw_a_missile_away() {
        let mut s = range(3000.);
        s.planes[0].locked = Some(5);
        run(&mut s, 14., |t, s| {
            let chased = s.shots.iter().any(|x| x.target == Some(5) && x.age > 1.);
            [
                launch(t, Kind::Infrared),
                Command {
                    flare: chased,
                    ..Command::default()
                },
            ]
        });
        assert_eq!(
            (count(&s, EventKind::Decoy), count(&s, EventKind::Hit)),
            (1, 0)
        );
        assert!(s.planes[1].flares < 24 && s.shots.is_empty());
    }

    #[test]
    fn gun_hits_in_range_and_missiles_respect_the_envelope() {
        let mut s = range(600.);
        s.planes[0].locked = Some(5);
        s.planes[0].pose.q = Quat::from_rotation_x(0.07); // angle of attack at 180 m/s
        run(&mut s, 2., |t, _| {
            [
                Command {
                    gun: t < 120,
                    ..launch(t, Kind::Radar)
                },
                Command::default(),
            ]
        });
        assert_eq!((s.planes[0].gun, s.planes[0].fox), (280, 4));
        assert!(count(&s, EventKind::Hit) > 20);

        let mut far = range(3000.);
        far.planes[0].locked = Some(5);
        run(&mut far, 3., |t, _| {
            [
                Command {
                    gun: t < 120,
                    ..Command::default()
                },
                Command::default(),
            ]
        });
        assert_eq!((count(&far, EventKind::Hit), far.shots.len()), (0, 0));
    }

    #[test]
    fn a_flare_ignores_missiles_launched_on_the_same_tick() {
        for flip in [false, true] {
            let mut s = range(3000.);
            s.planes[0].locked = Some(5);
            let order = |id, command| Order {
                id,
                command,
                ..Order::default()
            };
            let flare = Command {
                flare: true,
                ..Command::default()
            };
            let mut orders = [order(1, launch(0, Kind::Infrared)), order(5, flare)];
            if flip {
                orders.reverse();
            }
            Arsenal::default().advance(&mut s, &orders, &Rules::default(), DT);
            assert_eq!(count(&s, EventKind::Launch), 2);
            assert_eq!(count(&s, EventKind::Decoy), 0);
            let missile = s.shots.iter().find(|x| x.kind == Kind::Infrared);
            assert_eq!(missile.unwrap().target, Some(5));
        }
    }

    pub(super) fn strike_ground(from: Vec3, aim: Vec3) -> Snapshot {
        let mut s = range(9000.);
        let dir = (aim - from).normalize();
        s.planes[0].pose = Pose {
            p: from,
            q: Quat::from_rotation_arc(Vec3::NEG_Z, dir),
            v: dir * 200.,
        };
        run(&mut s, 15., |t, _| {
            let command = Command {
                aim: Some(aim),
                ..launch(t, Kind::Ground)
            };
            [command, Command::default()]
        });
        s
    }

    #[test]
    fn ground_missile_reaches_the_runway() {
        let runway = Vec3::new(1160., 24.07, 6200.);
        let s = strike_ground(Vec3::new(1160., 800., 9000.), runway);
        let hit = s.events.iter().find(|e| e.kind == EventKind::Impact);
        let hit = hit.expect("runway impact");
        assert!(hit.p.distance(runway) < 5., "{:?}", hit.p);
        assert_eq!((hit.building, hit.weapon), (0, Kind::Ground));
        assert_eq!(count(&s, EventKind::Explosion), 1);
    }

    #[test]
    fn terrain_stops_a_segment_that_starts_below_or_crosses_a_summit() {
        let floor = |x: f32, z: f32| relief::floor(x.into(), z.into()) as f32;
        let runway = Vec3::new(1160., 24.07, 6200.);
        assert_eq!(terrain(runway - Vec3::Y, runway + Vec3::Y * 5.), Some(0.));

        let node = |i: i32| i as f32 * 256.;
        let (x, z) = (-60..=60)
            .flat_map(|i| (-60..=60).map(move |j| (node(i), node(j))))
            .max_by(|a, b| floor(a.0, a.1).total_cmp(&floor(b.0, b.1)))
            .unwrap();
        // Graze the highest node 5 m below its top, from clear air to clear air.
        let y = floor(x, z) - 5.;
        let edge = |step: f32| {
            let d = (1..2000).map(|k| k as f32 * step);
            d.map(|d| Vec3::new(x + d, y, z)).find(|p| !below(*p))
        };
        let (a, b) = (edge(-1.).unwrap(), edge(1.).unwrap());
        assert!(!below(a) && !below(b));
        let t = terrain(a, b).expect("summit");
        assert!(t < 3. / a.distance(b), "{t}");
    }
}

/// Needs the 1-8 registry. Fails on an empty table, so it cannot pass unnoticed.
#[cfg(test)]
mod registered {
    use super::*;

    /// Drop a missile onto the middle of buildings whose roof centre is solid and
    /// has nothing above it (chosen from registry.csv and roofs.bin).
    #[test]
    fn missiles_report_the_building_they_hit() {
        for (id, key) in [
            (14, "02-cec5ec348d"),
            (59, "04-024593f054"),
            (253, "06-f5603b1702"),
        ] {
            let building = battle::buildings().iter().find(|b| b.id == id);
            let b = building.expect("NOT COVERED: merge the 1-8 registry first");
            assert_eq!(b.key, key);
            let s = tests::strike_ground(b.center + Vec3::Y * 900., b.center);
            let of = |kind| s.events.iter().filter(move |e| e.kind == kind);
            let hits: Vec<_> = of(EventKind::BuildingHit).collect();
            assert_eq!(hits.len(), 1, "{key}");
            assert_eq!((hits[0].building, hits[0].weapon), (id, Kind::Ground));
            // On the roof, not at the foot of a neighbour.
            let off = hits[0].p - b.center;
            assert!(off.y > 0. && off.x.hypot(off.z) < 3., "{key} {off:?}");
            let blasts: Vec<_> = of(EventKind::Explosion).map(|e| e.building).collect();
            assert_eq!(blasts, [id]);
            assert_eq!(
                of(EventKind::Impact).count() + of(EventKind::Hit).count(),
                0
            );
        }
    }
}

/// Bombs and ground missiles, flown with whatever sky_sim::ordnance provides.
#[cfg(test)]
mod ground {
    use super::*;

    fn factory() -> &'static battle::Building {
        battle::buildings().iter().find(|b| b.id == 29).unwrap()
    }
    fn alone(pose: Pose) -> Snapshot {
        Snapshot {
            planes: vec![Plane {
                pose,
                ..Plane::default()
            }],
            ..Snapshot::default()
        }
    }
    fn fly(pose: Pose, seconds: f32, command: impl FnMut(usize) -> Command) -> Snapshot {
        play(alone(pose), seconds, command)
    }
    /// The player in steady flight. `command` is called on every tick.
    fn play(
        mut s: Snapshot,
        seconds: f32,
        mut command: impl FnMut(usize) -> Command,
    ) -> Snapshot {
        let mut arsenal = Arsenal::default();
        for tick in 0..(seconds / DT) as usize {
            s.time += DT;
            let v = s.planes[0].pose.v;
            s.planes[0].pose.p += v * DT;
            let order = Order {
                id: PLAYER,
                command: command(tick),
                ..Order::default()
            };
            arsenal.advance(&mut s, &[order], &Rules::default(), DT);
        }
        s
    }
    fn once(kind: Kind, aim: Option<Vec3>) -> impl FnMut(usize) -> Command {
        move |tick| Command {
            launch: (tick == 0).then_some(kind),
            aim,
            ..Command::default()
        }
    }
    fn of(s: &Snapshot, kind: EventKind) -> Vec<Event> {
        s.events.iter().filter(|e| e.kind == kind).copied().collect()
    }
    /// Level pose whose bomb falls through `at`.
    fn release(at: Vec3, height: f32, v: Vec3) -> Pose {
        let (mut p, mut u, mut age) = (Vec3::ZERO, v, 0.);
        while p.y > -height {
            ordnance::advance(&mut p, &mut u, None, age, Vec3::ZERO, DT);
            age += DT;
        }
        Pose {
            p: at - p,
            q: Quat::from_rotation_arc(Vec3::NEG_Z, v.normalize()),
            v,
        }
    }

    #[test]
    fn a_level_bomb_run_and_a_ground_missile_each_hit_the_factory_once() {
        let b = factory();
        let roof = b.center + Vec3::Y * b.half.y;
        let run = release(roof, 700., Vec3::new(0., 0., -200.));
        let wall = Pose {
            p: b.center + Vec3::new(0., 500., 2800.),
            v: Vec3::new(0., 0., -200.),
            ..Pose::default()
        };
        // The bomb is given a point elsewhere and must ignore it.
        for (pose, kind, aim) in [
            (run, Kind::Bomb, Some(roof + Vec3::X * 900.)),
            (wall, Kind::Ground, Some(b.center)),
        ] {
            let s = fly(pose, 30., once(kind, aim));
            let hits = of(&s, EventKind::BuildingHit);
            assert_eq!(hits.len(), 1, "{kind:?} {:?}", s.events);
            assert_eq!((hits[0].building, hits[0].weapon), (29, kind));
            assert!(hits[0].energy >= 1.5 && hits[0].source == PLAYER);
            println!("{kind:?} after {:.1} s at {}", hits[0].time, hits[0].p);
            let blasts = of(&s, EventKind::Explosion);
            assert_eq!((blasts.len(), blasts[0].building), (1, 29));
            assert_eq!(blasts[0].p, hits[0].p);
            assert!(of(&s, EventKind::Impact).is_empty() && s.shots.is_empty());
            let left = (s.planes[0].bombs, s.planes[0].ag);
            assert_eq!(left, if kind == Kind::Bomb { (3, 4) } else { (4, 3) });
        }
    }

    fn toward(from: Vec3, at: Vec3, speed: f32) -> Pose {
        let dir = (at - from).normalize();
        Pose {
            p: from,
            q: Quat::from_rotation_arc(Vec3::NEG_Z, dir),
            v: dir * speed,
        }
    }

    /// The player's own path: crosshair, Command.aim, flight, event. An air lock
    /// held at the same time has no say in it.
    #[test]
    fn the_designated_building_is_the_one_a_missile_hits() {
        for id in [29, 74] {
            let b = battle::buildings().iter().find(|b| b.id == id).unwrap();
            let mut flown = 0;
            for k in 0..8 {
                let (sin, cos) = (k as f32 * std::f32::consts::TAU / 8.).sin_cos();
                let from = b.center + Vec3::new(sin, 0.25, -cos) * 2800.;
                let mut start = alone(toward(from, b.center, 200.));
                let (aim, seen) = strike::designate(start.planes[0].pose, &[]).unwrap();
                if seen != id {
                    continue; // something stands in front
                }
                start.planes.push(Plane {
                    id: 5,
                    team: Team::Red,
                    pose: Pose {
                        p: from + Vec3::Y * 1500. + (b.center - from).normalize() * 6000.,
                        ..Pose::default()
                    },
                    ..Plane::default()
                });
                start.planes[0].locked = Some(5);
                // Without a point the missile follows the nose to the same wall.
                for given in [Some(aim), None] {
                    let s = play(start.clone(), 12., once(Kind::Ground, given));
                    let hits = of(&s, EventKind::BuildingHit);
                    assert_eq!(hits.len(), 1, "{id} side {k}: {:?}", s.events);
                    assert_eq!((hits[0].building, hits[0].weapon), (id, Kind::Ground));
                    if given.is_some() {
                        assert!(hits[0].p.distance(aim) < 5., "{} {aim}", hits[0].p);
                    }
                    let blasts = of(&s, EventKind::Explosion);
                    assert_eq!((blasts.len(), blasts[0].building), (1, id));
                    assert!(of(&s, EventKind::Hit).is_empty());
                    assert!(of(&s, EventKind::Impact).is_empty());
                    assert_eq!(of(&s, EventKind::Launch).len(), 1);
                    let me = &s.planes[0];
                    assert_eq!((me.ag, me.bombs, me.fox, me.ir), (3, 4, 4, 4));
                    assert_eq!(me.locked, Some(5));
                }
                flown += 1;
            }
            println!("{id}: {flown} of 8 sides in sight");
            assert!(flown >= 5, "{id}: {flown}");
        }
    }

    /// Needs the 2-6 hit_live. Once 29 is down nothing may stop at its old walls.
    #[test]
    fn shots_and_crosshair_pass_where_a_fallen_building_stood() {
        let b = factory();
        let ruin = [Ward {
            id: 29,
            damage: 1.,
            collapse: 1.,
            seed: 0,
        }];
        let high = b.center + Vec3::Y * 0.7 * b.half.y;
        let mut compared = 0;
        for k in 0..8 {
            let (sin, cos) = (k as f32 * std::f32::consts::TAU / 8.).sin_cos();
            let pose = toward(high + Vec3::new(sin, 0.2, -cos) * 700., high, 200.);
            let Some((wall, 29)) = strike::designate(pose, &[]) else {
                continue;
            };
            compared += 1;
            let after = strike::designate(pose, &ruin);
            let lower = |p: Vec3| p.y < wall.y - 3.;
            assert!(after.map_or(true, |(p, id)| id != 29 || lower(p)), "{after:?}");
            for kind in [Kind::Ground, Kind::Gun] {
                let shoot = |wards: &[Ward]| {
                    let mut start = alone(pose);
                    start.wards = wards.to_vec();
                    of(&play(start, 6., once(kind, Some(wall))), EventKind::BuildingHit)
                };
                let before = shoot(&[]);
                assert_eq!((before.len(), before[0].building), (1, 29), "{kind:?}");
                assert!(before[0].p.distance(wall) < 8., "{kind:?} {}", before[0].p);
                let after = shoot(&ruin);
                let old = after.iter().find(|e| e.building == 29 && !lower(e.p));
                assert!(old.is_none(), "{kind:?} stopped by thin air: {old:?}");
            }
        }
        println!("{compared} of 8 sides compared");
        assert!(compared >= 4);

        // Straight from above both answer with 29, the ruin from further down.
        let roof = b.center + Vec3::Y * b.half.y;
        let run = release(roof, 700., Vec3::NEG_Y);
        let [whole, heap] = [&[][..], &ruin[..]].map(|wards| {
            let mut start = alone(run);
            start.wards = wards.to_vec();
            let s = play(start, 30., once(Kind::Bomb, None));
            let hits = of(&s, EventKind::BuildingHit);
            assert_eq!((hits.len(), hits[0].building), (1, 29), "{:?}", s.events);
            hits[0].p.y
        });
        println!("bomb stops at {whole:.1} m on the roof, {heap:.1} m on the ruin");
        assert!(heap < whole - 5.);
    }

    #[test]
    fn a_bomb_beside_the_wall_hurts_it_and_one_in_a_field_hurts_nothing() {
        let b = factory();
        let drop = |x: f32, z: f32| {
            let p = Vec3::new(x, 600., z);
            fly(release(p - Vec3::Y * 500., 500., Vec3::NEG_Y), 30., once(Kind::Bomb, None))
        };
        // Open ground 6 m outside one of the four walls, found from above.
        let (x, z) = (b.axis, b.axis.perp());
        let at = [x, -x, z, -z]
            .into_iter()
            .map(|n| {
                let r = if n.dot(x).abs() > 0.5 { b.half.x } else { b.half.z };
                glam::Vec2::new(b.center.x, b.center.z) + n * (r + 6.)
            })
            .find(|p| {
                let top = Vec3::new(p.x, 600., p.y);
                battle::hit(top, Vec3::new(p.x, 0., p.y)).is_none()
            })
            .expect("open side");
        let s = drop(at.x, at.y);
        assert_eq!(of(&s, EventKind::Impact).len(), 1);
        assert_eq!(of(&s, EventKind::Explosion).len(), 1);
        let hits = of(&s, EventKind::BuildingHit);
        let ours: Vec<_> = hits.iter().filter(|e| e.building == 29).collect();
        assert_eq!(ours.len(), 1, "{hits:?}");
        assert!((0.4..2.).contains(&ours[0].energy), "{:?}", ours[0]);
        let mut ids: Vec<_> = hits.iter().map(|e| e.building).collect();
        ids.sort_unstable();
        ids.dedup();
        assert_eq!(ids.len(), hits.len(), "each building once");
        // A finished ruin takes no more.
        let ruin = Ward {
            id: 29,
            damage: 1.,
            collapse: 1.,
            seed: 0,
        };
        let burst = of(&s, EventKind::Impact)[0].p;
        assert!(strike::splash(burst, SPLASH, &[ruin]).iter().all(|h| h.0 != 29));

        let s = drop(1160., 6200.); // runway
        assert_eq!(of(&s, EventKind::Impact).len(), 1);
        assert!(of(&s, EventKind::BuildingHit).is_empty());
    }

    #[test]
    fn four_bombs_and_four_missiles_then_empty_racks() {
        let high = Pose {
            p: Vec3::new(1160., 3000., 6200.),
            v: Vec3::new(0., 0., -200.),
            ..Pose::default()
        };
        for kind in [Kind::Bomb, Kind::Ground] {
            let s = fly(high, 12., |_| Command {
                launch: Some(kind),
                aim: Some(Vec3::NAN), // no usable point, still allowed
                ..Command::default()
            });
            assert_eq!(of(&s, EventKind::Launch).len(), 4, "{kind:?}");
            let left = (s.planes[0].bombs, s.planes[0].ag);
            assert_eq!(left, if kind == Kind::Bomb { (0, 4) } else { (4, 0) });
            let homing = kind == Kind::Ground;
            let fit = |x: &Projectile| x.p.is_finite() && x.aim.is_some() == homing;
            assert!(!s.shots.is_empty() && s.shots.iter().all(fit));
        }
        // A bomb starts with the speed of the aircraft, a missile 240 m/s faster.
        for (kind, speed) in [(Kind::Bomb, 200.), (Kind::Ground, 440.)] {
            let s = fly(high, 2. * DT, once(kind, None));
            let v = of(&s, EventKind::Launch)[0].v;
            assert!((v - Vec3::NEG_Z * speed).length() < 0.01, "{v}");
        }
        // Without a point a missile keeps to the line of the nose.
        let s = fly(high, 5., once(Kind::Ground, None));
        let flown = s.shots[0].p - high.p;
        assert!(flown.z < -2000. && flown.x.hypot(flown.y) < 5., "{flown}");
        // Not from the runway.
        let mut parked = high;
        parked.p.y = 27.;
        parked.v = Vec3::ZERO;
        let s = fly(parked, 1., once(Kind::Bomb, None));
        assert!(s.events.is_empty() && s.planes[0].bombs == 4);
    }
}
