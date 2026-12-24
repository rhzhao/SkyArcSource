//! Tactical display for a battle. Read-only: it draws the shared snapshot and
//! the player's own Scope. Enemy positions come from the Scope alone, so a jet
//! hidden by terrain or outside radar cover never appears here.
use super::{Color, Draw};
use crate::{
    gpu::{Settings, TimeOfDay},
    session::{Sample, Session},
};
use glam::{Mat4, Vec3};
use sky_battle::{Battle, EventKind, Id, Kind, Part, Plane, Role, Status, Team, Track, PLAYER};
use std::f32::consts::{PI, TAU};

const INK: Color = [0.90, 0.96, 1., 1.];
const MUTED: Color = [0.42, 0.55, 0.64, 1.];
const FRIEND: Color = [0.09, 0.50, 1., 1.];
const HOSTILE: Color = [1., 0.12, 0.08, 1.];
const WARN: Color = [1., 0.46, 0.05, 1.];
const READY: Color = [0.12, 0.93, 0.58, 1.];
const GLASS: Color = [0.004, 0.017, 0.032, 0.62];
const EDGE: Color = [0.35, 0.55, 0.68, 0.24];
const SHADE: Color = [0., 0.008, 0.018, 0.7];
/// How far the unguided ground aim is searched along the nose.
const GROUND_REACH: f32 = 9000.;
/// Cosine of the 60 degree launch cone in weapons.rs.
const LAUNCH_CONE: f32 = 0.5;

fn alpha(c: Color, a: f32) -> Color {
    [c[0], c[1], c[2], c[3] * a]
}
fn width(sz: f32, msg: &str) -> f32 {
    sz * 0.61 * msg.len() as f32 - sz * 0.1
}
/// Compass bearing of a world direction, clockwise from -Z.
fn bearing(v: Vec3) -> f32 {
    v.x.atan2(-v.z)
}
fn wrap(a: f32) -> f32 {
    (a + PI).rem_euclid(TAU) - PI
}
fn km(m: f32) -> String {
    if m < 1000. {
        format!("{m:.0} M")
    } else {
        format!("{:.1} KM", m / 1000.)
    }
}
pub fn name(id: Id) -> String {
    match id {
        PLAYER => "YOU".into(),
        2..=4 => format!("BLUE {id}"),
        5..=8 => format!("RED {}", id - 4),
        9 => "AWACS".into(),
        10 => "RED AWACS".into(),
        _ => "UNKNOWN".into(),
    }
}

/// Same camera as the renderer, for placing marks over the world.
pub struct View {
    p: Vec3,
    vp: Mat4,
    size: [f32; 2],
}
struct Mark {
    at: [f32; 2],
    seen: bool,
    /// Screen direction towards something outside the picture.
    dir: [f32; 2],
}
impl View {
    pub fn new(s: &Sample, settings: Settings, size: [f32; 2]) -> Self {
        let aspect = size[0] / size[1];
        let cockpit = || {
            let (eye, seat) = settings
                .tracked
                .unwrap_or((sky_view::Eye::desktop(aspect), settings.head()));
            eye.compose_for(s.q, seat, s.arc49)
        };
        let (_, vp) = (settings.camera == 7)
            .then(cockpit)
            .flatten()
            .unwrap_or_else(|| s.camera_at(settings.camera, settings.orbit, settings.look, aspect));
        Self { p: s.p, vp, size }
    }
    fn mark(&self, world: Vec3) -> Mark {
        let [w, h] = self.size;
        let c = self.vp * (world - self.p).extend(1.);
        let k = 1. / c.w.abs().max(1e-4);
        let (x, y) = (c.x * k, c.y * k);
        let dir = [c.x * w, -c.y * h];
        let len = dir[0].hypot(dir[1]);
        Mark {
            at: [(0.5 + 0.5 * x) * w, (0.5 - 0.5 * y) * h],
            seen: c.w > 0.01 && x.abs() < 0.97 && y.abs() < 0.95,
            dir: if len > 1e-3 {
                [dir[0] / len, dir[1] / len]
            } else {
                [0., 1.]
            },
        }
    }
}

/// First land, water or registered building along the nose.
pub fn ground_aim(p: Vec3, front: Vec3) -> Option<Vec3> {
    let front = front.try_normalize()?;
    let above = |t: f32| {
        let q = p + front * t;
        q.y - sky_world::relief::floor(q.x.into(), q.z.into()) as f32
    };
    let mut reach = GROUND_REACH;
    let mut found = false;
    let mut t = 60.;
    while t <= GROUND_REACH {
        if above(t) <= 0. {
            let (mut a, mut b) = (t - 60., t);
            for _ in 0..8 {
                let m = 0.5 * (a + b);
                if above(m) > 0. {
                    a = m
                } else {
                    b = m
                }
            }
            (reach, found) = (b, true);
            break;
        }
        t += 60.;
    }
    if let Some(hit) = sky_world::battle::hit(p, p + front * reach) {
        return Some(hit.point);
    }
    found.then(|| p + front * reach)
}

