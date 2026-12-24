// Build directly with rustc --test. Independent full-resolution oracle and
// control cases for the CPU contract; this does not execute or emulate Metal.
#[path = "hiz_math.rs"]
mod math;
use math::*;
const VP: [f32; 16] = [
    1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.,
];
const STAMP: [u32; 4] = [9, 112, 1, 42];
fn query(b: [f32; 6]) -> Query {
    Query {
        bounds: b,
        opaque_static: true,
    }
}
fn center() -> Query {
    query([-0.12, -0.05, 0.15, 0.18, 0.08, 0.25])
}

fn clean(z: f32) -> f32 {
    if z > 0. && z <= 1. {
        z
    } else {
        0.
    }
}
fn reduce(l: &Layout, z: &[f32]) -> Vec<f32> {
    let [mut w, mut h] = l.size;
    let mut src = z.to_vec();
    let mut tree = Vec::new();
    for layer in &l.levels {
        assert_eq!(layer.offset as usize, tree.len());
        let mut next = Vec::new();
        for y in 0..layer.height {
            for x in 0..layer.width {
                let mut m = 1_f32;
                for j in 2 * y..2 * y + 2 {
                    for i in 2 * x..2 * x + 2 {
                        let v = if i < w && j < h {
                            src[(j * w + i) as usize]
                        } else {
                            0.
                        };
                        m = m.min(clean(v));
                    }
                }
                next.push(m);
            }
        }
        tree.extend_from_slice(&next);
        src = next;
        w = layer.width;
        h = layer.height;
    }
    assert_eq!(tree.len(), l.words as usize);
    tree
}
fn inspect(l: &Layout, z: &[f32], q: [u32; 8]) -> f32 {
    let tree = reduce(l, z);
    let [x, y, r, b, base, w, k, _] = q;
    assert!(k > 0 && r - x < 4 && b - y < 4);
    let mut found = 1_f32;
    for j in y..=b {
        for i in x..=r {
            found = found.min(tree[(base + j * w + i) as usize]);
        }
    }
    found
}

fn row(q: [u32; 8], blocker: f32, hidden: bool) -> Row {
    Row {
        stamp: STAMP,
        meta: [
            3,
            u32::from(hidden),
            if hidden {
                1
            } else if blocker == 0. {
                5
            } else {
                6
            },
            q[6],
        ],
        z: [
            f32::from_bits(q[7]),
            blocker,
            (blocker / 32768.).max(1e-9),
            0.,
        ],
    }
}

#[test]
fn all_levels_match_independent_pixel_minimum_and_clear_padding() {
    for w in 1..=31 {
        for h in 1..=27 {
            let l = Layout::new([w, h]).unwrap();
            let z: Vec<_> = (0..w * h)
                .map(|i| ((i * 97) % 389 + 1) as f32 / 390.)
                .collect();
            let a = reduce(&l, &z);
            for (j, level) in l.levels.iter().enumerate() {
                let n = 2_u32 << j;
                for y in 0..level.height {
                    for x in 0..level.width {
                        let expected = if (x + 1) * n > w || (y + 1) * n > h {
                            0.
                        } else {
                            let mut m = 1_f32;
                            for py in y * n..(y + 1) * n {
                                for px in x * n..(x + 1) * n {
                                    m = m.min(z[(py * w + px) as usize]);
                                }
                            }
                            m
                        };
                        assert_eq!(a[(level.offset + y * level.width + x) as usize], expected);
                    }
                }
            }
        }
    }
    for dim in [[1536, 1081], [2048, 1440], [2853, 2007], [1, 8192]] {
        let l = Layout::new(dim).unwrap();
        assert!(l
            .levels
            .last()
            .is_some_and(|l| l.width <= 4 && l.height <= 4));
    }
    for dim in [[0, 1], [1, 0], [8192, 8192], [u32::MAX, 0]] {
        assert!(Layout::new(dim).is_none());
    }
}

#[test]
fn every_covered_texel_can_veto_and_no_history_is_reused() {
    let l = Layout::new([65, 47]).unwrap();
    let q = l.project(&VP, &[0.; 4], center());
    let mut z = vec![0.75; 65 * 47];
    assert_eq!(inspect(&l, &z, q), 0.75);
    assert!(validate(&row(q, 0.75, true), &q, STAMP, 3));
    for y in (q[1] << q[6])..((q[3] + 1) << q[6]) {
        for x in (q[0] << q[6])..((q[2] + 1) << q[6]) {
            let i = (65 * y + x) as usize;
            z[i] = 0.;
            assert_eq!(inspect(&l, &z, q), 0.);
            z[i] = 0.75;
        }
    }
    for bad in [f32::NAN, f32::NEG_INFINITY, f32::INFINITY, 1.001, -1., 0.] {
        z[65 * 23 + 32] = bad;
        assert_eq!(inspect(&l, &z, q), 0.);
        assert!(validate(&row(q, 0., false), &q, STAMP, 3));
        assert!(!validate(&row(q, 0., true), &q, STAMP, 3));
    }
    z[65 * 23 + 32] = 0.875;
    assert_eq!(inspect(&l, &z, q), 0.75);
}

#[test]
fn ties_and_small_reverse_z_deltas_cannot_pass() {
    let l = Layout::new([256, 256]).unwrap();
    let q = l.project(&VP, &[0.; 4], center());
    let near = f32::from_bits(q[7]);
    assert!(near > 0.25);
    for z in [
        0.125,
        0.25,
        near,
        f32::from_bits(q[7] + 1),
        near + near / 32768.,
    ] {
        assert!(validate(&row(q, z, false), &q, STAMP, 3));
        assert!(!validate(&row(q, z, true), &q, STAMP, 3));
    }
    assert!(validate(&row(q, near + near / 16384., true), &q, STAMP, 3));
}

