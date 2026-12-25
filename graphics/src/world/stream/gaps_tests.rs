use super::*;
use super::super::{cost, plan, Mesh, Page, Ready, ResultTile, BATCH_LIMIT};
use crate::world::{self, Vertex, NODES, SPAN};
use std::{
    collections::{HashMap, HashSet},
    sync::mpsc::{sync_channel, Receiver, SyncSender},
};

struct Blank;
impl Page for Blank {
    type Device = bool;
    fn load(fail: &bool, _: Mesh) -> Result<Self, String> {
        if *fail { Err("injected failure".into()) } else { Ok(Self) }
    }
    fn bytes(&self) -> u64 {
        MIN_CHARGE
    }
}
/// A stream whose worker is replaced by the test. Nothing is ever surveyed.
struct Rig {
    s: Stream<Blank>,
    answer: Option<SyncSender<ResultTile<Blank>>>,
    asked: Receiver<usize>,
}
const HOME: Vec3 = Vec3::new(512., 0., 512.);
fn id(col: i32, row: i32) -> usize {
    let half = SIDE as i32 / 2;
    (row + half) as usize * SIDE + (col + half) as usize
}
fn tile(col: i32, row: i32, relief: f32) -> Tile {
    Tile {
        id: id(col, row),
        center: Vec3::new(col as f32 * 1024. + 512., 0., row as f32 * 1024. + 512.),
        radius: 790. + relief,
        reach: f32::INFINITY,
        far: 0..0,
    }
}
fn line(cols: std::ops::RangeInclusive<i32>) -> Vec<Tile> {
    cols.map(|c| tile(c, 0, 0.)).collect()
}
/// `queue` requests fit before the channel is full.
fn rig(limit: u64, queue: usize, traced: bool) -> Rig {
    let mut s = Stream::<Blank>::new(Bake::Survey, Some(127));
    let (ask, asked) = sync_channel(queue);
    let (answer, complete) = sync_channel(16);
    (s.request, s.complete, s.limit) = (ask, complete, limit);
    s.gaps = traced.then(|| Gaps::new(None, Bake::Survey, Some(127), limit));
    Rig { s, answer: Some(answer), asked }
}
impl Rig {
    fn own(&mut self, ids: &[usize]) {
        for &id in ids {
            self.s.upload(&false, id, MIN_CHARGE, Ready::Mesh(Mesh::default()));
            assert!(self.s.active.contains_key(&id));
        }
    }
    fn know(&mut self, ids: &[usize]) {
        for &id in ids {
            self.s.costs[id] = Some(MIN_CHARGE);
        }
    }
    fn send(&mut self, id: usize, size: Option<u64>) {
        self.s.jobs.insert(id);
        let payload = size.map(|n| (n, Ready::Mesh(Mesh::default())));
        self.answer.as_ref().unwrap().send(ResultTile { id, payload }).unwrap();
    }
    fn fly(&mut self, tiles: &[Tile], p: Vec3) {
        self.s.advance(&false, tiles, p, Vec3::ZERO, false);
    }
    /// Look from `p` along `way`. Returns the frame and its reasons by tile.
    fn look(&self, tiles: &[Tile], p: Vec3, way: Vec3) -> (Frame, HashMap<usize, Row>) {
        self.s.note_view(tiles, || view(&self.s, tiles, p, way));
        let mut g = self.s.gaps.as_ref().unwrap().borrow_mut();
        let rows = g.rows.drain(..).map(|r| (r.id as usize, r)).collect();
        (g.frames.pop().unwrap(), rows)
    }
}
fn planes(m: Mat4) -> [Vec4; 4] {
    let r = m.transpose();
    [r.w_axis + r.x_axis, r.w_axis - r.x_axis, r.w_axis + r.y_axis, r.w_axis - r.y_axis]
        .map(|a| a / a.truncate().length().max(1e-5))
}
fn view(s: &Stream<Blank>, tiles: &[Tile], p: Vec3, way: Vec3) -> View {
    let vp = Mat4::perspective_infinite_reverse_rh(1., 1.5, 0.5)
        * Mat4::look_to_rh(Vec3::ZERO, way, Vec3::Y);
    let sides = planes(vp);
    // Counted here on its own, as the renderer does.
    let fine = tiles.iter().filter(|t| {
        t.center.distance_squared(p) < DETAIL * DETAIL
            && s.active.contains_key(&t.id)
            && sides.iter().all(|a| a.dot((t.center - p).extend(1.)) >= -t.radius)
    });
    let fine = fine.count();
    View {
        origin: p,
        eye: Vec3::ZERO,
        focus: p,
        vp,
        planes: sides,
        cutoff: f32::INFINITY,
        size: [1536, 1081],
        fine,
    }
}

