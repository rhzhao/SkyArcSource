//! `sky-arc --battle-demo-check DIR`, with --day, --dusk or --night. Flies the
//! same three minute demo as the window, one `Session::tick` at a time, and
//! judges it by what the battle itself reports. Writes events.csv and
//! battle-demo-check.txt.
//!
//! Pictures are taken only on request, by the coordinator:
//! `SKYARC_BATTLE_FRAMES=03@38.5,04@72` writes 03.png and 04.png at those
//! seconds of the demo, through the real renderer and display. Without the
//! variable no GPU is opened. Add --clean for pictures without the display.
//! The player's saved ruins are neither read nor written.
use super::{battle_check::Camera, Game};
use glam::Vec3;
use sky_arc::{hud::tactical::name, session::Session};
use sky_battle::{Event, EventKind, Id, Kind, Snapshot, Status, Team, Track, Ward};
use sky_world::battle::{buildings, hit_live, Building};
use std::{
    collections::{HashMap, HashSet},
    fmt::Write,
    fs,
    path::Path,
};

/// 180 seconds at the fixed 120 Hz step.
const TICKS: u32 = 21_600;
/// The foundry in the old industrial district.
const PLANT: u32 = 29;
/// A fire this close to a wreck was lit by it. Cells are 8 m wide.
const LIT: f32 = 30.;
/// Burnt or burning cells that count as a spreading fire.
const SPREAD: usize = 10;
/// The aircraft has left the ruin, then come back to this share of the way.
const AWAY: f32 = 2000.;
const BACK: f32 = 0.6;