#[test]
fn stale_tail_or_corrupt_gpu_outputs_are_never_valid() {
    let q = Layout::new([65, 65])
        .unwrap()
        .project(&VP, &[0.; 4], center());
    let r = row(q, 0.875, true);
    assert!(validate(&r, &q, STAMP, 3));
    assert!(!validate(&Row::default(), &q, STAMP, 3));
    assert!(!validate(&r, &q, STAMP, 2));
    for i in 0..4 {
        let mut bad = r;
        bad.stamp[i] += 1;
        assert!(!validate(&bad, &q, STAMP, 3));
        bad = r;
        bad.z[i] = f32::NAN;
        assert!(!validate(&bad, &q, STAMP, 3));
        bad = r;
        bad.meta[i] += 1;
        assert!(!validate(&bad, &q, STAMP, 3));
    }
    let mut bad = r;
    bad.z[2] = 0.;
    assert!(!validate(&bad, &q, STAMP, 3));
    assert_eq!(CANDIDATE, 1);
    assert!(MAX_QUERIES < usize::MAX / 48);
}

#[test]
fn near_far_touch_behind_and_screen_edges_keep() {
    let l = Layout::new([256, 256]).unwrap();
    for (i, z) in [
        (5, 1.),
        (5, 1.1),
        (2, 0.),
        (2, -0.1),
        (0, -0.99),
        (4, 0.995),
        (3, 2.),
        (1, -1.),
    ] {
        let mut a = center();
        a.bounds[i] = z;
        assert_eq!(l.project(&VP, &[0.; 4], a)[6], 0);
    }
    let mut vp = VP;
    vp[15] = 0.;
    vp[11] = -1.;
    assert_eq!(l.project(&vp, &[0.; 4], center())[6], 0);
    vp[11] = 1.;
    vp[10] = 0.;
    vp[14] = 0.1;
    let crossing = query([-0.01, -0.01, -0.5, 0.01, 0.01, 1.]);
    assert_eq!(l.project(&vp, &[0.; 4], crossing)[6], 0);
    let mut f = center();
    f.opaque_static = false;
    assert_eq!(l.project(&VP, &[0.; 4], f)[6], 0);
    for bad in [f32::NAN, f32::INFINITY, 65536.] {
        let mut m = VP;
        m[1] = bad;
        let mut a = center();
        a.bounds[2] = bad;
        assert_eq!(l.project(&m, &[0.; 4], center())[6], 0);
        assert_eq!(l.project(&VP, &[bad; 4], center())[6], 0);
        assert_eq!(l.project(&VP, &[0.; 4], a)[6], 0);
    }
}

#[test]
fn opaque_allowlist_and_triangle_intervals() {
    for k in [33., 34., 35., 38., 45., 60., 64.] {
        assert!(solid(3.5, k));
    }
    for k in [
        0.,
        1.,
        31.,
        32.,
        37.,
        39.5,
        49.,
        51.,
        52.,
        54.,
        59.,
        63.,
        127.,
        f32::NAN,
    ] {
        assert!(!solid(3.5, k));
    }
    for part in [4., 6., 35., 70., 87., 88.] {
        assert!(!solid(part, 39.));
    }
    let mask = [true, true, false, true];
    assert!(trusted(&mask, 0, 6));
    assert!(trusted(&mask, 9, 3));
    for (start, n) in [
        (0, 9),
        (3, 9),
        (1, 3),
        (0, 2),
        (3, 0),
        (9, 6),
        (u32::MAX, 3),
    ] {
        assert!(!trusted(&mask, start, n));
    }
}

#[test]
fn rolled_camera_projection_encloses_interior_and_depth() {
    let l = Layout::new([1536, 1081]).unwrap();
    let o = [8192., -40., 12000., 0.];
    let mut accepted = 0;
    for i in 0..80 {
        let (s, c) = (i as f32 * 0.113).sin_cos();
        let vp = [
            c, s, 0., 0.02, -s, c, 0., -0.035, 0., 0., 0., 1., 0., 0., 0.1, 0.,
        ];
        let x = 2. * s;
        let a = query([
            o[0] + x,
            o[1] - 0.5,
            o[2] + 8.,
            o[0] + x + 0.8,
            o[1] + 0.75,
            o[2] + 21.,
        ]);
        let q = l.project(&vp, &o, a);
        assert!(q[6] > 0);
        for j in 0..125 {
            let pos: [f32; 3] = std::array::from_fn(|k| {
                let f = ((j / 5usize.pow(k as u32)) % 5) as f32 * 0.25;
                a.bounds[k] + (a.bounds[k + 3] - a.bounds[k]) * f - o[k]
            });
            let clip: [f32; 4] = std::array::from_fn(|r| {
                vp[r] * pos[0] + vp[r + 4] * pos[1] + vp[r + 8] * pos[2] + vp[r + 12]
            });
            let px = ((1. + clip[0] / clip[3]) * 768.) as u32;
            let py = ((1. - clip[1] / clip[3]) * 540.5) as u32;
            assert!((q[0]..=q[2]).contains(&(px >> q[6])));
            assert!((q[1]..=q[3]).contains(&(py >> q[6])));
            assert!(clip[2] / clip[3] < f32::from_bits(q[7]));
            accepted += 1;
        }
    }
    assert_eq!(accepted, 10000);
}