#[test]
fn d03g_reasons_repeat_the_plan() {
    let mut dice = 0x2545_f491u32;
    let mut roll = |n: u32| {
        dice ^= dice << 13;
        dice ^= dice >> 17;
        dice ^= dice << 5;
        dice % n
    };
    let mut hits = HashSet::new();
    for round in 0..600 {
        let mut costs = [None; TILE_COUNT];
        let count = 1 + roll(260) as usize;
        for c in costs.iter_mut().take(count) {
            *c = match roll(8) {
                0 => None,
                1 => Some(0),
                2 if round % 3 != 0 => Some(MIN_CHARGE * u64::from(1 + roll(90))),
                // Small enough to run out of slots before the budget.
                _ if round % 3 == 0 => Some(MIN_CHARGE / 8),
                _ => Some(MIN_CHARGE + u64::from(roll(9000))),
            };
        }
        let limit = MIN_CHARGE * u64::from(1 + roll(80)) + u64::from(roll(5000));
        let before: Vec<_> = (0..count).map(|i| (i, i as f32)).collect();
        let mut after = before.clone();
        plan(&mut after, &costs, limit);
        let mut kept = vec![];
        explain(&before, &costs, limit, |id, why, left| {
            assert!(left <= limit);
            match why {
                None => kept.push((id, id as f32)),
                Some(w) => {
                    hits.insert(w as u8);
                }
            }
        });
        assert_eq!(kept, after, "round {round}");
    }
    let all = [Why::Budget, Why::Unsized, Why::TooBig, Why::Slots, Why::Empty];
    assert_eq!(hits, HashSet::from(all.map(|w| w as u8)), "a reason never came up");
}

// The question of this task: a full budget, and what of it can be seen.
#[test]
fn d03g_budget_distance_and_screen_are_told_apart() {
    // Centres at 0, 4096, 5120, 6144 and 7168 m.
    let tiles: Vec<_> = [0, 4, 5, 6, 7].map(|c| tile(c, 0, 0.)).into();
    let mut r = rig(2 * MIN_CHARGE, 8, true);
    r.own(&[id(0, 0), id(4, 0)]);
    r.know(&[id(5, 0), id(6, 0)]);
    r.fly(&tiles, HOME);
    // Settled, yet two tiles short. Waiting longer cannot help.
    assert!(!r.s.pending());
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    assert!(f.ok);
    assert_eq!((f.missing, f.drawn, f.boxed, f.trees), (2, 2, 2, 1));
    assert_eq!((f.far, f.far_trees), (1, 0));
    assert_eq!(f.by[Why::Budget as usize], 2);
    // The nearest ground of the first is 4608 m away and may lack trees.
    // The second begins at 5632 m, where no tree is ever drawn.
    let (a, b) = (&rows[&id(5, 0)], &rows[&id(6, 0)]);
    assert!((a.nearest - 4608.).abs() < 0.1 && (b.nearest - 5632.).abs() < 0.1);
    assert!(a.trees && !b.trees && a.boxed && b.boxed);
    assert_eq!((a.need, a.left), (Some(MIN_CHARGE), Some(0)));
    assert!(!a.shadow && !b.shadow);
    // Same stream, looking away: still short, but nothing of it on screen.
    let (f, rows) = r.look(&tiles, HOME, Vec3::NEG_X);
    assert!(f.ok && rows.len() == 2);
    assert_eq!((f.missing, f.drawn, f.boxed, f.trees), (2, 0, 0, 0));
    // The existing counter cannot tell the two views apart.
    assert_eq!(f.counter, 2);
}

