//! Independent reference for the crown index. For each receiver every stem of
//! every resident tile is tested with the arithmetic of canopy_visibility
//! (sun.wgsl), without cells, culling or a cache. The published buffer is then
//! read as the shader reads it. Both margins run side by side.
use super::{bounds::stem, *};
use crate::period::TimeOfDay::{self, *};

const START: Vec3 = Vec3::new(-3000., 260., 2000.);
const EPS: f32 = 0.02;

fn hash(n: usize) -> f32 {
    let mut a = (n as u32).wrapping_mul(0x9e3779b1);
    a = (a ^ a >> 15).wrapping_mul(0x85ebca6b);
    ((a ^ a >> 13) >> 8) as f32 / 16777216.
}
fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let x = ((x - a) / (b - a)).clamp(0., 1.);
    x * x * (3. - 2. * x)
}
fn root(s: Stem) -> Vec3 {
    Vec3::new(s[0], s[1], s[2])
}
fn tip(h: f32) -> f32 {
    if h < 4. { 0.49 } else { 0.625 }
}

// The strength of a stem's shadow at p if both cards were opaque throughout.
// `trim` shrinks the cards, to leave rounding at their very edge aside.
fn cast(s: Stem, p: Vec3, eye: Vec3, time: TimeOfDay, trim: f32) -> f32 {
    let sun = time.sun();
    let right = sun.cross(Vec3::Y).normalize();
    let (h, r, reach) = unpack(s[3]);
    let d = p - root(s);
    let x = d.dot(right);
    if x.abs() > r - trim {
        return 0.;
    }
    let flat = Vec2::new(sun.x, sun.z);
    let level = Vec2::new(d.x, d.z);
    let t = -level.dot(flat) / flat.length_squared();
    let mut fade = 1. - smooth(560., 700., t);
    if reach.is_finite() {
        let d2 = (eye - root(s)).length_squared();
        fade *= 1. - smooth((reach - 24.).powi(2), reach * reach, d2);
    }
    let y = d.y + t * sun.y;
    let side = t > 0.04 && y > trim && y < h - trim;
    let plan = (h * tip(h) - d.y) / sun.y;
    let over = plan > 0. && (level + plan * flat).length() < r - trim;
    if side || over { fade } else { 0. }
}

// Rolling ground with slopes up to about 30 degrees.
fn ground(x: f32, z: f32) -> f32 {
    90. * (x / 210.).sin() + 60. * (z / 260.).cos()
}
fn tile(id: usize, seed: usize, n: usize) -> Stems {
    let x = (id % world::SIDE) as f32 * 1024. - world::SPAN;
    let z = (id / world::SIDE) as f32 * 1024. - world::SPAN;
    let list: Vec<Stem> = (0..n)
        .map(|k| {
            let f = |j: usize| hash(id * 7919 + seed * 104729 + k * 5 + j);
            let h = if k % 3 == 0 { 0.8 + 2.6 * f(2) } else { 5. + 25. * f(2) };
            let (x, z) = (x + 1024. * f(0), z + 1024. * f(1));
            stem(Vec3::new(x, ground(x, z), z), h, h * (0.2 + 0.5 * f(3)), f(4))
        })
        .collect();
    list.into()
}
fn id(p: Vec3) -> usize {
    let [x, z] = [p.x, p.z].map(|v| ((v + world::SPAN) / 1024.) as usize);
    z * world::SIDE + x
}
fn forest(n: usize) -> Tiles<Stems> {
    let mut tiles = Tiles::new();
    for z in -4..=4 {
        for x in -4..=4 {
            let i = id(START + Vec3::new(x as f32, 0., z as f32) * 1024.);
            tiles.insert(i, tile(i, 0, n));
        }
    }
    tiles
}
// In id order, as the index adds them.
fn everything(tiles: &Tiles<Stems>) -> Vec<Stem> {
    let mut ids: Vec<_> = tiles.keys().copied().collect();
    ids.sort_unstable();
    ids.iter().flat_map(|i| tiles[i].iter().copied()).collect()
}

