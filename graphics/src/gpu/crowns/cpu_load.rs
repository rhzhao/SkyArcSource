//! CPU load of the crown index on the real map. No device, no GPU timing.
//!
//! Terrain::settle uses the real survey, tile builder, budget and eviction
//! rules to decide which tiles are resident, then the changes are replayed.
//! Only State::update is timed, with every arm on the same input in turn. The
//! first two arms are the same code and show the noise. The sink copies like
//! an upload does, but wgpu's own cost is missing.
//!
//! See README.md of the job for commands. Tests that time or build the map are
//! ignored by default.
use super::*;
use crate::period::TimeOfDay::{self, *};
use std::{collections::BTreeMap, fmt::Write as _, hint::black_box, path::PathBuf, time::Instant};

// ARMS BEGIN. Written by apply.py.
const HAS_TIGHT: bool = true;
const HAS_PATCH: bool = false;
fn configure(state: &mut State, arm: Arm) {
    state.build.margin = if arm.tight { TIGHT } else { None };
}
fn tally(_state: &State) -> String {
    String::new()
}
// ARMS END

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Arm {
    name: &'static str,
    // r1: tighter cells. r3: tiles patched in place.
    tight: bool,
    patch: bool,
}
const BASE: Arm = Arm { name: "base", tight: false, patch: false };
fn arms() -> Vec<Arm> {
    let mut arms = vec![BASE, Arm { name: "base_again", ..BASE }];
    if HAS_TIGHT {
        arms.push(Arm { name: "r1_tight", tight: true, ..BASE });
    }
    if HAS_PATCH {
        arms.push(Arm { name: "r3_patch", patch: true, ..BASE });
    }
    if HAS_TIGHT && HAS_PATCH {
        arms.push(Arm { name: "r1_r3", tight: true, patch: true });
    }
    arms
}

// ---------------------------------------------------------------- world

/// What the index needs of a resident tile.
struct Grove {
    stems: Stems,
}
impl Casters for Grove {
    fn casters(&self) -> &Stems {
        &self.stems
    }
}
impl world::stream::Page for Grove {
    type Device = ();
    fn load(_: &(), m: Mesh) -> Result<Self, String> {
        let stems = stems(&m);
        // Every tree of the tile must be a caster, or the load is too light.
        let trees = if m.glass_start == 0 {
            0
        } else {
            m.vertices[m.glass_start as usize..].iter().filter(|v| v.part == 2.).count()
        };
        assert_eq!(stems.len(), trees, "a tile left out shadow casters");
        Ok(Self { stems })
    }
    fn bytes(&self) -> u64 {
        (self.stems.len() * STRIDE) as u64
    }
}

type Lists = HashMap<usize, Vec<Stem>>;
fn enter(tiles: &mut Tiles<Grove>, id: usize, list: Vec<Stem>) {
    // From<Vec> gives a new stamp, as each upload does.
    tiles.insert(id, Grove { stems: list.into() });
}
fn resident(lists: &Lists, ids: &[usize]) -> Tiles<Grove> {
    let mut tiles = Tiles::new();
    for &id in ids {
        enter(&mut tiles, id, lists[&id].clone());
    }
    tiles
}
fn place(id: usize) -> Vec2 {
    let at = |k: usize| k as f32 * 1024. + 512. - world::SPAN;
    Vec2::new(at(id % world::SIDE), at(id / world::SIDE))
}
fn by_distance(ids: &mut [usize], eye: Vec3) {
    let p = Vec2::new(eye.x, eye.z);
    ids.sort_by(|&a, &b| place(a).distance(p).total_cmp(&place(b).distance(p)).then(a.cmp(&b)));
}
// Tiles that feed an index centred on the eye, nearest first.
fn feeders(tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay) -> Vec<usize> {
    let mut sources = Sources::new();
    feeding(tiles, eye, time.sun(), &mut sources);
    let mut ids: Vec<usize> = sources.iter().map(|s| s.0).collect();
    by_distance(&mut ids, eye);
    ids
}

/// The real residency rules, run to completion for each position. A flight
/// would get its tiles a little later than this, never earlier.
struct Terrain {
    survey: Vec<world::Tile>,
    stream: world::stream::Stream<Grove>,
    // Trees of every tile seen so far.
    lists: Lists,
    before: Vec<usize>,
}
impl Terrain {
    fn new() -> Self {
        let (mesh, _) = world::terrain_for(Day.bake());
        Self {
            survey: mesh.tiles,
            stream: world::stream::Stream::new(Day.bake(), Some(127)),
            lists: Lists::new(),
            before: vec![],
        }
    }
    fn settle(&mut self, focus: Vec3, velocity: Vec3) -> Vec<usize> {
        self.stream.advance(&(), &self.survey, focus, velocity, true);
        assert!(!self.stream.pending(), "tiles still missing");
        let mut ids: Vec<usize> = self.stream.active.keys().copied().collect();
        ids.sort_unstable();
        for &id in &ids {
            if self.before.binary_search(&id).is_ok() {
                continue;
            }
            let list = &self.stream.active[&id].stems.list;
            // A tile that comes back must have the same trees.
            let known = self.lists.entry(id).or_insert_with(|| list.clone());
            assert!(known == list, "tile {id} changed between two builds");
        }
        self.before.clone_from(&ids);
        ids
    }
}

