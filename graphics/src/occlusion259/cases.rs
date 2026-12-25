//! Counterexamples and fault injection for guard.rs (B03 diag4). Synthetic scenes only.
//! `false_cull` means: guard says hidden, the separate raster still sees a sample.
use super::guard::*;
use super::reference::{local, screen, Raster, Ray};

const EYE: V3 = [0., 100., 0.];
fn pose(eye: V3) -> Pose {
    Pose { eye, yaw: 0., pitch: 0., roll: 0., fov: 39., near: 0.55, size: [256, 176] }
}
fn thin(p: V3) -> [f32; 3] {
    p.map(|v| v as f32)
}
/// Upright wall between two points on the ground plan.
fn wall(a: [f64; 2], b: [f64; 2], y: [f64; 2]) -> [V3; 4] {
    [[a[0], y[0], a[1]], [b[0], y[0], b[1]], [b[0], y[1], b[1]], [a[0], y[1], a[1]]]
}
fn split(q: &[V3; 4]) -> [Tri; 2] {
    let q = q.map(thin);
    [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]
}
fn solid(lo: V3, hi: V3) -> Vec<Tri> {
    let p = |k: usize| -> [f32; 3] { std::array::from_fn(|a| (if k >> a & 1 == 0 { lo[a] } else { hi[a] }) as f32) };
    [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]]
        .iter()
        .flat_map(|f| [[p(f[0]), p(f[1]), p(f[2])], [p(f[0]), p(f[2]), p(f[3])]])
        .collect()
}
fn seen_by_raster(pose: Pose, drawn: &[Tri], lo: V3, hi: V3) -> bool {
    [[0., 0.], [0.25, -0.375], [-0.375, 0.125]].iter().any(|&shift| {
        let mut r = Raster::new(pose, shift);
        drawn.iter().for_each(|t| r.fill(t));
        solid(lo, hi).iter().any(|t| r.sees(t)[1] > 0)
    })
}
fn with_walls(pose: Pose, walls: &[[V3; 4]], fault: Fault) -> Depth {
    let mut d = Depth::new(View::new(&pose), fault);
    walls.iter().for_each(|w| d.face(&w.map(|p| wide(thin(p)))));
    d
}
fn drawn(walls: &[[V3; 4]]) -> Vec<Tri> {
    walls.iter().flat_map(split).collect()
}
/// The honest guard leaves the box alone, the fault hides it, and it is really visible.
fn caught(pose: Pose, walls: &[[V3; 4]], fault: Fault, lo: V3, hi: V3) {
    assert!(seen_by_raster(pose, &drawn(walls), lo, hi), "the scene does not show the box");
    assert_ne!(with_walls(pose, walls, Fault::None).test(lo, hi), Seen::Hidden, "false cull");
    assert_eq!(with_walls(pose, walls, fault).test(lo, hi), Seen::Hidden, "{fault:?} went unnoticed");
}

#[test]
fn a_real_wall_hides_what_is_behind_it() {
    let p = pose(EYE);
    let walls = [wall([-20., -50.], [20., -50.], [80., 120.])];
    let d = with_walls(p, &walls, Fault::None);
    let (lo, hi) = ([-5., 95., -205.], [5., 105., -195.]);
    assert_eq!(d.test(lo, hi), Seen::Hidden);
    assert!(!seen_by_raster(p, &drawn(&walls), lo, hi));
    // In front of it, inside it, and around the eye.
    assert_eq!(d.test([-1., 99., -40.], [1., 101., -38.]), Seen::Open);
    assert_eq!(d.test([-20., 80., -50.], [20., 120., -50.]), Seen::Open);
    assert_eq!(d.test([-5., 95., -205.], [5., 105., 1.]), Seen::Near);
    assert_eq!(d.test([-5., 95., 20.], [5., 105., 30.]), Seen::Outside);
}

#[test]
fn bounds_of_two_towers_are_not_a_wall() {
    let p = pose(EYE);
    let towers = [
        wall([-20., -50.], [-2., -50.], [80., 120.]),
        wall([2., -50.], [20., -50.], [80., 120.]),
    ];
    let (lo, hi) = ([-1., 99., -201.], [1., 101., -200.]);
    assert!(seen_by_raster(p, &drawn(&towers), lo, hi));
    assert_ne!(with_walls(p, &towers, Fault::None).test(lo, hi), Seen::Hidden);
    // The mistake: the front of the common bounding box as one opaque face.
    let bounds = [wall([-20., -50.], [20., -50.], [80., 120.])];
    assert_eq!(with_walls(p, &bounds, Fault::None).test(lo, hi), Seen::Hidden);
}

#[test]
fn partly_covered_cells_stay_open() {
    let walls = [wall([-20., -50.], [0., -50.], [80., 120.])];
    caught(pose(EYE), &walls, Fault::Outer, [2., 99., -201.], [4., 101., -200.]);
}