struct Rig {
    state: State,
    buffer: Vec<Stem>,
    origin: Vec2,
}
impl Rig {
    fn new(margin: Option<f32>) -> Self {
        let mut state = State::default();
        state.build.margin = margin;
        Self { state, buffer: vec![[-1.; 4]; WORDS], origin: Vec2::ZERO }
    }
    fn frame(&mut self, tiles: &Tiles<Stems>, eye: Vec3, time: TimeOfDay) {
        let Self { state, buffer, origin } = self;
        *origin = state.update(tiles, eye, time, &mut |at, data: &[Stem]| {
            buffer[at..at + data.len()].copy_from_slice(data);
        });
    }
    fn center(&self) -> Vec3 {
        self.state.live.as_ref().unwrap().0.center
    }
    fn entries(&self) -> usize {
        self.state.live.as_ref().unwrap().1.len()
    }
    // The lookup of canopy_visibility.
    fn cell(&self, p: Vec3, time: TimeOfDay) -> &[Stem] {
        let sun = time.sun();
        let right = sun.cross(Vec3::Y).normalize();
        let up = right.cross(sun);
        let uv = (Vec2::new(right.dot(p), up.dot(p)) - self.origin) / 12. + 128.;
        let bin = uv.floor().as_ivec2();
        if bin.min_element() < 0 || bin.max_element() >= 256 {
            return &[];
        }
        let [from, n, ..] = self.buffer[bin.x as usize + 256 * bin.y as usize];
        &self.buffer[from as usize..][..n as usize]
    }
}

// Receivers in the shadow of a random stem, on a card or its flat top, at any
// distance along the ray. Two in three sit on a border between two cells.
fn receivers(all: &[Stem], eye: Vec3, origin: Vec2, time: TimeOfDay, seed: usize, n: usize) -> Vec<Vec3> {
    let sun = time.sun();
    let right = sun.cross(Vec3::Y).normalize();
    let up = right.cross(sun);
    let mut out = vec![];
    for k in 0..400 * n {
        let f = |j: usize| hash(seed * 15485863 + k * 7 + j);
        let s = all[(f(0) * all.len() as f32) as usize % all.len()];
        let (h, r, _) = unpack(s[3]);
        let hit = if k % 2 == 0 {
            root(s) + right * (r * 0.98 * (2. * f(1) - 1.)) + Vec3::Y * h * (0.02 + 0.96 * f(2))
        } else {
            let a = f(1) * std::f32::consts::TAU;
            root(s) + Vec3::new(a.cos(), 0., a.sin()) * r * 0.98 * f(2).sqrt() + Vec3::Y * h * tip(h)
        };
        let mut p = hit - sun * (0.1 + 690. * f(3) * f(3));
        let (axis, at) = [(right, origin.x), (up, origin.y)][k / 2 % 2];
        if k % 3 != 0 {
            let u = (p.dot(axis) - at) / STEP;
            p += axis * ((u.round() - u) * STEP + if f(4) < 0.5 { -0.01 } else { 0.01 });
        }
        if p.distance(eye) < 1239. {
            out.push(p);
            if out.len() == n {
                break;
            }
        }
    }
    assert_eq!(out.len(), n, "too few receivers in range");
    out
}

#[derive(Default)]
struct Count {
    hits: usize,
    wrong: usize,
    reads: [usize; 2],
}
// Missing, stale or foreign casters all count as wrong, and so does a list
// that differs between the margins: equal lists in equal order give equal
// products, with or without the early exit.
fn compare(rigs: &[Rig; 2], all: &[Stem], eye: Vec3, time: TimeOfDay, points: &[Vec3]) -> Count {
    let mut c = Count::default();
    for &p in points {
        let loose: Vec<Stem> = all.iter().copied().filter(|&s| cast(s, p, eye, time, 0.) > 0.).collect();
        let sure: Vec<Stem> = loose.iter().copied().filter(|&s| cast(s, p, eye, time, EPS) > 0.).collect();
        let seen = [0, 1].map(|i| {
            let cell = rigs[i].cell(p, time);
            c.reads[i] += cell.len();
            cell.iter().copied().filter(|&s| cast(s, p, eye, time, 0.) > 0.).collect::<Vec<Stem>>()
        });
        c.hits += sure.len();
        let good = |v: &Vec<Stem>| sure.iter().all(|s| v.contains(s)) && v.iter().all(|s| loose.contains(s));
        c.wrong += usize::from(!good(&seen[0]) || !good(&seen[1]) || seen[0] != seen[1]);
    }
    c
}
fn pair() -> [Rig; 2] {
    [Rig::new(None), Rig::new(TIGHT)]
}
fn verify(rigs: &[Rig; 2], tiles: &Tiles<Stems>, eye: Vec3, time: TimeOfDay, seed: usize, n: usize) -> Count {
    let all = everything(tiles);
    let points = receivers(&all, eye, rigs[0].origin, time, seed, n);
    let c = compare(rigs, &all, eye, time, &points);
    assert!(c.hits > n / 4, "{time:?} {seed}: only {} shadows", c.hits);
    c
}