/// Everything the demo has to show, with the second at which it happened.
struct Watch {
    rows: String,
    logged: f32,
    time: f32,
    sane: bool,
    crashed: Option<f32>,
    airborne: Option<f32>,
    /// First second after takeoff at which each enemy fighter was known from
    /// the AWACS alone, not from our own radar.
    relayed: HashMap<Id, f32>,
    /// First missile of our side at each enemy.
    launched: HashMap<Id, f32>,
    hit: HashSet<Id>,
    kill: Option<(f32, Id, Id, Kind)>,
    /// Ground contacts of enemy wrecks.
    wrecks: Vec<(f32, Vec3)>,
    /// Second, and distance from the wreck.
    lit: Option<(f32, f32)>,
    most: usize,
    struck: Option<(f32, Id, Kind)>,
    opened: Option<f32>,
    fallen: Option<f32>,
    collapse: f32,
    /// The building moved before it was struck, or stood up again.
    wrong: bool,
    far: f32,
    near: f32,
}
impl Watch {
    fn new() -> Self {
        Self {
            rows: "time,event,source,target,weapon,part,building,x,y,z\n".into(),
            logged: -1.,
            time: 0.,
            sane: true,
            crashed: None,
            airborne: None,
            relayed: HashMap::new(),
            launched: HashMap::new(),
            hit: HashSet::new(),
            kill: None,
            wrecks: Vec::new(),
            lit: None,
            most: 0,
            struck: None,
            opened: None,
            fallen: None,
            collapse: 0.,
            wrong: false,
            far: 0.,
            near: f32::MAX,
        }
    }
    fn see(&mut self, s: &Session, time: f32, plant: &Building) {
        self.time = time;
        if self.airborne.is_none() && s.cur().extra[7] > 30. {
            self.airborne = Some(time);
        }
        // In the window a crash would stop the demo here.
        if self.crashed.is_none() && s.finished() && !s.sortie_done() {
            self.crashed = Some(time);
        }
        let Some(b) = &s.battle else { return };
        let snap = &b.snap;
        self.sane &= snap.planes.len() == 10
            && snap
                .planes
                .iter()
                .all(|p| p.pose.p.is_finite() && p.pose.v.is_finite() && p.pose.q.is_normalized())
            && snap
                .shots
                .iter()
                .all(|p| p.p.is_finite() && p.v.is_finite())
            && snap.debris.iter().all(|p| p.pose.p.is_finite());
        self.relay(&b.scope.tracks, time);
        // The queue holds five seconds. Everything in one tick shares a time.
        let since = self.logged;
        let mut newest = since;
        for e in snap.events.iter().filter(|e| e.time > since) {
            newest = newest.max(e.time);
            self.event(e, snap, time);
        }
        self.logged = newest;

        if self.lit.is_none() {
            for &(when, at) in &self.wrecks {
                let reach = snap
                    .burn
                    .iter()
                    .filter(|c| c.flame > 0. && c.start >= when - 0.05)
                    .map(|c| {
                        let (x, z) = (c.x as f32 * 8. + 4., c.z as f32 * 8. + 4.);
                        (x - at.x).hypot(z - at.z)
                    })
                    .min_by(f32::total_cmp);
                if let Some(d) = reach.filter(|d| *d <= LIT) {
                    self.lit = Some((time, d));
                    break;
                }
            }
        }
        self.most = self.most.max(snap.burn.len());

        let collapse = ward(&snap.wards).map_or(0., |w| w.collapse);
        self.wrong |= collapse < self.collapse || (collapse > 0. && self.struck.is_none());
        self.collapse = collapse;
        if collapse > 0. {
            self.opened.get_or_insert(time);
        }
        if collapse >= 1. {
            self.fallen.get_or_insert(time);
            let d = snap.player().pose.p.distance(plant.center);
            if d > self.far {
                (self.far, self.near) = (d, d);
            } else {
                self.near = self.near.min(d);
            }
        }
    }
    fn relay(&mut self, tracks: &[Track], time: f32) {
        if !self.airborne.is_some_and(|t| t < time) {
            return;
        }
        for t in tracks {
            if (5..=8).contains(&t.id) && t.relay && !t.own {
                self.relayed.entry(t.id).or_insert(time);
            }
        }
    }
    /// Takeoff, AWACS report, launch and kill, in this order and all about the
    /// aircraft that was shot down. Returns it with the report and the launch.
    fn warning(&self) -> Option<(Id, f32, f32)> {
        let (killed, _, id, _) = self.kill?;
        let (relay, launch) = (*self.relayed.get(&id)?, *self.launched.get(&id)?);
        (relay < launch && launch < killed).then_some((id, relay, launch))
    }
    fn event(&mut self, e: &Event, snap: &Snapshot, time: f32) {
        writeln!(
            self.rows,
            "{:.3},{:?},{},{},{:?},{:?},{},{:.1},{:.1},{:.1}",
            e.time, e.kind, e.source, e.target, e.weapon, e.part, e.building, e.p.x, e.p.y, e.p.z
        )
        .unwrap();
        let team = |id: Id| snap.plane(id).map(|p| p.team);
        let ours = team(e.source) == Some(Team::Blue);
        let shot = matches!(e.weapon, Kind::Radar | Kind::Infrared | Kind::Gun);
        match e.kind {
            EventKind::Launch
                if ours
                    && matches!(e.weapon, Kind::Radar | Kind::Infrared)
                    && team(e.target) == Some(Team::Red) =>
            {
                self.launched.entry(e.target).or_insert(time);
            }
            EventKind::Hit if ours && shot && team(e.target) == Some(Team::Red) => {
                self.hit.insert(e.target);
            }
            // A crash also reports Destroyed. Only a jet we have hit counts.
            EventKind::Destroyed
                if self.kill.is_none() && ours && shot && self.hit.contains(&e.target) =>
            {
                self.kill = Some((time, e.source, e.target, e.weapon));
            }
            // A wreck reports itself as both source and target.
            EventKind::Impact
                if e.source == e.target && e.building == 0 && team(e.source) == Some(Team::Red) =>
            {
                self.wrecks.push((e.time, e.p));
            }
            EventKind::BuildingHit
                if self.struck.is_none()
                    && e.building == PLANT
                    && ours
                    && matches!(e.weapon, Kind::Ground | Kind::Bomb)
                    && e.source != e.target =>
            {
                self.struck = Some((time, e.source, e.weapon));
            }
            _ => {}
        }
    }
}

fn ward(wards: &[Ward]) -> Option<&Ward> {
    wards.iter().find(|w| w.id == PLANT)
}
/// Highest point of the plant that still stops a shot from above, over its base.
fn standing(plant: &Building, wards: &[Ward]) -> f32 {
    let (x, z) = (plant.axis, plant.axis.perp());
    let mut top = 0f32;
    for (i, j) in [(0., 0.), (0.5, 0.), (-0.5, 0.), (0., 0.5), (0., -0.5)] {
        let flat = x * (plant.half.x * i) + z * (plant.half.z * j);
        let at = plant.center + Vec3::new(flat.x, 0., flat.y);
        let up = Vec3::Y * plant.half.y;
        let hit = hit_live(at + up + Vec3::Y * 6., at - up, wards);
        if let Some(hit) = hit.filter(|h| h.id == plant.id) {
            top = top.max(hit.point.y - (plant.center.y - plant.half.y));
        }
    }
    top
}