/// Hostile contacts the player is allowed to see.
pub fn hostiles(b: &Battle) -> impl Iterator<Item = &Track> {
    b.scope
        .tracks
        .iter()
        .filter(move |t| b.snap.plane(t.id).is_some_and(|p| p.team == Team::Red))
}
/// The locked contact, only while the Scope still reports it.
pub fn target(b: &Battle) -> Option<&Track> {
    let id = b.snap.player().locked?;
    hostiles(b).find(|t| t.id == id)
}
fn distance(b: &Battle, t: &Track) -> f32 {
    t.p.distance(b.snap.player().pose.p)
}
/// Why a missile would stay on the rail, or None when it can leave. Same
/// envelope as weapons.rs, judged on the Scope contact alone.
pub fn refusal(b: &Battle, kind: Kind) -> Option<&'static str> {
    let me = b.snap.player();
    let r = &b.rules;
    let (left, near, far) = match kind {
        Kind::Radar => (me.fox, r.radar_min, r.radar_max),
        Kind::Infrared => (me.ir, r.ir_min, r.ir_max),
        _ => return None,
    };
    if left == 0 {
        return Some("NO MISSILES LEFT");
    }
    let Some(t) = target(b) else {
        return Some("NO TARGET   /   TAB TO SELECT");
    };
    let to = t.p - me.pose.p;
    if to.length() < near {
        Some("TARGET TOO CLOSE")
    } else if to.length() > far {
        Some("TARGET OUT OF RANGE")
    } else if me.pose.forward().dot(to.normalize_or_zero()) <= LAUNCH_CONE {
        Some("TURN TOWARD THE TARGET")
    } else {
        None
    }
}
/// Guided missile that can be launched at the locked contact right now.
pub fn best_missile(b: &Battle) -> Option<Kind> {
    [Kind::Infrared, Kind::Radar]
        .into_iter()
        .find(|&k| refusal(b, k).is_none())
}
/// Everything except the player is drawn at the instant of the interpolated
/// player pose, a fraction of one step before the snapshot. Same rule as the
/// renderer (gpu/fleet.rs), so a mark stays on its aircraft.
fn lag(s: &Session) -> f32 {
    (s.blend.clamp(0., 1.) - 1.) * sky_battle::DT
}
/// Contact under the pointer. Coordinates are fractions of the window.
pub fn pick(s: &Session, settings: Settings, aspect: f32, x: f32, y: f32) -> Option<Id> {
    let b = s.battle.as_ref()?;
    let size = [1440., 1440. / aspect];
    let view = View::new(&s.sample(), settings, size);
    hostiles(b)
        .filter_map(|t| {
            let m = view.mark(t.p + t.v * lag(s));
            let d = (m.at[0] - x * size[0]).hypot(m.at[1] - y * size[1]);
            (m.seen && d < 34.).then_some((t.id, d))
        })
        .min_by(|a, b| a.1.total_cmp(&b.1))
        .map(|v| v.0)
}
/// Distance of the nearest enemy fighter that the Scope reports and the
/// picture shows clear of its edges.
pub fn nearest_in_view(s: &Session, settings: Settings, aspect: f32) -> Option<f32> {
    let b = s.battle.as_ref()?;
    let view = View::new(&s.sample(), settings, [1440., 1440. / aspect]);
    hostiles(b)
        .filter(|t| t.role == Role::Fighter)
        .filter(|t| {
            let m = view.mark(t.p + t.v * lag(s));
            m.seen && m.at[0] > 160. && m.at[0] < 1280.
        })
        .map(|t| distance(b, t))
        .min_by(f32::total_cmp)
}