// Every point of both cards must fall into a listed cell, and no cell may be
// listed that the wider bounds leave out.
#[test]
fn tight_bounds_hold_both_cards() {
    for time in [Day, Dusk] {
        let wide = View::new(START, time.sun());
        let tight = View { margin: TIGHT, ..View::new(START, time.sun()) };
        let (mut before, mut after) = (0, 0);
        for k in 0..4000 {
            let f = |j: usize| hash(k * 11 + j);
            let h = if k % 2 == 0 { 0.1 + 3.8 * f(0) } else { 4. + 32. * f(0) };
            let r = (h * (0.1 + 1.9 * f(1))).min(31.);
            let at = START + (Vec3::new(f(2), f(3), f(4)) - 0.5) * 600.;
            let s = stem(at, h, r, f(5));
            let ([ax, ay, bx, by], [x0, y0, x1, y1]) = (wide.cells(s).unwrap(), tight.cells(s).unwrap());
            assert!(ax == x0 && bx == x1 && ay <= y0 && y1 <= by);
            before += usize::from(by - ay) + 1;
            after += usize::from(y1 - y0) + 1;
            let (h, r, _) = unpack(s[3]);
            for j in 0..32 {
                let a = j as f32 * std::f32::consts::TAU / 32.;
                let card = wide.axis * r * a.cos() + Vec3::Y * h * (0.5 + 0.5 * a.sin());
                let flat = Vec3::new(a.cos(), 0., a.sin()) * r + Vec3::Y * h * tip(h);
                for p in [card, flat].map(|v| root(s) + v * 0.9999) {
                    let v = (p.dot(wide.up) - wide.origin.y) / STEP + 128.;
                    let row = v.floor() as i32;
                    assert!((i32::from(y0)..=i32::from(y1)).contains(&row), "{time:?} {s:?} {row}");
                }
            }
        }
        eprintln!("C03 {time:?} rows per stem, wide to tight: {before} {after}");
        assert!(after < before);
    }
}

#[test]
fn crossing_cells_and_flying_back_keeps_every_shadow() {
    let tiles = forest(900);
    let all = everything(&tiles);
    for (time, dir) in [(Day, Vec3::new(0.8, 0.05, -0.6)), (Dusk, Vec3::new(-0.42, 0., -0.91))] {
        let v = dir.normalize() * 5.;
        let mut rigs = pair();
        let mut there = vec![];
        for k in 0..=240usize {
            // Out for 600 m, then back over the same points.
            let step = if k <= 120 { k } else { 240 - k };
            let eye = START + v * step as f32;
            rigs.iter_mut().for_each(|r| r.frame(&tiles, eye, time));
            if step % 24 != 0 {
                continue;
            }
            let c = verify(&rigs, &tiles, eye, time, k, 60);
            assert_eq!(c.wrong, 0, "{time:?} {k}");
            assert!(c.reads[1] < c.reads[0]);
            // The same receivers on both legs, whatever the centre is now.
            let points = receivers(&all, eye, Vec2::ZERO, time, 1000 + step, 40);
            let lists: Vec<Vec<Stem>> = points
                .iter()
                .map(|&p| {
                    let cell = rigs[1].cell(p, time).iter().copied();
                    cell.filter(|&s| cast(s, p, eye, time, EPS) > 0.).collect()
                })
                .collect();
            if k < 120 {
                there.push((rigs[1].center(), lists));
            } else if k > 120 {
                let (center, want) = there.pop().unwrap();
                assert!(lists == want, "{time:?} {k}: {center} {}", rigs[1].center());
            }
        }
        assert!(there.is_empty());
    }
}