/// "03@38.5,04@72" to file names and ticks, in order of time.
fn frames(list: &str) -> Result<Vec<(String, u32)>, String> {
    let mut out: Vec<(String, u32)> = Vec::new();
    for item in list.split(',').map(str::trim).filter(|v| !v.is_empty()) {
        let bad = || format!("SKYARC_BATTLE_FRAMES: \"{item}\" is not NUMBER@SECONDS");
        let (name, at) = item.split_once('@').ok_or_else(bad)?;
        let seconds: f32 = at.parse().map_err(|_| bad())?;
        let plain = |b: u8| b.is_ascii_alphanumeric() || b == b'-';
        if name.is_empty() || !name.bytes().all(plain) || !(0. ..=180.).contains(&seconds) {
            return Err(bad());
        }
        if out.iter().any(|v| v.0 == name) {
            return Err(format!("SKYARC_BATTLE_FRAMES: {name} is listed twice"));
        }
        out.push((name.into(), (seconds * 120.).round() as u32));
    }
    out.sort_by_key(|v| v.1);
    Ok(out)
}
/// The window's own demo, in the requested light.
fn demo_args(args: &[String]) -> Vec<String> {
    let keep = ["--day", "--dusk", "--sunset", "--night", "--clean"];
    let mut out = vec!["--battle-demo".to_owned()];
    out.extend(args.iter().filter(|a| keep.contains(&a.as_str())).cloned());
    out
}