/// Radius of the scope: the nearest preset that holds the contact of interest.
fn scope_range(d: Option<f32>) -> f32 {
    let d = d.unwrap_or(0.);
    [10_000., 20_000., 40_000.]
        .into_iter()
        .find(|r| d < r * 0.94)
        .unwrap_or(80_000.)
}
fn clock(rel: f32) -> u32 {
    let hour = (rel.rem_euclid(TAU) / TAU * 12.).round() as u32 % 12;
    if hour == 0 {
        12
    } else {
        hour
    }
}
/// Newest first. Only what the player's side would know: its own launches,
/// losses, kills and damage. Repeated gun hits collapse into one line.
fn feed(b: &Battle) -> Vec<(String, Color, f32)> {
    let mut out: Vec<(String, Color, f32)> = Vec::new();
    let blue = |id: Id| b.snap.plane(id).is_some_and(|p| p.team == Team::Blue);
    for e in b.snap.events.iter().rev() {
        let good = |v: bool| if v { READY } else { WARN };
        let row = match e.kind {
            EventKind::Launch if blue(e.source) => {
                let weapon = match e.weapon {
                    Kind::Radar => "RADAR MISSILE",
                    Kind::Infrared => "HEAT MISSILE",
                    Kind::Ground => "GROUND MISSILE",
                    Kind::Bomb => "BOMB",
                    Kind::Gun | Kind::Flare => continue,
                };
                (format!("{}  {weapon}", name(e.source)), INK)
            }
            EventKind::Hit => (
                format!("{}  HIT  {}", name(e.source), name(e.target)),
                good(!blue(e.target)),
            ),
            EventKind::Destroyed => (format!("{}  DOWN", name(e.target)), good(!blue(e.target))),
            EventKind::Breakup => {
                let part = match e.part {
                    Part::Body => continue,
                    Part::Port => "LEFT WING",
                    Part::Starboard => "RIGHT WING",
                    Part::Tail => "TAIL",
                };
                (
                    format!("{}  LOST {part}", name(e.target)),
                    good(!blue(e.target)),
                )
            }
            EventKind::BuildingHit => (format!("BUILDING {}  HIT", e.building), WARN),
            EventKind::Decoy => (
                format!("{}  DECOYED MISSILE", name(e.source)),
                good(blue(e.source)),
            ),
            _ => continue,
        };
        if out.iter().all(|v| v.0 != row.0) {
            out.push((row.0, row.1, b.snap.time - e.time));
        }
        if out.len() == 5 {
            break;
        }
    }
    out
}

impl Draw {
    fn right(&mut self, x: f32, y: f32, sz: f32, c: Color, msg: &str) {
        self.text(x - width(sz, msg), y, sz, c, msg);
    }
    fn mid(&mut self, x: f32, y: f32, sz: f32, c: Color, msg: &str) {
        self.text(x - 0.5 * width(sz, msg), y, sz, c, msg);
    }
    /// Text directly over the scene.
    fn float(&mut self, x: f32, y: f32, sz: f32, c: Color, msg: &str) {
        for (dx, dy) in [(1.1, 1.1), (-0.7, 0.4)] {
            self.text(x + dx, y + dy, sz, alpha(SHADE, c[3]), msg);
        }
        self.text(x, y, sz, c, msg);
    }
    fn glass(&mut self, r: [f32; 4]) {
        self.ink.panel(r, 7., GLASS);
        self.ink.frame(r, 7., 1., EDGE);
    }
}

pub(super) fn build(
    d: &mut Draw,
    s: &Session,
    b: &Battle,
    settings: Settings,
    fps: u32,
    notice: Option<&str>,
) {
    let sample = s.sample();
    let me = b.snap.player();
    let heading = bearing(sample.q * Vec3::NEG_Z);
    let view = View::new(&sample, settings, [d.w, d.h]);
    let locked = target(b);
    let alive = me.status == Status::Flying;

    world(d, b, &view, &sample, locked, lag(s));
    compass(d, b, &sample, heading, locked);
    tally(d, b);
    corner(d, settings, fps);
    if alive {
        flight(d, s, me, settings.camera == 7);
        weapons(d, b, locked);
        warnings(d, b, heading);
    }
    scope(d, b, &sample, heading, locked);
    banner(d, s, b, notice);
}

