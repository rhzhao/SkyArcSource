import pathlib,re
r=pathlib.Path('/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-1/graphics/src')
f=r/'hud/tactical.rs'
t=f.read_text()
def sub(a,b,n=1):
    global t
    assert t.count(a)==n,(t.count(a),a)
    t=t.replace(a,b)
def cut(start,end,new):
    """Replace from start up to, not including, end."""
    global t
    assert t.count(start)==1 and t.count(end)==1,(t.count(start),t.count(end),start)
    i,j=t.index(start),t.index(end); assert i<j
    t=t[:i]+new+t[j:]

sub("use sky_battle::{Battle, EventKind, Id, Kind, Part, Plane, Role, Status, Team, Track, PLAYER};",
"""use sky_battle::{
    strike, Battle, BuildingId, EventKind, Id, Kind, Part, Plane, Pose, Role, Status, Team, Track,
    Ward, PLAYER,
};""")
sub("""/// How far the unguided ground aim is searched along the nose.
const GROUND_REACH: f32 = 9000.;
""","""/// The only wingman that takes ground targets.
const WINGMAN: Id = 2;
/// weapons.rs keeps a bomb on the rack closer to the ground than this.
const BOMB_CLEARANCE: f32 = 15.;
/// Length of the demo, in seconds.
pub const DEMO: f32 = 180.;
""")
cut("/// First land, water or registered building along the nose.\n","/// Hostile contacts the player is allowed to see.\n",
'''/// Ground target given to Blue 2.
#[derive(Clone, Copy, Debug)]
pub struct Order {
    pub at: Vec3,
    pub building: BuildingId,
    pub time: f32,
}
impl Order {
    /// Until the missile lands, Blue 2 is lost or its run times out (ai.rs).
    pub fn open(&self, b: &Battle) -> bool {
        b.snap.time < self.time + 120.
            && b.snap
                .plane(WINGMAN)
                .is_some_and(|p| p.status == Status::Flying)
            && !b.snap.events.iter().any(|e| {
                e.source == WINGMAN
                    && e.time > self.time
                    && e.weapon == Kind::Ground
                    && matches!(e.kind, EventKind::BuildingHit | EventKind::Impact)
            })
    }
}
pub fn wingman_refusal(b: &Battle) -> Option<&'static str> {
    match b.snap.plane(WINGMAN) {
        Some(p) if p.status == Status::Flying => (p.ag == 0).then_some("BLUE 2   NO GROUND MISSILES"),
        _ => Some("BLUE 2 IS LOST"),
    }
}

/// Where a bomb released now would land: the flight model of the weapon itself,
/// in longer steps. Building ID or 0, as for the nose point.
fn bomb_point(me: Pose, wind: Vec3, wards: &[Ward]) -> Option<(Vec3, BuildingId)> {
    const STEP: f32 = 0.1;
    let floor = |p: Vec3| sky_world::relief::floor(p.x.into(), p.z.into()) as f32;
    if me.p.y - BOMB_CLEARANCE <= floor(me.p) {
        return None;
    }
    let (mut p, mut v) = (me.p, me.v);
    for i in 0..900 {
        let from = p;
        sky_sim::ordnance::advance(&mut p, &mut v, None, i as f32 * STEP, wind, STEP);
        if !p.is_finite() || p.x.abs().max(p.z.abs()) >= sky_world::HALF_EXTENT as f32 {
            return None;
        }
        let ground = floor(p);
        // Taller than anything registered, so high steps skip the city.
        if p.y < ground + 260. {
            if let Some(hit) = sky_world::battle::hit_live(from, p, wards) {
                return Some((hit.point, hit.id));
            }
        }
        if p.y <= ground {
            let (mut a, mut b) = (0., 1.);
            for _ in 0..6 {
                let m = 0.5 * (a + b);
                let q = from.lerp(p, m);
                if q.y > floor(q) {
                    a = m
                } else {
                    b = m
                }
            }
            return Some((from.lerp(p, b), 0));
        }
    }
    None
}
/// "BUILDING 29   DAMAGED", or None for open ground.
fn place_name(id: BuildingId, wards: &[Ward]) -> Option<String> {
    let state = match wards.iter().find(|w| w.id == id) {
        Some(w) if w.collapse >= 1. => "   RUIN",
        Some(w) if w.damage >= 1. && w.collapse > 0. => "   COLLAPSING",
        Some(w) if w.damage > 0. => "   DAMAGED",
        _ => "",
    };
    (id != 0).then(|| format!("BUILDING {id}{state}"))
}

''')
sub('''        Kind::Infrared => (me.ir, r.ir_min, r.ir_max),
        _ => return None,
    };
''','''        Kind::Infrared => (me.ir, r.ir_min, r.ir_max),
        Kind::Ground => return (me.ag == 0).then_some("NO GROUND MISSILES LEFT"),
        Kind::Bomb => {
            let p = me.pose.p;
            let ground = sky_world::relief::floor(p.x.into(), p.z.into()) as f32;
            return if me.bombs == 0 {
                Some("NO BOMBS LEFT")
            } else if p.y - BOMB_CLEARANCE <= ground {
                Some("TOO LOW TO DROP")
            } else {
                None
            };
        }
        _ => return None,
    };
''')
# ---- layout helper, placed before the Draw helpers
sub('''impl Draw {
    fn right(&mut self''','''/// Screen boxes that text has to stay clear of: x, y, width, height.
struct Space {
    size: [f32; 2],
    used: Vec<[f32; 4]>,
}
impl Space {
    /// Starts with the panels of the display.
    fn new([w, h]: [f32; 2]) -> Self {
        let cx = w * 0.5;
        Self {
            size: [w, h],
            used: vec![
                [cx - 222., 20., 444., 74.],
                [22., 20., 270., 84.],
                [w - 290., 20., 270., 42.],
                [cx - 374., h * 0.5 - 23., 100., 66.],
                [cx + 274., h * 0.5 - 23., 100., 66.],
                [22., h - 108., 254., 86.],
                [cx - 366., h - 86., 732., 66.],
                [w - 224., h - 240., 204., 220.],
            ],
        }
    }
    fn fits(&self, r: [f32; 4]) -> bool {
        r[0] >= 4.
            && r[1] >= 4.
            && r[0] + r[2] <= self.size[0] - 4.
            && r[1] + r[3] <= self.size[1] - 4.
            && self.used.iter().all(|u| !overlap(*u, r))
    }
    /// Claim the nearest free box of this size around a mark, right side first.
    fn beside(&mut self, mark: [f32; 4], [w, h]: [f32; 2]) -> Option<[f32; 4]> {
        let [x, y, mw, mh] = mark;
        let (cx, cy) = (x + 0.5 * mw, y + 0.5 * mh);
        for gap in [6., 24., 46., 72., 104.] {
            let (left, right) = (x - gap - w, x + mw + gap);
            let (above, below) = (y - gap - h, y + mh + gap);
            for at in [
                [right, cy - 0.5 * h],
                [left, cy - 0.5 * h],
                [cx - 0.5 * w, above],
                [cx - 0.5 * w, below],
                [right, above],
                [right, below],
                [left, above],
                [left, below],
            ] {
                let r = [at[0], at[1], w, h];
                if self.fits(r) {
                    self.used.push(r);
                    return Some(r);
                }
            }
        }
        None
    }
}
fn overlap(a: [f32; 4], b: [f32; 4]) -> bool {
    a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3]
}
fn around([x, y]: [f32; 2], r: f32) -> [f32; 4] {
    [x - r, y - r, 2. * r, 2. * r]
}
/// Marks so close together that separate labels could not be told apart.
fn clusters(at: &[[f32; 2]]) -> Vec<Vec<usize>> {
    let mut left: Vec<usize> = (0..at.len()).rev().collect();
    let mut out = Vec::new();
    while let Some(first) = left.pop() {
        let mut group = vec![first];
        let mut i = 0;
        while i < group.len() {
            let a = at[group[i]];
            left.retain(|&k| {
                let near = (at[k][0] - a[0]).abs() < 40. && (at[k][1] - a[1]).abs() < 28.;
                if near {
                    group.push(k);
                }
                !near
            });
            i += 1;
        }
        out.push(group);
    }
    out
}

impl Draw {
    /// Lines of text beside a mark, clear of everything else on the display.
    /// A thin line leads back to the mark when the text had to move away.
    fn tag(
        &mut self,
        space: &mut Space,
        mark: [f32; 4],
        lines: &[(f32, Color, &str)],
    ) -> Option<[f32; 4]> {
        let wide = lines.iter().map(|l| width(l.0, l.2)).fold(0., f32::max);
        let tall: f32 = lines.iter().map(|l| l.0 + 5.).sum();
        let r = space.beside(mark, [wide + 4., tall])?;
        let near = |v: f32, lo: f32, len: f32| v.clamp(lo, lo + len);
        let center = [mark[0] + 0.5 * mark[2], mark[1] + 0.5 * mark[3]];
        let b = [near(center[0], r[0], r[2]), near(center[1], r[1], r[3])];
        let a = [near(b[0], mark[0], mark[2]), near(b[1], mark[1], mark[3])];
        if (a[0] - b[0]).hypot(a[1] - b[1]) > 12. {
            self.ink.line(a, b, 1., alpha(INK, 0.5));
        }
        self.lines(r, lines);
        Some(r)
    }
    fn lines(&mut self, r: [f32; 4], lines: &[(f32, Color, &str)]) {
        let mut y = r[1] + 3.;
        for (size, color, msg) in lines {
            self.float(r[0] + 2., y, *size, *color, msg);
            y += size + 5.;
        }
    }
    fn right(&mut self''')