struct Pose {
    eye: Vec3,
    focus: Vec3,
    velocity: Vec3,
}
/// The route at a fixed frame rate, out and then back along the same track.
/// The tour's two seconds of warm-up are not in the table.
fn route(text: &str, fps: f32) -> Vec<Pose> {
    let mut lines = text.lines();
    let names: Vec<&str> = lines.next().unwrap().split(',').collect();
    let columns = [
        "t_s", "cam_x", "cam_y", "cam_z", "x_east_m", "y_alt_m", "z_south_m", "vx", "vy", "vz",
    ]
    .map(|n| names.iter().position(|m| *m == n).unwrap_or_else(|| panic!("no column {n}")));
    let rows: Vec<[f32; 10]> = lines
        .filter(|l| !l.is_empty())
        .map(|l| {
            let cells: Vec<&str> = l.split(',').collect();
            columns.map(|c| cells[c].parse().unwrap())
        })
        .collect();
    assert!(rows.len() > 1 && rows.windows(2).all(|w| w[0][0] < w[1][0]));
    let (first, last) = (rows[0][0], rows[rows.len() - 1][0]);
    let count = ((last - first) * fps) as usize + 1;
    let mut k = 0;
    let mut out: Vec<Pose> = (0..count)
        .map(|f| {
            let t = (first + f as f32 / fps).min(last);
            while k + 2 < rows.len() && rows[k + 1][0] < t {
                k += 1;
            }
            let (a, b) = (&rows[k], &rows[k + 1]);
            let s = ((t - a[0]) / (b[0] - a[0])).clamp(0., 1.);
            let v = |i: usize| {
                let [x, y, z] = [i, i + 1, i + 2].map(|j| a[j] + (b[j] - a[j]) * s);
                Vec3::new(x, y, z)
            };
            Pose { eye: v(1), focus: v(4), velocity: v(7) }
        })
        .collect();
    let back: Vec<Pose> = out
        .iter()
        .rev()
        .skip(1)
        .map(|p| Pose { eye: p.eye, focus: p.focus, velocity: -p.velocity })
        .collect();
    out.extend(back);
    out
}

/// Positions, and the tiles that came or went before each of them.
struct Trace {
    poses: Vec<Pose>,
    start: Vec<usize>,
    // Frame, tile, and whether it came.
    changes: Vec<(usize, usize, bool)>,
}
impl Trace {
    fn record(terrain: &mut Terrain, poses: Vec<Pose>) -> Self {
        let start = terrain.settle(poses[0].focus, poses[0].velocity);
        let (mut now, mut changes) = (start.clone(), vec![]);
        for (k, p) in poses.iter().enumerate().skip(1) {
            let next = terrain.settle(p.focus, p.velocity);
            if next != now {
                changes.extend(now.iter().filter(|i| !next.contains(i)).map(|&i| (k, i, false)));
                changes.extend(next.iter().filter(|i| !now.contains(i)).map(|&i| (k, i, true)));
                now = next;
            }
        }
        Self { poses, start, changes }
    }
}

// ---------------------------------------------------------------- arms

struct Sink {
    buffer: Vec<Stem>,
    copy: bool,
    origin: Vec2,
    entries: usize,
    headers: usize,
    writes: usize,
    // Fault injection: leave out this write of the next update.
    skip: Option<usize>,
}
impl Sink {
    fn put(&mut self, at: usize, data: &[Stem]) {
        if self.copy && self.skip != Some(self.writes) {
            self.buffer[at..at + data.len()].copy_from_slice(data);
        } else {
            black_box(data);
        }
        self.writes += 1;
        if at < HEADERS {
            self.headers += data.len();
        } else {
            self.entries += data.len();
        }
    }
}

struct Player {
    arm: Arm,
    state: State,
    sink: Sink,
}
impl Player {
    fn new(arm: Arm, copy: bool) -> Self {
        // Not zero, so that all pages are in memory before the first sample.
        let buffer = vec![[-1.; 4]; if copy { WORDS } else { 1 }];
        let sink =
            Sink { buffer, copy, origin: Vec2::ZERO, entries: 0, headers: 0, writes: 0, skip: None };
        let mut player = Self { arm, state: State::default(), sink };
        player.renew();
        player
    }
    // As a new renderer starts: no index, no memory.
    fn renew(&mut self) {
        self.state = State::default();
        configure(&mut self.state, self.arm);
    }
    // No index, but the memory of the last one.
    fn forget(&mut self) {
        self.state.live = None;
        self.state.next = None;
    }
    fn step(&mut self, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay) -> u64 {
        let Self { state, sink, .. } = self;
        (sink.entries, sink.headers, sink.writes) = (0, 0, 0);
        let start = Instant::now();
        let origin = state.update(tiles, eye, time, &mut |at, data: &[Stem]| sink.put(at, data));
        let ns = start.elapsed().as_nanos() as u64;
        sink.origin = black_box(origin);
        sink.skip = None;
        ns
    }
}