/// Markers attached to things in the world.
fn world(d: &mut Draw, b: &Battle, view: &View, s: &Sample, locked: Option<&Track>, lag: f32) {
    let [cx, cy] = [d.w * 0.5, d.h * 0.5];
    for p in &b.snap.planes {
        if p.id == PLAYER || p.team != Team::Blue || p.status != Status::Flying {
            continue;
        }
        let m = view.mark(p.pose.p + p.pose.v * lag);
        if !m.seen {
            continue;
        }
        let [x, y] = m.at;
        // A small caret above the jet leaves its silhouette visible.
        d.ink.line([x - 6., y - 25.], [x, y - 19.], 1.6, FRIEND);
        d.ink.line([x + 6., y - 25.], [x, y - 19.], 1.6, FRIEND);
        let tag = name(p.id);
        let half = 0.5 * width(10., &tag);
        d.float(x - half, y - 39., 10., FRIEND, &tag);
    }
    for t in hostiles(b) {
        let m = view.mark(t.p + t.v * lag);
        let chosen = locked.is_some_and(|v| v.id == t.id);
        let range = distance(b, t);
        if !m.seen {
            if chosen {
                let at = [cx + m.dir[0] * d.w * 0.33, cy + m.dir[1] * d.h * 0.30];
                let angle = m.dir[0].atan2(-m.dir[1]);
                d.ink.halo_dart(at, 11., angle, HOSTILE);
                let msg = km(range);
                let half = 0.5 * width(11., &msg);
                d.float(at[0] - half, at[1] + 18., 11., INK, &msg);
            }
            continue;
        }
        let [x, y] = m.at;
        if !chosen {
            // Relay-only contacts stay hollow and thin, like on the scope.
            let c = alpha(HOSTILE, if t.own { 1. } else { 0.72 });
            d.ink.diamond(m.at, 8., if t.own { 1.8 } else { 1.1 }, c);
            let msg = km(range);
            d.float(x + 14., y - 4., 10., alpha(INK, 0.86), &msg);
            continue;
        }
        let ready = best_missile(b).is_some() || range < b.rules.gun_range;
        let c = if ready { READY } else { HOSTILE };
        d.ink.corners(m.at, 19., 1.9, c);
        d.ink.disc(m.at, 1.6, c);
        let closing = (t.v - s.v).dot((s.p - t.p).normalize_or_zero());
        d.float(x + 28., y - 18., 13., INK, &name(t.id));
        d.float(x + 28., y - 1., 12., INK, &km(range));
        let link = if t.own { "" } else { "   LINK" };
        d.float(
            x + 28.,
            y + 15.,
            10.,
            alpha(INK, 0.78),
            &format!("{closing:+.0} M/S{link}"),
        );
    }

    let nose = s.q * Vec3::NEG_Z;
    let bore = view.mark(s.p + nose * 2500.);
    if bore.seen {
        let [x, y] = bore.at;
        let close = locked.is_some_and(|t| distance(b, t) < b.rules.gun_range);
        let c = if close { READY } else { INK };
        for (a, e) in [
            ([-15., 0.], [-6., 0.]),
            ([15., 0.], [6., 0.]),
            ([0., -13.], [0., -6.]),
        ] {
            d.ink
                .line([x + a[0], y + a[1]], [x + e[0], y + e[1]], 1.7, c);
        }
        d.ink.disc(bore.at, 1.5, c);
    }
    if let Some(way) = s.v.try_normalize().filter(|_| s.v.length() > 25.) {
        let m = view.mark(s.p + way * 2500.);
        if m.seen {
            let [x, y] = m.at;
            let c = alpha(INK, 0.82);
            d.ink.halo_ring(m.at, 5.5, 1.4, c);
            d.ink.line([x - 13., y], [x - 6., y], 1.4, c);
            d.ink.line([x + 13., y], [x + 6., y], 1.4, c);
            d.ink.line([x, y - 11.], [x, y - 6.], 1.4, c);
        }
    }
    // The ground missile flies to this point when nothing in the air is locked.
    if nose.y < -0.02 {
        if let Some(at) = ground_aim(s.p, nose) {
            let m = view.mark(at);
            if m.seen {
                let c = alpha(WARN, 0.95);
                for i in 0..4 {
                    d.ink
                        .arc(m.at, 24., 1.6, PI * (0.25 + 0.5 * i as f32), 0.42, c);
                }
                let msg = format!("GROUND {}", km(at.distance(s.p)));
                let half = 0.5 * width(10., &msg);
                d.float(m.at[0] - half, m.at[1] + 33., 10., c, &msg);
            }
        }
    }
}

fn compass(d: &mut Draw, b: &Battle, s: &Sample, heading: f32, locked: Option<&Track>) {
    const HALF: f32 = 208.;
    const STEP: f32 = 5.2; // canvas units per degree
    let cx = d.w * 0.5;
    d.glass([cx - HALF - 12., 22., 2. * HALF + 24., 40.]);
    let deg = heading.to_degrees().rem_euclid(360.);
    let first = ((deg - HALF / STEP) / 5.).ceil() as i32;
    let last = ((deg + HALF / STEP) / 5.).floor() as i32;
    for n in first..=last {
        let x = cx + (n as f32 * 5. - deg) * STEP;
        let fade = 1. - 0.75 * ((x - cx).abs() / HALF).powi(3);
        let major = n % 3 == 0;
        let c = alpha(if major { INK } else { MUTED }, fade);
        d.ink
            .rule([x, 28.], [x, if major { 36. } else { 32. }], 1.2, c);
        if major {
            let v = (n * 5).rem_euclid(360);
            let (msg, size): (String, f32) = match v {
                0 => ("N".into(), 13.),
                90 => ("E".into(), 13.),
                180 => ("S".into(), 13.),
                270 => ("W".into(), 13.),
                _ => (format!("{v:03}"), 11.),
            };
            d.mid(x, 44., size, c, &msg);
        }
    }
    let mut caret = |rel: f32, c: Color| {
        let x = cx + (rel.to_degrees() * STEP).clamp(-HALF, HALF);
        d.ink.dart([x, 65.], 6., 0., c);
    };
    for t in b.scope.threats.iter().filter(|t| t.missile) {
        caret(wrap(bearing(t.bearing) - heading), WARN);
    }
    if let Some(t) = locked {
        caret(wrap(bearing(t.p - s.p) - heading), HOSTILE);
    }
    d.ink.panel([cx - 23., 72., 46., 20.], 5., GLASS);
    let msg = format!("{:03}", deg.round() as u32 % 360);
    d.mid(cx, 77., 13., INK, &msg);
}

