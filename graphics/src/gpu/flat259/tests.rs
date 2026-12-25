use super::{build::build, mirror_size, plane::*};
use crate::world::{survey::FacadeVertex, Tile, Vertex};
use glam::{DVec3, Mat4, Vec2, Vec3};
use std::{collections::HashSet, ops::Range};

const WALL: [f32; 4] = [0.5, 0.25, 0.125, 39.];
const GLASS: [f32; 4] = [0.5, 0.25, 0.125, 32.];
/// Quads along a side of the usual sheet, and metres of each.
const N: usize = 32;
const STEP: f32 = 4.;

#[derive(Default)]
struct Town {
    vertices: Vec<Vertex>,
    indices: Vec<u32>,
    tiles: Vec<Tile>,
}
impl Town {
    /// Quads never share vertices, as in the shipping city.
    fn quad(&mut self, corners: [[f32; 3]; 4], paint: [f32; 4]) {
        let i = self.vertices.len() as u32;
        self.vertices.extend(corners.map(|p| Vertex { p, n: [0.6, -0.8, 0.], paint, part: 3.5 }));
        self.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    /// Upright, facing +z, its lower left corner at (0, 2, z).
    fn sheet(&mut self, z: f32, high: impl Fn(usize, usize) -> f32, paint: impl Fn(usize, usize) -> [f32; 4]) {
        for y in 0..N {
            for x in 0..N {
                let p = |x: usize, y: usize| [x as f32 * STEP, 2. + y as f32 * STEP, z + high(x, y)];
                self.quad([p(x, y), p(x + 1, y), p(x + 1, y + 1), p(x, y + 1)], paint(x, y));
            }
        }
    }
    /// Everything since the last tile.
    fn tile(mut self) -> Self {
        let far = self.tiles.last().map_or(0, |t| t.far.end)..self.indices.len() as u32;
        let (mut lo, mut hi) = (Vec3::MAX, Vec3::MIN);
        for &i in &self.indices[far.start as usize..far.end as usize] {
            let p = Vec3::from(self.vertices[i as usize].p);
            (lo, hi) = (lo.min(p), hi.max(p));
        }
        self.tiles.push(Tile {
            id: self.tiles.len(),
            center: (lo + hi) * 0.5,
            radius: (hi - lo).length() * 0.5 + 0.05,
            reach: f32::INFINITY,
            far,
        });
        self
    }
    fn patches(&self) -> Vec<Patch> {
        build(&self.vertices, &self.indices, &self.tiles, &HashSet::new())
    }
    fn flat(&self, p: &[Patch]) -> Result<(Flat, Vec<u32>), String> {
        Flat::build(&self.vertices, &self.indices, &self.tiles, p)
    }
    fn triangle(&self, t: u32) -> [u32; 3] {
        std::array::from_fn(|k| self.indices[t as usize * 3 + k])
    }
    fn p(&self, i: u32) -> Vec3 {
        Vec3::from(self.vertices[i as usize].p)
    }
    /// A sheet by hand: a fan around the corner in its middle.
    fn fan(&self, source: Range<u32>, cell: u32, level: u32) -> Patch {
        let find = |x: usize, y: usize| {
            let want = Vec2::new(x as f32 * STEP, 2. + y as f32 * STEP);
            let all = &self.indices[source.start as usize * 3..source.end as usize * 3];
            *all.iter().find(|&&i| self.p(i).truncate() == want).unwrap()
        };
        let ring: Vec<u32> = (0..N).map(|k| (k, 0)).chain((0..N).map(|k| (N, k)))
            .chain((0..N).map(|k| (N - k, N))).chain((0..N).map(|k| (0, N - k)))
            .map(|(x, y)| find(x, y)).collect();
        let hub = find(N / 2, N / 2);
        let corners = (0..ring.len()).flat_map(|k| [hub, ring[k], ring[(k + 1) % ring.len()]]).collect();
        Patch { tile: 0, cell, level, axis: 2, slope: [0.; 2], source: source.collect(), corners }
    }
    /// Every triangle as its own patch.
    fn same(&self, source: Range<u32>, cell: u32, level: u32) -> Vec<Patch> {
        source.map(|t| {
            let c = self.triangle(t);
            let q = c.map(|i| self.p(i).as_dvec3());
            let n = (q[1] - q[0]).cross(q[2] - q[0]);
            let slope = [(-n.x / n.z) as f32, (-n.y / n.z) as f32];
            Patch { tile: 0, cell, level, axis: 2, slope, source: vec![t], corners: c.to_vec() }
        }).collect()
    }
}
fn plain(paint: [f32; 4]) -> Town {
    let mut t = Town::default();
    t.sheet(0., |_, _| 0., |_, _| paint);
    t
}
fn count(p: &[Patch], level: u32) -> usize {
    p.iter().filter(|p| p.level == level).map(|p| p.corners.len() / 3).sum()
}
fn view(eye: Vec3, gain: f32) -> View {
    View { kind: Kind::Main, real: eye, optical: eye, gain }
}
/// Main view of the balanced picture, 39 degrees.
const GAIN: f32 = 4208.;
const SHEET: u32 = 2 * (N * N) as u32;

#[test]
fn a_flat_wall_keeps_its_outline_only() {
    let t = plain(WALL).tile();
    let p = t.patches();
    assert_eq!(p.len(), LEVELS);
    // 128 corners on the outline.
    assert_eq!(count(&p, 0), 126);
    let (f, _) = t.flat(&p).unwrap();
    assert_eq!((f.total, f.saved), (2048, 1922));
    assert!(f.cells[0].error.iter().all(|&e| e < 1e-4));
}
#[test]
fn the_same_place_is_covered_once_and_a_window_not_at_all() {
    let window = |x: usize, y: usize| (15..17).contains(&x) && (15..17).contains(&y);
    let mut t = Town::default();
    t.sheet(0., |_, _| 0., |x, y| if window(x, y) { GLASS } else { WALL });
    let t = t.tile();
    let p = t.patches();
    // V - 2 + 2H with 128 + 8 corners and one hole.
    assert_eq!(count(&p, 0), 136);
    assert!(p.iter().flat_map(|p| &p.source).all(|&s| t.vertices[t.triangle(s)[0] as usize].paint == WALL));
    for k in 0..4000 {
        let q = Vec2::new((k as f32 * 0.618_034).fract(), (k as f32 * 0.754_878).fract()) * 128.;
        let q = Vec2::new(q.x, q.y + 2.);
        let hits = p[0].corners.chunks_exact(3).filter(|c| {
            let a = [c[0], c[1], c[2]].map(|i| t.p(i).truncate() - q);
            (0..3).all(|k| a[k].perp_dot(a[(k + 1) % 3]) > 0.)
        }).count();
        let glass = window((q.x / STEP) as usize, ((q.y - 2.) / STEP) as usize);
        // A point on a new edge is hit by neither side of this strict test.
        assert!(hits <= usize::from(!glass), "{q} {hits}");
        if hits == 0 && !glass {
            let edge = p[0].corners.chunks_exact(3).any(|c| (0..3).any(|k| {
                let (a, b) = (t.p(c[k]).truncate(), t.p(c[(k + 1) % 3]).truncate());
                ((b - a).perp_dot(q - a) / (b - a).length()).abs() < 1e-3
            }));
            assert!(edge, "hole at {q}");
        }
    }
}
#[test]
fn corners_that_others_stand_on_stay() {
    let corner = Vec3::new(64., 66., 0.);
    let has = |t: &Town, p: &[Patch]| p[0].corners.iter().any(|&i| t.p(i) == corner);
    let mut t = plain(WALL);
    let i = t.vertices.len() as u32;
    // A pole at right angles to the wall.
    for p in [[64., 66., 0.], [64., 66., 5.], [64., 70., 5.]] {
        t.vertices.push(Vertex { p, n: [0.6, -0.8, 0.], paint: GLASS, part: 3.5 });
    }
    t.indices.extend([i, i + 1, i + 2]);
    let t = t.tile();
    let p = t.patches();
    assert_eq!(count(&p, 0), 128);
    assert!(has(&t, &p));
    // The same corner, used by another page.
    let t = plain(WALL).tile();
    let other = HashSet::from([place(&Vertex { p: corner.to_array(), n: [0.; 3], paint: WALL, part: 3.5 })]);
    let p = build(&t.vertices, &t.indices, &t.tiles, &other);
    assert_eq!(count(&p, 0), 128);
    assert!(has(&t, &p));
    assert!(!has(&t, &t.patches()));
}
#[test]
fn a_pane_close_in_front_keeps_the_wall_behind_it() {
    let pane = |z: f32| {
        let mut t = plain(WALL);
        t.quad([[61., 61., z], [63., 61., z], [63., 63., z], [61., 63., z]], GLASS);
        t.tile()
    };
    assert_eq!(count(&pane(0.5).patches(), 0), 126);
    let t = pane(0.01);
    let p = t.patches();
    assert!(!p.is_empty(), "the other half of the wall is free");
    let q = Vec3::new(62.1, 62.3, 0.);
    for p in &p {
        for &s in &p.source {
            let a = t.triangle(s).map(|i| (t.p(i) - q).truncate());
            assert!(!(0..3).all(|k| a[k].perp_dot(a[(k + 1) % 3]) >= 0.));
        }
    }
}
/// Nothing to gain means no action, not a small loss.
#[test]
fn pages_without_gain_are_left_alone() {
    let striped = {
        let mut t = Town::default();
        t.sheet(0., |_, _| 0., |x, _| [x as f32 / 32., 0.25, 0.125, 39.]);
        t.tile()
    };
    let mut loose = Town::default();
    for k in 0..1000 {
        let x = k as f32 * 3.;
        loose.quad([[x, 2., 0.], [x + 2., 2., 0.], [x + 2., 4., 0.], [x, 4., 0.]], WALL);
    }
    // Glass, window courses, light, moving water, and roof tiles without a normal.
    let other = [32., 37., 63., 54., 59., 47., 51., 60.].map(|m| plain([0.5, 0.25, 0.125, m]).tile());
    for t in [striped, loose.tile()].into_iter().chain(other) {
        let p = t.patches();
        assert!(p.is_empty());
        assert!(t.flat(&p).is_err());
    }
}
/// Certificates notice every kind of damage.
#[test]
fn a_wrong_patch_is_refused() {
    let make = || {
        let mut t = plain(WALL);
        t.quad([[0., 200., 0.], [4., 200., 0.], [4., 204., 0.], [0., 204., 0.]], [0.9, 0.25, 0.125, 39.]);
        let t = t.tile();
        let p = t.patches();
        (t, p)
    };
    let (t, p) = make();
    assert!(t.flat(&p).is_ok());
    let edits: [(&str, fn(&mut Town, &mut Vec<Patch>)); 14] = [
        ("hole", |_, p| p[0].corners.truncate(3 * 125)),
        ("twice", |_, p| p[0].corners.extend_from_within(..3)),
        ("turned", |_, p| p[0].corners.swap(0, 1)),
        ("other paint", |t, p| p[0].corners[0] = t.vertices.len() as u32 - 1),
        ("outside", |_, p| p[0].corners[0] = u32::MAX),
        ("source twice", |_, p| { let s = p[0].source[0]; p[0].source.push(s) }),
        ("source missing", |_, p| { p[0].source.pop(); }),
        ("axis", |_, p| p[0].axis = 0),
        ("slope", |_, p| p[0].slope[0] = f32::NAN),
        ("level", |_, p| p[2].level = 3),
        ("level missing", |_, p| { p.remove(1); }),
        ("cell", |_, p| p[2].cell += 1),
        ("tile", |_, p| p.iter_mut().for_each(|p| p.tile = 1)),
        // A corner inside, 1 cm out. Level 1 allows 2 mm.
        ("dent", |t, _| t.vertices.iter_mut().filter(|v| v.p[..2] == [64., 66.]).for_each(|v| v.p[2] = 0.01)),
    ];
    for (name, edit) in edits {
        let (mut t, mut p) = make();
        edit(&mut t, &mut p);
        assert!(t.flat(&p).is_err(), "{name} went unnoticed");
    }
}
#[test]
fn files_come_back_whole_or_not_at_all() {
    let t = plain(WALL).tile();
    let p = t.patches();
    let file = write(13, &t.vertices, &t.indices, &t.tiles, &p);
    let get = |f: &[u8], page: u32, t: &Town| read(f, page, &t.vertices, &t.indices, &t.tiles);
    assert_eq!(get(&file, 13, &t), Ok(p));
    assert!(get(&file, 14, &t).is_err());
    for cut in [0, 8, 35, 36, 40, file.len() - 4] {
        assert!(get(&file[..cut], 13, &t).is_err());
    }
    for at in [0, 9, 33, 50, file.len() - 1] {
        let mut bad = file.clone();
        bad[at] ^= 1;
        assert!(get(&bad, 13, &t).is_err(), "byte {at}");
    }
    let mut moved = plain(WALL).tile();
    moved.vertices[9].p[2] += 0.001;
    assert!(get(&file, 13, &moved).is_err());
    let mut reach = plain(WALL).tile();
    reach.tiles[0].reach = 2500.;
    assert!(get(&file, 13, &reach).is_err());
}
/// Slightly bent walls. Whatever levels come out, each keeps its promise.
#[test]
fn levels_only_get_coarser_and_stay_within_their_bounds() {
    for fold in [0.0003f32, 0.00082, 0.003, 0.02] {
        let mut t = Town::default();
        t.sheet(0., |x, _| x.saturating_sub(16) as f32 * STEP * fold, |_, _| WALL);
        let t = t.tile();
        let p = t.patches();
        for p in &p {
            let e = certify(&t.vertices, &t.indices, p).unwrap();
            assert!(f64::from(e) <= LIMITS[p.level as usize].0 * 1.001);
        }
        assert!((1..LEVELS as u32).all(|l| count(&p, l) <= count(&p, l - 1)));
        assert!(count(&p, 0) > 0, "both halves are flat");
        assert!(t.flat(&p).is_ok());
    }
}
/// Two walls in one tile, 2 km apart.
fn pair(dent: f32) -> Town {
    let mut t = plain(WALL);
    t.sheet(-2000., |x, y| if (x, y) == (N / 2, N / 2) { dent } else { 0. }, |_, _| WALL);
    t.tile()
}
fn by_hand(t: &Town) -> Vec<Patch> {
    let mut p: Vec<Patch> = (0..LEVELS as u32).map(|l| t.fan(0..SHEET, 0, l)).collect();
    for l in 0..LEVELS as u32 - 1 {
        p.extend(t.same(SHEET..2 * SHEET, 1, l));
    }
    p.push(t.fan(SHEET..2 * SHEET, 1, LEVELS as u32 - 1));
    p
}
/// The dent of one wall does not hold the other wall back.
#[test]
fn an_error_stays_in_its_cell() {
    // A 5 cm dent on a diagonal of a 4 m cell tilts the normal
    // by atan(sqrt(2)*.05/4), over the one degree limit. Never relax it.
    let bad = pair(0.05);
    assert!(matches!(bad.flat(&by_hand(&bad)),Err(e) if e=="tilted too far"));
    let t = pair(0.04);
    let (f, _) = t.flat(&by_hand(&t)).unwrap();
    assert!(f.cells[0].error[2] < 1e-3 && f.cells[1].error[1] < 1e-3);
    assert!((f.cells[1].error[2] - 0.04).abs() < 1e-3, "{:?}", f.cells[1].error);
    let mut w = Work::default();
    f.reserve(&mut w);
    // 1000 m from both, once with a long lens.
    let eye = Vec3::new(64., 66., -1000.);
    f.plan(&view(eye, 50_000.), &mut w);
    assert_eq!(w.levels, [3, 2]);
    f.plan(&view(eye, GAIN), &mut w);
    assert_eq!(w.levels, [3, 3]);
}
#[test]
fn nothing_within_500_m_is_replaced_and_the_far_wall_still_is() {
    let t = pair(0.);
    let p = t.patches();
    let (f, list) = t.flat(&p).unwrap();
    assert_eq!(f.cells.len(), 2);
    let shipping: HashSet<[u32; 3]> = (0..2 * SHEET).map(|k| t.triangle(k)).collect();
    let mut w = Work::default();
    f.reserve(&mut w);
    let (mut mixed, mut all) = (0, 0);
    for k in (0..1600).chain((0..1600).rev()) {
        let eye = Vec3::new(64., 66., k as f32 * 0.5);
        f.plan(&view(eye, GAIN), &mut w);
        for (_, r) in &w.spans {
            let mut new = 0;
            for c in w.runs[r.clone()].iter().flat_map(|r| list[r.start as usize..r.end as usize].chunks_exact(3)) {
                let c = [c[0], c[1], c[2]];
                if !shipping.contains(&c) {
                    new += 1;
                    assert!(c.iter().all(|&i| t.p(i).distance(eye) > GUARD));
                }
            }
            assert!(new > 0);
        }
        mixed += usize::from(w.levels.contains(&0) && w.levels.contains(&3) && !w.spans.is_empty());
        all += usize::from(w.levels == [3, 3]);
    }
    assert!(mixed > 100 && all > 100, "{mixed} {all}");
}
#[test]
fn the_guard_is_exact_and_counts_both_eyes() {
    let c = Cell { centre: Vec3::ZERO, radius: 10., error: [0.; LEVELS], index: std::array::from_fn(|_| 0..0) };
    let at = |d: f32| Vec3::Z * d;
    assert_eq!(view(at(510.5), GAIN).level(&c), 0);
    assert_eq!(view(at(510.6), GAIN).level(&c), LEVELS as u8);
    // The camera is near, its mirror image is not, and the other way round.
    for (real, optical) in [(400., 900.), (900., 400.)] {
        let v = View { kind: Kind::Mirror, real: at(real), optical: at(optical), gain: GAIN };
        assert_eq!(v.level(&c), 0);
    }
    assert_eq!(view(Vec3::NAN, GAIN).level(&c), 0);
    assert_eq!(view(at(900.), f32::NAN).level(&c), 0);
}
/// Every chosen list shows each part once, whatever the mix of levels.
#[test]
fn any_mix_of_levels_covers_the_tile_once() {
    let t = pair(0.);
    let (f, list) = t.flat(&t.patches()).unwrap();
    let area = |r: &Range<u32>| -> f64 {
        list[r.start as usize..r.end as usize].chunks_exact(3).map(|c| {
            let q = [c[0], c[1], c[2]].map(|i| t.p(i).as_dvec3());
            (q[1] - q[0]).cross(q[2] - q[0]).length() * 0.5
        }).sum()
    };
    let whole = 2. * 128. * 128.;
    assert!((area(&f.blocks[0].fine) - whole).abs() < 1e-6);
    // The control holds the shipping triangles, each once.
    let sort = |mut v: Vec<[u32; 3]>| { v.sort_unstable(); v };
    let fine = &f.blocks[0].fine;
    let control = list[fine.start as usize..fine.end as usize].chunks_exact(3).map(|c| [c[0], c[1], c[2]]).collect();
    assert_eq!(sort(control), sort((0..2 * SHEET).map(|k| t.triangle(k)).collect()));
    let mut w = Work::default();
    f.reserve(&mut w);
    let room = (w.levels.capacity(), w.runs.capacity(), w.spans.capacity());
    let mut seen = HashSet::new();
    for k in 0..300 {
        let eye = Vec3::new(64., 66., k as f32 * 20. - 3000.);
        f.plan(&view(eye, GAIN), &mut w);
        seen.insert(w.levels.clone());
        for (_, r) in &w.spans {
            assert!(r.len() <= RUNS);
            assert!((w.runs[r.clone()].iter().map(area).sum::<f64>() - whole).abs() < 1e-6);
        }
    }
    assert!(seen.len() >= 3, "{seen:?}");
    // No frame takes memory.
    assert_eq!(room, (w.levels.capacity(), w.runs.capacity(), w.spans.capacity()));
}

fn camera(at: Vec3, turn: Mat4, size: [u32; 2]) -> (Vec3, Vec3, Mat4) {
    let origin = at - Vec3::new(3., 2., 9.);
    let vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), size[0] as f32 / size[1] as f32, 0.55)
        * turn * Mat4::from_translation(origin - at);
    (origin, at - origin, vp)
}
#[test]
fn turning_the_camera_changes_no_level() {
    let size = [1536, 1081];
    let at = Vec3::new(500., 300., 900.);
    for k in 0..24 * 5 * 6 {
        let (yaw, pitch, roll) = (k % 24 * 15, k / 24 % 5 * 40 - 80, k / 120 * 30);
        let turn = Mat4::from_rotation_z((roll as f32).to_radians())
            * Mat4::from_rotation_x((pitch as f32).to_radians())
            * Mat4::from_rotation_y((yaw as f32).to_radians());
        let (o, eye, vp) = camera(at, turn, size);
        let v = View::new(Kind::Main, vp, size, o, eye, 0.5).unwrap();
        assert!((v.gain / GAIN - 1.).abs() < 2e-3, "{}", v.gain);
        assert!(v.real.distance(at) < 1e-3);
    }
}
#[test]
fn main_and_mirror_have_their_own_eye_and_pixels() {
    let at = Vec3::new(500., 300., 900.);
    let size = [1536, 1081];
    let (o, eye, vp) = camera(at, Mat4::IDENTITY, size);
    let flip = vp * Mat4::from_translation(Vec3::Y * (-2. * o.y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
    let small = mirror_size(size);
    assert_eq!(small, [768, 541]);
    assert_eq!(mirror_size([2853, 2007]), [951, 669]);
    let main = View::new(Kind::Main, vp, size, o, eye, 0.5).unwrap();
    let mirror = View::new(Kind::Mirror, flip, small, o, eye, 1.).unwrap();
    assert_eq!(mirror.optical, Vec3::new(500., -300., 900.));
    assert!((main.gain / mirror.gain - 4.).abs() < 0.05);
    // Neither matrix passes for the other, nor for a camera that has moved.
    assert!(View::new(Kind::Mirror, vp, small, o, eye, 1.).is_none());
    assert!(View::new(Kind::Main, flip, size, o, eye, 0.5).is_none());
    assert!(View::new(Kind::Main, vp, size, o, eye + Vec3::X, 0.5).is_none());
    assert!(View::new(Kind::Main, vp * f32::NAN, size, o, eye, 0.5).is_none());
    assert!(View::new(Kind::Main, Mat4::orthographic_rh(-1., 1., -1., 1., 0.1, 10.), size, o, eye, 0.5).is_none());
}
/// A point may move by the allowed error in any direction, corners included.
#[test]
fn allowed_error_stays_below_the_tolerance() {
    let (at, size) = (Vec3::new(10., 900., 20.), [1536, 1081]);
    let (o, eye, vp) = camera(at, Mat4::from_rotation_z(0.6) * Mat4::from_rotation_y(0.4), size);
    let v = View::new(Kind::Main, vp, size, o, eye, 0.5).unwrap();
    let pixel = |p: DVec3| {
        let c = vp.as_dmat4() * (p - o.as_dvec3()).extend(1.);
        glam::DVec2::new(c.x / c.w * 768., c.y / c.w * 540.5)
    };
    let inverse = vp.inverse();
    let mut worst = 0f64;
    for (x, y) in [(0., 0.), (1., 0.), (0., 1.), (1., 1.), (-1., 1.), (0.7, -0.9)] {
        let ray = (inverse.project_point3(Vec3::new(x, y, 0.5)) - eye).normalize().as_dvec3();
        for d in [501f64, 3000.] {
            let p = at.as_dvec3() + ray * d;
            for k in 0..400 {
                let (a, z) = (f64::from(k) * 2.399_963, 1. - (f64::from(k) + 0.5) / 200.);
                let r = (1. - z * z).sqrt();
                let move_by = DVec3::new(a.cos() * r, a.sin() * r, z) * d / (f64::from(v.gain) + 1.);
                worst = worst.max(pixel(p + move_by).distance(pixel(p)));
            }
        }
    }
    assert!(worst <= 0.501 && worst > 0.45, "{worst}");
}

/// Runs over the city of this source tree, page by page.
#[cfg(not(feature = "survey143"))]
fn city(mut f: impl FnMut(u32, &crate::world::Mesh)) -> crate::world::Mesh {
    let mut base = crate::world::map_settlements(true, Default::default(), Some(127));
    let mut id = 0;
    crate::world::kovik::districts(&mut base, |m| {
        id += 1;
        if FacadeVertex::supports(&m) {
            f(id, &m);
        }
    });
    base
}
/// Writes pageNN.flat for every page that gains, and pages.csv for all.
/// Needs SKY259_D01P_OUT, an empty or new folder.
#[cfg(not(feature = "survey143"))]
#[test]
#[ignore = "offline, writes files"]
fn make_pages() {
    use std::{collections::HashMap, fmt::Write};
    let out = std::path::PathBuf::from(std::env::var_os("SKY259_D01P_OUT").expect("SKY259_D01P_OUT"));
    std::fs::create_dir_all(&out).unwrap();
    assert!(std::fs::read_dir(&out).unwrap().next().is_none(), "{out:?} is not empty");
    // Places that more than one page uses. Page 0 is the base mesh.
    let mut first = HashMap::<Place, u32>::new();
    let mut shared = HashSet::<Place>::new();
    let mut note = |id: u32, v: &[Vertex]| {
        for v in v {
            let p = place(v);
            if *first.entry(p).or_insert(id) != id {
                shared.insert(p);
            }
        }
    };
    let base = city(|id, m| note(id, &m.vertices));
    note(0, &base.vertices);
    drop((base, first));
    let mut csv = String::from("page,triangles,plain,patches1,saved1,saved2,saved3,cells,worst_m,seconds,result\n");
    city(|id, m| {
        let start = std::time::Instant::now();
        let p = build(&m.vertices, &m.indices, &m.scenery, &shared);
        let saved = |l: u32| -> usize {
            p.iter().filter(|p| p.level == l).map(|p| p.source.len() - p.corners.len() / 3).sum()
        };
        let plain = m.indices.chunks_exact(3).filter(|t| allowed(&key(&m.vertices[t[0] as usize]))).count();
        let (cells, worst, result) = match Flat::build(&m.vertices, &m.indices, &m.scenery, &p) {
            Ok((f, _)) => {
                let file = write(id, &m.vertices, &m.indices, &m.scenery, &p);
                assert_eq!(read(&file, id, &m.vertices, &m.indices, &m.scenery).as_ref(), Ok(&p));
                std::fs::write(out.join(format!("page{id:02}.flat")), file).unwrap();
                (f.cells.len(), f.cells.iter().map(|c| c.error[LEVELS - 1]).fold(0., f32::max), "written".to_string())
            }
            Err(e) => {
                // Only this may happen to what the builder makes.
                assert!(e.starts_with("not worth it"), "page {id}: {e}");
                (0, 0., "none".to_string())
            }
        };
        writeln!(
            csv, "{id},{},{plain},{},{},{},{},{cells},{worst:.4},{:.1},{result}",
            m.indices.len() / 3, p.iter().filter(|p| p.level == 0).count(),
            saved(0), saved(1), saved(2), start.elapsed().as_secs_f64(),
        ).unwrap();
        eprint!("{}", csv.lines().last().unwrap().to_string() + "\n");
    });
    std::fs::write(out.join("pages.csv"), csv).unwrap();
}
/// What the fixed points 01 and 02 would submit. Counts only, tiles outside
/// the picture included. Needs SKY259_D01P_DIR.
#[cfg(not(feature = "survey143"))]
#[test]
#[ignore = "offline, needs the files of make_pages"]
fn real_pages_choose() {
    let dir = std::path::PathBuf::from(std::env::var_os("SKY259_D01P_DIR").expect("SKY259_D01P_DIR"));
    let mut used = 0;
    city(|id, m| {
        let Ok(file) = std::fs::read(dir.join(format!("page{id:02}.flat"))) else { return };
        let p = read(&file, id, &m.vertices, &m.indices, &m.scenery).unwrap();
        let (f, _) = Flat::build(&m.vertices, &m.indices, &m.scenery, &p).unwrap();
        let mut w = Work::default();
        f.reserve(&mut w);
        for (name, at) in [("01", Vec3::new(304.84, 918.59, -5464.04)), ("02", Vec3::new(1683.43, 432.24, -2041.72))] {
            let below = at * Vec3::new(1., -1., 1.);
            for (kind, optical, gain) in [(Kind::Main, at, GAIN), (Kind::Mirror, below, GAIN / 4.)] {
                f.plan(&View { kind, real: at, optical, gain }, &mut w);
                let (mut old, mut new) = (0, 0);
                for (b, r) in &w.spans {
                    old += f.blocks[*b].fine.len() / 3;
                    new += w.runs[r.clone()].iter().map(|r| r.len() / 3).sum::<usize>();
                }
                used += w.spans.len();
                eprintln!("page {id} {name} {kind:?}: {} of {} tiles, {old} -> {new} triangles, {} draws", w.spans.len(), f.blocks.len(), w.runs.len());
            }
        }
    });
    eprintln!("{used} tiles used in all. None is a result, not a fault.");
}