// ---------------------------------------------------------------- checks

fn list(buffer: &[Stem], cell: usize) -> &[Stem] {
    let [from, n, ..] = buffer[cell];
    &buffer[from as usize..][..n as usize]
}
// Would the shader shade p by this stem if both cards were opaque? The rim is
// left out, where rounding may decide either way.
fn shades(s: &Stem, p: Vec3, eye: Vec3, sun: Vec3) -> bool {
    const RIM: f32 = 0.02;
    let right = sun.cross(Vec3::Y).normalize();
    let (h, r, reach) = unpack(s[3]);
    let root = Vec3::new(s[0], s[1], s[2]);
    let d = p - root;
    if d.dot(right).abs() > r - RIM || (eye - root).length() > reach - RIM {
        return false;
    }
    let flat = Vec2::new(sun.x, sun.z);
    let level = Vec2::new(d.x, d.z);
    let t = -level.dot(flat) / flat.length_squared();
    if t > 700. - RIM {
        return false;
    }
    let y = d.y + t * sun.y;
    let tip = if h < 4. { 0.49 } else { 0.625 };
    let plan = (h * tip - d.y) / sun.y;
    (t > 0.04 && y > RIM && y < h - RIM)
        || (plan > RIM && plan < 700. - RIM && (level + plan * flat).length() < r - RIM)
}
/// Mistakes in a published buffer. Its lists must be those of a new index of
/// the old code around the same centre: equal, or for tighter cells a part of
/// them in the same order. Then receivers all over the range are tested
/// against every resident tree without any cells or culling.
fn mistakes(player: &Player, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay) -> usize {
    let Some((key, _)) = player.state.live.as_ref() else {
        return HEADERS;
    };
    let mut plain = Player::new(BASE, true);
    plain.step(tiles, key.center, time);
    if plain.sink.origin != player.sink.origin || key.time != time {
        return HEADERS;
    }
    let (got, want) = (&player.sink.buffer, &plain.sink.buffer);
    let mut wrong = (0..HEADERS)
        .filter(|&i| {
            let (got, want) = (list(got, i), list(want, i));
            if player.arm.tight {
                let mut rest = want.iter();
                !got.iter().all(|s| rest.any(|w| w == s))
            } else {
                got != want
            }
        })
        .count();
    let sun = time.sun();
    let right = sun.cross(Vec3::Y).normalize();
    let up = right.cross(sun);
    let mut ids: Vec<usize> = tiles.keys().copied().collect();
    ids.sort_unstable();
    // Receivers lie within 1239 m, their casters 700 m up the ray plus a crown.
    let mut all: Vec<Stem> = ids.iter().flat_map(|i| tiles[i].stems.iter().copied()).collect();
    all.retain(|s| Vec3::new(s[0], s[1], s[2]).distance(eye) < 2100.);
    let near: Vec<&Stem> =
        all.iter().filter(|s| Vec3::new(s[0], s[1], s[2]).distance(eye) < 1150.).collect();
    // The foot of a tree, or a point down the ray through its crown.
    for k in 0..near.len().min(48) {
        let s = near[k * near.len() / near.len().min(48)];
        let (h, ..) = unpack(s[3]);
        let root = Vec3::new(s[0], s[1], s[2]);
        let p = root + Vec3::Y * h * 0.5 - sun * [0.5, 30., 90.][k % 3];
        if p.distance(eye) >= 1239. {
            continue;
        }
        let uv = (Vec2::new(p.dot(right), p.dot(up)) - player.sink.origin) / 12. + 128.;
        let bin = uv.floor().as_ivec2();
        if bin.min_element() < 0 || bin.max_element() >= SIDE as i32 {
            wrong += 1;
            continue;
        }
        let cell = list(got, bin.x as usize + SIDE * bin.y as usize);
        wrong += all.iter().filter(|s| shades(s, p, eye, sun) && !cell.contains(s)).count();
    }
    wrong
}

// ---------------------------------------------------------------- timing