/// Score by silhouettes: a lost jet turns into an outline-dark stub.
fn tally(d: &mut Draw, b: &Battle) {
    d.glass([24., 22., 266., 66.]);
    let time = b.snap.time.max(0.) as u32;
    d.text(38., 34., 13., INK, "AIR BATTLE");
    d.right(
        276.,
        34.,
        13.,
        MUTED,
        &format!("{:02}:{:02}", time / 60, time % 60),
    );
    for (team, x, c) in [(Team::Blue, 47., FRIEND), (Team::Red, 178., HOSTILE)] {
        let mut alive = 0;
        let fighters = b
            .snap
            .planes
            .iter()
            .filter(|p| p.team == team && p.role == Role::Fighter);
        for (i, p) in fighters.enumerate() {
            let up = p.status == Status::Flying;
            alive += u32::from(up);
            let at = [x + i as f32 * 19., 68.];
            d.ink
                .dart(at, 7.5, 0., if up { c } else { alpha(MUTED, 0.35) });
        }
        d.text(x + 77., 62., 15., INK, &alive.to_string());
    }
    d.ink.rule([157., 59.], [157., 77.], 1., EDGE);
    for (i, (msg, c, age)) in feed(b).into_iter().enumerate() {
        let fade = ((5. - age) / 1.2).clamp(0., 1.);
        d.float(28., 106. + i as f32 * 19., 12., alpha(c, fade), &msg);
    }
}

fn corner(d: &mut Draw, settings: Settings, fps: u32) {
    let light = match settings.time_of_day {
        TimeOfDay::Day => "DAY",
        TimeOfDay::Dusk => "GOLDEN HOUR",
        TimeOfDay::Sunset => "TWILIGHT",
        TimeOfDay::Night => "NIGHT",
    };
    let mut line = format!("CAM {:02}   {light}", settings.camera + 1);
    if fps > 0 {
        line = format!("{:03} FPS   {line}", fps.min(999));
    }
    for (y, sz, c, msg) in [
        (28., 12., alpha(INK, 0.9), line.as_str()),
        (47., 10., alpha(INK, 0.62), crate::dev_build_label()),
    ] {
        let x = d.w - 28. - width(sz, msg);
        d.float(x, y, sz, c, msg);
    }
}

/// Speed left, height right, engine and airframe bottom left.
fn flight(d: &mut Draw, s: &Session, me: &Plane, cockpit: bool) {
    let f = s.cur();
    let (state, extra) = (&f.state, &f.extra);
    let y = d.h * 0.5 - 21.;
    let cx = d.w * 0.5;
    for (x, name, value, under) in [
        (
            cx - 372.,
            "M/S",
            format!("{:.0}", extra[6]),
            format!("MACH {:.2}", state[16]),
        ),
        (
            cx + 276.,
            "ALT M",
            format!("{:.0}", state[1]),
            format!("AGL {:.0}", extra[7].max(0.)),
        ),
    ] {
        d.ink.panel([x, y, 96., 42.], 6., GLASS);
        d.text(x + 10., y + 7., 9., MUTED, name);
        d.right(x + 87., y + 20., 20., INK, &value);
        d.float(x + 10., y + 51., 10., alpha(INK, 0.85), &under);
    }
    // The cockpit has physical engine instruments in this corner.
    if cockpit {
        return;
    }
    let (x, y) = (24., d.h - 106.);
    d.glass([x, y, 250., 82.]);
    let thrust = extra[0] as f32;
    let boost = thrust > 1.;
    d.text(x + 14., y + 13., 10., MUTED, "THRUST");
    d.right(
        x + 236.,
        y + 11.,
        13.,
        if boost { WARN } else { INK },
        &format!("{:.0}%", thrust * 100.),
    );
    let bar = |d: &mut Draw, y: f32, k: f32, c: Color| {
        d.ink.panel([x + 14., y, 222., 4.], 2., alpha(EDGE, 1.2));
        if k > 0.01 {
            d.ink.panel([x + 14., y, 222. * k.min(1.), 4.], 2., c);
        }
    };
    bar(d, y + 29., thrust / 1.2, if boost { WARN } else { FRIEND });
    let hull = match me.hp {
        v if v > 0.66 => READY,
        v if v > 0.33 => WARN,
        _ => HOSTILE,
    };
    let gear = match state[13] {
        v if v > 0.97 => "GEAR DOWN",
        v if v < 0.03 => "GEAR UP",
        _ => "GEAR MOVING",
    };
    d.text(x + 14., y + 44., 10., MUTED, "HULL");
    d.text(
        x + 52.,
        y + 44.,
        10.,
        INK,
        &format!("{:.0}%", me.hp.max(0.) * 100.),
    );
    d.right(
        x + 236.,
        y + 44.,
        10.,
        INK,
        &format!("{gear}   {:+.1} G", state[17]),
    );
    bar(d, y + 61., me.hp, hull);
}