# ---- build and world
cut("pub(super) fn build(\n","fn compass(d: &mut Draw",'''pub(super) fn build(
    d: &mut Draw,
    s: &Session,
    b: &Battle,
    settings: Settings,
    fps: u32,
    notice: Option<&str>,
    order: Option<Order>,
) {
    let sample = s.sample();
    let me = b.snap.player();
    let heading = bearing(sample.q * Vec3::NEG_Z);
    let view = View::new(&sample, settings, [d.w, d.h]);
    let locked = target(b);
    let alive = me.status == Status::Flying;
    let mut space = Space::new([d.w, d.h]);
    let pose = Pose {
        p: sample.p,
        q: sample.q,
        v: velocity(s.cur()),
    };
    let sight = if alive {
        Sight {
            nose: strike::designate(pose, &b.snap.wards),
            bomb: (me.bombs > 0)
                .then(|| bomb_point(pose, b.snap.wind, &b.snap.wards))
                .flatten(),
        }
    } else {
        Sight::default()
    };

    if alive {
        reserve_aim(&mut space, &view, &sample);
    }
    contacts(d, b, &view, &sample, locked, lag(s), &mut space);
    if let Some(order) = order {
        assigned(d, &view, order, &mut space);
    }
    if alive {
        aiming(d, b, &view, &sample, locked, &sight, &mut space);
    }
    compass(d, b, &sample, heading, locked);
    tally(d, b);
    corner(d, settings, fps);
    if alive {
        flight(d, s, me, settings.camera == 7);
        weapons(d, b, locked, &sight);
        warnings(d, b, heading);
    }
    scope(d, b, &sample, heading, locked);
    banner(d, s, b, notice);
}

/// Ground points of this frame, each with its building or 0.
#[derive(Default)]
struct Sight {
    nose: Option<(Vec3, BuildingId)>,
    bomb: Option<(Vec3, BuildingId)>,
}

/// Aircraft. Labels never cover each other, a mark or a panel.
fn contacts(
    d: &mut Draw,
    b: &Battle,
    view: &View,
    s: &Sample,
    locked: Option<&Track>,
    lag: f32,
    space: &mut Space,
) {
    let [cx, cy] = [d.w * 0.5, d.h * 0.5];
    // Marks first: they sit on their aircraft and cannot move.
    let mut seen: Vec<(&Track, [f32; 2])> = Vec::new();
    let mut chosen = None;
    for t in hostiles(b) {
        let m = view.mark(t.p + t.v * lag);
        let lead = locked.is_some_and(|v| v.id == t.id);
        if m.seen {
            space.used.push(around(m.at, if lead { 21. } else { 11. }));
            if lead {
                chosen = Some((t, m.at));
            } else {
                // Relay-only contacts stay hollow and thin, like on the scope.
                let c = alpha(HOSTILE, if t.own { 1. } else { 0.72 });
                d.ink
                    .diamond(m.at, 8., if t.own { 1.8 } else { 1.1 }, c);
                seen.push((t, m.at));
            }
        } else if lead {
            let at = [cx + m.dir[0] * d.w * 0.33, cy + m.dir[1] * d.h * 0.30];
            let angle = m.dir[0].atan2(-m.dir[1]);
            d.ink.halo_dart(at, 11., angle, HOSTILE);
            let msg = km(distance(b, t));
            let half = 0.5 * width(11., &msg);
            d.float(at[0] - half, at[1] + 18., 11., INK, &msg);
            space.used.push(around(at, 34.));
        }
    }
    let mut friends = Vec::new();
    for p in &b.snap.planes {
        if p.id == PLAYER || p.team != Team::Blue || p.status != Status::Flying {
            continue;
        }
        let at = p.pose.p + p.pose.v * lag;
        let m = view.mark(at);
        if !m.seen {
            continue;
        }
        // A small caret clear of the fins leaves the silhouette visible.
        let top = view.mark(at + Vec3::Y * 4.);
        let y = if top.seen {
            m.at[1].min(top.at[1])
        } else {
            m.at[1]
        };
        let at = [m.at[0], y - 16.];
        d.ink
            .line([at[0] - 6., at[1] - 6.], at, 1.6, FRIEND);
        d.ink
            .line([at[0] + 6., at[1] - 6.], at, 1.6, FRIEND);
        let mark = [at[0] - 8., at[1] - 8., 16., 10.];
        space.used.push(mark);
        friends.push((p.id, mark));
    }

    if let Some((t, at)) = chosen {
        let range = distance(b, t);
        let ready = best_missile(b).is_some() || range < b.rules.gun_range;
        let c = if ready { READY } else { HOSTILE };
        d.ink.corners(at, 19., 1.9, c);
        d.ink.disc(at, 1.6, c);
        let closing = (t.v - s.v).dot((s.p - t.p).normalize_or_zero());
        let link = if t.own { "" } else { "   LINK" };
        let (who, far) = (name(t.id), km(range));
        let rate = format!("{closing:+.0} M/S{link}");
        let lines = [
            (13., INK, who.as_str()),
            (12., INK, far.as_str()),
            (10., alpha(INK, 0.78), rate.as_str()),
        ];
        // The locked target always keeps its label.
        if d.tag(space, around(at, 21.), &lines).is_none() {
            d.lines([at[0] + 27., at[1] - 25., 0., 0.], &lines);
        }
    }

    // One label for contacts that share a spot, nearest group first.
    let at: Vec<_> = seen.iter().map(|v| v.1).collect();
    let mut groups: Vec<(f32, usize, [f32; 4])> = clusters(&at)
        .into_iter()
        .map(|g| {
            let mut near = f32::MAX;
            let (mut lo, mut hi) = ([f32::MAX; 2], [f32::MIN; 2]);
            for &i in &g {
                near = near.min(distance(b, seen[i].0));
                for k in 0..2 {
                    lo[k] = lo[k].min(at[i][k] - 11.);
                    hi[k] = hi[k].max(at[i][k] + 11.);
                }
            }
            (near, g.len(), [lo[0], lo[1], hi[0] - lo[0], hi[1] - lo[1]])
        })
        .collect();
    groups.sort_by(|a, b| a.0.total_cmp(&b.0));
    for (range, count, mark) in groups {
        let msg = if count == 1 {
            km(range)
        } else {
            format!("{count} CONTACTS   {}", km(range))
        };
        d.tag(space, mark, &[(10., alpha(INK, 0.9), &msg)]);
    }
    for (id, mark) in friends {
        let msg = name(id);
        let size = [width(10., &msg) + 4., 15.];
        let r = [
            mark[0] + 8. - 0.5 * size[0],
            mark[1] - size[1] - 1.,
            size[0],
            size[1],
        ];
        // Without room for a name the caret alone still tells the side.
        if space.fits(r) {
            space.used.push(r);
            d.lines(r, &[(10., FRIEND, &msg)]);
        } else {
            d.tag(space, mark, &[(10., FRIEND, &msg)]);
        }
    }
}

/// Keep the gun cross and the flight path marker free of labels.
fn reserve_aim(space: &mut Space, view: &View, s: &Sample) {
    let way = s.v.try_normalize().unwrap_or(s.q * Vec3::NEG_Z);
    for dir in [s.q * Vec3::NEG_Z, way] {
        let m = view.mark(s.p + dir * 2500.);
        if m.seen {
            space.used.push(around(m.at, 17.));
        }
    }
}

/// What Blue 2 has been sent to.
fn assigned(d: &mut Draw, view: &View, order: Order, space: &mut Space) {
    let m = view.mark(order.at);
    if !m.seen {
        return;
    }
    d.ink.diamond(m.at, 12., 1.8, FRIEND);
    d.ink.disc(m.at, 2., FRIEND);
    let mark = around(m.at, 14.);
    space.used.push(mark);
    let msg = match order.building {
        0 => "BLUE 2   GROUND TARGET".to_owned(),
        id => format!("BLUE 2   BUILDING {id}"),
    };
    d.tag(space, mark, &[(10., FRIEND, &msg)]);
}

fn aiming(
    d: &mut Draw,
    b: &Battle,
    view: &View,
    s: &Sample,
    locked: Option<&Track>,
    sight: &Sight,
    space: &mut Space,
) {
    let me = b.snap.player();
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
    // Brackets: the ground missile and Blue 2 go to this point.
    if let Some((at, id)) = sight.nose {
        let m = view.mark(at);
        if m.seen {
            let c = if id != 0 && me.ag > 0 { READY } else { WARN };
            for i in 0..4 {
                d.ink
                    .arc(m.at, 24., 1.6, PI * (0.25 + 0.5 * i as f32), 0.42, c);
            }
            let mark = around(m.at, 26.);
            space.used.push(mark);
            let what = place_name(id, &b.snap.wards).unwrap_or("GROUND".into());
            let far = km(at.distance(s.p));
            let size = if id == 0 { 10. } else { 13. };
            d.tag(space, mark, &[(size, c, &what), (10., INK, &far)]);
        }
    }
    // Ring with a drop line: a bomb released now lands here.
    if let Some((at, id)) = sight.bomb {
        let m = view.mark(at);
        if m.seen {
            let c = if id != 0 { READY } else { WARN };
            d.ink.halo_ring(m.at, 9., 1.8, c);
            d.ink.disc(m.at, 2., c);
            d.ink
                .line([m.at[0], m.at[1] - 26.], [m.at[0], m.at[1] - 10.], 1.4, c);
            let mark = [m.at[0] - 11., m.at[1] - 27., 22., 38.];
            space.used.push(mark);
            let msg = match place_name(id, &b.snap.wards) {
                Some(what) => format!("BOMB   {what}"),
                None => "BOMB".into(),
            };
            d.tag(space, mark, &[(10., c, &msg)]);
        }
    }
}

/// What the demo has shown so far, read from the battle and not from the clock.
fn chapter(b: Option<&Battle>) -> String {
    let Some(b) = b else {
        return "TAKEOFF".into();
    };
    if let Some(w) = b
        .snap
        .wards
        .iter()
        .max_by(|a, b| a.collapse.total_cmp(&b.collapse))
        .filter(|w| w.collapse > 0.)
    {
        return if w.collapse < 1. {
            format!("BUILDING {}   COLLAPSING", w.id)
        } else {
            format!("BUILDING {}   IN RUINS", w.id)
        };
    }
    let down = b
        .snap
        .planes
        .iter()
        .find(|p| p.team == Team::Red && p.status != Status::Flying);
    if b.snap.burn.iter().any(|c| c.flame > 0.) {
        "FOREST ON FIRE".into()
    } else if let Some(p) = down {
        format!("{}   SHOT DOWN", name(p.id))
    } else if hostiles(b).any(|t| t.own) {
        "ENEMY ON RADAR".into()
    } else if hostiles(b).next().is_some() {
        "AWACS REPORTS ENEMY AIRCRAFT".into()
    } else {
        "TAKEOFF".into()
    }
}
/// The demo flies and films itself: no aiming symbols, only what is happening
/// and how to leave.
pub(super) fn demo(d: &mut Draw, s: &Session, settings: Settings, fps: u32) {
    if let Some(b) = &s.battle {
        let sample = s.sample();
        let view = View::new(&sample, settings, [d.w, d.h]);
        let heading = bearing(sample.q * Vec3::NEG_Z);
        let locked = target(b);
        let mut space = Space::new([d.w, d.h]);
        contacts(d, b, &view, &sample, locked, lag(s), &mut space);
        tally(d, b);
        scope(d, b, &sample, heading, locked);
    }
    corner(d, settings, fps);

    let (cx, y) = (d.w * 0.5, d.h - 98.);
    let done = s.sortie_done();
    let time = if done {
        DEMO
    } else {
        (s.cur().tick as f32 / 120.).min(DEMO)
    };
    d.glass([cx - 290., y, 580., 76.]);
    let title = if done {
        "DEMO COMPLETE".into()
    } else if s.paused {
        "DEMO PAUSED".into()
    } else {
        chapter(s.battle.as_ref())
    };
    d.text(cx - 274., y + 14., 16., INK, &title);
    let clock = |t: f32| format!("{:02}:{:02}", t as u32 / 60, t as u32 % 60);
    let msg = format!("{} / {}", clock(time), clock(DEMO));
    d.right(cx + 274., y + 16., 13., MUTED, &msg);
    d.ink
        .panel([cx - 274., y + 39., 548., 4.], 2., alpha(EDGE, 1.2));
    if time > 1. {
        d.ink
            .panel([cx - 274., y + 39., 548. * time / DEMO, 4.], 2., READY);
    }
    let keys = if done {
        "R  WATCH AGAIN     ENTER  FLY IT YOURSELF     L  TIME OF DAY"
    } else if s.paused {
        "SPACE  CONTINUE     R  RESTART     ENTER  FLY IT YOURSELF"
    } else {
        "SPACE  PAUSE     R  RESTART     ENTER  FLY IT YOURSELF     L  TIME OF DAY"
    };
    d.mid(cx, y + 55., 11., READY, keys);
}

''')
sub("    session::{Sample, Session},","    session::{velocity, Sample, Session},")
# ---- weapons bar
sub("fn weapons(d: &mut Draw, b: &Battle, locked: Option<&Track>) {\n    const W: f32 = 120.;","fn weapons(d: &mut Draw, b: &Battle, locked: Option<&Track>, sight: &Sight) {\n    const W: f32 = 112.;")
sub("let mut x = d.w * 0.5 - 2.5 * W - 2. * GAP;","let mut x = d.w * 0.5 - 3. * W - 2.5 * GAP;")
sub('''        ("GROUND", "OPT 3", None, false),
''','''        (
            "GROUND",
            "OPT 3",
            Some(me.ag as u32),
            sight.nose.is_some_and(|v| v.1 != 0),
        ),
        (
            "BOMB",
            "OPT 4",
            Some(me.bombs as u32),
            sight.bomb.is_some_and(|v| v.1 != 0),
        ),
''')
sub("(fits || (i == 4 && missile))","(fits || (i == FLARE && missile))")
sub("        let c = match i {\n            4 => WARN,\n            _ => READY,\n        };\n        d.glass([x, y, W, 50.]);","        let c = if i == FLARE { WARN } else { READY };\n        d.glass([x, y, W, 50.]);")
sub("    const GAP: f32 = 7.;\n","    const GAP: f32 = 7.;\n    const FLARE: usize = 5;\n")
# ---- pause card and first hint
sub('''    if lost {
        let y = d.h * 0.27;''','''    if notice.is_none() && !lost && !s.paused && b.snap.time < 12. {
        let msg = "SPACE  ALL KEYS     OPT D  WATCH THE 3 MIN DEMO";
        let half = 0.5 * width(12., msg) + 16.;
        let y = d.h - 122.;
        d.ink.panel([cx - half, y, 2. * half, 30.], 6., GLASS);
        d.mid(cx, y + 11., 12., INK, msg);
    }
    if lost {
        let y = d.h * 0.27;''')