struct Sample {
    scene: usize,
    label: usize,
    time: TimeOfDay,
    arm: usize,
    rep: usize,
    ns: u64,
    entries: usize,
    headers: usize,
    writes: usize,
}
struct Bench {
    players: Vec<Player>,
    samples: Vec<Sample>,
    names: Vec<String>,
    scene: usize,
    rep: usize,
    turn: usize,
    // Check after every step instead of at the end of each scene.
    strict: bool,
}
impl Bench {
    fn new(copy: bool, strict: bool) -> Self {
        Self {
            players: arms().into_iter().map(|a| Player::new(a, copy)).collect(),
            samples: Vec::with_capacity(1 << 18),
            names: vec![],
            scene: 0,
            rep: 0,
            turn: 0,
            strict,
        }
    }
    fn name(&mut self, name: &str) -> usize {
        if let Some(k) = self.names.iter().position(|n| n == name) {
            return k;
        }
        self.names.push(name.into());
        self.names.len() - 1
    }
    fn scene(&mut self, name: &str) {
        self.scene = self.name(name);
        self.rep = 0;
    }
    // Reach a state without a sample.
    fn quiet(&mut self, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay) {
        for p in &mut self.players {
            p.step(tiles, eye, time);
        }
    }
    // One sample of each arm on the same input. The first arm changes.
    fn each(&mut self, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay, label: &str) {
        let label = self.name(label);
        let n = self.players.len();
        for k in 0..n {
            let arm = (k + self.turn) % n;
            let p = &mut self.players[arm];
            let ns = p.step(tiles, eye, time);
            self.samples.push(Sample {
                scene: self.scene,
                label,
                time,
                arm,
                rep: self.rep,
                ns,
                entries: p.sink.entries,
                headers: p.sink.headers,
                writes: p.sink.writes,
            });
        }
        self.turn += 1;
        let written = self.players.iter().any(|p| p.sink.headers > 0);
        if self.strict && (written || self.turn % 211 == 0) {
            self.check(tiles, eye, time);
        }
    }
    fn check(&self, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay) {
        for p in self.players.iter().filter(|p| p.sink.copy) {
            let wrong = mistakes(p, tiles, eye, time);
            assert_eq!(wrong, 0, "{} {} {time:?}", self.names[self.scene], p.arm.name);
        }
    }

    fn cold(&mut self, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay, reps: usize) {
        for rep in 0..reps {
            self.rep = rep;
            self.players.iter_mut().for_each(Player::renew);
            self.each(tiles, eye, time, "new");
            self.players.iter_mut().for_each(Player::forget);
            self.each(tiles, eye, time, "kept_memory");
        }
        self.check(tiles, eye, time);
    }
    // Far below the clock's resolution, hence in batches.
    fn hot(&mut self, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay, reps: usize) {
        const BATCH: u64 = 256;
        self.quiet(tiles, eye, time);
        let label = self.name("unchanged");
        let n = self.players.len();
        for rep in 0..reps {
            for k in 0..n {
                let arm = (k + rep) % n;
                let Player { state, sink, .. } = &mut self.players[arm];
                (sink.entries, sink.headers, sink.writes) = (0, 0, 0);
                let start = Instant::now();
                for _ in 0..BATCH {
                    let eye = black_box(eye);
                    black_box(state.update(tiles, eye, time, &mut |at, data: &[Stem]| {
                        sink.put(at, data)
                    }));
                }
                let ns = start.elapsed().as_nanos() as u64 / BATCH;
                assert_eq!(sink.writes, 0, "an unchanged index was written");
                let (scene, writes) = (self.scene, 0);
                self.samples.push(Sample {
                    scene, label, time, arm, rep, ns, entries: 0, headers: 0, writes,
                });
            }
        }
        self.check(tiles, eye, time);
    }
    fn sun(&mut self, tiles: &Tiles<Grove>, eye: Vec3, reps: usize) {
        self.quiet(tiles, eye, Day);
        for rep in 0..reps {
            self.rep = rep;
            self.each(tiles, eye, Dusk, "flip");
            self.each(tiles, eye, Day, "flip");
        }
        self.check(tiles, eye, Day);
    }
    // Trees edited and restored in tiles at three distances.
    fn edits(&mut self, tiles: &mut Tiles<Grove>, lists: &Lists, eye: Vec3, time: TimeOfDay, reps: usize) {
        self.quiet(tiles, eye, time);
        let ids = feeders(tiles, eye, time);
        if ids.is_empty() {
            return;
        }
        let picks = [("near", ids[0]), ("mid", ids[ids.len() / 2]), ("edge", ids[ids.len() - 1])];
        for rep in 0..reps {
            self.rep = rep;
            for (ring, id) in picks {
                let old = &lists[&id];
                let felled: Vec<Stem> = old.iter().skip(1).copied().collect();
                let thinned: Vec<Stem> =
                    old.iter().enumerate().filter(|(k, _)| k % 5 != 0).map(|(_, s)| *s).collect();
                enter(tiles, id, felled);
                self.each(tiles, eye, time, &format!("{ring}_one_tree"));
                enter(tiles, id, old.clone());
                self.each(tiles, eye, time, &format!("{ring}_one_tree_undo"));
                enter(tiles, id, thinned);
                self.each(tiles, eye, time, &format!("{ring}_fifth"));
                enter(tiles, id, old.clone());
                self.each(tiles, eye, time, &format!("{ring}_fifth_undo"));
                tiles.remove(&id);
                self.each(tiles, eye, time, &format!("{ring}_tile_out"));
                enter(tiles, id, old.clone());
                self.each(tiles, eye, time, &format!("{ring}_tile_in"));
                enter(tiles, id, old.clone());
                self.each(tiles, eye, time, &format!("{ring}_same_again"));
            }
        }
        self.check(tiles, eye, time);
    }
    // Night has no direct sun and never calls update. Three tiles change
    // meanwhile, and the first frame of the day sees all of it at once.
    fn pause(&mut self, tiles: &mut Tiles<Grove>, lists: &Lists, eye: Vec3, time: TimeOfDay, reps: usize) {
        self.quiet(tiles, eye, time);
        let ids: Vec<usize> = feeders(tiles, eye, time).into_iter().take(3).collect();
        for rep in 0..reps {
            self.rep = rep;
            for id in &ids {
                tiles.remove(id);
            }
            self.each(tiles, eye, time, "resume_3_out");
            for &id in &ids {
                enter(tiles, id, lists[&id].clone());
            }
            self.each(tiles, eye, time, "resume_3_in");
        }
        self.check(tiles, eye, time);
    }
    // A new version of the whole world: same trees, raised ground, and back.
    fn versions(&mut self, tiles: &mut Tiles<Grove>, lists: &Lists, eye: Vec3, time: TimeOfDay, reps: usize) {
        self.quiet(tiles, eye, time);
        let ids: Vec<usize> = tiles.keys().copied().collect();
        for rep in 0..reps {
            self.rep = rep;
            for (label, rise) in [("same_trees", 0.), ("ground_raised", 0.5), ("ground_restored", 0.)] {
                for &id in &ids {
                    let raised = lists[&id].iter().map(|s| [s[0], s[1] + rise, s[2], s[3]]).collect();
                    enter(tiles, id, raised);
                }
                self.each(tiles, eye, time, label);
            }
        }
        self.check(tiles, eye, time);
    }
    // Cuts out of the ball of one index and back. A turn of the head on the
    // spot is no input of the index: that case is hot().
    fn cuts(&mut self, tiles: &Tiles<Grove>, eye: Vec3, time: TimeOfDay, reps: usize) {
        self.quiet(tiles, eye, time);
        for rep in 0..reps {
            self.rep = rep;
            for (label, by) in [("cut_250m", 250.), ("cut_1500m", 1500.)] {
                self.each(tiles, eye + Vec3::X * by, time, label);
                self.each(tiles, eye, time, &format!("{label}_back"));
            }
        }
        self.check(tiles, eye, time);
    }
    // Arrival at a new place: one tile a frame, nearest first.
    fn fill(&mut self, lists: &Lists, ids: &[usize], eye: Vec3, time: TimeOfDay, reps: usize) {
        let mut ids = ids.to_vec();
        by_distance(&mut ids, eye);
        for rep in 0..reps {
            self.rep = rep;
            let mut tiles = Tiles::new();
            self.players.iter_mut().for_each(Player::forget);
            self.quiet(&tiles, eye, time);
            for &id in &ids {
                enter(&mut tiles, id, lists[&id].clone());
                self.each(&tiles, eye, time, "tile_arrives");
            }
            self.check(&tiles, eye, time);
        }
    }
    fn fly(&mut self, trace: &Trace, lists: &Lists, time: TimeOfDay, reps: usize) {
        let turn = trace.poses.len() / 2;
        for rep in 0..reps {
            self.rep = rep;
            let mut tiles = resident(lists, &trace.start);
            self.players.iter_mut().for_each(Player::renew);
            self.quiet(&tiles, trace.poses[0].eye, time);
            let mut next = 0;
            for (k, pose) in trace.poses.iter().enumerate().skip(1) {
                while next < trace.changes.len() && trace.changes[next].0 == k {
                    let (_, id, came) = trace.changes[next];
                    if came {
                        enter(&mut tiles, id, lists[&id].clone());
                    } else {
                        tiles.remove(&id);
                    }
                    next += 1;
                }
                self.each(&tiles, pose.eye, time, if k <= turn { "out" } else { "back" });
            }
            assert_eq!(next, trace.changes.len());
            self.check(&tiles, trace.poses.last().unwrap().eye, time);
        }
        for p in &self.players {
            println!("C03 {} {} {time:?} last flight {}", self.names[self.scene], p.arm.name, tally(&p.state));
        }
    }