fn weapons(d: &mut Draw, b: &Battle, locked: Option<&Track>) {
    const W: f32 = 120.;
    const GAP: f32 = 7.;
    let me = b.snap.player();
    let range = locked.map(|t| distance(b, t));
    let y = d.h - 74.;
    let mut x = d.w * 0.5 - 2.5 * W - 2. * GAP;
    let cells = [
        (
            "GUN",
            "ENTER",
            Some(me.gun as u32),
            range.is_some_and(|r| r <= b.rules.gun_range),
        ),
        (
            "RADAR",
            "OPT 1",
            Some(me.fox as u32),
            refusal(b, Kind::Radar).is_none(),
        ),
        (
            "HEAT",
            "OPT 2",
            Some(me.ir as u32),
            refusal(b, Kind::Infrared).is_none(),
        ),
        ("GROUND", "OPT 3", None, false),
        ("FLARE", "DELETE", Some(me.flares as u32), false),
    ];
    for (i, (name, key, count, fits)) in cells.into_iter().enumerate() {
        let empty = count == Some(0);
        let missile = b.scope.threats.iter().any(|t| t.missile);
        let lit = !empty && (fits || (i == 4 && missile));
        let c = match i {
            4 => WARN,
            _ => READY,
        };
        d.glass([x, y, W, 50.]);
        if lit {
            d.ink.panel([x, y, W, 50.], 7., alpha(c, 0.13));
            d.ink.frame([x, y, W, 50.], 7., 1.6, c);
        }
        let on = if empty { alpha(MUTED, 0.6) } else { INK };
        d.text(x + 11., y + 11., 12., on, name);
        d.text(x + 11., y + 32., 9., MUTED, key);
        if let Some(n) = count {
            let color = if empty { HOSTILE } else { on };
            d.right(x + W - 10., y + 25., 18., color, &n.to_string());
        }
        x += W + GAP;
    }
}

fn warnings(d: &mut Draw, b: &Battle, heading: f32) {
    let missile = b.scope.threats.iter().any(|t| t.missile);
    if b.scope.threats.is_empty() {
        return;
    }
    // Gentle 2 Hz pulse on simulation time. It rests while the game is paused.
    let pulse = 0.72 + 0.28 * (b.snap.time * TAU * 2.).sin();
    let c = if missile { HOSTILE } else { WARN };
    let at = [d.w * 0.5, d.h * 0.5];
    let mut nearest = None;
    for t in &b.scope.threats {
        let rel = wrap(bearing(t.bearing) - heading);
        let (width, half) = if t.missile { (5., 0.16) } else { (2., 0.10) };
        let c = alpha(if t.missile { HOSTILE } else { WARN }, pulse);
        d.ink.arc(at, 196., width, rel, half, c);
        if t.missile == missile {
            nearest = nearest.or(Some(rel));
        }
    }
    let hour = nearest.map_or(12, clock);
    let msg = if missile {
        format!("MISSILE   {hour} O'CLOCK")
    } else {
        format!("RADAR WARNING   {hour} O'CLOCK")
    };
    let size = if missile { 18. } else { 12. };
    let half = 0.5 * width(size, &msg) + 18.;
    let y = d.h * 0.20;
    if missile {
        let plate = [at[0] - half, y - 12., 2. * half, 36.];
        d.ink.panel(plate, 7., GLASS);
        d.ink.panel(plate, 7., alpha(c, 0.24));
        d.ink.frame(plate, 7., 1.6, alpha(c, pulse));
        d.mid(at[0], y, size, INK, &msg);
    } else {
        d.float(at[0] - half + 18., y, size, WARN, &msg);
    }
}