// Trees are cut by the distance to each root, so the centre says too little.
#[test]
fn d03g_a_tile_may_lack_trees_although_its_centre_is_beyond_them() {
    let tiles = [tile(0, 0, 0.), tile(5, 2, 0.)];
    let mut r = rig(MIN_CHARGE, 8, true);
    r.own(&[id(0, 0)]);
    r.know(&[id(5, 2)]);
    r.fly(&tiles, HOME);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    let row = &rows[&id(5, 2)];
    assert!(row.center > TREES && row.nearest < TREES);
    assert!(f.ok && row.trees && f.trees == 1);
}

#[test]
fn d03g_each_kind_of_waiting_has_its_own_name() {
    let tiles = line(0..=4);
    // Two requests fit in the queue, none is answered.
    let mut r = rig(40 * BATCH_LIMIT, 2, true);
    r.fly(&tiles, HOME);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    assert!(f.ok && f.missing == 5);
    let why = |rows: &HashMap<usize, Row>, c| rows[&id(c, 0)].why;
    assert_eq!([0, 1, 2, 3, 4].map(|c| why(&rows, c)), {
        use Why::*;
        [Flight, Flight, Queued, Queued, Queued]
    });
    assert_eq!(r.asked.try_iter().collect::<Vec<_>>(), [id(0, 0), id(1, 0)]);
    // Close enough to feed crown shadows, unlike the outer ones.
    assert!(rows[&id(2, 0)].shadow && !rows[&id(3, 0)].shadow);
    // Both arrive, but the second is too large for the same frame.
    r.send(id(0, 0), Some(MIN_CHARGE));
    r.send(id(1, 0), Some(BATCH_LIMIT));
    r.fly(&tiles, HOME);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    assert!(f.ok && f.missing == 4);
    assert_eq!(why(&rows, 1), Why::Held);
    r.fly(&tiles, HOME);
    assert!(!r.look(&tiles, HOME, Vec3::X).1.contains_key(&id(1, 0)));
}

#[test]
fn d03g_unknown_empty_and_oversized_tiles_are_not_plain_budget() {
    let tiles = line(0..=4);
    let mut r = rig(3 * MIN_CHARGE - 1, 8, true);
    r.own(&[id(0, 0), id(1, 0)]);
    r.s.costs[id(2, 0)] = Some(0);
    r.s.costs[id(3, 0)] = Some(3 * MIN_CHARGE);
    r.fly(&tiles, HOME);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    assert!(f.ok && f.missing == 3);
    assert_eq!(rows[&id(2, 0)].why, Why::Empty);
    assert_eq!(rows[&id(3, 0)].why, Why::TooBig);
    let last = &rows[&id(4, 0)];
    assert_eq!((last.why, last.need, last.left), (Why::Unsized, None, Some(MIN_CHARGE - 1)));
}

// `fallback_tile_frames` stands still once the worker is gone. The gaps do not.
#[test]
fn d03g_a_lost_worker_still_leaves_gaps() {
    let tiles = line(0..=2);
    let mut r = rig(40 * MIN_CHARGE, 8, true);
    r.own(&[id(0, 0)]);
    r.fly(&tiles, HOME);
    r.answer = None;
    r.fly(&tiles, HOME);
    assert!(r.s.stopped);
    let counted = r.s.misses;
    r.fly(&tiles, HOME);
    assert_eq!(r.s.misses, counted);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    assert!(f.ok);
    assert_eq!((f.missing, f.counter), (2, 0));
    assert!(rows.values().all(|r| r.why == Why::Stopped));
}

#[test]
fn d03g_a_failed_allocation_is_not_called_waiting() {
    let tiles = line(0..=1);
    let mut r = rig(9 * MIN_CHARGE, 8, true);
    r.send(id(0, 0), Some(MIN_CHARGE));
    r.s.advance(&true, &tiles, HOME, Vec3::ZERO, false);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    assert!(f.ok && f.failed && f.missing == 2);
    assert!(rows.values().all(|r| r.why == Why::Failed));
    // From the next plan on, the lowered budget is the reason.
    r.fly(&tiles, HOME);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    assert!(f.ok && f.failed);
    assert_eq!(rows[&id(0, 0)].why, Why::TooBig);
    assert_eq!(rows[&id(1, 0)].why, Why::Unsized);
}