#[test]
fn a_slanted_wall_counts_from_its_far_side() {
    // From 20 m to 400 m deep over 200 pixels, with the box just in front of it.
    let walls = [wall([-7.874, -20.], [157.48, -400.], [60., 140.])];
    caught(pose(EYE), &walls, Fault::Nearest, [50.2, 99.5, -151.], [50.8, 100.5, -150.]);
}

#[test]
fn a_wall_cut_by_the_near_plane_hides_nothing() {
    let walls = [wall([-5., -0.3], [5., -0.3], [95., 105.])];
    caught(pose(EYE), &walls, Fault::NoNear, [-1., 99., -201.], [1., 101., -200.]);
    // One edge in front of the plane is not enough.
    let walls = [wall([-0.4, -0.3], [60., -50.], [60., 140.])];
    assert_eq!(with_walls(pose(EYE), &walls, Fault::None).filled(), 0);
}

#[test]
fn depth_of_an_earlier_camera_is_refused() {
    let walls = [wall([-20., -50.], [20., -50.], [80., 120.])];
    let now = pose([60., 100., 0.]);
    let (lo, hi) = ([-1., 99., -201.], [1., 101., -200.]);
    assert!(seen_by_raster(now, &drawn(&walls), lo, hi));
    assert_ne!(with_walls(now, &walls, Fault::None).test(lo, hi), Seen::Hidden);
    let mut stale = with_walls(pose(EYE), &walls, Fault::None);
    stale.view = View::new(&now);
    assert_eq!(stale.test(lo, hi), Seen::Hidden, "a stale depth went unnoticed");
}

fn plain(_: f32, z: f32) -> f32 {
    10. + 90. * (1. - (z + 512.).abs() / 64.).max(0.)
}
/// The same ridge with a gully one post wide.
fn gully(x: f32, z: f32) -> f32 {
    if x == 0. { 10. } else { plain(x, z) }
}
fn tile(j: usize, h: fn(f32, f32) -> f32) -> Vec<Tri> {
    let mut out = Vec::new();
    for n in 0..TILE {
        for k in 0..TILE {
            let p = |a: usize, b: usize| {
                let x = -512. + (k + a) as f32 * 16.;
                let z = -2048. + j as f32 * 1024. + (n + b) as f32 * 16.;
                [x, h(x, z), z]
            };
            out.push([p(0, 0), p(0, 1), p(1, 0)]);
            out.push([p(1, 0), p(0, 1), p(1, 1)]);
        }
    }
    out
}
fn ground(states: &[fn(f32, f32) -> f32]) -> Ground {
    let mut g = Ground::new([-512., -2048.], [1, 2], states.len() as u8);
    for &h in states {
        for j in 0..2 {
            g.add([0, j], tile(j, h).into_iter(), plain);
        }
    }
    assert_eq!(g.defects, 0);
    g
}
fn behind(g: &Ground, pose: Pose, fault: Fault, lo: V3, hi: V3) -> Seen {
    let mut d = Depth::new(View::new(&pose), fault);
    d.ground(g, 1500.);
    d.test(lo, hi)
}
fn land(h: fn(f32, f32) -> f32) -> Vec<Tri> {
    (0..2).flat_map(|j| tile(j, h)).collect()
}

#[test]
fn a_ridge_hides_the_valley_and_not_the_sky_above() {
    let p = pose([0., 60., -100.]);
    let g = ground(&[plain]);
    let (lo, hi) = ([-10., 12., -801.], [10., 30., -795.]);
    assert_eq!(behind(&g, p, Fault::None, lo, hi), Seen::Hidden);
    assert!(!seen_by_raster(p, &land(plain), lo, hi));
    let (lo, hi) = ([-10., 150., -801.], [10., 170., -795.]);
    assert_eq!(behind(&g, p, Fault::None, lo, hi), Seen::Open);
    assert!(seen_by_raster(p, &land(plain), lo, hi));
}

#[test]
fn a_gully_in_either_detail_level_keeps_the_view_open() {
    let p = pose([0., 60., -100.]);
    let (lo, hi) = ([-3., 28., -801.], [3., 32., -800.]);
    assert!(seen_by_raster(p, &land(gully), lo, hi));
    assert_ne!(behind(&ground(&[gully]), p, Fault::None, lo, hi), Seen::Hidden);
    assert_eq!(behind(&ground(&[gully]), p, Fault::Upper, lo, hi), Seen::Hidden, "Upper went unnoticed");
    // The far mesh alone would hide it while the near mesh is on screen.
    assert_eq!(behind(&ground(&[plain]), p, Fault::None, lo, hi), Seen::Hidden);
    assert_ne!(behind(&ground(&[plain, gully]), p, Fault::None, lo, hi), Seen::Hidden);
}