    fn report(&self) -> String {
        let mut groups: BTreeMap<(usize, u8, usize), Vec<Vec<&Sample>>> = BTreeMap::new();
        for s in &self.samples {
            let key = (s.scene, s.time as u8, s.label);
            groups.entry(key).or_insert_with(|| self.players.iter().map(|_| vec![]).collect())[s.arm].push(s);
        }
        let mut out = String::from(
            "scene,time,step,arm,n,p50_ns,p95_ns,p99_ns,max_ns,sum_us,paired_p50_ns,paired_sum_us,faster_share,entries_per_step,headers_per_step,steps_with_writes\n",
        );
        for ((scene, _, label), arms) in &groups {
            for (a, samples) in arms.iter().enumerate() {
                let mut ns: Vec<u64> = samples.iter().map(|s| s.ns).collect();
                let sum: u64 = ns.iter().sum();
                ns.sort_unstable();
                // Samples of one step were taken on the same input.
                let mut gap: Vec<i64> =
                    samples.iter().zip(&arms[0]).map(|(s, b)| s.ns as i64 - b.ns as i64).collect();
                let total: i64 = gap.iter().sum();
                let faster = gap.iter().filter(|&&d| d < 0).count();
                gap.sort_unstable();
                let n = samples.len();
                let mean = |f: fn(&Sample) -> usize| samples.iter().map(|s| f(s)).sum::<usize>() / n;
                writeln!(
                    out,
                    "{},{:?},{},{},{n},{},{},{},{},{},{},{},{:.3},{},{},{}",
                    self.names[*scene],
                    samples[0].time,
                    self.names[*label],
                    self.players[a].arm.name,
                    quantile(&ns, 0.5),
                    quantile(&ns, 0.95),
                    quantile(&ns, 0.99),
                    ns[n - 1],
                    sum / 1000,
                    quantile(&gap, 0.5),
                    total / 1000,
                    faster as f64 / n as f64,
                    mean(|s| s.entries),
                    mean(|s| s.headers),
                    samples.iter().filter(|s| s.writes > 0).count(),
                )
                .unwrap();
            }
        }
        out
    }
    fn raw(&self) -> String {
        let mut out = String::from("scene,time,step,arm,rep,order,ns,entries,headers,writes\n");
        for (k, s) in self.samples.iter().enumerate() {
            writeln!(
                out,
                "{},{:?},{},{},{},{k},{},{},{},{}",
                self.names[s.scene],
                s.time,
                self.names[s.label],
                self.players[s.arm].arm.name,
                s.rep,
                s.ns,
                s.entries,
                s.headers,
                s.writes
            )
            .unwrap();
        }
        out
    }
}
fn quantile<T: Copy>(sorted: &[T], q: f64) -> T {
    sorted[((sorted.len() - 1) as f64 * q).round() as usize]
}