// Dynamic recycling: one tile leaves twice, for two different reasons.
#[test]
fn d03g_gaps_of_a_recycled_tile_are_separate_episodes() {
    let tiles = line(0..=9);
    let (home, away) = (id(0, 0), id(9, 0));
    let mut r = rig(MIN_CHARGE, 16, true);
    r.own(&[home]);
    // Everything else is known to be empty, so only these two compete.
    for t in &tiles[1..9] {
        r.s.costs[t.id] = Some(0);
    }
    r.know(&[away]);
    r.fly(&tiles, HOME);
    assert!(!r.look(&tiles, HOME, Vec3::X).1.contains_key(&home));
    // 5 km on, both are within DETAIL and the far end is closer.
    let mid = HOME + Vec3::X * 5000.;
    r.fly(&tiles, mid);
    let (f, rows) = r.look(&tiles, mid, Vec3::NEG_X);
    let row = &rows[&home];
    assert!(f.ok && row.why == Why::Budget);
    assert_eq!((row.since, row.episode, row.gone), (1, 1, Some((2, Why::Budget))));
    // The same gap goes on.
    r.fly(&tiles, mid);
    let (_, rows) = r.look(&tiles, mid, Vec3::NEG_X);
    assert_eq!((rows[&home].since, rows[&home].episode), (1, 1));
    // Return. Its page is dropped again only by flying out of range.
    r.fly(&tiles, HOME);
    r.send(home, Some(MIN_CHARGE));
    r.fly(&tiles, HOME);
    assert!(!r.look(&tiles, HOME, Vec3::X).1.contains_key(&home));
    r.fly(&tiles, HOME + Vec3::X * 9000.);
    assert!(!r.s.active.contains_key(&home));
    r.fly(&tiles, HOME);
    let (f, rows) = r.look(&tiles, HOME, Vec3::X);
    let row = &rows[&home];
    assert!(f.ok && row.episode == 2 && row.since == f.draw);
    assert_eq!(row.gone.unwrap().1, Why::Far);
}

#[test]
fn d03g_a_second_view_does_not_count_twice_or_blame_the_plan() {
    let tiles = line(0..=12);
    let mut r = rig(40 * MIN_CHARGE, 1, true);
    r.fly(&tiles, HOME);
    let (a, _) = r.look(&tiles, HOME, Vec3::X);
    let (b, rows) = r.look(&tiles, HOME, Vec3::NEG_X);
    assert_eq!((a.draw, a.view, b.draw, b.view), (0, 0, 0, 1));
    assert!(a.ok && b.ok && rows[&id(3, 0)].episode == 1);
    // A camera elsewhere sees tiles the stream was never asked for.
    let there = HOME + Vec3::X * 7168.;
    let (c, rows) = r.look(&tiles, there, Vec3::X);
    assert!(c.ok);
    assert_eq!(rows[&id(12, 0)].why, Why::Elsewhere);
    // The same from its own focus would be a fault of this module.
    r.s.gaps.as_ref().unwrap().borrow_mut().focus = there;
    assert!(!r.look(&tiles, there, Vec3::X).0.ok);
}

// Same script with and without the record: turn, return, late and lost results.
#[test]
fn d03g_recording_changes_no_decision() {
    let run = |traced| {
        let tiles: Vec<_> = (-9..=9).flat_map(|z| (-9..=9).map(move |x| tile(x, z, 0.))).collect();
        let mut r = rig(40 * MIN_CHARGE, 5, traced);
        let mut log = vec![];
        for k in 0..240usize {
            let a = k as f32 * 0.21;
            let p = HOME + Vec3::new(a.sin(), 0., a.cos()) * (k % 80) as f32 * 45.;
            let asked: Vec<_> = r.asked.try_iter().collect();
            // Answer in reverse, cancel some, and make a few of them large.
            for &id in asked.iter().rev() {
                let size = [Some(MIN_CHARGE), Some(3 * MIN_CHARGE), Some(BATCH_LIMIT / 3), None];
                let size = size[(id + k) % 4];
                r.answer.as_ref().unwrap().send(ResultTile {
                    id,
                    payload: size.map(|n| (n, Ready::Mesh(Mesh::default()))),
                }).unwrap();
            }
            r.fly(&tiles, p);
            r.s.note_view(&tiles, || view(&r.s, &tiles, p, Vec3::X));
            let mut active: Vec<_> = r.s.active.keys().copied().collect();
            let mut jobs: Vec<_> = r.s.jobs.iter().copied().collect();
            active.sort_unstable();
            jobs.sort_unstable();
            log.push((asked, active, jobs, r.s.bytes, r.s.uploaded, r.s.misses));
        }
        if let Some(g) = &r.s.gaps {
            let g = g.borrow();
            assert!(g.frames.len() == 240 && g.frames.iter().all(|f| f.ok));
            assert!(g.frames.iter().any(|f| f.by[Why::Budget as usize] > 0));
        }
        assert!(r.s.evicted > 0);
        log
    };
    assert!(run(false) == run(true));
}