pub fn run(dir: &Path, args: &[String]) -> bool {
    let list = std::env::var("SKYARC_BATTLE_FRAMES").unwrap_or_default();
    let shots = match frames(&list) {
        Ok(v) => v,
        Err(e) => {
            eprintln!("SkyArc: {e}");
            return false;
        }
    };
    fs::create_dir_all(dir).expect("demo check output");
    let plant = buildings()
        .iter()
        .find(|b| b.id == PLANT)
        .expect("building 29 is registered");
    let mut game = Game::new(&demo_args(args));
    let mut results: Vec<(&str, bool, String)> = Vec::new();
    let mut report = |name, ok: bool, detail: String| {
        println!("{}  {name}   {detail}", if ok { "PASS" } else { "FAIL" });
        results.push((name, ok, detail));
    };

    // A save or a previous run must not decide the outcome.
    let (wards, burn) = game
        .s
        .battle
        .as_ref()
        .map_or((0, 0), |b| (b.snap.wards.len(), b.snap.burn.len()));
    report(
        "clean start",
        game.s.sortie_active() && wards == 0 && burn == 0,
        format!(
            "running {}, {wards} damaged buildings, {burn} burnt cells",
            game.s.sortie_active()
        ),
    );
    let before = standing(plant, &[]);

    let camera = (!shots.is_empty()).then(|| Camera::new(game.opt.time_of_day));
    let mut due = shots.iter().peekable();
    let mut pictures: Vec<(String, u8)> = Vec::new();
    let mut shoot = |game: &Game, tick: u32| {
        while let Some((name, _)) = due.next_if(|v| v.1 <= tick) {
            if let Some(camera) = &camera {
                let file = format!("{name}.png");
                let spread = camera.shot(game, &dir.join(&file));
                pictures.push((file, spread));
            }
        }
    };
    let mut watch = Watch::new();
    let mut ticks = 0;
    shoot(&game, 0);
    // The first step belongs to Session::new, so the end may be one step off.
    while ticks < TICKS + 2 && !game.s.sortie_done() {
        game.s.tick(Default::default());
        ticks += 1;
        watch.see(&game.s, ticks as f32 / 120., plant);
        shoot(&game, ticks);
    }
    // The last frame stays on screen, so a picture at 180 s shows that.
    shoot(&game, TICKS);

    let at = |t: Option<f32>| t.map_or("never".into(), |t| format!("at {t:.1} s"));
    let done = game.s.sortie_done();
    report(
        "three minutes",
        done && ticks + 2 >= TICKS,
        format!("{ticks} ticks, finished {done}"),
    );
    report(
        "safe flight",
        watch.crashed.is_none() && watch.airborne.is_some(),
        format!(
            "airborne {}, crash {}",
            at(watch.airborne),
            at(watch.crashed)
        ),
    );
    report("snapshot health", watch.sane, format!("{ticks} ticks"));
    let killed = watch.kill.map(|k| k.0);
    report(
        "AWACS warning",
        watch.warning().is_some(),
        watch.warning().map_or(
            format!(
                "no report before the shot: relayed {:?}, launched {:?}",
                watch.relayed, watch.launched
            ),
            |(id, relay, launch)| {
                format!(
                    "{} by relay alone at {relay:.1} s, missile at {launch:.1} s",
                    name(id)
                )
            },
        ),
    );
    report(
        "air kill",
        killed.is_some(),
        watch.kill.map_or("no enemy shot down".into(), |k| {
            format!(
                "{} by {} with {:?}, {:.1} s",
                name(k.2),
                name(k.1),
                k.3,
                k.0
            )
        }),
    );
    report(
        "wreck lights the forest",
        watch.lit.is_some(),
        watch.lit.map_or(
            format!(
                "{} wreck impacts on land or water, no fire",
                watch.wrecks.len()
            ),
            |l| format!("first cell {:.0} m from the wreck at {:.1} s", l.1, l.0),
        ),
    );
    report(
        "fire spreads",
        watch.lit.is_some() && watch.most >= SPREAD,
        format!("{} cells", watch.most),
    );
    report(
        "building 29 struck",
        watch.struck.is_some(),
        watch.struck.map_or("never".into(), |v| {
            format!("{:?} from {} at {:.1} s", v.2, name(v.1), v.0)
        }),
    );
    let took = watch.opened.zip(watch.fallen).map(|(a, b)| b - a);
    report(
        "building 29 falls",
        !watch.wrong && took.is_some_and(|t| (2. ..=10.).contains(&t)),
        format!(
            "opened {}, in ruins {}, reversed or early {}",
            at(watch.opened),
            at(watch.fallen),
            watch.wrong
        ),
    );
    report(
        "leaves and returns",
        watch.far >= AWAY && watch.near <= BACK * watch.far,
        if watch.fallen.is_some() {
            format!("{:.0} m away, back to {:.0} m", watch.far, watch.near)
        } else {
            "no ruin to return to".into()
        },
    );
    let (ruin, burnt, after) = game.s.battle.as_ref().map_or((0., 0, before), |b| {
        (
            ward(&b.snap.wards).map_or(0., |w| w.collapse),
            b.snap.burn.iter().filter(|c| c.charred > 0.).count(),
            standing(plant, &b.snap.wards),
        )
    });
    report(
        "ruin and burnt ground remain",
        ruin >= 1. && burnt > 0,
        format!("collapse {ruin:.2}, {burnt} charred cells at the end"),
    );
    report(
        "the walls are gone for shots too",
        before > 0. && after < 0.6 * before,
        format!("{before:.1} m standing before, {after:.1} m after"),
    );
    if let Some(b) = &game.s.battle {
        let me = b.snap.player();
        report(
            "player survives",
            me.status == Status::Flying,
            format!("{:?}, hull {:.2}", me.status, me.hp),
        );
    }
    for (file, spread) in &pictures {
        report("picture", *spread > 24, format!("{file} spread {spread}"));
    }
    if pictures.len() != shots.len() {
        report(
            "picture",
            false,
            format!("{} of {} taken", pictures.len(), shots.len()),
        );
    }

    let failed = results.iter().filter(|r| !r.1).count();
    let mut text = format!(
        "SkyArc Dev battle demo, {:?}   {} checks, {failed} failed\n",
        game.opt.time_of_day,
        results.len()
    );
    for (name, ok, detail) in &results {
        let mark = if *ok { "PASS" } else { "FAIL" };
        writeln!(text, "{mark}  {name}   {detail}").unwrap();
    }
    fs::write(dir.join("battle-demo-check.txt"), text).unwrap();
    fs::write(dir.join("events.csv"), &watch.rows).unwrap();
    println!("{} checks, {failed} failed", results.len());
    failed == 0
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn picture_requests_are_sorted_and_checked() {
        assert!(frames("").unwrap().is_empty());
        assert_eq!(
            frames("04@72.0, 03@38.5").unwrap(),
            [("03".to_owned(), 4620), ("04".to_owned(), 8640)]
        );
        for bad in [
            "03", "03@", "03@soon", "03@-1", "03@181", "@4", "../3@4", "3@1,3@2", "3@NaN",
        ] {
            assert!(frames(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn the_check_flies_the_demo_in_the_chosen_light() {
        let args = ["--battle-demo-check", "out", "--night"].map(String::from);
        assert_eq!(demo_args(&args), ["--battle-demo", "--night"]);
        let game = Game::new(&demo_args(&args));
        assert!(game.demo() && !game.persistent);
        assert_eq!(game.opt.time_of_day, sky_arc::gpu::TimeOfDay::Night);
    }

    #[test]
    fn the_awacs_has_to_report_the_jet_that_is_shot_down_before_the_shot() {
        let mut s = Session::new(10, true);
        s.start_battle();
        let snap = s.battle.as_ref().unwrap().snap.clone();
        let seen = |id: Id, own: bool| Track {
            id,
            own,
            relay: true,
            ..Track::default()
        };
        // Reports as (second, aircraft, also on our own radar). The missile
        // leaves for aircraft 5 at 18 s and brings it down at 28 s.
        let fly = |reports: &[(f32, Id, bool)]| {
            let mut w = Watch::new();
            w.airborne = Some(14.);
            for &(time, id, own) in reports {
                w.relay(&[seen(id, own)], time);
            }
            for (kind, time) in [
                (EventKind::Launch, 18.),
                (EventKind::Hit, 28.),
                (EventKind::Destroyed, 28.),
            ] {
                let e = Event {
                    kind,
                    source: 1,
                    target: 5,
                    weapon: Kind::Radar,
                    ..Default::default()
                };
                w.event(&e, &snap, time);
            }
            assert!(w.kill.is_some());
            w.warning()
        };
        assert_eq!(fly(&[(15., 5, false)]), Some((5, 15., 18.)));
        // Another aircraft, too late, on the runway, or our own radar had it.
        assert_eq!(fly(&[(15., 6, false)]), None);
        assert_eq!(fly(&[(15., 6, false), (20., 5, false)]), None);
        assert_eq!(fly(&[(13., 5, false)]), None);
        assert_eq!(fly(&[(15., 5, true)]), None);
    }

    #[test]
    fn only_a_hit_enemy_counts_as_a_kill_and_only_its_wreck_as_a_fire() {
        let mut s = Session::new(10, true);
        s.start_battle();
        let snap = s.battle.as_ref().unwrap().snap.clone();
        let mut w = Watch::new();
        let shot = Event {
            source: 1,
            target: 5,
            weapon: Kind::Infrared,
            ..Default::default()
        };
        let down = Event {
            kind: EventKind::Destroyed,
            ..shot
        };
        w.event(&down, &snap, 1.);
        assert!(w.kill.is_none(), "never hit");
        let hit = Event {
            kind: EventKind::Hit,
            ..shot
        };
        w.event(&hit, &snap, 2.);
        w.event(&down, &snap, 2.);
        assert_eq!(w.kill, Some((2., 1, 5, Kind::Infrared)));
        // A missile that misses is not a wreck.
        for (source, target) in [(1, 0), (2, 2), (5, 5)] {
            let e = Event {
                kind: EventKind::Impact,
                source,
                target,
                ..Default::default()
            };
            w.event(&e, &snap, 3.);
        }
        assert_eq!(w.wrecks.len(), 1);
        // The plant has to be struck by a ground weapon from our side.
        for (source, weapon, counts) in [
            (1, Kind::Gun, false),
            (5, Kind::Bomb, false),
            (2, Kind::Ground, true),
        ] {
            let e = Event {
                kind: EventKind::BuildingHit,
                building: PLANT,
                source,
                weapon,
                ..Default::default()
            };
            w.event(&e, &snap, 4.);
            assert_eq!(w.struck.is_some(), counts);
        }
        let plant = buildings().iter().find(|b| b.id == PLANT).unwrap();
        assert!(standing(plant, &[]) > 20.);
    }
}