sub('''            ("OPT 3", "GROUND MISSILE"),
''','''            ("OPT 3", "GROUND MISSILE AT NOSE POINT"),
            ("OPT 4", "BOMB, FALLS ON THE RING"),
            ("OPT 5", "BLUE 2 ATTACKS NOSE POINT"),
            ("OPT 6", "BLUE 2 REJOINS"),
''')
sub('''            ("X", "AIR BRAKE"),
''','''            ("X", "AIR BRAKE"),
            ("C", "CAMERA"),
            ("L", "TIME OF DAY"),
''')
sub('''            ("OPT B", "FLY SOLO"),
            ("SPACE", "CONTINUE"),''','''            ("OPT B", "FLY SOLO"),
            ("OPT D", "WATCH THE 3 MIN DEMO"),
            ("SPACE", "CONTINUE"),''')
sub("d.glass([cx - 170., y, 340., height]);","d.glass([cx - 180., y, 372., height]);")
# ---- tests
sub('Draw::build(&s, opt, [1280, 720], 60, Some("NO TARGET"));','Draw::build(&s, opt, [1280, 720], 60, Some("NO TARGET"), None);')
sub('''    #[test]
    fn bearings_read_like_a_clock_and_a_compass() {''','''    /// Boxes that belong to labels, without the panels and marks of `space`.
    fn labels(space: &Space, before: usize) -> &[[f32; 4]] {
        &space.used[before..]
    }
    #[test]
    fn labels_of_a_distant_formation_never_overlap() {
        // Dev 237, 01-bay.png and 02-contact.png: four jets within 80 units.
        for marks in [
            vec![[738., 191.], [761., 188.], [768., 194.], [800., 191.]],
            vec![[741., 183.], [768., 179.], [812., 184.], [755., 172.]],
            (0..8).map(|i| [500. + 45. * i as f32, 300.]).collect(),
            (0..8).map(|i| [1330., 200. + 30. * i as f32]).collect(),
        ] {
            let groups = clusters(&marks);
            let mut all: Vec<_> = groups.iter().flatten().copied().collect();
            all.sort_unstable();
            assert_eq!(all, (0..marks.len()).collect::<Vec<_>>());
            let mut space = Space::new([1440., 810.]);
            space.used.extend(marks.iter().map(|m| around(*m, 11.)));
            let fixed = space.used.len();
            for g in &groups {
                let r = space.beside(around(marks[g[0]], 11.), [120., 15.]).unwrap();
                assert!(r[0] >= 0. && r[0] + r[2] <= 1440.);
            }
            let used = space.used.clone();
            for (i, r) in labels(&space, fixed).iter().enumerate() {
                for (k, u) in used.iter().enumerate() {
                    assert!(k == fixed + i || !overlap(*r, *u), "{r:?} {u:?}");
                }
            }
        }
        // The first picture is one spot in the sky, so it gets one label.
        let bay = [[738., 191.], [761., 188.], [768., 194.], [800., 191.]];
        assert_eq!(clusters(&bay).len(), 1);
        assert_eq!(clusters(&[[100., 100.], [200., 100.]]).len(), 2);
    }

    #[test]
    fn a_wingman_order_ends_with_the_hit_the_loss_or_the_clock() {
        let mut s = battle();
        let b = s.battle.as_mut().unwrap();
        b.snap.time = 10.;
        let order = Order {
            at: Vec3::ZERO,
            building: 29,
            time: 10.,
        };
        assert!(order.open(b) && wingman_refusal(b).is_none());
        let hit = Event {
            kind: EventKind::BuildingHit,
            source: WINGMAN,
            weapon: Kind::Ground,
            building: 29,
            time: 24.,
            ..Default::default()
        };
        // Someone else's hit, or an earlier one of its own, is not the answer.
        b.snap.events = vec![Event { source: 3, ..hit }, Event { time: 9., ..hit }];
        assert!(order.open(b));
        b.snap.events.push(hit);
        assert!(!order.open(b));
        b.snap.events.clear();
        b.snap.time = 131.;
        assert!(!order.open(b));
        b.snap.time = 11.;
        b.snap.planes[1].status = Status::Falling;
        assert!(!order.open(b) && wingman_refusal(b).is_some());
    }

    #[test]
    fn the_bomb_ring_is_where_the_bomb_lands() {
        // Level run over the runway, no wind: compare with 120 Hz steps.
        let me = Pose {
            p: Vec3::new(1160., 640., 8600.),
            v: Vec3::new(0., 0., -200.),
            ..Pose::default()
        };
        let (at, _) = bomb_point(me, Vec3::ZERO, &[]).unwrap();
        let (mut p, mut v, mut age) = (me.p, me.v, 0.);
        while p.y > at.y && age < 60. {
            sky_sim::ordnance::advance(&mut p, &mut v, None, age, Vec3::ZERO, 1. / 120.);
            age += 1. / 120.;
        }
        assert!(at.distance(p) < 12., "{at} {p}");
        let low = Pose {
            p: Vec3::new(1160., 30., 6200.),
            ..me
        };
        assert!(bomb_point(low, Vec3::ZERO, &[]).is_none());
        assert_eq!(place_name(0, &[]), None);
        let ward = Ward {
            id: 29,
            damage: 1.,
            collapse: 1.,
            seed: 0,
        };
        assert_eq!(place_name(29, &[ward]).unwrap(), "BUILDING 29   RUIN");
        assert_eq!(place_name(29, &[]).unwrap(), "BUILDING 29");
    }

    #[test]
    fn the_demo_display_has_no_aiming_symbols_and_always_shows_the_way_out() {
        let mut s = Session::new(1, true);
        s.start_sortie();
        let d = Draw::build(&s, Settings::default(), [1280, 720], 60, None, None);
        assert!((60..super::super::GLYPHS).contains(&d.items.len()));
        assert!(d.items.iter().flatten().all(|v| v.is_finite()));
        assert_eq!(chapter(None), "TAKEOFF");
        let mut s = battle();
        let b = s.battle.as_mut().unwrap();
        b.snap.planes[4].status = Status::Falling;
        assert_eq!(chapter(Some(b)), "RED 1   SHOT DOWN");
        b.snap.wards = vec![Ward {
            id: 29,
            damage: 1.,
            collapse: 0.5,
            seed: 0,
        }];
        assert_eq!(chapter(Some(b)), "BUILDING 29   COLLAPSING");
    }

    #[test]
    fn bearings_read_like_a_clock_and_a_compass() {''')