// ---------------------------------------------------------------- runs

fn setting(name: &str, default: usize) -> usize {
    std::env::var(name).map_or(default, |v| v.parse().unwrap_or_else(|_| panic!("{name}={v}")))
}
fn save(name: &str, text: &str) {
    use std::io::Write;
    let dir = PathBuf::from(std::env::var_os("C03_OUT").expect("set C03_OUT to a new directory"));
    // Never replaces an earlier result.
    let mut file = std::fs::File::create_new(dir.join(name)).unwrap_or_else(|e| panic!("{name}: {e}"));
    file.write_all(text.as_bytes()).unwrap();
}
// Views 01 and 02 of the brief, lines 7 and 5 of inputs/path.txt.
const SITES: [(&str, Vec3); 2] = [
    ("p01", Vec3::new(304.84, 918.59, -5464.04)),
    ("p02", Vec3::new(1683.43, 432.24, -2041.72)),
];
fn tour() -> Vec<Pose> {
    let path = std::env::var_os("C03_ROUTE").map_or_else(
        || PathBuf::from("/Volumes/SkyArcStorage/SideChat/2026-12-24-Flight-Tour258/route-10hz.csv"),
        PathBuf::from,
    );
    let text = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    route(&text, setting("C03_FPS", 60) as f32)
}

fn run_sites(bench: &mut Bench, reps: usize) {
    let mut terrain = Terrain::new();
    for (site, eye) in SITES {
        let ids = terrain.settle(eye, Vec3::ZERO);
        let lists = &terrain.lists;
        let trees: usize = ids.iter().map(|i| lists[i].len()).sum();
        for time in [Day, Dusk] {
            let mut tiles = resident(lists, &ids);
            let feed = feeders(&tiles, eye, time);
            let fed: usize = feed.iter().map(|i| lists[i].len()).sum();
            println!("C03 {site} {time:?} tiles={} trees={trees} feeding={} trees={fed}", ids.len(), feed.len());
            assert!(fed > 0, "no casters at {site}");
            bench.scene(&format!("{site}_cold"));
            bench.cold(&tiles, eye, time, reps);
            bench.scene(&format!("{site}_hot"));
            bench.hot(&tiles, eye, time, 4 * reps);
            bench.scene(&format!("{site}_edit"));
            bench.edits(&mut tiles, lists, eye, time, reps);
            bench.scene(&format!("{site}_pause"));
            bench.pause(&mut tiles, lists, eye, time, reps);
            bench.scene(&format!("{site}_world"));
            bench.versions(&mut tiles, lists, eye, time, reps);
            bench.scene(&format!("{site}_camera"));
            bench.cuts(&tiles, eye, time, reps);
            bench.scene(&format!("{site}_fill"));
            bench.fill(lists, &ids, eye, time, reps.div_ceil(4));
        }
        let tiles = resident(lists, &ids);
        bench.scene(&format!("{site}_sun"));
        bench.sun(&tiles, eye, reps);
    }
}
fn run_tour(bench: &mut Bench, reps: usize) -> String {
    let mut terrain = Terrain::new();
    let trace = Trace::record(&mut terrain, tour());
    // How often do tiles that feed the index change at all? This alone says
    // whether r3 has anything to do on this route.
    let mut events = String::from("frame,tile,came,trees,plan_distance_m,feeds_eye_day,feeds_eye_dusk\n");
    let mut close = 0;
    for &(k, id, came) in &trace.changes {
        let eye = trace.poses[k].eye;
        let away = place(id) - Vec2::new(eye.x, eye.z);
        let trees = terrain.lists[&id].len();
        let feed = [Day, Dusk].map(|t| trees > 0 && feeds(away, t.sun()));
        close += usize::from(feed[0] || feed[1]);
        writeln!(events, "{k},{id},{came},{trees},{:.0},{},{}", away.length(), feed[0], feed[1]).unwrap();
    }
    println!(
        "C03 tour frames={} tile_changes={} within_reach_of_the_eye={close}",
        trace.poses.len(),
        trace.changes.len()
    );
    for time in [Dusk, Day] {
        bench.scene("tour258");
        bench.fly(&trace, &terrain.lists, time, reps);
    }
    events
}