/// Heading-up plan view, player in the middle.
fn scope(d: &mut Draw, b: &Battle, s: &Sample, heading: f32, locked: Option<&Track>) {
    const R: f32 = 92.;
    let at = [d.w - 24. - R, d.h - 24. - R];
    let me = b.snap.player();
    let nearest = hostiles(b)
        .filter(|t| t.role == Role::Fighter)
        .map(|t| distance(b, t))
        .min_by(f32::total_cmp);
    let range = scope_range(locked.map(|t| distance(b, t)).or(nearest));
    d.ink.disc(at, R, [GLASS[0], GLASS[1], GLASS[2], 0.70]);
    d.ink.ring(at, R, 1.2, alpha(EDGE, 2.4));
    d.ink.ring(at, R * 0.5, 1., EDGE);
    d.ink.rule([at[0] - R, at[1]], [at[0] + R, at[1]], 1., EDGE);
    d.ink.rule([at[0], at[1] - R], [at[0], at[1] + R], 1., EDGE);
    let polar = |rel: f32, r: f32| [at[0] + rel.sin() * r, at[1] - rel.cos() * r];
    let north = polar(-heading, R - 11.);
    d.mid(north[0], north[1] - 4., 10., MUTED, "N");

    // World position to scope. Distant contacts rest on the rim.
    let place = |p: Vec3| {
        let v = p - s.p;
        let r = v.x.hypot(v.z) / range * R;
        (polar(bearing(v) - heading, r.min(R - 5.)), r > R - 5.)
    };
    for p in b
        .snap
        .planes
        .iter()
        .filter(|p| p.team == Team::Blue && p.id != PLAYER && p.status == Status::Flying)
    {
        let (q, far) = place(p.pose.p);
        let c = alpha(FRIEND, if far { 0.5 } else { 1. });
        if p.role == Role::Awacs {
            d.ink.ring(q, 5., 1.6, c);
        } else {
            d.ink.dart(q, 5., bearing(p.pose.forward()) - heading, c);
        }
    }
    for t in hostiles(b) {
        let (q, far) = place(t.p);
        let c = alpha(HOSTILE, if far { 0.5 } else { 1. });
        let v = t.v.try_normalize().unwrap_or(Vec3::NEG_Z);
        let turn = bearing(v) - heading;
        if t.role == Role::Awacs {
            d.ink.ring(q, 5., 1.6, c);
        } else if t.own {
            d.ink.dart(q, 5.4, turn, c);
        } else {
            // Relayed by the AWACS, not seen by our own radar.
            d.ink.ring(q, 3.2, 1.3, c);
            d.ink
                .rule(q, [q[0] + turn.sin() * 9., q[1] - turn.cos() * 9.], 1.2, c);
        }
        if locked.is_some_and(|v| v.id == t.id) {
            d.ink.ring(q, 9.5, 1.5, INK);
        }
    }
    let pulse = 0.72 + 0.28 * (b.snap.time * TAU * 2.).sin();
    for t in &b.scope.threats {
        let rel = bearing(t.bearing) - heading;
        let c = alpha(if t.missile { HOSTILE } else { WARN }, pulse);
        d.ink
            .arc(at, R + 5., if t.missile { 5. } else { 2.5 }, rel, 0.14, c);
    }
    d.ink.dart(at, 6.5, 0., INK);

    let y = at[1] - R - 25.;
    let (msg, c) = if me.radar {
        ("RADAR ON", READY)
    } else {
        ("RADAR OFF", WARN)
    };
    d.float(at[0] - R, y, 11., c, msg);
    let scale = format!("{:.0} KM", range / 1000.);
    let x = at[0] + R - width(11., &scale);
    d.float(x, y, 11., INK, &scale);
}