f.write_text(t)

f=r/'hud.rs'; t=f.read_text()
sub('''        notice: Option<&str>,
    ) -> Self {''','''        notice: Option<&str>,
        order: Option<tactical::Order>,
    ) -> Self {''')
sub('''        if let Some(battle) = &s.battle {
            tactical::build(&mut d, s, battle, settings, fps, notice);
            return d;
        }
''','''        if s.sortie_active() || s.sortie_done() {
            tactical::demo(&mut d, s, settings, fps);
            return d;
        }
        if let Some(battle) = &s.battle {
            tactical::build(&mut d, s, battle, settings, fps, notice, order);
            return d;
        }
''')
sub('''    pub notice: std::cell::Cell<Option<&'static str>>,
''','''    pub notice: std::cell::Cell<Option<&'static str>>,
    /// Blue 2's ground target, shown until the input layer clears it.
    pub order: std::cell::Cell<Option<tactical::Order>>,
''')
sub('''            notice: Default::default(),
''','''            notice: Default::default(),
            order: Default::default(),
''')
sub("Draw::build(s, settings, info.0, info.1, self.notice.get());","Draw::build(\n            s,\n            settings,\n            info.0,\n            info.1,\n            self.notice.get(),\n            self.order.get(),\n        );")
sub('''        d.label(
            w - 482.,
            h - 68.,
''','''        // Only the Mac window opens battles and the demo from here.
        if cfg!(target_os = "macos") {
            let msg = if s.live && !s.is_arc49() {
                "OPT B  4V4 BATTLE     OPT D  3 MIN BATTLE DEMO"
            } else {
                "OPT D  3 MIN BATTLE DEMO"
            };
            d.label(w - 482., h - 97., SEA, msg);
        }
        d.label(
            w - 482.,
            h - 68.,
''')
f.write_text(t)