#[test]
fn d03g_full_tables_drop_whole_frames() {
    let tiles = line(0..=2);
    let mut r = rig(MIN_CHARGE, 1, true);
    r.fly(&tiles, HOME);
    let v = view(&r.s, &tiles, HOME, Vec3::X);
    let mut g = r.s.gaps.as_ref().unwrap().borrow_mut();
    g.scan(&r.s, &tiles, &v);
    let one = g.rows.len();
    assert!(one > 1);
    while g.rows.len() + one <= ROWS {
        // Frames are not the limit in this test.
        g.frames.clear();
        g.scan(&r.s, &tiles, &v);
    }
    let (frames, rows) = (g.frames.len(), g.rows.len());
    if rows == ROWS {
        g.rows.pop();
    }
    let rows = g.rows.len();
    g.scan(&r.s, &tiles, &v);
    assert_eq!((g.frames.len(), g.rows.len(), g.lost), (frames, rows, [0, 1]));
}

#[test]
fn d03g_names_and_distances() {
    assert_eq!(name(id(0, 0)), "x+00z+00");
    assert_eq!(name(id(-3, 11)), "x-03z+11");
    let t = tile(0, 0, 100.);
    assert_eq!(nearest(HOME, bounds(&t)), 0.);
    assert_eq!(nearest(HOME + Vec3::Y * 1108., bounds(&t)), 1000.);
    assert_eq!(nearest(HOME + Vec3::new(515., 0., -516.), bounds(&t)), 5.);
    // The order of WHY is the order of the numbers.
    assert!(WHY.iter().enumerate().all(|(i, w)| w.0 as usize == i));
}