fn header(copy: bool) -> String {
    let names: Vec<_> = arms().iter().map(|a| a.name).collect();
    format!("C03 arms={names:?} copy={copy} fps={}", setting("C03_FPS", 60))
}
fn measured_build() {
    // Arms are set per State. A switch would also act on the base arms.
    for (name, _) in std::env::vars_os() {
        assert!(!name.to_string_lossy().starts_with("SKY259_"), "unset {name:?}");
    }
    assert!(!cfg!(debug_assertions), "timing needs a release build");
}

#[test]
#[ignore = "CPU timing on the real map. Set C03_OUT. Run alone, release."]
fn time_sites() {
    measured_build();
    let copy = setting("C03_COPY", 1) != 0;
    println!("{}", header(copy));
    let mut bench = Bench::new(copy, false);
    run_sites(&mut bench, setting("C03_REPS", 24).max(1));
    save("sites-raw.csv", &bench.raw());
    save("sites.csv", &bench.report());
}
#[test]
#[ignore = "CPU timing along tour258 and back. Set C03_OUT. Run alone, release."]
fn time_tour() {
    measured_build();
    let copy = setting("C03_COPY", 1) != 0;
    println!("{}", header(copy));
    let mut bench = Bench::new(copy, false);
    let events = run_tour(&mut bench, setting("C03_FLIGHTS", 3).max(1));
    save("tour-events.csv", &events);
    save("tour-raw.csv", &bench.raw());
    save("tour.csv", &bench.report());
}
// The cost of a tile before the index sees it. This runs on the terrain
// worker, only the packing on the render thread.
#[test]
#[ignore = "CPU timing of tile builds. Set C03_OUT. Run alone, release."]
fn time_tiles() {
    measured_build();
    let mut out = String::from("site,tile,rep,bake,trees,build_ns,pack_ns,same_trees_as_day\n");
    for (site, eye) in SITES {
        let mut ids: Vec<usize> = (0..world::TILE_COUNT).collect();
        by_distance(&mut ids, eye);
        for &id in &ids[..9] {
            let mut day: Vec<Stem> = vec![];
            for rep in 0..setting("C03_TILE_REPS", 3).max(1) {
                for time in [Day, Dusk] {
                    let start = Instant::now();
                    let mesh = black_box(world::detailed_map(id, time.bake(), Some(127)));
                    let build = start.elapsed().as_nanos();
                    let start = Instant::now();
                    let packed = black_box(stems(&mesh));
                    let pack = start.elapsed().as_nanos();
                    if rep == 0 && time == Day {
                        day.clone_from(&packed.list);
                    }
                    let same = packed.list == day;
                    writeln!(out, "{site},{id},{rep},{time:?},{},{build},{pack},{same}", packed.len()).unwrap();
                }
            }
        }
    }
    save("tiles.csv", &out);
}
/// The same runs with a full check after every step that wrote headers.
#[test]
#[ignore = "Checks all scenes on the real map. Slow, no timing."]
fn check_sites() {
    let mut bench = Bench::new(true, true);
    run_sites(&mut bench, 1);
    println!("{} steps checked", bench.samples.len());
}
#[test]
#[ignore = "Checks tour258 and back on the real map. Slow, no timing."]
fn check_tour() {
    let mut bench = Bench::new(true, true);
    run_tour(&mut bench, 1);
    println!("{} steps checked", bench.samples.len());
}

// ---------------------------------------------------------------- self tests

fn hash(n: usize) -> f32 {
    let mut a = (n as u32).wrapping_mul(0x9e3779b1);
    a = (a ^ a >> 15).wrapping_mul(0x85ebca6b);
    ((a ^ a >> 13) >> 8) as f32 / 16777216.
}
const HOME: Vec3 = Vec3::new(-3000., 200., 2000.);
// A small wood of made-up trees. Real ones are for the ignored tests.
fn wood() -> (Lists, Vec<usize>) {
    let cell = |v: f32| ((v + world::SPAN) / 1024.) as usize;
    let mut lists = Lists::new();
    for k in 0..49 {
        let (x, z) = (cell(HOME.x) + k % 7 - 3, cell(HOME.z) + k / 7 - 3);
        let id = z * world::SIDE + x;
        let corner = place(id) - 512.;
        let points: Vec<world::Vertex> = (0..300)
            .map(|j| {
                let f = |i: usize| hash(id * 7919 + j * 5 + i);
                let h = if j % 3 == 0 { 0.8 + 2.6 * f(2) } else { 5. + 25. * f(2) };
                let (x, z) = (corner.x + 1024. * f(0), corner.y + 1024. * f(1));
                world::Vertex {
                    p: [x, 60. * (x / 200.).sin(), z],
                    n: [h, h * (0.2 + 0.4 * f(3)), 0.],
                    paint: [0., 0., f(4), 0.],
                    part: 2.,
                }
            })
            .collect();
        lists.insert(id, pack(&points));
    }
    let mut ids: Vec<usize> = lists.keys().copied().collect();
    ids.sort_unstable();
    (lists, ids)
}

