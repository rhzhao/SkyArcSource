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
        generation: 7,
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
                        let v = src[(j.min(h - 1) * w + i.min(w - 1)) as usize];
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
fn all_levels_match_independent_pixel_minimum_over_real_samples() {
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
                        let expected = {
                            let mut m = 1_f32;
                            for py in y * n..((y + 1) * n).min(h) {
                                for px in x * n..((x + 1) * n).min(w) {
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
fn target_is_not_a_blocker_and_stale_tables_fail() {
    for k in [
        0., 1., 5., 6., 32., 33., 37., 49., 54., 58., 59., 60., 63., 64.,
    ] {
        assert!(target(3.5, k));
    }
    for k in [
        24.,
        28.,
        31.,
        39.5,
        46.,
        48.,
        50.,
        51.,
        52.,
        65.,
        67.,
        127.,
        f32::NAN,
    ] {
        assert!(!target(3.5, k));
    }
    for part in [4., 6., 35., 70., 87., 88.] {
        assert!(!target(part, 39.));
    }
    let mask = Targets219::build(8, 3 * 150, false, |i| i != 64 && i != 146);
    for start in 0..150 {
        for count in 1..=150 - start {
            let q = mask.query(8, 450, [4, 4], start * 3, count * 3, center().bounds);
            assert_eq!(
                q.opaque_static,
                !(start..start + count).any(|i| i == 64 || i == 146)
            );
            assert_eq!(q.generation, 8);
        }
    }
    for (gen, len, short, start, count) in [
        (0, 450, false, 0, 3),
        (7, 450, false, 0, 3),
        (8, 447, false, 0, 3),
        (8, 450, true, 3, 9),
        (8, 450, false, 1, 3),
        (8, 450, false, 0, 2),
        (8, 450, false, 3, 0),
        (8, 450, false, 447, 6),
        (8, 450, false, u32::MAX, 3),
    ] {
        let q = mask.query(
            gen,
            len,
            if short { [2, 2] } else { [4, 4] },
            start,
            count,
            center().bounds,
        );
        assert!(!q.opaque_static && q.generation == 0);
    }
    assert!(
        mask.query(8, 450, [2, 2], 6, 3, center().bounds)
            .opaque_static
    );
}

#[test]
fn layer_descriptor_blocks_cross_level_reads() {
    for size in [[1536, 1081], [2853, 2007], [1, 8192], [8192, 1], [1, 1]] {
        let l = Layout::new(size).unwrap();
        for (i, desc) in l.descriptors().iter().take(l.levels.len()).enumerate() {
            let [w, h, base, end] = *desc;
            assert_eq!(w, size[0].div_ceil(2 << i));
            assert_eq!(h, size[1].div_ceil(2 << i));
            assert_eq!(end, base + w * h);
            assert!(end <= l.words);
            if i + 1 < l.levels.len() {
                assert!(base + w * h < l.words); // R1 accepted (0,h), first texel of next level
                assert_eq!(l.levels[i + 1].offset, base + w * h);
            }
        }
    }
}

#[test]
fn last_partial_cell_with_real_hole_vetoes() {
    let l = Layout::new([37, 35]).unwrap();
    let mut z = vec![0.75; 37 * 35];
    let q = l.project(&VP, &[0.; 4], query([-0.27, -0.73, 0.15, 0.74, 0.30, 0.25]));
    assert!(q[6] > 0);
    assert_eq!(inspect(&l, &z, q), 0.75);
    let x = (((q[2] + 1) << q[6]) - 1).min(36);
    let y = (((q[3] + 1) << q[6]) - 1).min(34);
    assert!(x == 36 || y == 34);
    z[(y * 37 + x) as usize] = 0.;
    assert_eq!(inspect(&l, &z, q), 0.);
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

#[path = "soft219.rs"]
mod soft;
const RV: [f32; 16] = [
    1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 0., 1., 0., 0., 1., 0.,
];
fn retained() -> soft::Face {
    soft::Face {
        p: [[-1.9, -1.9, 2.], [1.5, -1.9, 2.], [-0.05, 1.9, 2.]],
        stamp: STAMP,
        generation: 4,
        submitted_opaque: true,
        material: None,
    }
}
fn slot(bounds: [f32; 6], faces: &[soft::Face]) -> soft::Slot<'_> {
    soft::Slot {
        stamp: STAMP,
        page_generation: 7,
        query: query(bounds),
        faces,
    }
}

#[test]
fn independent_sources_can_only_mark_later_slots() {
    let l = Layout::new([1536, 1081]).unwrap();
    let mut t = retained();
    t.p[1][0] = 0.85;
    t.p[2][0] = -0.25;
    let mut f = t;
    f.generation = 7;
    f.material = Some(33);
    for v in &mut f.p {
        v[0] = -v[0];
    }
    let run = |terrain: &[soft::Face], facade: &[soft::Face]| {
        soft::observe(
            &l,
            RV,
            [0.; 4],
            STAMP,
            4,
            terrain,
            &[
                slot([-1.5, -1.9, 2., 1.9, 1.9, 2.], facade),
                slot([-1.3, -0.12, 6., 1.3, 0.12, 6.], &[]),
                slot([-0.1, -0.1, 2., 0.1, 0.1, 2.], &[]),
                slot([-0.1, -0.1, 0.8, 0.1, 0.1, 2.], &[]),
            ],
        )
    };
    let m = run(&[t], &[f]).unwrap();
    assert_eq!(m.proposals, [false, true, false, false]);
    assert!(m.terrain_cells > 0 && m.facade_cells > 0 && !m.exhausted);
    assert_eq!(run(&[], &[f]).unwrap().proposals, [false; 4]);
    assert_eq!(run(&[t], &[]).unwrap().proposals, [false; 4]);
    let mut bad = f;
    bad.material = Some(32);
    assert_eq!(run(&[t], &[bad]).unwrap().proposals, [false; 4]);
    bad = f;
    bad.submitted_opaque = false;
    assert_eq!(run(&[t], &[bad]).unwrap().proposals, [false; 4]);
    bad = f;
    bad.stamp[2] += 1;
    assert!(run(&[t], &[bad]).is_none());
    bad = f;
    bad.generation = 8;
    assert!(run(&[t], &[bad]).is_none());
}

#[test]
fn soft_holes_stale_or_exhausted_sources_never_fill_gaps() {
    let l = Layout::new([2853, 2007]).unwrap();
    let run = |terrain: &[soft::Face]| {
        soft::observe(
            &l,
            RV,
            [0.; 4],
            STAMP,
            4,
            terrain,
            &[slot([-0.02, -0.02, 6., 0.02, 0.02, 6.], &[])],
        )
    };
    let mut t = retained();
    assert!(run(&[t]).unwrap().proposals[0]);
    t.p[1][0] = -0.01;
    let mut r = t;
    for p in &mut r.p {
        p[0] = -p[0];
    }
    assert!(!run(&[t, r]).unwrap().proposals[0]);
    t.p[1] = t.p[0];
    assert!(!run(&[t]).unwrap().proposals[0]);
    let mut stale = t;
    stale.generation += 1;
    assert!(run(&[stale]).is_none());
    let mut many = vec![t; 322];
    many.push(retained());
    let m = run(&many).unwrap();
    assert!(m.exhausted && !m.proposals[0] && m.cell_tests <= 35840);
    assert!(!run(&[]).unwrap().proposals[0]);
}

#[test]
fn odd_atlas02_page_has_full_rows_but_never_a_proposal() {
    let mask = Targets219::build(17, 59772, true, |_| panic!("fully vetoed page scanned"));
    let layout = Layout::new([1536, 1081]).unwrap();
    for first in [0, 6, 44313, 48639, 59769] {
        let q = mask.query(17, 59772, [2, 4], first, 3, center().bounds);
        assert_eq!(q.generation, 17);
        assert!(!q.opaque_static);
        let input = layout.project(&VP, &[0.; 4], q);
        assert_eq!(input, [0, 0, 0, 0, 0, 0, 0, 2]);
        let mut r = Row {
            stamp: STAMP,
            meta: [1, 0, 2, 0],
            z: [0.; 4],
        };
        assert!(validate(&r, &input, STAMP, 1));
        r.meta[1] = 1;
        assert!(!validate(&r, &input, STAMP, 1));
        for widths in [[2, 2], [4, 4], [4, 2], [0, 4]] {
            assert_eq!(
                mask.query(17, 59772, widths, first, 3, center().bounds)
                    .generation,
                0
            );
        }
    }
    assert_eq!(
        mask.query(18, 59772, [2, 4], 0, 3, center().bounds)
            .generation,
        0
    );
    let regular = Targets219::build(17, 59772, false, |_| true);
    assert!(!regular.widths_valid([2, 4]));
    assert!(
        regular
            .query(17, 59772, [4, 4], 44313, 3, center().bounds)
            .opaque_static
    );
}

#[test]
fn clipped_experiment_keeps_default_strict_and_rejects_near_or_large_error() {
    for size in [[1536, 1081], [2853, 2007]] {
        let l = Layout::new(size).unwrap();
        let q = slot([-0.1, -0.1, 5., 0.1, 0.1, 5.], &[]);
        let slots = [q];
        let mut t = retained();
        t.p = [[-8., -8., 2.], [8., -8., 2.], [0., 8., 2.]];
        let run = |t| soft::observe_clipped(&l, RV, [0.; 4], STAMP, 4, &[t], &slots).unwrap();
        assert!(
            !soft::observe(&l, RV, [0.; 4], STAMP, 4, &[t], &slots)
                .unwrap()
                .proposals[0]
        );
        assert!(run(t).proposals[0]);
        t.p.swap(0, 1);
        assert!(run(t).proposals[0]);
        for z in [1., 0.9, -2., f32::NAN] {
            let mut bad = t;
            bad.p[0][2] = z;
            assert_eq!(run(bad).terrain_cells, 0);
        }
        let mut bad = t;
        bad.p[0][0] = 65000.;
        assert_eq!(run(bad).terrain_cells, 0);
        let mut far = t;
        for p in &mut far.p {
            p[0] += 30.;
        }
        assert_eq!(run(far).terrain_cells, 0);
        let mut equal = t;
        for p in &mut equal.p {
            p[2] = 5.;
        }
        assert!(!run(equal).proposals[0]);
    }
}

#[test]
fn viewport_intersection_cannot_bridge_a_one_pixel_hole() {
    let layout = Layout::new([1536, 1081]).unwrap();
    let run = |t: &[soft::Face]| {
        soft::observe_clipped(
            &layout,
            RV,
            [0.; 4],
            STAMP,
            4,
            t,
            &[slot([-0.01, -0.01, 6., 0.01, 0.01, 6.], &[])],
        )
        .unwrap()
    };
    let mut left = retained();
    let half = 2. / 1536.;
    left.p = [[-half, -8., 2.], [-half, 8., 2.], [-8., 0., 2.]];
    let mut right = left;
    for p in &mut right.p {
        p[0] = -p[0];
    }
    let p = run(&[left, right]);
    assert!(p.terrain_cells > 0 && !p.proposals[0]);
    let mut across = left;
    across.p[0][0] = 0.75;
    across.p[1][0] = 0.75;
    assert!(run(&[across]).proposals[0]);
}

#[test]
fn missed_control_lane_never_looks_like_a_written_hole() {
    for n in 1..=13 {
        let run = |omitted| {
            let mut pair = [0.75, 0.];
            for level in 0..n {
                let mut tail = [-1.; 2];
                for i in 0..2 {
                    if omitted != Some((level, i)) && pair == [0.75, 0.] {
                        tail[i] = clean(pair[i]).min(0.875);
                    }
                }
                pair = tail;
            }
            pair == [0.75, 0.]
        };
        assert!(run(None));
        for level in 0..n {
            for i in 0..2 {
                assert!(!run(Some((level, i))));
            }
        }
    }
}

#[test]
fn positive_w_does_not_prove_reverse_z_near_clearance() {
    let l = Layout::new([256, 256]).unwrap();
    let mut vp = VP;
    vp[10] = 0.;
    vp[11] = -1.;
    vp[14] = 0.55;
    vp[15] = 0.;
    let project = |z| l.project(&vp, &[0.; 4], query([-0.05, -0.05, -1., 0.05, 0.05, z]));
    // All W positive. Crossing, touching, and one ULP inside still fail strict clearance.
    for z in [-0.4, -0.55, -f32::from_bits(0.55f32.to_bits() + 1)] {
        let q = project(z);
        assert_eq!((q[6], q[7]), (0, 3));
    }
    assert_ne!(project(-0.85)[6], 0);
}