// Everything below reads trees, from the same generator the renderer uses.
fn reach(height: f32, variant: f32) -> f32 {
    let base = if height >= 12. { TREES } else if height < 4. { 940. } else { 2300. };
    base * (0.68 + 0.32 * variant)
}
#[test]
fn d03g_tree_range_is_still_that_of_the_shader() {
    let src = include_str!("../../../shaders/grove.wgsl").replace([' ', '\n'], "");
    let rule = "returnselect(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*variant);";
    assert_eq!(src.matches(rule).count(), 1);
}
struct Pose {
    eye: Vec3,
    origin: Vec3,
    vp: Mat4,
    size: [f32; 2],
}
#[derive(Clone, Copy, Default, Debug, PartialEq)]
struct Count {
    stems: u32,
    /// Close enough to be drawn, then also on screen, then not behind ground.
    reach: u32,
    framed: u32,
    open: u32,
    /// Bounding boxes of the last group. Overlaps count more than once.
    area: f64,
    tallest: f32,
}
/// Is the ground anywhere above the line of sight? Buildings and the aircraft
/// are not considered, so the visible count is an upper bound.
fn hidden(eye: Vec3, to: Vec3, ground: &dyn Fn(f32, f32) -> f32) -> bool {
    let way = to - eye;
    let length = way.length();
    let mut t = 16.;
    while t < length - 32. {
        let p = eye + way * (t / length);
        if ground(p.x, p.z) > p.y + 1. {
            return true;
        }
        t += 16.;
    }
    false
}
fn count(stems: &[Vertex], pose: &Pose, ground: &dyn Fn(f32, f32) -> f32) -> Count {
    let mut c = Count { stems: stems.len() as u32, ..Default::default() };
    let zoom = pose.vp.row(1).truncate().length();
    for v in stems {
        let (root, [h, radius, _]) = (Vec3::from(v.p), v.n);
        let distance = root.distance(pose.eye);
        if distance > reach(h, v.paint[2]) {
            continue;
        }
        c.reach += 1;
        // Pixels per metre, as in grove_vs().
        let scale = pose.size[1] * 0.5 * zoom / distance.max(1.);
        let mid = pose.vp * (root + Vec3::Y * (h * 0.5) - pose.origin).extend(1.);
        let edge = |half: f32, size: f32| 1. + 2. * half * scale / size;
        if mid.w <= 0.
            || mid.x.abs() > mid.w * edge(radius, pose.size[0])
            || mid.y.abs() > mid.w * edge(h * 0.5, pose.size[1])
        {
            continue;
        }
        c.framed += 1;
        if hidden(pose.eye, root + Vec3::Y * (h * 0.85), ground) {
            continue;
        }
        c.open += 1;
        c.area += f64::from(2. * radius * scale * h * scale);
        c.tallest = c.tallest.max(h * scale);
    }
    c
}
fn stem(p: Vec3, height: f32, variant: f32) -> Vertex {
    Vertex {
        p: p.to_array(),
        n: [height, 3., 0.5],
        paint: [0., 0., variant, 0.],
        part: 2.,
    }
}
#[test]
fn d03g_tree_count_thins_frames_and_hides() {
    let eye = Vec3::new(0., 100., 0.);
    let vp = Mat4::perspective_infinite_reverse_rh(1., 1.5, 0.5)
        * Mat4::look_to_rh(Vec3::ZERO, Vec3::X, Vec3::Y);
    let pose = Pose { eye, origin: eye, vp, size: [1536., 1081.] };
    let flat = |_: f32, _: f32| 0.;
    let ridge = |x: f32, _: f32| if (2000.0..2100.).contains(&x) { 90. } else { 0. };
    let at = |x: f32, height, variant| stem(Vec3::new(x, 0., 0.), height, variant);
    // At 5 km a tree needs a variant of 0.77 or more to be drawn at all.
    let trees = [at(5000., 20., 0.70), at(5000., 20., 0.85), at(5000., 11., 1.), at(5500., 20., 1.)];
    let c = count(&trees, &pose, &flat);
    assert_eq!((c.stems, c.reach, c.framed, c.open), (4, 1, 1, 1));
    assert!((3.0..5.).contains(&c.tallest), "{c:?}");
    let c = count(&trees, &pose, &ridge);
    assert_eq!((c.reach, c.framed, c.open, c.area), (1, 1, 0, 0.));
    // Behind the camera, and beside the frame.
    let away = [at(-4000., 20., 1.), stem(Vec3::new(2000., 0., 3000.), 20., 1.)];
    let c = count(&away, &pose, &flat);
    assert_eq!((c.reach, c.framed), (2, 0));
}

struct Sheet {
    names: HashMap<String, usize>,
    rows: Vec<Vec<String>>,
}
impl Sheet {
    fn parse(text: &str) -> Self {
        let mut lines = text.lines().map(|l| l.split(',').map(String::from).collect::<Vec<_>>());
        let names = lines.next().unwrap().into_iter().enumerate().map(|(i, n)| (n, i)).collect();
        let rows: Vec<_> = lines.collect();
        let sheet = Self { names, rows };
        assert!(sheet.rows.iter().all(|r| r.len() == sheet.names.len()), "damaged table");
        sheet
    }
    fn get<'a>(&self, row: &'a [String], name: &str) -> &'a str {
        &row[self.names[name]]
    }
    fn num<T: std::str::FromStr>(&self, row: &[String], name: &str) -> T {
        let v = self.get(row, name);
        v.parse().unwrap_or_else(|_| panic!("{name}={v}"))
    }
    fn point(&self, row: &[String], name: &str) -> Vec3 {
        Vec3::from_array(["x", "y", "z"].map(|a| self.num(row, &format!("{name}_{a}"))))
    }
    fn pose(&self, row: &[String]) -> Pose {
        Pose {
            eye: self.point(row, "eye"),
            origin: self.point(row, "origin"),
            vp: Mat4::from_cols_array(&std::array::from_fn(|i| self.num(row, &format!("vp{i}")))),
            size: ["width", "height"].map(|n| self.num(row, n)),
        }
    }
}
#[test]
fn d03g_files_give_back_the_exact_view() {
    let tiles = line(0..=7);
    let mut r = rig(2 * MIN_CHARGE, 8, true);
    r.own(&[id(0, 0), id(1, 0)]);
    let p = HOME + Vec3::new(0.1, 1. / 3., -7.7);
    r.fly(&tiles, p);
    let v = view(&r.s, &tiles, p, Vec3::new(0.9, -0.1, 0.2).normalize());
    let mut g = r.s.gaps.as_ref().unwrap().borrow_mut();
    g.scan(&r.s, &tiles, &v);
    let (mut a, mut b) = (vec![], vec![]);
    g.write_frames(&mut a).unwrap();
    g.write_rows(&mut b).unwrap();
    let frames = Sheet::parse(std::str::from_utf8(&a).unwrap());
    let rows = Sheet::parse(std::str::from_utf8(&b).unwrap());
    assert_eq!((frames.rows.len(), rows.rows.len()), (1, g.rows.len()));
    let pose = frames.pose(&frames.rows[0]);
    assert!(pose.eye == p && pose.origin == p && pose.vp == v.vp && pose.size == [1536., 1081.]);
    assert!(frames.num::<f32>(&frames.rows[0], "cutoff").is_infinite());
    assert_eq!(frames.num::<u32>(&frames.rows[0], "missing"), g.frames[0].missing);
    for (text, row) in rows.rows.iter().zip(&g.rows) {
        assert_eq!(rows.num::<u32>(text, "tile"), row.id);
        assert_eq!(rows.get(text, "why"), WHY[row.why as usize].1);
        assert_eq!(rows.get(text, "by"), "never");
    }
}