#[test]
fn every_scene_is_sound_on_a_small_wood() {
    let (lists, ids) = wood();
    let mut bench = Bench::new(true, true);
    for time in [Day, Dusk] {
        let mut tiles = resident(&lists, &ids);
        bench.scene("small");
        bench.cold(&tiles, HOME, time, 1);
        bench.hot(&tiles, HOME, time, 1);
        bench.edits(&mut tiles, &lists, HOME, time, 1);
        bench.pause(&mut tiles, &lists, HOME, time, 1);
        bench.versions(&mut tiles, &lists, HOME, time, 1);
        bench.cuts(&tiles, HOME, time, 1);
        bench.fill(&lists, &ids, HOME, time, 1);
    }
    bench.sun(&resident(&lists, &ids), HOME, 1);
    // The two equal arms must have done equal work.
    let work = |arm: usize| -> Vec<_> {
        let mine = bench.samples.iter().filter(|s| s.arm == arm);
        mine.map(|s| (s.label, s.entries, s.headers, s.writes)).collect()
    };
    assert!(work(0) == work(1) && work(0).iter().any(|w| w.1 > 0));
    let report = bench.report();
    assert!(report.lines().all(|l| l.split(',').count() == 16), "{report}");
    assert!(bench.raw().lines().count() == bench.samples.len() + 1);
}

#[test]
fn the_checks_notice_deliberate_faults() {
    let (lists, ids) = wood();
    for arm in arms() {
        for time in [Day, Dusk] {
            let mut tiles = resident(&lists, &ids);
            let near = feeders(&tiles, HOME, time)[0];
            let built = |tiles: &Tiles<Grove>, skip: Option<usize>| {
                let mut p = Player::new(arm, true);
                p.sink.skip = skip;
                p.step(tiles, HOME, time);
                p
            };
            let mut good = built(&tiles, None);
            assert_eq!(mistakes(&good, &tiles, HOME, time), 0, "{arm:?}");
            // An upload that never arrived: entries first, then headers. The
            // buffer behind it holds an older index.
            for skip in [0, 1] {
                let mut p = built(&tiles, None);
                tiles.remove(&near);
                p.forget();
                p.sink.skip = Some(skip);
                p.step(&tiles, HOME, time);
                assert!(p.sink.writes > skip);
                assert!(mistakes(&p, &tiles, HOME, time) > 0, "{arm:?} write {skip}");
                enter(&mut tiles, near, lists[&near].clone());
            }
            // The other sun.
            let other = if time == Day { Dusk } else { Day };
            assert!(mistakes(&good, &tiles, HOME, other) > 0);
            // Trees edited behind the back of the stamp. Take up the new one first.
            good.step(&tiles, HOME, time);
            assert_eq!(mistakes(&good, &tiles, HOME, time), 0);
            let stamp = tiles[&near].stems.stamp;
            tiles.get_mut(&near).unwrap().stems.list.iter_mut().for_each(|s| s[0] += 30.);
            good.step(&tiles, HOME, time);
            assert!(good.sink.writes == 0 && tiles[&near].stems.stamp == stamp);
            assert!(mistakes(&good, &tiles, HOME, time) > 0, "{arm:?} stale");
            // Casters left out of the load.
            enter(&mut tiles, near, lists[&near].clone());
            let mut fewer = resident(&lists, &ids);
            fewer.remove(&near);
            let thin = built(&fewer, None);
            assert!(mistakes(&thin, &tiles, HOME, time) > 0, "{arm:?} missing tile");
            // No index at all.
            good.forget();
            assert!(mistakes(&good, &tiles, HOME, time) > 0);
        }
    }
}

#[test]
fn the_route_runs_out_and_back_at_the_asked_rate() {
    let names = "t_s,x_east_m,y_alt_m,z_south_m,vx,vy,vz,cam_x,cam_y,cam_z";
    let text = format!("{names}\n0,0,10,0,100,0,0,-20,15,0\n1,100,10,0,100,0,0,80,15,0\n2,200,10,0,100,0,0,180,15,0\n");
    let poses = route(&text, 10.);
    assert_eq!(poses.len(), 41);
    for (k, p) in poses.iter().enumerate() {
        let (t, way) = if k <= 20 { (k as f32, 1.) } else { ((40 - k) as f32, -1.) };
        assert!((p.focus.x - 10. * t).abs() < 0.01 && (p.eye.x - 10. * t + 20.).abs() < 0.01, "{k}");
        assert_eq!(p.velocity.x, 100. * way);
    }
}

#[test]
fn quantiles_pick_real_samples() {
    let v: Vec<u64> = (0..=100).collect();
    assert_eq!([0., 0.5, 0.95, 1.].map(|q| quantile(&v, q)), [0, 50, 95, 100]);
    assert_eq!(quantile(&[7], 0.99), 7);
}