fn banner(d: &mut Draw, s: &Session, b: &Battle, notice: Option<&str>) {
    let cx = d.w * 0.5;
    let me = b.snap.player();
    let lost = me.status != Status::Flying || s.finished();
    if let Some(msg) = notice {
        let half = 0.5 * width(13., msg) + 16.;
        let y = d.h - 122.;
        d.ink.panel([cx - half, y, 2. * half, 30.], 6., GLASS);
        d.mid(cx, y + 11., 13., WARN, msg);
    }
    if lost {
        let y = d.h * 0.27;
        d.glass([cx - 210., y, 420., 76.]);
        let title = if s.cur().end == sky_sim::End::Outside {
            "OUT OF AREA"
        } else {
            "AIRCRAFT LOST"
        };
        d.mid(cx, y + 18., 21., WARN, title);
        d.mid(cx, y + 50., 12., INK, "R  FIGHT AGAIN      OPT B  FLY SOLO");
    } else if s.paused {
        let keys = [
            ("TAB", "NEXT TARGET"),
            ("ENTER", "HOLD TO FIRE GUN"),
            ("OPT 1", "RADAR MISSILE"),
            ("OPT 2", "HEAT MISSILE"),
            ("OPT 3", "GROUND MISSILE"),
            ("DELETE", "FLARES"),
            ("OPT T", "RADAR ON OR OFF"),
            ("X", "AIR BRAKE"),
            ("R", "RESTART BATTLE"),
            ("OPT B", "FLY SOLO"),
            ("SPACE", "CONTINUE"),
        ];
        let height = 58. + 21. * keys.len() as f32;
        let y = (d.h - height) * 0.46;
        d.glass([cx - 170., y, 340., height]);
        d.mid(cx, y + 18., 18., INK, "PAUSED");
        for (i, (key, what)) in keys.into_iter().enumerate() {
            let y = y + 50. + 21. * i as f32;
            d.right(cx - 58., y, 12., READY, key);
            d.text(cx - 36., y, 12., INK, what);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_battle::{Event, Pose, Threat};

    fn battle() -> Session {
        let mut s = Session::new(10, true);
        s.start_battle();
        let b = s.battle.as_mut().unwrap();
        let me = b.snap.player().pose;
        // Start blind, whatever the real radar already reported.
        b.scope = Default::default();
        b.snap.planes = (1..=10)
            .map(|id| Plane {
                id,
                team: if id <= 4 || id == 9 {
                    Team::Blue
                } else {
                    Team::Red
                },
                role: if id >= 9 { Role::Awacs } else { Role::Fighter },
                pose: Pose {
                    p: me.p + Vec3::new(id as f32 * 60. - 60., 0., -400. * (id - 1) as f32),
                    ..me
                },
                ..Plane::default()
            })
            .collect();
        s
    }
    fn track(s: &Session, id: Id) -> Track {
        let p = s.battle.as_ref().unwrap().snap.plane(id).unwrap();
        Track {
            id,
            role: p.role,
            p: p.pose.p,
            v: p.pose.v,
            own: true,
            ..Default::default()
        }
    }

    #[test]
    fn unseen_enemies_never_reach_the_display() {
        let mut s = battle();
        let settings = Settings::default();
        assert!(nearest_in_view(&s, settings, 1.6).is_none());
        s.battle.as_mut().unwrap().snap.planes[0].locked = Some(5);
        assert!(target(s.battle.as_ref().unwrap()).is_none());
        let t = track(&s, 5);
        s.battle.as_mut().unwrap().scope.tracks.push(t);
        assert_eq!(target(s.battle.as_ref().unwrap()).unwrap().id, 5);
        assert!(nearest_in_view(&s, settings, 1.6).is_some_and(|d| d > 1000.));
        // Click exactly on its mark.
        let view = View::new(&s.sample(), settings, [1440., 900.]);
        let m = view.mark(t.p);
        assert!(m.seen);
        let hit = pick(&s, settings, 1.6, m.at[0] / 1440., m.at[1] / 900.);
        assert_eq!(hit, Some(5));
        assert_eq!(pick(&s, settings, 1.6, 0.02, 0.98), None);
        // The aircraft is still there, but the Scope has lost it.
        s.battle.as_mut().unwrap().scope.tracks.clear();
        assert!(nearest_in_view(&s, settings, 1.6).is_none());
        assert!(target(s.battle.as_ref().unwrap()).is_none());
    }

    #[test]
    fn missile_choice_follows_the_rules_file() {
        let mut s = battle();
        let mut t = track(&s, 5);
        let b = s.battle.as_mut().unwrap();
        b.snap.planes[0].locked = Some(5);
        let me = b.snap.player().pose.p;
        for (range, expected) in [
            (3000., Some(Kind::Infrared)),
            (15_000., Some(Kind::Radar)),
            (31_000., None),
        ] {
            t.p = me + Vec3::NEG_Z * range;
            b.scope.tracks = vec![t];
            assert_eq!(best_missile(b), expected);
        }
        assert_eq!(refusal(b, Kind::Radar), Some("TARGET OUT OF RANGE"));
        t.p = me + Vec3::Z * 3000.;
        b.scope.tracks = vec![t];
        assert_eq!(refusal(b, Kind::Infrared), Some("TURN TOWARD THE TARGET"));
        b.scope.tracks.clear();
        assert!(refusal(b, Kind::Radar).is_some_and(|m| m.contains("NO TARGET")));
        b.snap.planes[0].ir = 0;
        t.p = me + Vec3::NEG_Z * 3000.;
        b.scope.tracks = vec![t];
        assert_eq!(best_missile(b), None);
    }

    #[test]
    fn a_full_battle_fits_the_buffers_in_every_view() {
        let mut s = battle();
        let tracks: Vec<_> = [5, 6, 7, 8, 10].map(|id| track(&s, id)).into();
        let b = s.battle.as_mut().unwrap();
        b.snap.planes[0].locked = Some(6);
        b.scope.tracks = tracks;
        b.scope.threats = vec![
            Threat {
                from: 5,
                bearing: Vec3::X,
                missile: true,
            };
            6
        ];
        b.snap.events = (0..40)
            .map(|i| Event {
                kind: EventKind::Hit,
                source: 1 + i % 8,
                target: 8 - i % 8,
                ..Default::default()
            })
            .collect();
        s.paused = true;
        for camera in [0, 1, 7] {
            let opt = Settings {
                camera,
                ..Default::default()
            };
            let d = Draw::build(&s, opt, [1280, 720], 60, Some("NO TARGET"));
            assert!((100..super::super::GLYPHS).contains(&d.items.len()));
            assert!((60..super::super::strokes::LIMIT).contains(&d.ink.items.len()));
            assert!(d.items.iter().flatten().all(|v| v.is_finite()));
        }
        assert!(feed(s.battle.as_ref().unwrap()).len() <= 5);
    }

    #[test]
    fn bearings_read_like_a_clock_and_a_compass() {
        assert_eq!(bearing(Vec3::NEG_Z), 0.);
        assert!((bearing(Vec3::X) - PI / 2.).abs() < 1e-6);
        assert_eq!([0., PI / 2., PI, -PI / 2.].map(clock), [12, 3, 6, 9]);
        assert_eq!(scope_range(None), 10_000.);
        assert_eq!(scope_range(Some(9_500.)), 20_000.);
        assert_eq!(scope_range(Some(3e5)), 80_000.);
    }
}