/// SKY259_D03G_READ=<dir>/gaps-<pid>-<scene>, SKY259_D03G_EVERY=<draws>.
/// Surveys each recorded tile again and counts the trees that the frame should
/// have shown. CPU only, but slow: never run it beside a timing.
#[test]
#[ignore = "reads a D03G record"]
fn d03g_census() {
    let prefix = std::env::var("SKY259_D03G_READ").unwrap();
    let every: u32 = std::env::var("SKY259_D03G_EVERY").map_or(1, |v| v.parse().unwrap());
    let read = |name: &str| fs::read_to_string(format!("{prefix}-{name}")).unwrap();
    let scene = read("scene.txt");
    let value = |key: &str| {
        scene.lines().find_map(|l| l.strip_prefix(key)?.strip_prefix('=')).unwrap()
    };
    assert_eq!(value("side"), SIDE.to_string());
    let atlas = (value("atlas") != "none").then(|| value("atlas").parse::<u8>().unwrap());
    let (frames, tiles) = (Sheet::parse(&read("frames.csv")), Sheet::parse(&read("tiles.csv")));
    let key = |s: &Sheet, r: &[String]| (s.num::<u32>(r, "draw"), s.num::<u32>(r, "view"));
    let index: HashMap<_, _> = frames.rows.iter().map(|r| (key(&frames, r), r)).collect();
    let bad = frames.rows.iter().filter(|&r| frames.get(r, "ok") != "1").count();
    assert_eq!(bad, 0, "the record contradicts itself");

    let grid = world::lighting::heights();
    let ground = |x: f32, z: f32| {
        let cell = |v: f32| ((v + SPAN) / 16.).clamp(0., NODES as f32 - 1.001);
        let (u, v) = (cell(x), cell(z));
        let (i, j) = (u as usize, v as usize);
        let (a, b) = (u.fract(), v.fract());
        let at = |i: usize, j: usize| grid[j * NODES + i];
        (at(i, j) * (1. - a) + at(i + 1, j) * a) * (1. - b)
            + (at(i, j + 1) * (1. - a) + at(i + 1, j + 1) * a) * b
    };
    let mut land = HashMap::<usize, (Vec<Vertex>, u64)>::new();
    // A fixed camera repeats its pose. Do not count the same view again.
    let mut last = (Vec::new(), HashMap::<usize, Count>::new());
    let mut out = BufWriter::new(fs::File::create(format!("{prefix}-trees.csv")).unwrap());
    writeln!(
        out,
        "draw,view,tile,name,why,charge,stems,in_range,on_screen,unhidden,area_px,tallest_px"
    )
    .unwrap();
    let mut sums = std::collections::BTreeMap::<(u32, u32), (u32, u32, u64, f64)>::new();
    let mut wrong = vec![];
    for r in &tiles.rows {
        let at = key(&tiles, r);
        if at.0 % every != 0 {
            continue;
        }
        let frame = index[&at];
        let from = frames.names["eye_x"];
        if last.0 != frame[from..] {
            last = (frame[from..].to_vec(), HashMap::new());
        }
        let id: usize = tiles.num(r, "tile");
        assert_eq!(tiles.get(r, "name"), name(id));
        // Trees stand in the same places at every time of day. Night has the
        // least light to bake.
        let (stems, charge) = land.entry(id).or_insert_with(|| {
            let m = world::detailed_map(id, Bake::Night, atlas);
            (m.vertices[m.glass_start as usize..].to_vec(), cost(&m))
        });
        let c = *last.1.entry(id).or_insert_with(|| count(stems, &frames.pose(frame), &ground));
        let why = tiles.get(r, "why");
        let flag = |n| tiles.get(r, n) == "1";
        // The quick flags of the record must never rule out a real tree.
        let clear = frames.num::<f32>(frame, "cutoff").is_infinite();
        if (!flag("trees") && c.reach > 0) || (clear && !flag("boxed") && c.framed > 0) {
            wrong.push(format!("{at:?} {id} {c:?}"));
        }
        let need = tiles.get(r, "need");
        if !need.is_empty() && need != charge.to_string() {
            wrong.push(format!("{at:?} {id}: charged {need}, now {charge}. The world changed."));
        }
        if why != "far" {
            let s = sums.entry(at).or_default();
            s.0 += 1;
            s.1 += u32::from(c.open > 0);
            s.2 += *charge;
            s.3 += c.area;
        }
        writeln!(
            out,
            "{},{},{id},{},{why},{charge},{},{},{},{},{:.1},{:.2}",
            at.0, at.1, name(id), c.stems, c.reach, c.framed, c.open, c.area, c.tallest
        )
        .unwrap();
    }
    out.flush().unwrap();
    let worst = sums.iter().max_by(|a, b| a.1 .3.total_cmp(&b.1 .3));
    let shown = sums.iter().take(1).chain(worst);
    for (at, (missing, visible, bytes, area)) in shown {
        eprintln!(
            "draw {at:?}: {missing} near tiles missing, {visible} of them should show trees, \
             {bytes} B needed for all, crowns at most {area:.0} px before overlap"
        );
    }
    eprintln!("{} views with gaps, {} tiles surveyed, {prefix}-trees.csv", sums.len(), land.len());
    assert!(wrong.is_empty(), "{} contradictions, first: {:?}", wrong.len(), wrong.first());
}