#[test]
fn incomplete_or_open_terrain_proves_nothing() {
    let p = pose([0., 60., -100.]);
    let (lo, hi) = ([-10., 12., -801.], [10., 30., -795.]);
    // Only one of two states is known.
    let mut g = Ground::new([-512., -2048.], [1, 2], 2);
    (0..2).for_each(|j| g.add([0, j], tile(j, plain).into_iter(), plain));
    assert_eq!(behind(&g, p, Fault::None, lo, hi), Seen::Open);
    // One triangle is missing from the ridge.
    let mut g = Ground::new([-512., -2048.], [1, 2], 1);
    g.add([0, 0], tile(0, plain).into_iter(), plain);
    g.add([0, 1], tile(1, plain).into_iter().filter(|t| t[0] != [0., 100., -512.]), plain);
    assert!(g.defects > 0);
    assert_eq!(behind(&g, p, Fault::None, lo, hi), Seen::Open);
    // A tile whose rim is off the shared posts can leave a crack.
    let mut g = Ground::new([-512., -2048.], [1, 2], 1);
    g.add([0, 1], tile(1, plain).into_iter(), |x, z| plain(x, z) + 0.01);
    assert!(g.defects > 0);
    // Eye closer to the ground than the near plane.
    let g = ground(&[plain]);
    let mut d = Depth::new(View::new(&pose([0., 10.4, -100.])), Fault::None);
    d.ground(&g, 1500.);
    assert_eq!(d.filled(), 0);
}

struct Dice(u64);
impl Dice {
    fn next(&mut self, lo: f64, hi: f64) -> f64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        lo + (hi - lo) * ((self.0 >> 33) as f64 / (1u64 << 31) as f64)
    }
}
fn any_pose(r: &mut Dice) -> Pose {
    Pose {
        eye: [r.next(-900., 900.), r.next(50., 900.), r.next(-900., 900.)],
        yaw: r.next(-180., 180.),
        pitch: r.next(-30., 80.),
        roll: r.next(-70., 70.),
        fov: r.next(30., 60.),
        near: 0.55,
        size: [256, 176],
    }
}

#[test]
fn both_projections_agree() {
    let mut r = Dice(7);
    for _ in 0..2000 {
        let p = any_pose(&mut r);
        let v = View::new(&p);
        let at = [r.next(0., 256.), r.next(0., 176.)];
        let w = r.next(1., 5000.);
        let q = along(p.eye, v.ray(at[0], at[1]), w);
        let (a, l) = (v.place(q), local(&p, q));
        let b = screen(&p, l);
        assert!((a[0] - at[0]).abs() < 1e-6 && (a[1] - at[1]).abs() < 1e-6 && (a[2] - w).abs() < 1e-6);
        assert!((b[0] - at[0]).abs() < 1e-6 && (b[1] - at[1]).abs() < 1e-6 && (l[2] - w).abs() < 1e-6);
    }
}

#[test]
fn random_walls_never_hide_a_visible_box() {
    let mut r = Dice(259);
    let mut hidden = 0;
    for _ in 0..200 {
        let p = any_pose(&mut r);
        let v = View::new(&p);
        let metre = |w: f64| w * 2. * v.tan[1] / v.size[1];
        let walls: Vec<[V3; 4]> = (0..6)
            .map(|_| {
                let w = r.next(5., 300.);
                let c = along(p.eye, v.ray(r.next(0., 256.), r.next(0., 176.)), w);
                let a = along([0.; 3], v.right, r.next(8., 90.) * metre(w));
                let a = along(a, v.fwd, r.next(-0.4, 0.4) * w);
                let b = along([0.; 3], v.up, r.next(8., 90.) * metre(w));
                let b = along(b, v.fwd, r.next(-0.4, 0.4) * w);
                let mut q = [(-1., -1.), (1., -1.), (1., 1.), (-1., 1.)].map(|(i, j)| along(along(c, a, i), b, j));
                // Not quite flat, like many real quads.
                q[2] = along(q[2], v.fwd, r.next(-0.02, 0.02) * w);
                q
            })
            .collect();
        let d = with_walls(p, &walls, Fault::None);
        let tris = drawn(&walls);
        for _ in 0..12 {
            let w = r.next(5., 900.);
            let c = along(p.eye, v.ray(r.next(0., 256.), r.next(0., 176.)), w);
            let h: V3 = std::array::from_fn(|_| r.next(0.3, 6.) * metre(w));
            let (lo, hi) = (sub(c, h), along(c, h, 1.));
            if d.test(lo, hi) != Seen::Hidden {
                continue;
            }
            hidden += 1;
            assert!(!seen_by_raster(p, &tris, lo, hi), "raster sees a hidden box, {p:?}");
            for t in solid(lo, hi) {
                for q in t {
                    if let Some(mut ray) = Ray::new(&p, wide(q)) {
                        tris.iter().for_each(|t| ray.meet(p.eye, t));
                        assert!(ray.blocked, "a ray reaches a hidden box, {p:?}");
                    }
                }
            }
        }
    }
    assert!(hidden > 0, "nothing was hidden, so nothing was checked");
    println!("{hidden} hidden boxes checked");
}