// One tree up a slope towards the sun. The shader fades its shadow over the
// last 140 of 700 m along the ray. The index must hold it all the way, for
// eyes on any side of the receiver.
#[test]
fn long_shadows_down_steep_slopes_last_to_the_end_of_the_fade() {
    for time in [Day, Dusk] {
        let sun = time.sun();
        for t in [1., 300., 559., 560., 630., 690., 701., 720., 900.] {
            for y in [0.05, 0.5, 0.95] {
                for turn in 0..8 {
                    let p = START;
                    let s = stem(p + sun * t - Vec3::Y * 20. * y, 20., 6., 0.);
                    let a = turn as f32 * std::f32::consts::TAU / 8.;
                    let eye = p + Vec3::new(a.cos(), 0.2, a.sin()).normalize() * 1238.;
                    let tiles = Tiles::from([(id(root(s)), Stems::from(vec![s]))]);
                    let light = cast(s, p, eye, time, 0.);
                    assert!((light - (1. - smooth(560., 700., t))).abs() < 0.002, "{time:?} {t} {light}");
                    for mut rig in pair() {
                        // Arrive from 109 m further on, so that the centre lags.
                        rig.frame(&tiles, eye + (eye - p).normalize() * 109., time);
                        rig.frame(&tiles, eye, time);
                        let held = rig.cell(p, time).contains(&s);
                        assert!(held || light == 0., "{time:?} {t} {y} {turn}");
                    }
                }
            }
        }
    }
}

#[test]
fn a_new_sun_or_tile_shows_at_once_even_after_a_night() {
    let mut tiles = forest(900);
    let mut rigs = pair();
    let mut eye = START;
    let at = id(START + Vec3::new(200., 0., -150.));
    for (k, time) in [Day, Dusk, Day, Dusk].into_iter().enumerate() {
        rigs.iter_mut().for_each(|r| r.frame(&tiles, eye, time));
        assert_eq!(verify(&rigs, &tiles, eye, time, k, 80).wrong, 0, "sun {k}");
        // Night and economy do not call update. Tiles go on changing.
        match k {
            0 => drop(tiles.insert(at, tile(at, 1, 900))),
            1 => drop(tiles.remove(&at)),
            _ => drop(tiles.insert(at, tile(at, k, 1500))),
        }
        eye += Vec3::new(37., 2., 21.);
        rigs.iter_mut().for_each(|r| r.frame(&tiles, eye, time));
        assert_eq!(verify(&rigs, &tiles, eye, time, 10 + k, 80).wrong, 0, "tile {k}");
    }
}

// Every kind of mistake the tests above are meant to catch, made on purpose.
#[test]
fn the_reference_detects_deliberate_faults() {
    let mut tiles = forest(900);
    for time in [Day, Dusk] {
        let mut rigs = pair();
        rigs.iter_mut().for_each(|r| r.frame(&tiles, START, time));
        assert_eq!(verify(&rigs, &tiles, START, time, 1, 150).wrong, 0);
        // The index of the other sun.
        let other = if time == Day { Dusk } else { Day };
        assert!(verify(&rigs, &tiles, START, other, 2, 150).wrong > 0);
        // Bounds six metres too small.
        let mut small = [Rig::new(None), Rig::new(Some(-6.))];
        small.iter_mut().for_each(|r| r.frame(&tiles, START, time));
        assert!(verify(&small, &tiles, START, time, 3, 150).wrong > 0);
        // One entry per cell.
        for rig in &mut rigs {
            rig.buffer[..HEADERS].iter_mut().for_each(|h| h[1] = h[1].min(1.));
        }
        assert!(verify(&rigs, &tiles, START, time, 4, 150).wrong > 0);
        // A tile replaced without an update.
        let mut rigs = pair();
        rigs.iter_mut().for_each(|r| r.frame(&tiles, START, time));
        for i in [id(START), id(START + time.sun() * 300.)] {
            tiles.insert(i, tile(i, 7 + time as usize, 900));
        }
        assert!(verify(&rigs, &tiles, START, time, 5, 150).wrong > 0);
    }
}