/// SKY259_D03G_A and _B are two pictures of one view, SKY259_D03G_MASK is
/// written. Prints how many pixels differ, for a few thresholds.
#[test]
#[ignore = "compares two pictures"]
fn d03g_compare() {
    let var = |n: &str| std::env::var_os(format!("SKY259_D03G_{n}")).unwrap();
    let load = |n: &str| {
        let mut r = png::Decoder::new(fs::File::open(var(n)).unwrap()).read_info().unwrap();
        let mut data = vec![0; r.output_buffer_size()];
        let info = r.next_frame(&mut data).unwrap();
        assert_eq!((info.color_type, info.bit_depth), (png::ColorType::Rgba, png::BitDepth::Eight));
        data.truncate(info.buffer_size());
        ((info.width, info.height), data)
    };
    let (a, b) = (load("A"), load("B"));
    assert_eq!(a.0, b.0);
    let delta: Vec<u8> = (a.1.chunks_exact(4).zip(b.1.chunks_exact(4)))
        .map(|(p, q)| (0..3).map(|i| p[i].abs_diff(q[i])).max().unwrap())
        .collect();
    for limit in [0u8, 2, 8, 24] {
        let n = delta.iter().filter(|&&d| d > limit).count();
        eprintln!("over {limit}: {n} px, {:.3} %", 100. * n as f64 / delta.len() as f64);
    }
    let file = BufWriter::new(fs::File::create(var("MASK")).unwrap());
    let mut png = png::Encoder::new(file, a.0 .0, a.0 .1);
    png.set_color(png::ColorType::Grayscale);
    png.set_depth(png::BitDepth::Eight);
    let mask: Vec<u8> = delta.iter().map(|d| d.saturating_mul(8)).collect();
    png.write_header().unwrap().write_image_data(&mask).unwrap();
}