// Big crowns in a small space. Past the whole buffer the index does lose
// shadows: that is the existing limit, stated here with its order of loss.
#[test]
fn capacity_loses_nothing_until_the_whole_buffer_is_full() {
    let sun = Day.sun();
    let dense = |n: usize| {
        let list: Vec<Stem> = (0..n)
            .map(|k| {
                let p = Vec3::new(hash(3 * k), hash(3 * k + 1) * 0.4, hash(3 * k + 2)) * 700.;
                stem(START - sun * 100. + p - 350., 30., 31., 0.)
            })
            .collect();
        Tiles::from([(id(START), Stems::from(list))])
    };
    let room = HEADERS * SHARE;
    let tiles = dense(42000);
    let all = everything(&tiles);
    let mut rigs = pair();
    rigs.iter_mut().for_each(|r| r.frame(&tiles, START, Day));
    assert!(rigs[0].entries() > HALF && rigs[0].entries() < room);
    assert!(rigs[1].entries() < rigs[0].entries());
    let points = receivers(&all, START, rigs[0].origin, Day, 1, 60);
    let c = compare(&rigs, &all, START, Day, &points);
    assert!(c.wrong == 0 && c.hits > 60);

    let tiles = dense(80000);
    let all = everything(&tiles);
    let mut lost = vec![];
    for mut rig in pair() {
        rig.frame(&tiles, START, Day);
        assert!(rig.entries() <= room);
        let view = View { margin: rig.state.build.margin, ..View::new(rig.center(), sun) };
        let mut wanted = 0;
        all.iter().filter_map(|&s| view.cells(s)).for_each(|c| visit(c, |_| wanted += 1));
        lost.push(wanted - rig.entries());
        // Whatever a cell drops is no nearer to the centre than what it keeps.
        let range = |s: &Stem| root(*s).distance_squared(rig.center());
        let boxes: Vec<_> = all.iter().filter_map(|s| view.cells(*s).map(|c| (range(s), c.map(usize::from)))).collect();
        for i in (0..HEADERS).step_by(127) {
            let (x, y) = (i % SIDE, i / SIDE);
            let mut want: Vec<f32> = boxes
                .iter()
                .filter(|(_, [x0, y0, x1, y1])| (*x0..=*x1).contains(&x) && (*y0..=*y1).contains(&y))
                .map(|b| b.0)
                .collect();
            want.sort_unstable_by(f32::total_cmp);
            let [from, n, ..] = rig.buffer[i];
            let mut kept: Vec<f32> = rig.buffer[from as usize..][..n as usize].iter().map(range).collect();
            kept.sort_unstable_by(f32::total_cmp);
            assert!(kept[..] == want[..kept.len()], "cell {i}");
        }
    }
    eprintln!("C03 entries over capacity, wide and tight: {lost:?}");
    assert!(lost[0] > 0 && lost[1] < lost[0]);
}

#[test]
#[ignore = "CPU counts and times on real trees. No GPU timing, receivers are not weighted by visibility."]
#[cfg(not(feature = "survey143"))]
fn crown_bounds_real_trees() {
    use std::time::Instant;
    // Views 5, 6 and 7 of inputs/path.txt.
    for eye in [[1683.43, 432.24, -2041.72], [834.27, 785.57, -4573.18], [304.84, 918.59, -5464.04]] {
        let eye = Vec3::from(eye);
        let mut tiles = Tiles::new();
        for z in -4..=4 {
            for x in -4..=4 {
                let i = id(eye + Vec3::new(x as f32, 0., z as f32) * 1024.);
                let mesh = world::detailed_map(i, Day.bake(), Some(127));
                tiles.insert(i, stems(&mesh));
            }
        }
        let all = everything(&tiles);
        // The foot of each tree in range, and half way up.
        let near: Vec<Vec3> = all
            .iter()
            .flat_map(|&s| [0.1, 0.5].map(|k| root(s) + Vec3::Y * unpack(s[3]).0 * k))
            .filter(|p| p.distance(eye) < 1240.)
            .collect();
        for time in [Day, Dusk] {
            let mut rigs = pair();
            rigs.iter_mut().for_each(|r| r.frame(&tiles, eye, time));
            let reads = [0, 1].map(|i| near.iter().map(|&p| rigs[i].cell(p, time).len()).sum::<usize>());
            let step = (near.len() / 300).max(1);
            let some: Vec<Vec3> = near.iter().copied().step_by(step).collect();
            let c = compare(&rigs, &all, eye, time, &some);
            assert_eq!(c.wrong, 0);
            // Alternate the arms. The first is repeated as a control.
            let mut times = [vec![], vec![], vec![]];
            for k in 0..60 {
                let arm = [k % 3, (k + 1) % 3, (k + 2) % 3];
                for a in arm {
                    let mut state = State::default();
                    state.build.margin = [None, TIGHT, None][a];
                    let t = Instant::now();
                    state.update(&tiles, eye, time, &mut |_, _| {});
                    times[a].push(t.elapsed().as_micros());
                }
            }
            let p50 = times.map(|mut v| {
                v.sort_unstable();
                v[30]
            });
            eprintln!(
                "C03 {eye} {time:?} stems={} receivers={} checked={} hits={} entries={:?} reads={reads:?} full_us_p50(wide,tight,wide)={p50:?}",
                all.len(), near.len(), some.len(), c.hits, [rigs[0].entries(), rigs[1].entries()]
            );
        }
    }
}
