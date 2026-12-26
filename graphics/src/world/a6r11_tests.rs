use super::*;
fn build(f: &[Face], base: &[Face], cfg: &Config) -> Far {
    super::build(f, f.len(), base, cfg)
}
type V = [f32; 3];
fn rect(o: V, t: V, u: [f32; 2], y: [f32; 2], d: f32, rgb: [f32; 3], k: f32) -> [Face; 2] {
    // Outward normal is (-t.z,0,t.x) for a horizontal unit tangent t.
    let n = [-t[2], 0., t[0]];
    let at = |a: f32, b: f32| {
        [
            o[0] + t[0] * a + n[0] * d,
            o[1] + b,
            o[2] + t[2] * a + n[2] * d,
        ]
    };
    let p = [
        at(u[0], y[0]),
        at(u[1], y[0]),
        at(u[1], y[1]),
        at(u[0], y[1]),
    ];
    [[0, 1, 2], [0, 2, 3]].map(|i| Face {
        p: i.map(|j| p[j]),
        rgb,
        k,
        bent: false,
    })
}
const O: V = [2450., 23., -4016.];
const T: V = [1., 0., 0.];
/// 8 x 6 punched bays, pitch 2.5 x 3.4, pane 1.4 x 2, plus fine sills.
fn punched(t: V) -> Vec<Face> {
    let mut v = vec![];
    v.extend(rect(
        O,
        t,
        [0., 20.],
        [0., 20.4],
        0.1,
        [0.3, 0.28, 0.25],
        39.,
    ));
    for j in 0..6 {
        for i in 0..8 {
            let (x, y) = (i as f32 * 2.5 + 0.55, j as f32 * 3.4 + 0.7);
            v.extend(rect(
                O,
                t,
                [x, x + 1.4],
                [y, y + 2.],
                0.15,
                [0.03, 0.08, 0.1],
                32.25,
            ));
            for s in 0..4 {
                let a = x + s as f32 * 0.35;
                v.extend(rect(
                    O,
                    t,
                    [a, a + 0.35],
                    [y - 0.1, y],
                    0.3,
                    [0.5, 0.5, 0.5],
                    33.,
                ));
            }
        }
    }
    v
}
fn shell(d: f32) -> [Face; 2] {
    rect(O, T, [0., 20.], [0., 20.4], d, [0.76, 0.78, 0.76], 2.25)
}
fn extent(q: &Quad) -> [f32; 2] {
    let d = |a: V, b: V| (a[0] - b[0]).hypot(a[2] - b[2]).hypot(a[1] - b[1]);
    [d(q.p[0], q.p[1]), d(q.p[1], q.p[2])]
}
fn glass(f: &Far) -> Vec<&Quad> {
    f.quads
        .iter()
        .filter(|q| class(q.k) == Class::Glass)
        .collect()
}

#[test]
fn grouping_keeps_glass_area_and_does_not_touch_colour_classes() {
    for t in [T, [0.6, 0., 0.8], [-1., 0., 0.]] {
        let src = punched(t);
        let far = build(&src, &[], &Config::cells(5., 3.4));
        assert!(
            far.kept.is_empty() && far.triangles() < src.len() / 3,
            "{}",
            far.triangles()
        );
        let s = far.stats;
        assert!((s.glass_src - 134.4).abs() < 4., "{s:?}");
        assert!((s.glass_out / s.glass_src - 1.).abs() < 0.02, "{s:?}");
        for q in &far.quads {
            let n = normal(&[q.p[0], q.p[1], q.p[2]]).unwrap().0;
            assert!(n[0] * -t[2] as f64 + n[2] * t[0] as f64 > 0.999);
            if class(q.k) == Class::Glass {
                assert!(q.k == 32.25 && (q.rgb[0] - 0.03).abs() < 1e-5);
            } else {
                assert!(q.rgb[0] > 0.29 && q.rgb[0] < 0.36);
            }
        }
    }
}
#[test]
fn ribbons_and_fins_keep_their_direction() {
    let mut a = rect(O, T, [0., 24.], [0., 24.], 0., [0.4; 3], 39.).to_vec();
    let mut b = a.clone();
    for i in 0..6 {
        let x = i as f32 * 4.;
        for j in 0..12 {
            let c = j as f32 * 2.;
            a.extend(rect(
                O,
                T,
                [c, c + 2.],
                [x + 1., x + 3.],
                0.1,
                [0.03; 3],
                32.,
            ));
            b.extend(rect(
                O,
                T,
                [x + 1., x + 3.],
                [c, c + 2.],
                0.1,
                [0.03; 3],
                32.,
            ));
        }
    }
    for (src, axis) in [(a, 0), (b, 1)] {
        let far = build(&src, &[], &Config::cells(4., 4.));
        for q in glass(&far) {
            let e = extent(q);
            assert!(e[axis] > 3. * e[1 - axis], "{e:?}");
        }
        assert!(!glass(&far).is_empty());
    }
}
#[test]
fn equal_bays_make_equal_groups_without_beating() {
    let mut cfg = Config::cells(2., 3.);
    cfg.gain = 9.;
    let far = build(&punched(T), &[], &cfg);
    let g = glass(&far);
    assert_eq!(g.len(), 48);
    for q in g {
        let e = extent(q);
        assert!(
            (e[0] - 1.4).abs() < 0.35 && (e[1] - 2.).abs() < 0.35,
            "{e:?}"
        );
    }
}
#[test]
fn steps_and_holes_are_never_paved_over() {
    // An L-shaped front: nothing may appear in the missing quarter.
    let mut src = vec![];
    for i in 0..20 {
        for j in 0..20 {
            if i < 10 || j < 10 {
                let (x, y) = (i as f32, j as f32);
                src.extend(rect(O, T, [x, x + 1.], [y, y + 1.], 0., [0.3; 3], 39.));
            }
        }
    }
    let far = build(&src, &[], &Config::cells(7., 7.));
    assert!(!far.quads.is_empty() && far.kept.is_empty());
    for q in &far.quads {
        assert!(q.p[1][0] - O[0] < 10.45 || q.p[2][1] - O[1] < 10.45);
    }
    assert!((far.stats.cover_out / far.stats.cover_src - 1.).abs() < 0.08);
}
#[test]
fn a_shell_in_front_blocks_and_a_shell_behind_does_not() {
    let src = punched(T);
    let cfg = Config::cells(5., 3.4);
    assert!(!build(&src, &shell(-0.2), &cfg).quads.is_empty());
    let hidden = build(&src, &shell(0.6), &cfg);
    assert!(hidden.quads.is_empty() && hidden.stats.cover_src == 0.);
}
#[test]
fn cheap_or_procedural_walls_fall_back_to_source() {
    let plain = rect(O, T, [0., 20.], [0., 20.], 0., [0.3; 3], 39.);
    let far = build(&plain, &[], &Config::cells(5., 3.4));
    assert_eq!(
        (far.quads.len(), far.kept.len(), far.stats.kept_walls),
        (0, 2, 1)
    );
    let mut src = punched(T);
    let at = src.len() as u32;
    src.extend(rect(O, T, [20., 26.], [0., 9.], 0.1, [0.6; 3], 3.));
    let far = build(&src, &[], &Config::cells(5., 3.4));
    assert!(far.kept.contains(&at) && far.kept.contains(&(at + 1)));
}
#[test]
fn separate_buildings_on_one_plane_stay_separate() {
    let mut src = punched(T);
    let mut other = punched(T);
    for f in &mut other {
        for p in &mut f.p {
            p[0] += 40.;
        }
    }
    src.extend(other);
    let far = build(&src, &[], &Config::cells(12., 12.));
    assert_eq!(far.stats.walls, 2);
    for q in &far.quads {
        let x = [q.p[0][0] - O[0], q.p[1][0] - O[0]];
        assert!(x[1] <= 20.01 || x[0] >= 39.99, "{x:?}");
    }
}
#[test]
fn degenerate_and_nonfinite_input_is_dropped_not_propagated() {
    let mut src = punched(T);
    src.push(Face {
        p: [[1.; 3]; 3],
        rgb: [1.; 3],
        k: 39.,
        bent: false,
    });
    src.push(Face {
        p: [[f32::NAN; 3], O, T],
        rgb: [1.; 3],
        k: 39.,
        bent: false,
    });
    let far = build(&src, &[], &Config::cells(5., 3.4));
    assert_eq!(far.stats.omitted_tris, 2);
    assert!(
        far.quads
            .iter()
            .flat_map(|q| q.p)
            .flatten()
            .all(f32::is_finite)
    );
    assert!(build(&[], &[], &Config::cells(5., 3.)).quads.is_empty());
}
#[test]
fn output_ignores_input_order_of_unequal_faces_and_is_repeatable() {
    let src = punched(T);
    let cfg = Config::cells(5., 3.4);
    let (a, b) = (build(&src, &[], &cfg), build(&src, &[], &cfg));
    assert_eq!(a.quads.len(), b.quads.len());
    assert!(
        a.quads
            .iter()
            .zip(&b.quads)
            .all(|(x, y)| x.p == y.p && x.rgb == y.rgb)
    );
}
#[test]
fn railings_do_not_become_walls_and_hidden_faces_are_not_kept() {
    let mut rail = vec![];
    for i in 0..40 {
        let x = i as f32 * 0.5;
        rail.extend(rect(O, T, [x, x + 0.45], [0., 1.2], 0., [0.5; 3], 0.));
    }
    let far = build(&rail, &[], &Config::cells(5., 3.4));
    assert!(far.triangles() == 0 && far.stats.minor > 0.);
    // A panel directly in front hides the first one from the fallback.
    let mut two = rect(O, T, [0., 9.], [0., 9.], 0., [0.3; 3], 39.).to_vec();
    two.extend(rect(O, T, [0., 9.], [0., 9.], 0.2, [0.3; 3], 39.));
    assert_eq!(build(&two, &[], &Config::cells(5., 3.4)).kept, [2, 3]);
}
/// Punched windows with sashes, but no finish of their own.
fn sparse() -> Vec<Face> {
    punched(T).into_iter().skip(2).collect()
}
#[test]
fn windows_on_a_wall_that_stays_need_no_backing() {
    let src = sparse();
    let far = build(&src, &shell(-0.1), &Config::cells(5., 3.4));
    assert!(!far.quads.is_empty() && far.kept.is_empty());
    assert!(far.quads.iter().all(|q| class(q.k) == Class::Glass));
    assert!((far.stats.glass_out / far.stats.glass_src - 1.).abs() < 0.02);
    assert!(far.stats.trimmed > 0. && far.triangles() < src.len() / 6);
    // Without that wall the panes would float. Never take the same path.
    let bare = build(&src, &[], &Config::cells(5., 3.4));
    assert!(bare.stats.trimmed == 0.);
    // A real finish must stay, even when some wall shows through its joints.
    let clad = build(&punched(T), &shell(-0.1), &Config::cells(5., 3.4));
    assert!(clad.stats.trimmed == 0. && clad.quads.iter().any(|q| q.k == 39.));
}
#[test]
fn a_pane_that_fills_its_cell_survives_rounding() {
    // Found on the real city: min 10.500000000000002, max 10.499999999999998.
    for w in 1..60usize {
        for h in 1..60usize {
            for miss in 0..3usize {
                let n = (w * h).saturating_sub(miss).max(1);
                let r = [7., 3., 7. + w as f64, 3. + h as f64];
                let q = fit([r[0] * n as f64, r[3] * n as f64], n, h, n as f64, r);
                assert!(((q[2] - q[0]) * (q[3] - q[1]) - n as f64).abs() < 1e-6 * n as f64);
                assert!((0..2).all(|i| q[i] >= r[i] - 1e-9 && q[i + 2] <= r[i + 2] + 1e-9));
            }
        }
    }
}
#[test]
fn storeys_lower_than_the_cell_limit_would_merge_unevenly() {
    // Seen on a surveyed house: 2.9 m storeys. 3.3 m cells pair some of them.
    let mut src = vec![];
    for j in 0..4 {
        for i in 0..6 {
            let (x, y) = (i as f32 * 2., j as f32 * 2.9 + 0.7);
            src.extend(rect(
                O,
                T,
                [x + 0.4, x + 1.6],
                [y, y + 1.4],
                0.1,
                [0.03, 0.08, 0.1],
                32.25,
            ));
            for s in 0..3 {
                let a = x + 0.4 + s as f32 * 0.4;
                src.extend(rect(O, T, [a, a + 0.4], [y - 0.1, y], 0.2, [0.5; 3], 33.));
            }
        }
    }
    let wall = rect(O, T, [0., 12.], [0., 11.6], 0., [0.5; 3], 0.);
    let tall = |v: f32| {
        let far = build(&src, &wall, &Config::cells(4., v));
        assert!(!glass(&far).is_empty());
        glass(&far).iter().map(|q| extent(q)[1]).fold(0., f32::max)
    };
    assert!(tall(2.4) < 1.7);
    assert!(tall(3.3) > 2.);
}
#[test]
fn normal_bins_cover_the_joining_tolerance_across_the_wrap() {
    for i in 0..7200 {
        let a = (i as f64 * 0.05).to_radians();
        for d in [-2.5f64, 0., 2.5] {
            let b = a + d.to_radians();
            assert!(around(bin([a.sin(), a.cos()])).contains(&bin([b.sin(), b.cos()])));
        }
    }
}
#[test]
fn a_leaning_seed_does_not_take_its_neighbours_with_it() {
    // Eleven degrees off vertical over 12 m leaves the 0.9 m slab.
    let mut src = punched(T);
    let (a, b, c) = (
        [2450., 23., -4015.9],
        [2490., 23., -4015.9],
        [2450., 35., -4018.2],
    );
    src.push(Face {
        p: [a, b, c],
        rgb: [0.3; 3],
        k: 39.,
        bent: false,
    });
    let far = build(&src, &[], &Config::cells(5., 2.4));
    assert!(far.kept.contains(&(src.len() as u32 - 1)));
    assert!(
        far.stats.glass_out > 130. && far.stats.minor == 0.,
        "{:?}",
        far.stats
    );
}
#[test]
fn bay_jambs_are_kept_so_the_pale_wall_stays_covered() {
    // Surveyed bay at (2453, -4016): 0.84 m splayed jambs, 23 m tall, over a
    // white permanent wall. A 1 m width limit used to drop them.
    let jamb = |w: f32, h: f32| rect(O, T, [0., w], [0., h], 0.3, [0.5, 0.43, 0.32], 0.);
    let run = |f: [Face; 2]| build(&f, &shell(-0.1), &Config::cells(5.4, 2.4)).kept;
    assert_eq!(run(jamb(0.84, 11.6)), [0, 1]);
    assert!(run(jamb(0.84, 3.)).is_empty());
    assert!(run(jamb(0.4, 12.)).is_empty());
}

// ---- second round: counterexamples reported by OT, AN1, AN2 and AT ----
fn x(q: &Quad) -> [f32; 2] {
    [
        q.p.iter().map(|p| p[0]).fold(f32::MAX, f32::min),
        q.p.iter().map(|p| p[0]).fold(f32::MIN, f32::max),
    ]
}
fn y(q: &Quad) -> [f32; 2] {
    [q.p[0][1], q.p[2][1]]
}
const Z: V = [0.; 3];
const CLEAR: V = [0.03, 0.08, 0.1];
const STONE: V = [0.35, 0.33, 0.3];
/// Is this point of the z = const wall covered by the result?
fn covers(f: &Far, src: &[Face], u: f32, v: f32) -> bool {
    let quad = f
        .quads
        .iter()
        .any(|q| x(q)[0] < u && x(q)[1] > u && y(q)[0] < v && y(q)[1] > v);
    quad || f.kept.iter().any(|&i| {
        let p = src[i as usize].p;
        let e = |a: V, b: V| (b[0] - a[0]) * (v - a[1]) - (b[1] - a[1]) * (u - a[0]);
        let s = [e(p[0], p[1]), e(p[1], p[2]), e(p[2], p[0])];
        s.iter().all(|v| *v >= 0.) || s.iter().all(|v| *v <= 0.)
    })
}
fn split_panes(w: f32, gap: f32) -> Vec<Face> {
    let mut v = rect(
        Z,
        T,
        [0., 0.5 * (w - gap)],
        [0., 4.],
        0.,
        [0.05, 0.06, 0.1],
        32.,
    )
    .to_vec();
    v.extend(rect(
        Z,
        T,
        [0.5 * (w + gap), w],
        [0., 4.],
        0.,
        [0.05, 0.06, 0.1],
        32.,
    ));
    v
}
#[test]
fn ot_open_air_between_two_panes_stays_open() {
    for (w, gap, group) in [
        (10., 1., 10.8),
        (5., 0.6, 5.4),
        (1.6, 0.16, 1.6),
        (9., 0.4, 10.8),
    ] {
        for gain in [0.8, 9.] {
            let src = split_panes(w, gap);
            let mut cfg = Config::cells(group, 2.4);
            cfg.gain = gain;
            let far = build(&src, &[], &cfg);
            assert!(!covers(&far, &src, w / 2., 1.7), "{w} {gap} {gain}");
            assert!(
                covers(&far, &src, w * 0.2, 1.7) && covers(&far, &src, w * 0.8, 1.7),
                "{w} {gap} {gain}: {:?}",
                far.quads
            );
            let s = far.stats;
            assert!(
                (s.glass_out / s.glass_src - 1.).abs() < 0.06,
                "{w} {gap}: {s:?}"
            );
        }
    }
}
#[test]
fn ot_authored_windows_are_kept_at_any_size_and_angle() {
    for (w, h) in [(1., 3.), (0.5, 12.), (1., 6.), (0.3, 0.3)] {
        for k in [1., 3., 5., 54., 57., 60.] {
            assert_eq!(
                build(
                    &rect(Z, T, [0., w], [0., h], 0., CLEAR, k),
                    &[],
                    &Config::cells(5.4, 2.4)
                )
                .kept,
                [0, 1]
            );
        }
    }
    let roof = Face {
        p: [[0.; 3], [2., 0., 0.], [0., 0., 2.]],
        rgb: STONE,
        k: 3.,
        bent: false,
    };
    assert_eq!(build(&[roof], &[], &Config::cells(5.4, 2.4)).kept, [0]);
}
#[test]
fn an1_warm_and_dark_k37_never_average() {
    // Tints of the real packet; every share, side by side in one group.
    let tints = [0.032, 0.053, 0.082, 0.151];
    for lit in 0..=10 {
        let mut src = rect(Z, T, [0., 10.], [0., 4.8], 0., STONE, 39.).to_vec();
        for i in 0..10 {
            let r = if i < lit { tints[3] } else { tints[i % 3] };
            for j in 0..2 {
                src.extend(rect(
                    Z,
                    T,
                    [i as f32 + 0.05, i as f32 + 0.95],
                    [j as f32 * 2.4 + 0.2, j as f32 * 2.4 + 2.2],
                    0.1,
                    [r, 0.1, 0.1],
                    37.25,
                ));
            }
        }
        let mut cfg = Config::cells(10., 4.8);
        cfg.gain = 9.;
        let far = build(&src, &[], &cfg);
        for q in glass(&far) {
            assert_eq!(q.k, 37.25);
            // smoothstep(.103,.131) is 0 or 1 for every pane, as in the source.
            assert!(
                q.rgb[0] < 0.0821 || (q.rgb[0] - 0.151).abs() < 1e-5,
                "{lit}: {:?}",
                q.rgb
            );
        }
        let s = far.stats;
        assert!(
            (s.lit_out - s.lit_src).abs() < 0.03 * s.glass_src
                && (s.glass_out / s.glass_src - 1.).abs() < 0.03,
            "{lit}: {s:?}"
        );
        assert_eq!(s.lit_src > 0., lit > 0);
    }
}
#[test]
fn an2_material_number_and_tint_come_from_the_same_glass() {
    let mut src = vec![];
    for i in 0..10 {
        let (k, r) = if i < 4 {
            (37., 0.03)
        } else if i < 7 {
            (49., 0.151)
        } else {
            (32.25, 0.151)
        };
        src.extend(rect(
            Z,
            T,
            [i as f32 * 0.54, i as f32 * 0.54 + 0.54],
            [0., 2.4],
            0.05,
            [r, 0.1, 0.1],
            k,
        ));
    }
    let mut cfg = Config::cells(5.4, 2.4);
    cfg.gain = 9.;
    let far = build(&src, &[], &cfg);
    let mut seen: Vec<_> = glass(&far)
        .iter()
        .map(|q| (q.k, (q.rgb[0] * 1000.).round() as i32))
        .collect();
    seen.sort_by(|a, b| a.partial_cmp(b).unwrap());
    assert_eq!(seen, [(32.25, 151), (37., 30), (49., 151)]);
    // Louvres are a finish. 1.5 m2 panels used to be dropped as trim.
    let mut fins = vec![];
    for i in 0..20 {
        fins.extend(rect(
            Z,
            T,
            [(i % 10) as f32 * 1.5, (i % 10) as f32 * 1.5 + 1.5],
            [(i / 10) as f32 * 2., (i / 10) as f32 * 2. + 2.],
            0.,
            [0.4; 3],
            42.,
        ));
    }
    let far = build(&fins, &[], &Config::cells(5.4, 2.4));
    assert!((far.stats.cover_out / far.stats.cover_src - 1.).abs() < 0.03);
    assert!(
        far.quads
            .iter()
            .all(|q| q.k == 0. && (q.rgb[0] - 0.312).abs() < 1e-3)
    );
}
#[test]
fn an2_a_stepped_front_is_not_buried_in_the_permanent_wall() {
    let mut src = rect(Z, T, [0., 20.], [0., 15.], 0., STONE, 39.).to_vec();
    src.extend(rect(Z, T, [0., 20.], [15., 25.], 0.55, STONE, 39.));
    for i in 0..8 {
        for j in 0..6 {
            let (a, b, d) = (
                i as f32 * 2.5 + 0.5,
                if j < 4 { 0.7 } else { 2.1 } + j as f32 * 3.4,
                if j < 4 { 0.05 } else { 0.6 },
            );
            src.extend(rect(Z, T, [a, a + 1.4], [b, b + 1.8], d, CLEAR, 32.25));
        }
    }
    let mut base = rect(Z, T, [0., 20.], [0., 15.], -0.1, [0.75; 3], 2.25).to_vec();
    base.extend(rect(Z, T, [0., 20.], [15., 25.], 0.45, [0.75; 3], 2.25));
    let mut cfg = Config::cells(5.4, 2.4);
    cfg.gain = 9.;
    let far = build(&src, &base, &cfg);
    assert!(far.kept.is_empty() && !far.quads.is_empty());
    for q in &far.quads {
        let z = q.p[0][2];
        assert!(
            if y(q)[1] > 15.3 {
                (0.48..0.65).contains(&z)
            } else {
                (-0.05..0.1).contains(&z)
            },
            "{:?} {z}",
            y(q)
        );
    }
}
#[test]
fn an2_at_open_notch_beside_a_permanent_wall_is_not_paved() {
    // AT: public wide setting, unchanged gain. AN2: shell outside the outline.
    let mut src = vec![];
    for i in 0..20 {
        let a = i as f32 * 0.5;
        src.extend(rect(Z, T, [a, a + 0.5], [2.4, 4.8], 0., STONE, 39.));
        if i < 12 {
            src.extend(rect(Z, T, [a, a + 0.5], [0., 1.2], 0., STONE, 39.));
        }
        if i < 6 {
            src.extend(rect(Z, T, [a, a + 0.5], [1.2, 2.4], 0., STONE, 39.));
        }
    }
    for base in [
        vec![],
        rect(Z, T, [6., 9.], [0., 2.4], 0.4, STONE, 2.25).to_vec(),
    ] {
        let far = build(&src, &base, &Config::cells(10.8, 2.4));
        assert!(!covers(&far, &src, 4.5, 1.8));
        assert!(
            covers(&far, &src, 1., 1.8)
                && covers(&far, &src, 4.5, 0.6)
                && covers(&far, &src, 8., 3.6)
        );
    }
    let mut src = vec![];
    for i in 0..12 {
        src.extend(rect(
            Z,
            T,
            [i as f32 * 0.5, i as f32 * 0.5 + 0.5],
            [0., 2.2],
            0.,
            STONE,
            39.,
        ));
    }
    for j in 0..8 {
        src.extend(rect(
            Z,
            T,
            [0., 2.8],
            [2.2 + j as f32 * 0.325, 2.525 + j as f32 * 0.325],
            0.,
            STONE,
            39.,
        ));
    }
    for i in 0..17 {
        src.extend(rect(
            Z,
            T,
            [7.4 + i as f32 * 0.5, 7.9 + i as f32 * 0.5],
            [0., 4.8],
            0.,
            STONE,
            39.,
        ));
    }
    src.extend(rect(Z, T, [8., 15.4], [0.6, 4.2], 0.05, CLEAR, 32.25));
    let far = build(
        &src,
        &rect(Z, T, [6., 7.4], [0., 4.8], 0.4, STONE, 2.25),
        &Config::cells(7.4, 4.8),
    );
    assert!(!covers(&far, &src, 4.4, 3.5) && covers(&far, &src, 1.4, 3.5));
}
#[test]
fn an2_small_tiles_do_not_empty_a_wall() {
    let mut src = vec![];
    for i in 0..33 {
        for j in 0..12 {
            src.extend(rect(
                Z,
                T,
                [i as f32 * 0.6, i as f32 * 0.6 + 0.6],
                [j as f32 * 0.8, j as f32 * 0.8 + 0.8],
                0.,
                [0.35; 3],
                39.,
            ));
        }
    }
    let far = build(&src, &[], &Config::cells(5.4, 2.4));
    assert!(
        far.triangles() > 0
            && far.triangles() < 60
            && (far.stats.cover_out / 190.08 - 1.).abs() < 0.03,
        "{:?}",
        far.stats
    );
    let mut mix = vec![];
    for i in 0..4 {
        let a = i as f32 * 3.;
        mix.extend(rect(Z, T, [a, a + 1.5], [0., 2.], 0.05, CLEAR, 32.25));
        for s in 0..3 {
            let b = a + 1.5 + s as f32 * 0.5;
            mix.extend(rect(Z, T, [b, b + 0.5], [0., 1.1], 0., STONE, 39.));
        }
    }
    let mut cfg = Config::cells(5.4, 2.4);
    cfg.gain = 0.01;
    let s = build(&mix, &[], &cfg).stats;
    assert!(
        s.cover_out >= (cfg.cover as f64 - 0.005) * s.cover_src,
        "{s:?}"
    );
}
#[test]
fn an2_a_broad_pier_stays_between_its_windows() {
    let mut src = vec![];
    for i in 0..9 {
        src.extend(rect(
            Z,
            T,
            [i as f32 * 0.6, i as f32 * 0.6 + 0.6],
            [0., 2.4],
            0.,
            STONE,
            39.,
        ));
    }
    for a in [0.3, 3.7] {
        src.extend(rect(Z, T, [a, a + 1.4], [0.3, 2.1], 0.05, CLEAR, 32.25));
    }
    let far = build(&src, &[], &Config::cells(5.4, 2.4));
    let g = glass(&far);
    assert_eq!(g.len(), 2);
    assert!(g.iter().all(|q| x(q)[1] < 1.9 || x(q)[0] > 3.5));
    // 14 % notch: the glass may not grow into it.
    let mut cut = vec![];
    for i in 0..20 {
        let a = i as f32 * 0.5;
        cut.extend(rect(
            Z,
            T,
            [a, a + 0.5],
            [0., if a >= 7.2 { 2. } else { 4. }],
            0.,
            STONE,
            39.,
        ));
    }
    cut.extend(rect(Z, T, [0.5, 6.5], [0.5, 3.5], 0.05, CLEAR, 32.25));
    let mut cfg = Config::cells(10., 4.);
    cfg.gain = 9.;
    let far = build(&cut, &[], &cfg);
    assert!(
        (far.stats.glass_out / far.stats.glass_src - 1.).abs() < 0.03,
        "{:?}",
        far.stats
    );
    assert!(!covers(&far, &cut, 8.6, 3.));
}
#[test]
fn an2_at_corners_stay_closed_and_round_bays_stay() {
    let mut src = vec![];
    for (t, d) in [(T, -0.45), ([0., 0., -1.], -0.15)] {
        for i in 0..20 {
            src.extend(rect(
                Z,
                t,
                [i as f32, i as f32 + 1.],
                [0., 12.],
                if i < 6 { 0. } else { d },
                STONE,
                39.,
            ));
        }
    }
    let far = build(&src, &[], &Config::cells(5.4, 2.4));
    let corner = |axis: usize| {
        far.quads
            .iter()
            .flat_map(|q| q.p)
            .chain(far.kept.iter().flat_map(|&i| src[i as usize].p))
            .any(|p| p[axis].abs() < 0.05 && p[2 - axis].abs() < 0.05)
    };
    assert!(corner(0) && corner(2));
    let mut bay = vec![];
    for i in 0..16 {
        let at = |i: usize| {
            let a = i as f32 * std::f32::consts::TAU / 16.;
            [3. * a.cos(), 3. * a.sin()]
        };
        let ([a, b], [c, d]) = (at(i), at(i + 1));
        let p = [[a, 0., b], [c, 0., d], [c, 3., d], [a, 3., b]];
        for t in [[0, 1, 2], [0, 2, 3]] {
            bay.push(Face {
                p: t.map(|i| p[i]),
                rgb: CLEAR,
                k: 32.25,
                bent: false,
            });
        }
    }
    assert_eq!(build(&bay, &[], &Config::cells(5.4, 2.4)).triangles(), 32);
}
#[test]
fn an1_a_wall_across_a_tile_border_gets_one_layout() {
    // 40 m of stepped bays across x = 448. Each tile knows the other's part.
    let o = [430.3, 20., 5.];
    let mut all = vec![];
    for i in 0..16 {
        for j in 0..6 {
            let (a, b) = (i as f32 * 2.5, j as f32 * 3.4);
            all.extend(rect(o, T, [a, a + 2.5], [b, b + 3.4], 0.1, STONE, 39.));
            all.extend(rect(
                o,
                T,
                [a + 0.5, a + 1.9],
                [b + 0.7, b + 2.7],
                0.15,
                CLEAR,
                32.25,
            ));
        }
    }
    // One side holds a larger, slightly deeper face that used to lead alone.
    all.extend(rect(o, T, [32., 40.], [20.4, 26.], 0.02, STONE, 39.));
    let (l, r): (Vec<Face>, Vec<Face>) = all.iter().partition(|f| f.p[0][0] < 448.);
    let mut cfg = Config::cells(5.4, 2.4);
    cfg.gain = 9.;
    let side = |own: &Vec<Face>, other: &Vec<Face>, joined: bool| {
        let mut f = own.clone();
        if joined {
            f.extend(context(own, other, 448.));
        }
        super::build(&f, own.len(), &[], &cfg)
    };
    let whole = build(&all, &[], &cfg);
    let area = |f: &Far| f.stats.cover_out;
    let (a, b) = (side(&l, &r, true), side(&r, &l, true));
    assert!((area(&a) + area(&b) - area(&whole)).abs() < 0.03 * area(&whole));
    let depth = |f: &Far, k: f32| {
        f.quads
            .iter()
            .filter(|q| q.k == k && y(q)[1] < 40.)
            .map(|q| q.p[0][2])
            .collect::<Vec<_>>()
    };
    for k in [39., 32.25] {
        let (p, q) = (depth(&a, k), depth(&b, k));
        assert!(
            !p.is_empty() && !q.is_empty() && p.iter().chain(&q).all(|z| (z - p[0]).abs() < 1e-3),
            "{p:?} {q:?}"
        );
    }
    // No tile reaches over the other's share.
    let overlap = |a: &Far, b: &Far| {
        let area = |k: fn(f32) -> bool| {
            let pairs = a
                .quads
                .iter()
                .filter(move |q| k(q.k))
                .flat_map(|p| b.quads.iter().filter(move |q| k(q.k)).map(move |q| (p, q)));
            pairs
                .map(|(p, q)| {
                    (x(p)[1].min(x(q)[1]) - x(p)[0].max(x(q)[0])).max(0.)
                        * (y(p)[1].min(y(q)[1]) - y(p)[0].max(y(q)[0])).max(0.)
                })
                .sum::<f32>()
        };
        area(|k| class(k) == Class::Glass) + area(|k| class(k) != Class::Glass)
    };
    let edge = |f: &Far, i: usize| {
        f.quads.iter().map(|q| x(q)[i]).fold(
            if i == 0 { f32::MAX } else { f32::MIN },
            if i == 0 { f32::min } else { f32::max },
        )
    };
    let last = 450.3; // the source panel that starts before 448 ends here
    assert!(
        edge(&a, 1) <= last + 0.01 && edge(&b, 0) >= last - 2.01 && overlap(&a, &b) < 0.5,
        "{} {}",
        edge(&a, 1),
        edge(&b, 0)
    );
}
#[test]
fn full_keeps_roofs_and_small_walls_that_grouping_leaves_out() {
    let mut src = punched(T);
    let roof = src.len() as u32;
    for k in [0., 30.] {
        src.push(Face {
            p: [[0., 9., 0.], [0., 9., 4.], [4., 9., 0.]],
            rgb: STONE,
            k,
            bent: false,
        });
    }
    let mut cfg = Config::cells(5.4, 2.4);
    assert!(!build(&src, &[], &cfg).kept.contains(&roof));
    cfg.extra = 2.;
    let kept = build(&src, &[], &cfg).kept;
    assert!(kept.contains(&roof) && !kept.contains(&(roof + 1)));
}
#[test]
fn ot_curved_glass_with_its_own_normals_is_not_flattened() {
    let mut src = punched(T);
    assert!(!build(&src, &[], &Config::cells(5.4, 2.4)).quads.is_empty());
    for f in src.iter_mut().filter(|f| class(f.k) == Class::Glass) {
        f.bent = true;
    }
    let far = build(&src, &[], &Config::cells(5.4, 2.4));
    assert!(far.quads.is_empty());
    assert_eq!(
        far.kept.iter().filter(|&&i| src[i as usize].bent).count(),
        96
    );
}
#[test]
fn verbatim_quads_keep_both_halves() {
    // Frames around broad panels: each frame half shows a different number of
    // samples, and the share limit used to stop between the two.
    let mut src = vec![];
    for i in 0..4 {
        for j in 0..3 {
            let (a, b) = (i as f32 * 6., j as f32 * 5.);
            src.extend(rect(O, T, [a, a + 6.], [b, b + 5.], 0., STONE, 39.));
            src.extend(rect(
                O,
                T,
                [a + 1., a + 4.6],
                [b + 1., b + 3.7],
                0.1,
                CLEAR,
                32.25,
            ));
            for s in 0..5 {
                src.extend(rect(
                    O,
                    T,
                    [a, a + 5.9 - s as f32 * 0.7],
                    [b + 4. + s as f32 * 0.13, b + 4.13 + s as f32 * 0.13],
                    0.05,
                    [0.4; 3],
                    33.,
                ));
            }
        }
    }
    let other = halves(&src);
    assert!((0..src.len()).all(|i| other[i] as usize == i ^ 1));
    for cover in [0.5, 0.8, 0.9, 0.95, 0.99] {
        let mut cfg = Config::cells(5.4, 2.4);
        (cfg.gain, cfg.cover) = (0., cover);
        let kept = build(&src, &[], &cfg).kept;
        assert!(
            kept.len() > 24 && kept.iter().all(|i| kept.contains(&(i ^ 1))),
            "{cover}: {kept:?}"
        );
    }
}

// ---- third round: OT2, AN3, AN4. ----
/// Tiles of `w` x `h` over an area, so that a group is worth it.
fn tiles(
    u: [f32; 2],
    y: [f32; 2],
    w: f32,
    h: f32,
    d: f32,
    paint: impl Fn(usize, usize) -> (V, f32),
) -> Vec<Face> {
    let count = |r: [f32; 2], s: f32| ((r[1] - r[0]) / s).round() as usize;
    let mut v = vec![];
    for j in 0..count(y, h) {
        for i in 0..count(u, w) {
            let (a, b) = (u[0] + i as f32 * w, y[0] + j as f32 * h);
            let (rgb, k) = paint(i, j);
            v.extend(rect(O, T, [a, a + w], [b, b + h], d, rgb, k));
        }
    }
    v
}
fn cells() -> Config {
    Config::cells(5.4, 2.4)
}
fn area(q: &Quad) -> f32 {
    let e = extent(q);
    e[0] * e[1]
}
#[test]
fn an4_a_bay_of_glass_alone_does_not_pull_the_wall_out() {
    // AN4's CE-4a: stone at 0, glass at 0.55 m, shell 0.45 m behind the glass.
    let mut own = tiles([0., 10.8], [0., 1.35], 0.6, 0.45, 0., |_, _| {
        ([0.35, 0.34, 0.32], 39.)
    });
    own.extend(tiles([0., 10.8], [1.35, 2.4], 0.6, 1.05, 0.55, |_, _| {
        ([0.04, 0.07, 0.09], 32.25)
    }));
    let mut base = rect(O, T, [0., 10.8], [0., 1.35], -0.05, [0.5; 3], 2.25).to_vec();
    base.extend(rect(O, T, [0., 10.8], [1.35, 2.4], 0.45, [0.5; 3], 2.25));
    let depth = |q: &Quad| q.p[0][2] - O[2];
    let new = build(&own, &base, &cells());
    let stone: Vec<_> = new.quads.iter().filter(|q| q.k == 39.).collect();
    assert!(!stone.is_empty() && stone.iter().all(|q| depth(q).abs() < 0.02));
    // The glass still stands in front of its own wall.
    // Only the row of samples on the edge may go with the stone.
    let sum = |deep: bool| {
        glass(&new)
            .iter()
            .filter(|q| !deep || depth(q) > 0.45)
            .map(|q| area(q))
            .sum::<f32>()
    };
    assert!(
        sum(true) > 0.94 * sum(false) && (sum(false) / 11.34 - 1.).abs() < 0.06,
        "{} {}",
        sum(true),
        sum(false)
    );
}
#[test]
fn an3_panes_with_another_night_stay_apart() {
    for other in [32.25, 63.] {
        let own = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0.1, |i, _| {
            ([0.04, 0.07, 0.09], if i % 9 < 5 { 32. } else { other })
        });
        let share = |f: &Far, k: f32| {
            glass(f)
                .iter()
                .filter(|q| q.k == k)
                .map(|q| area(q))
                .sum::<f32>()
                / glass(f).iter().map(|q| area(q)).sum::<f32>()
        };
        let new = build(&own, &[], &cells());
        assert!(new.kept.is_empty());
        assert!(
            (share(&new, other) - 4. / 9.).abs() < 0.04,
            "{other}: {}",
            share(&new, other)
        );
    }
}
#[test]
fn ot2_a_small_lit_window_is_neither_lost_nor_spread() {
    // One lit pane of 0.2 m2 in each 13 m2 of dark glass: under 2 percent.
    let own = tiles([0., 10.8], [0., 7.2], 0.45, 0.45, 0.1, |i, j| {
        (
            if (i % 12, j % 5) == (4, 2) {
                [0.151, 0.1, 0.06]
            } else {
                [0.04, 0.07, 0.09]
            },
            37.25,
        )
    });
    let new = build(&own, &[], &cells());
    assert!(new.kept.is_empty());
    assert!(
        (new.stats.lit_out / new.stats.lit_src - 1.).abs() < 0.1,
        "{:?}",
        new.stats
    );
    assert!(
        glass(&new)
            .iter()
            .all(|q| q.rgb[0] == 0.151 || q.rgb[0] < 0.05)
    );
}
#[test]
fn ot2_one_curved_pane_keeps_the_wall() {
    let mut own = tiles([0., 10.8], [0., 7.2], 0.45, 0.45, 0.1, |_, _| {
        ([0.04, 0.07, 0.09], 32.25)
    });
    own[100].bent = true;
    own[101].bent = true;
    let new = build(&own, &[], &cells());
    assert!(new.quads.is_empty() && new.kept.len() == own.len());
}
#[test]
fn an4_joined_walls_do_not_drift_in_colour() {
    // Every group is a little under the tolerance away from the mean so far.
    let (mut shade, mut sum) = ([0.2f32; 12], 0.2f32);
    for i in 1..12 {
        shade[i] = sum / i as f32 + 0.055;
        sum += shade[i];
    }
    let own = tiles([0., 64.8], [0., 2.4], 0.6, 0.6, 0.1, |i, _| {
        ([shade[i / 9]; 3], 39.)
    });
    // Largest error of any group against the rectangle that now covers it.
    let worst = |f: &Far| {
        (0..12)
            .map(|i| {
                let at = O[0] + i as f32 * 5.4 + 2.7;
                let q = f
                    .quads
                    .iter()
                    .find(|q| x(q)[0].min(x(q)[1]) < at && x(q)[0].max(x(q)[1]) > at)
                    .unwrap();
                (q.rgb[0] - shade[i]).abs()
            })
            .fold(0f32, f32::max)
    };
    let new = build(&own, &[], &cells());
    assert!(worst(&new) < 0.08, "{}", worst(&new));
}

// ---- fourth round: OT3, AN5, AN6. check_reviews.sh runs them on the old rounds. ----
const WALL: (V, f32) = ([0.4, 0.38, 0.35], 39.);
const DARK: (V, f32) = ([0.05, 0.08, 0.11], 32.);
fn deep(q: &Quad) -> f32 {
    q.p[0][2] - O[2]
}
/// Every source face of `own` is kept; nothing is grouped.
fn complete(f: &Far, own: &[Face]) -> bool {
    f.quads.is_empty() && f.kept == (0..own.len() as u32).collect::<Vec<_>>()
}
#[test]
fn ot3_a_curved_wall_keeps_its_curved_faces_and_all_the_rest() {
    let last = |mut v: Vec<Face>, n: usize| {
        let from = v.len() - n;
        v[from..].iter_mut().for_each(|f| f.bent = true);
        v
    };
    // OT3's own wall: the curved quad is the last of 216 equal ones.
    let plain = last(tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL), 2);
    // Half of a quad only; masonry; a wall that is mostly glass.
    let half = last(
        plain.iter().map(|f| Face { bent: false, ..*f }).collect(),
        1,
    );
    let brick = last(
        tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |i, j| {
            if (i, j) == (17, 11) {
                ([0.3; 3], 0.)
            } else {
                WALL
            }
        }),
        2,
    );
    let mixed = last(
        tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |i, j| {
            if (i, j) == (17, 11) { WALL } else { DARK }
        }),
        2,
    );
    for own in [&plain, &half, &brick, &mixed] {
        for cfg in [cells(), cells().full()] {
            assert!(complete(&build(own, &[], &cfg), own));
        }
    }
    // Too thin to meet any sample: 3 cm proud of the wall, 2 cm wide.
    let mut own = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    own.extend(
        rect(O, T, [3.01, 3.03], [2.02, 2.1], 0.03, [0.3; 3], 0.).map(|f| Face { bent: true, ..f }),
    );
    assert!(complete(&build(&own, &[], &cells()), &own));
    // The same thing behind the wall is not a reason.
    let behind = own.len() - 2;
    for f in &mut own[behind..] {
        f.p.iter_mut().for_each(|p| p[2] -= 0.2);
    }
    assert!(!build(&own, &[], &cells()).quads.is_empty());
}
#[test]
fn ot3_both_tiles_of_a_curved_wall_decide_alike() {
    let own = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    let mut all = own.clone();
    let mut next = tiles([10.8, 16.2], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    next[7].bent = true;
    all.extend(next);
    assert!(complete(
        &super::build(&all, own.len(), &[], &cells()),
        &own
    ));
}
#[test]
fn ot3_unmerged_shows_the_same_walls_as_their_source() {
    let c = cells();
    let apart = Config {
        form: Form::Source,
        ..c
    };
    let own = punched(T);
    let (a, b) = (
        build(&own, &shell(-0.3), &c),
        build(&own, &shell(-0.3), &apart),
    );
    assert!(!a.quads.is_empty() && b.quads.is_empty());
    // Whatever both keep is the same; only the rectangles changed.
    assert!(a.kept.iter().all(|i| b.kept.contains(i)));
    assert!((b.stats.cover_out / b.stats.cover_src - 1.).abs() < 1e-9);
    assert!(b.stats.lit_out == b.stats.lit_src && b.stats.glass_out == b.stats.glass_src);
    // Hidden faces stay out, so occlusion is not a second variable.
    let mut more = own.clone();
    more.extend(rect(O, T, [2., 3.], [2., 3.], -0.6, [0.3; 3], 39.));
    let b = build(&more, &shell(-0.3), &apart);
    assert!(b.kept.iter().all(|&i| (i as usize) < own.len()));
    // A wall that is not grouped anyway comes out identical.
    let mut curved = own.clone();
    curved[0].bent = true;
    let [a, b] = [c, apart].map(|c| build(&curved, &shell(-0.3), &c));
    assert!(a.quads.is_empty() && a.kept == b.kept);
}
/// A 5.4 x 2.4 m wall with a strip of glass, 2.4 x 0.2 m, 0.55 m in front of
/// it and the permanent wall right behind the strip: too small for a step.
fn strip(wall: (V, f32), glass: (V, f32)) -> (Vec<Face>, Vec<Face>) {
    let mut own = tiles([0., 5.4], [0., 2.2], 0.9, 0.55, 0., |_, _| wall);
    own.extend(tiles([0., 2.4], [2.2, 2.4], 0.8, 0.2, 0.55, |_, _| glass));
    own.extend(tiles([2.4, 5.4], [2.2, 2.4], 1., 0.2, 0., |_, _| wall));
    let base = rect(O, T, [0., 2.4], [2.2, 2.4], 0.45, [0.3; 3], 2.25);
    (own, base.to_vec())
}
#[test]
fn an5_an6_no_pane_is_buried_and_no_wall_is_pulled_to_it() {
    let warm = ([0.151, 0.12, 0.09], 37.);
    for (wall, glass) in [(DARK, DARK), (WALL, warm), (WALL, DARK)] {
        let (own, base) = strip(wall, glass);
        let new = build(&own, &base, &cells());
        // Either 0.53 m off the wall or 0.41 m behind the shell.
        let low = |f: &Far| {
            f.quads
                .iter()
                .filter(|q| y(q)[0] - O[1] < 1.)
                .map(deep)
                .fold(0f32, f32::max)
        };
        let sunk = |f: &Far| {
            f.quads.iter().any(|q| {
                y(q)[0] - O[1] > 2.1
                    && x(q)[0].min(x(q)[1]) < O[0] + 1.
                    && deep(q) < 0.45
                    && q.k == glass.1
            })
        };
        assert!(low(&new) < 0.05 && !sunk(&new));
        // The strip is there, in front of the shell, as a group or as itself.
        let seen = new
            .quads
            .iter()
            .filter(|q| q.k == glass.1 && deep(q) > 0.45)
            .map(area)
            .sum::<f32>();
        assert!(
            !new.kept.is_empty() || (seen / 0.48 - 1.).abs() < 0.25,
            "{seen}"
        );
        assert!((new.stats.lit_out - new.stats.lit_src).abs() < 0.05);
    }
}
/// Area of `k` that is drawn and not covered by the permanent rectangle
/// `at`..`end`, whose depth is `shell`. Point by point, from what is emitted.
fn visible(f: &Far, own: &[Face], k: f32, at: [f32; 2], end: [f32; 2], shell: f32) -> f32 {
    let kept = f
        .kept
        .iter()
        .map(|&i| &own[i as usize])
        .filter(|f| f.k == k);
    let kept = kept.map(|f| {
        let e = |i: usize| [f.p[i][0] - f.p[0][0], f.p[i][1] - f.p[0][1]];
        (e(1)[0] * e(2)[1] - e(1)[1] * e(2)[0]).abs() * 0.5
    });
    let quads = f.quads.iter().filter(|q| q.k == k).map(|q| {
        let (a, b) = (x(q), y(q));
        let r = [
            a[0].min(a[1]) - O[0],
            b[0] - O[1],
            a[0].max(a[1]) - O[0],
            b[1] - O[1],
        ];
        let cut = |i: usize| (r[i + 2].min(end[i]) - r[i].max(at[i])).max(0.);
        area(q) - if deep(q) > shell { 0. } else { cut(0) * cut(1) }
    });
    kept.sum::<f32>() + quads.sum::<f32>()
}
#[test]
fn an6_bays_of_any_size_stay_in_front_of_the_permanent_wall() {
    // A lit bay over dark glass and over stone, in every position in its cell,
    // and with 0 to 24 samples of the wall inside it: the range where the step
    // rule has no say.
    let mut groups = 0;
    for (i, w) in [0.4f32, 0.8, 1.6, 3.2, 5.4].into_iter().enumerate() {
        for h in [0.2f32, 0.4, 1., 2.4] {
            for wall in [DARK, WALL] {
                for sill in [0f32, 0.2, 0.4] {
                    if sill * 2. > w || sill * 2. > h {
                        continue;
                    }
                    let at = [0.7 + i as f32 * 0.9, 0.9 + i as f32 * 0.3];
                    let end = [at[0] + w, at[1] + h];
                    let mut own = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| wall);
                    let lamp = ([0.151, 0.1, 0.06], 37.);
                    let mut bay = |a: [f32; 2], b: [f32; 2]| {
                        if b[0] - a[0] > 1e-3 && b[1] - a[1] > 1e-3 {
                            own.extend(rect(
                                O,
                                T,
                                [a[0], b[0]],
                                [a[1], b[1]],
                                0.55,
                                lamp.0,
                                lamp.1,
                            ));
                        }
                    };
                    // Its lower left corner is open down to the wall.
                    bay([at[0] + sill, at[1]], [end[0], at[1] + sill]);
                    bay([at[0], at[1] + sill], end);
                    let mut base = rect(
                        O,
                        T,
                        [at[0] + sill, end[0]],
                        [at[1], end[1]],
                        0.45,
                        [0.3; 3],
                        2.25,
                    )
                    .to_vec();
                    if sill > 0. {
                        base.extend(rect(
                            O,
                            T,
                            [at[0], at[0] + sill],
                            [at[1] + sill, end[1]],
                            0.45,
                            [0.3; 3],
                            2.25,
                        ));
                    }
                    let want = w * h - sill * sill;
                    let f = build(&own, &base, &cells());
                    let share = visible(&f, &own, 37., at, end, 0.45) / want;
                    groups += f.quads.len();
                    // One sample, and half a sample along its outline.
                    let slack = 0.04 + 0.1 * 2. * (w + h);
                    assert!(
                        (share - 1.) * want > -slack.min(want * 0.75),
                        "{w} x {h}, sill {sill}: {share}"
                    );
                }
            }
        }
    }
    assert!(groups > 100, "{groups}");
}
#[test]
fn glass_in_front_of_no_wall_keeps_its_own_place() {
    // A glazed bay without frames beside a stone wall; nothing behind it.
    let mut own = tiles([0., 10.8], [0., 2.4], 0.6, 0.6, 0., |_, _| WALL);
    own.extend(tiles([0., 10.8], [2.4, 4.8], 0.6, 0.6, 0.6, |_, _| DARK));
    let f = build(&own, &[], &cells());
    assert!(f.quads.iter().any(|q| q.k == 32.));
    assert!(
        f.quads
            .iter()
            .all(|q| q.k == 39. || (deep(q) - 0.6).abs() < 0.05)
    );
    // In a frame, 0.2 m back, it moves to the frame as before.
    let own = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |i, _| {
        if i % 3 == 0 { WALL } else { DARK }
    });
    let f = build(&own, &[], &cells());
    assert!(f.quads.iter().all(|q| deep(q).abs() < 0.05));
}
#[test]
fn an5_an6_half_lit_panes_are_a_class_of_their_own() {
    let shade = |r: f32| ([r, 0.09, 0.08], 37.);
    // A narrow half lit pane beside dark glass, then half of a wall of 37.
    for (n, other) in [
        (1, DARK),
        (1, shade(0.07)),
        (12, shade(0.07)),
        (12, shade(0.151)),
    ] {
        let own = tiles([0., 5.4], [0., 7.2], 0.2, 0.6, 0., |i, _| {
            if i < n { shade(0.116) } else { other }
        });
        let new = build(&own, &[], &cells());
        let have = |f: &Far| {
            f.quads
                .iter()
                .filter(|q| q.rgb[0] == 0.116)
                .map(area)
                .sum::<f32>()
        };
        assert!(
            (have(&new) / (n as f32 * 0.2 * 7.2) - 1.).abs() < 0.05,
            "{n} {}",
            have(&new)
        );
    }
    // The limits are the shader's: dark up to .103, fully lit from .131.
    let bin = |r| tint(&rect(O, T, [0., 1.], [0., 1.], 0., [r; 3], 37.)[0]);
    assert_eq!(
        [0.07, 0.103, 0.104, 0.13, 0.131, 0.151].map(bin),
        [2, 2, 6, 6, 0, 0]
    );
}
#[test]
fn an5_panes_with_and_without_mullions_stay_apart() {
    for (a, b) in [(37., 32.), (32., 37.)] {
        let own = tiles([0., 5.4], [0., 2.4], 0.2, 0.6, 0., |i, _| {
            ([0.08, 0.09, 0.1], if i < 26 { a } else { b })
        });
        let new = build(&own, &[], &cells());
        let have = |f: &Far| f.quads.iter().filter(|q| q.k == b).map(area).sum::<f32>();
        assert!((have(&new) / 0.48 - 1.).abs() < 0.05);
    }
}
#[test]
fn an5_joined_walls_do_not_drift_in_depth() {
    let mut own = vec![];
    for i in 0..8 {
        let u = i as f32 * 5.4;
        own.extend(tiles(
            [u, u + 5.4],
            [0., 2.4],
            0.9,
            0.6,
            i as f32 * 0.04,
            |_, _| WALL,
        ));
    }
    let worst = |f: &Far| {
        (0..8)
            .map(|i| {
                let at = O[0] + i as f32 * 5.4 + 2.7;
                let q = f
                    .quads
                    .iter()
                    .find(|q| x(q)[0].min(x(q)[1]) < at && x(q)[0].max(x(q)[1]) > at);
                (deep(q.unwrap()) - i as f32 * 0.04).abs()
            })
            .fold(0f32, f32::max)
    };
    let new = build(&own, &[], &cells());
    assert!(worst(&new) < 0.081, "{}", worst(&new));
}

// ---- fifth round: AN7. ----
#[test]
fn an7_only_a_normal_that_agrees_at_every_corner_may_go() {
    let p = rect(O, T, [0., 1.], [0., 1.], 0., [0.4; 3], 39.)[0].p;
    let (out, mark, paint) = ([0., 0., 1.], [0.6, -0.8, 0.], [[0.4, 0.4, 0.4, 39.]; 3]);
    let tilt = |deg: f32| [deg.to_radians().sin(), 0., deg.to_radians().cos()];
    for same in [out, mark, tilt(0.9), [0., 0., 3.]] {
        assert!(!uneven(&p, [same; 3], paint), "{same:?}");
    }
    // The shader turns only the marker to the viewer: a face that is reversed
    // as a whole is as different as one corner.
    for bad in [
        [0., 0., -1.],
        [0.; 3],
        [f32::NAN, 0., 1.],
        [f32::INFINITY, 0., 1.],
        [0., 0., f32::INFINITY],
        [0., 0., f32::NEG_INFINITY],
        tilt(1.1),
        tilt(-30.),
    ] {
        assert!(uneven(&p, [bad; 3], paint), "{bad:?}");
        for i in 0..3 {
            for rest in [out, mark] {
                let mut n = [rest; 3];
                n[i] = bad;
                assert!(uneven(&p, n, paint), "{bad:?} {i}");
            }
        }
    }
    for i in 0..3 {
        let mut n = [out; 3];
        n[i] = mark;
        assert!(uneven(&p, n, paint));
        for c in 0..4 {
            let mut other = paint;
            other[i][c] += 0.01;
            assert!(uneven(&p, [out; 3], other));
        }
    }
}
#[test]
fn an7_a_curved_half_counts_when_only_the_other_is_seen() {
    let wall = |u: [f32; 2]| tiles(u, [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    let (mut own, next) = (wall([0., 10.8]), wall([10.8, 21.6]));
    own[1].bent = true;
    // Hidden by a veneer of this tile, then by the permanent wall.
    for permanent in [false, true] {
        let mut cover = own[1];
        cover.bent = false;
        cover.p.iter_mut().for_each(|p| p[2] += 0.02);
        let (mut own, base) = (own.clone(), [cover]);
        if !permanent {
            own.push(cover);
        }
        let base = if permanent { &base[..] } else { &[] };
        for form in [Form::Joined, Form::Cells, Form::Source] {
            let c = Config { form, ..cells() };
            assert!(complete(&build(&own, base, &c), &own));
            // The same wall from the tile beside it.
            let all: Vec<Face> = next.iter().chain(&own).copied().collect();
            assert!(complete(&super::build(&all, next.len(), base, &c), &next));
        }
    }
}
#[test]
fn ot4_what_shows_beside_a_flush_band_stays_in_every_form() {
    // A permanent band 2 cm in front of the middle: 0.5 of the 0.8 m shows.
    let band = |y, z| rect(O, T, [0., 30.], y, z, [0.3; 3], 2.25);
    let next = |form| Config { form, ..cells() };
    for paint in [WALL, ([0.151, 0.09, 0.06], 37.)] {
        let own = tiles([0., 30.], [0., 0.8], 0.5, 0.8, 0., |_, _| paint);
        // The same alone and under a wall that does group.
        let mut both = tiles([0., 30.], [0.8, 8.], 0.5, 0.8, 0., |_, _| WALL);
        both.extend(own.clone());
        for form in [Form::Joined, Form::Cells, Form::Source] {
            for cfg in [next(form), next(form).full()] {
                for own in [&own, &both] {
                    let f = build(own, &band([0.25, 0.55], 0.02), &cfg);
                    let s = f.stats;
                    assert!(f.triangles() > 0 && s.lost == 0., "{form:?}");
                    let share = s.cover_out / s.cover_src;
                    assert!(
                        share > cfg.cover as f64 - 0.001 && share < 1.01,
                        "{form:?} {s:?}"
                    );
                    assert!((s.lit_out - s.lit_src).abs() < 0.01 * s.lit_src + 1e-6);
                    // No rectangle lies across the band.
                    for q in f.quads.iter().filter(|q| q.k == paint.1) {
                        let y = q.p.map(|p| p[1]);
                        let (a, b) = (y[0].min(y[2]), y[0].max(y[2]));
                        assert!(b < 0.36 || a > 0.44, "{a} {b}");
                    }
                }
                // Wholly covered: gone in every form.
                let f = build(&own, &band([-0.1, 0.9], 0.02), &cfg);
                assert_eq!(f.triangles(), 0, "{form:?}");
            }
        }
    }
}
#[test]
fn an7_the_three_forms_share_walls_and_decisions() {
    // Eight equal bays, one with a curved pane elsewhere, one too plain.
    let mut own = tiles([0., 43.2], [0., 7.2], 0.6, 0.6, 0., |i, _| {
        if i % 3 == 0 { WALL } else { DARK }
    });
    let far = V::from([60., 0., 0.]);
    for f in tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL) {
        let p = f.p.map(|p| [0, 1, 2].map(|i| p[i] + far[i]));
        own.push(Face { p, bent: true, ..f });
    }
    let [joined, apart, source] = [Form::Joined, Form::Cells, Form::Source]
        .map(|form| build(&own, &[], &Config { form, ..cells() }));
    assert!(joined.quads.len() < apart.quads.len() && source.quads.is_empty());
    assert_eq!(joined.kept, apart.kept);
    assert!(joined.kept.iter().all(|i| source.kept.contains(i)));
    let sum = |f: &Far, k: f32| f.quads.iter().filter(|q| q.k == k).map(area).sum::<f32>();
    for k in [WALL.1, DARK.1] {
        assert!((sum(&joined, k) / sum(&apart, k) - 1.).abs() < 0.01);
    }
}
#[test]
fn an7_what_forces_the_source_is_in_it() {
    // Panels in front of the permanent wall and flush ones, alternating at
    // less than any group: 6a. They are the smallest faces of the wall.
    let mut own: Vec<Face> = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    own.truncate(own.len() - 2);
    let mut base = vec![];
    for (i, j) in [(0, 0), (1, 1), (1, 0), (0, 1)] {
        let (u, y) = (10.2 + i as f32 * 0.3, 6.6 + j as f32 * 0.3);
        let at = |d| rect(O, T, [u, u + 0.3], [y, y + 0.3], d, WALL.0, WALL.1);
        own.extend(at(if i == j { 0.55 } else { 0. }));
        if i == j {
            base.extend(at(0.45).map(|f| Face { k: 2.25, ..f }));
        }
    }
    let f = build(&own, &base, &cells());
    assert!(f.stats.blocked == 1 && complete(&f, &own), "{:?}", f.stats);
}
#[test]
fn an7_no_wall_moves_for_a_part_of_it_and_nothing_is_buried() {
    // 6b: 3.7 % of a glass wall, 0.29 m out over a wall at 0.28 m. Before: all
    // of it 0.36 m out. 6c: 0.12 m2 over stone, left 0.41 m behind the wall.
    for (d, shell) in [(0.12, 0.11), (0.29, 0.28), (0.31, 0.3), (0.55, 0.45)] {
        for w in [0.2f32, 0.6, 2.4] {
            for (wall, glass) in [(DARK, DARK), (WALL, DARK), (WALL, WALL)] {
                let mut own = tiles([0., 5.4], [0., 2.2], 0.6, 0.2, 0., |_, _| wall);
                own.extend(rect(O, T, [0., w], [2.2, 2.4], d, glass.0, glass.1));
                own.extend(rect(O, T, [w, 5.4], [2.2, 2.4], 0., wall.0, wall.1));
                let base = rect(O, T, [0., w], [2.2, 2.4], shell, [0.3; 3], 2.25);
                let f = build(&own, &base, &cells());
                assert!(f.stats.buried == 0. && !f.quads.is_empty());
                for q in &f.quads {
                    // Glass, its lift and the clearance.
                    let low = y(q)[0] - O[1] < 1.;
                    assert!(!low || deep(q) < 0.15, "{d} {w}: {}", deep(q));
                }
            }
        }
    }
    // Any arrangement of small panels, sunk and proud: nothing behind.
    let mut seed = 7u32;
    let mut next = |n: u32| {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (seed >> 16) % n
    };
    let (mut groups, mut blocked) = (0, 0);
    for _ in 0..60 {
        let (mut own, mut base) = (vec![], vec![]);
        for j in 0..12 {
            for i in 0..18 {
                let (u, h) = (i as f32 * 0.6, j as f32 * 0.6);
                let out = next(12) == 0;
                let d = if out { next(8) as f32 * 0.1 } else { 0. };
                let paint = if next(3) == 0 { DARK } else { WALL };
                let at = |d, c: (V, f32)| rect(O, T, [u, u + 0.6], [h, h + 0.6], d, c.0, c.1);
                own.extend(at(d, paint));
                base.extend(at(d - 0.05 - next(3) as f32 * 0.02, ([0.3; 3], 2.25)));
            }
        }
        let f = build(&own, &base, &cells());
        assert!(f.stats.buried == 0., "{:?}", f.stats);
        groups += f.quads.len();
        blocked += f.stats.blocked;
    }
    assert!(groups > 200, "{groups} {blocked}");
}

#[test]
fn astra_a_thin_curved_face_counts_exactly_when_it_is_seen() {
    let wall = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    // 1 mm wide: no sample meets it, nor what covers it.
    let tip = |d: f32| {
        let mut f = rect(O, T, [1.01, 1.012], [1.01, 1.012], d, WALL.0, 39.)[0];
        f.bent = true;
        f
    };
    let add = |own: &[Face], f: Face| [own, &[f]].concat();
    let full = |d: f32| rect(O, T, [0., 10.8], [0., 7.2], d, [0.3; 3], 2.25).to_vec();
    let near = |u: [f32; 2], d: f32| rect(O, T, u, [1., 1.02], d, [0.3; 3], 2.25).to_vec();
    let last = wall.len() as u32;
    // Alone in front of the permanent wall, the rest of the wall behind it.
    let f = build(&add(&wall, tip(0.55)), &full(0.5), &cells());
    assert!(f.kept == [last] && f.quads.is_empty(), "{:?}", f.kept);
    let f = build(&add(&wall, tip(0.45)), &full(0.5), &cells());
    assert!(f.triangles() == 0);
    // What hides it is named, however small (OT5): no sample could tell.
    let dot = rect(O, T, [1., 1.02], [1., 1.02], 0.15, [0.3; 3], 2.25);
    let away = rect(O, T, [3., 3.02], [1., 1.02], 0.15, [0.3; 3], 2.25);
    let f = build(&add(&wall, tip(0.02)), &[away, dot].concat(), &cells());
    // The other one hides a piece of the wall: so exact since OT6.
    assert!(
        !f.quads.is_empty() && f.relies == [0, 1, 2, 3],
        "{:?}",
        f.relies
    );
    let back = rect(O, T, [3., 3.02], [1., 1.02], -0.15, [0.3; 3], 2.25);
    let f = build(&add(&wall, tip(0.02)), &[back, dot].concat(), &cells());
    assert!(!f.quads.is_empty() && f.relies == [2, 3], "{:?}", f.relies);
    // On the open wall: seen, then behind one small cover, then two halves of
    // one, then only one half of it.
    let own = add(&wall, tip(0.02));
    let hidden = |base: &[Face]| {
        let f = build(&own, base, &cells());
        assert!(f.quads.is_empty() == complete(&f, &own));
        !f.quads.is_empty()
    };
    assert!(!hidden(&[]));
    assert!(hidden(&near([1., 1.02], 0.15)));
    let halves = [near([1., 1.011], 0.15), near([1.011, 1.02], 0.15)];
    assert!(hidden(&halves.concat()));
    assert!(!hidden(&halves[0]) && !hidden(&halves[1]));
    // Two covers that dip behind a longer one at opposite ends.
    let mut long = rect(O, T, [1.01, 1.41], [1.01, 1.011], 0.02, WALL.0, 39.)[0];
    long.bent = true;
    let own_long = add(&wall, long);
    let lean = |to: f32| {
        let mut v = rect(O, T, [1., 1.42], [1., 1.02], 0., [0.3; 3], 2.25).to_vec();
        for p in v.iter_mut().flat_map(|f| &mut f.p) {
            p[2] = O[2] + 0.023 + to * (p[0] - O[0] - 1.21) * 0.02;
        }
        v
    };
    let hides = |base: &[Face]| !build(&own_long, base, &cells()).quads.is_empty();
    assert!(!hides(&lean(1.)) && !hides(&lean(-1.)));
    assert!(hides(&[lean(1.), lean(-1.)].concat()) && hides(&[lean(-1.), lean(1.)].concat()));
    // A cover behind it or in its plane hides nothing.
    assert!(!hidden(&near([1., 1.02], 0.01)) && !hidden(&near([1., 1.02], 0.02)));
    // The same rule for a cover that belongs to the wall itself.
    let mut more = own.clone();
    more.extend(
        near([1., 1.02], 0.15)
            .into_iter()
            .map(|f| Face { k: 39., ..f }),
    );
    assert!(!build(&more, &[], &cells()).quads.is_empty());
    // In no wall at all: kept, as masonry too.
    let f = build(&[tip(0.)], &[], &cells());
    assert!(f.kept == [0]);
}

#[test]
fn astra_curves_do_not_depend_on_tiles_or_their_order() {
    // The first quad is curved in its hidden half, and its halves lie in two
    // tiles; the rest of the wall is a third.
    let mut wall = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    wall[1].bent = true;
    let mut cover = wall[1];
    cover.p.iter_mut().for_each(|p| p[2] += 0.15);
    cover.k = 2.25;
    let parts = [&wall[..1], &wall[1..4], &wall[4..]];
    for order in [
        [0, 1, 2],
        [0, 2, 1],
        [1, 0, 2],
        [1, 2, 0],
        [2, 0, 1],
        [2, 1, 0],
    ] {
        let all = order.map(|i| parts[i]).concat();
        let own = parts[order[0]].len();
        let f = super::build(&all, own, &[cover], &cells());
        assert!(f.quads.is_empty(), "{order:?}");
        // In between a neighbour's face that has nothing to do with it.
        let f = super::build(
            &[
                &all[..own],
                &rect(O, T, [30., 31.], [0., 1.], 0., WALL.0, 39.),
                &all[own..],
            ]
            .concat(),
            own,
            &[cover],
            &cells(),
        );
        assert!(f.quads.is_empty(), "{order:?}");
    }
    // The curved half leans off the wall: context() still brings it along.
    let mut fold = wall[1];
    fold.p[2][2] += 0.1;
    let own = &wall[4..];
    let near = context(own, &[wall[0], fold], own[0].p[0][0]);
    assert_eq!(near, [wall[0], fold]);
    fold.bent = false;
    assert_eq!(context(own, &[wall[0], fold], own[0].p[0][0]), [wall[0]]);
}

#[test]
fn astra_minus_zero_is_zero_and_a_curved_roof_is_not_a_wall() {
    // At the origin, for coordinates and paint that are zero.
    for k in [39f32, 0.] {
        let mut own = tiles([0., 9.6], [0., 7.2], 2.4, 2.4, 0., |_, _| {
            ([0.4, 0.38, 0.], k)
        });
        for p in own.iter_mut().flat_map(|f| &mut f.p) {
            *p = [p[0] - O[0], p[1] - O[1], 0.];
        }
        own[1].bent = true;
        let mut cover = Face {
            k: 2.25,
            bent: false,
            ..own[1]
        };
        cover.p.iter_mut().for_each(|p| p[2] += 0.15);
        assert!(complete(&build(&own, &[cover], &cells()), &own));
        let before = own[0];
        own[0].p.iter_mut().for_each(|p| p[2] = -0.);
        own[0].rgb[2] = -0.;
        own[0].k = if k == 0. { -0. } else { k };
        assert!(complete(&build(&own, &[cover], &cells()), &own));
        assert_eq!(key(&own[0]), key(&before));
    }
    // A curved roof in the paint of the wall, on its top edge.
    let mut own = tiles([0., 10.8], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
    let top = own[own.len() - 1];
    let mut roof = top;
    for p in roof.p.iter_mut().filter(|p| p[1] < O[1] + 7.1) {
        *p = [p[0], O[1] + 7.3, p[2] - 3.];
    }
    roof.bent = true;
    let same = |e| Curves::edges(&top).any(|t| t == e);
    assert!(vertical(&roof).is_none() && Curves::edges(&roof).any(same));
    own.push(roof);
    let f = build(&own, &[], &cells());
    assert!(!f.quads.is_empty() && f.stats.curved == 0);
}
const LAMP: (V, f32) = ([0.151, 0.12, 0.1], 37.);
/// The three plans of one layout, then the first with the whole page.
fn plans() -> [Config; 4] {
    let form = |form| Config { form, ..cells() };
    [
        form(Form::Joined),
        form(Form::Cells),
        form(Form::Source),
        cells().full(),
    ]
}
#[test]
fn an9_what_shows_beside_a_wall_in_front_does_not_slip_behind_it() {
    // 1: a lit band, the permanent wall some way in front of its middle.
    let own = tiles([0., 30.], [0., 0.8], 0.5, 0.8, 0., |_, _| LAMP);
    for band in [[0.2f32, 0.6], [0.25, 0.55], [0., 0.4], [0.2, 0.4]] {
        for d in [0.02f32, 0.05, 0.08, 0.3, 0.8] {
            let base = rect(O, T, [0., 30.], band, d, [0.55; 3], 1.25);
            let want = 30. * (0.8 - (band[1] - band[0]));
            for cfg in plans() {
                let f = build(&own, &base, &cfg);
                if !f.kept.is_empty() {
                    assert!(complete(&f, &own) && f.quads.is_empty());
                    continue;
                }
                let seen = visible(&f, &own, LAMP.1, [0., band[0]], [30., band[1]], d);
                assert!(
                    (seen / want - 1.).abs() < 0.05,
                    "{band:?} at {d}: {seen} of {want}"
                );
                assert!(
                    (f.stats.lit_out as f32 / want - 1.).abs() < 0.05,
                    "{:?}",
                    f.stats
                );
                assert!(f.stats.veiled < 0.01 && f.stats.pierced == 0.);
            }
        }
    }
    // 2: a pier with nothing of this wall behind it, between two lit panes of
    // one cell. Their common centre is the pier.
    for w in [0.4f32, 0.8, 1.2] {
        let mut own = tiles([0., 21.6], [0., 7.2], 0.6, 0.6, 0., |_, _| WALL);
        let a = 2.2;
        own.retain(|f| f.p.iter().all(|p| (p[0] - O[0] - a - w * 0.5).abs() > 1.6));
        for (u, v) in [(a - 0.8, a), (a + w, a + w + 0.8)] {
            own.extend(rect(O, T, [u, v], [0., 7.2], 0., LAMP.0, LAMP.1));
        }
        let (at, end) = ([a, 0.], [a + w, 7.2]);
        let base = rect(O, T, [at[0], end[0]], [at[1], end[1]], 0.3, [0.5; 3], 1.25);
        for cfg in plans() {
            let f = build(&own, &base, &cfg);
            let seen = visible(&f, &own, LAMP.1, at, end, 0.3);
            assert!((seen / 11.52 - 1.).abs() < 0.08, "{w}: {seen}");
        }
    }
}
/// Two lit bays, `deep` apart, and a permanent pilaster at `d` before one.
fn bays(deep: [f32; 2], d: f32, on: usize) -> (Vec<Face>, Vec<Face>, [f32; 2]) {
    let mut own = vec![];
    for (i, z) in deep.into_iter().enumerate() {
        for j in 0..6 {
            let u = [0., 0.9].map(|v| i as f32 * 5.4 + j as f32 * 0.9 + v);
            for (y, m) in [([0., 0.8], WALL), ([0.8, 1.8], LAMP), ([1.8, 2.4], WALL)] {
                own.extend(rect(O, T, u, y, z, m.0, m.1));
            }
        }
    }
    let u = [2.6, 2.8].map(|v| v + on as f32 * 5.4);
    (
        own,
        rect(O, T, u, [0.8, 1.8], d, [0.6; 3], 1.25).to_vec(),
        u,
    )
}
#[test]
fn an9_joining_does_not_pull_glass_through_the_wall_in_front() {
    let mut joined = 0;
    for on in 0..2 {
        for (step, d) in [(0.045f32, 0.08f32), (0.03, 0.08), (0.045, 0.3), (0., 0.08)] {
            let mut at = [step; 2];
            at[on] = 0.;
            let (own, base, u) = bays(at, d, on);
            for cfg in plans() {
                let f = build(&own, &base, &cfg);
                let over = f.quads.iter().filter(|q| {
                    let a = x(q).map(|v| v - O[0]);
                    a[0].min(a[1]) < u[1] && a[0].max(a[1]) > u[0] && deep(q) > d - 0.029
                });
                assert_eq!(over.count(), 0, "{on} {step} {d}");
                assert!((f.stats.lit_out / f.stats.lit_src - 1.).abs() < 0.03);
            }
            joined += usize::from(build(&own, &base, &cells()).quads.len() < 6);
        }
    }
    // Where the pilaster is far enough, the bays are still one.
    assert!(joined >= 4, "{joined}");
}
#[test]
fn an9_what_the_permanent_wall_hid_stays_hidden() {
    // A lower part 0.2 m back, behind the permanent wall, whose depth is
    // between that and the upper part.
    for h in [0.4f32, 0.6, 1., 1.4] {
        for wall in [WALL, LAMP] {
            let mut own = tiles([0., 21.6], [h, 2.4], 0.9, 2.4 - h, 0., |_, _| wall);
            own.extend(tiles([0., 21.6], [0., h], 0.9, h, -0.2, |_, _| wall));
            let base = rect(O, T, [0., 21.6], [0., h], -0.1, [0.5; 3], 1.25);
            for cfg in plans() {
                let f = build(&own, &base, &cfg);
                let low = f.quads.iter().filter(|q| deep(q) > -0.1);
                let low = low.map(|q| y(q)[0] - O[1]).fold(h, f32::min);
                assert!(low > h - 0.11, "{h}: {low}");
                assert_eq!(f.stats.pierced, 0.);
            }
        }
    }
}
#[test]
fn an9_unjoined_differs_from_joined_only_between_cells() {
    // Flush with the wall: cells are cut down to samples and put together.
    let own = tiles([0., 30.], [0., 0.8], 0.5, 0.8, 0., |_, _| LAMP);
    for band in [[0.2f32, 0.6], [0., 0.4], [0.4, 0.8]] {
        let base = rect(O, T, [0., 30.], band, 0.02, [0.55; 3], 1.25);
        let [a, b, c, _] = plans().map(|cfg| build(&own, &base, &cfg));
        assert!(a.kept.is_empty() && a.triangles() <= b.triangles());
        assert!(b.triangles() < c.triangles() / 2, "{}", b.triangles());
        let sum = |f: &Far| f.quads.iter().map(area).sum::<f32>();
        assert!((sum(&a) / sum(&b) - 1.).abs() < 1e-3);
    }
}
#[test]
fn an9_a_band_across_a_cell_neither_hides_nor_is_covered() {
    // Lit strips above and below a band of the permanent wall. `d`: the band
    // against the strips. `back`: this wall's own face behind it, if any.
    for (d, back) in [
        (0.3f32, None),
        (0.08, None),
        (-0.1, Some(-0.2f32)),
        (-0.05, Some(-0.4)),
    ] {
        for h in [0.2f32, 0.4, 0.6] {
            let (a, b) = (0.8, 0.8 + h);
            for pane in [LAMP, DARK] {
                let mut own = tiles([0., 21.6], [0., a], 0.9, a, 0., |_, _| pane);
                own.extend(tiles([0., 21.6], [b, 2.4], 0.9, 2.4 - b, 0., |_, _| pane));
                if let Some(back) = back {
                    own.extend(tiles([0., 21.6], [a, b], 0.9, h, back, |_, _| pane));
                }
                let base = rect(O, T, [0., 21.6], [a, b], d, [0.5; 3], 1.25);
                let want = 21.6 * (2.4 - h);
                for cfg in plans() {
                    let f = build(&own, &base, &cfg);
                    // Whatever lies on the band is out of place, on either side.
                    let mut on = 0.;
                    for q in &f.quads {
                        let r = y(q).map(|v| v - O[1]);
                        on += (r[1].min(b) - r[0].max(a)).max(0.) * area(q) / (r[1] - r[0]);
                    }
                    assert!(on < want * 0.05, "{d} {h}: {on} of {want}");
                    let seen = f.stats.glass_out as f32;
                    assert!((seen / want - 1.).abs() < 0.05, "{d} {h}: {seen} of {want}");
                    assert_eq!(f.stats.pierced, 0.);
                }
            }
        }
    }
}
#[test]
fn ot6_faces_in_front_are_found_exactly_and_in_any_direction() {
    // One pane and what lies in front of it, turned every way.
    let turns: [fn(V) -> V; 4] = [
        |p| p,
        |p| [p[2], p[1], -p[0]],
        |p| [p[0], p[2], -p[1]],
        |p| [p[0] * 0.8 - p[1] * 0.6, p[0] * 0.6 + p[1] * 0.8, p[2]],
    ];
    for turn in turns {
        let quad = |u: [f32; 2], y: [f32; 2], d: f32, k: f32| {
            rect([0.; 3], T, u, y, d, [0.3; 3], k).map(|f| Face {
                p: f.p.map(|p| turn(p).map(|v| v + 64.)),
                ..f
            })
        };
        let pane = quad([0., 12.], [0., 1.], 0., 37.);
        let find = |front: &[Face], all| super::covers(pane.to_vec(), front, &alone(front), all);
        // Millimetres wide, across the pane or past its end by a hair.
        assert_eq!(
            find(&quad([5., 5.004], [0.2, 0.9], 0.1, 6.), false),
            [true; 2]
        );
        assert_eq!(
            find(&quad([11.99, 13.], [0., 1.], 0.02, 6.), false),
            [true; 2]
        );
        for (u, d) in [
            ([12., 13.], 0.1),
            ([5., 6.], 0.),
            ([5., 6.], -0.1),
            ([5., 6.], 1.),
        ] {
            assert_eq!(
                find(&quad(u, [0., 1.], d, 6.), true),
                [false; 2],
                "{u:?} {d}"
            );
        }
        // One in front of the other, the outer one beside the pane.
        let two = [
            quad([11., 13.], [0., 1.], 0.1, 6.),
            quad([12.5, 14.], [0., 1.], 0.2, 6.),
        ];
        assert_eq!(find(&two.concat(), false), [true, true, false, false]);
        assert_eq!(find(&two.concat(), true), [true; 4]);
        // Facing the other way it hides nothing; masonry only counts with `all`.
        let mut back = quad([5., 6.], [0., 1.], 0.1, 6.);
        back.iter_mut().for_each(|f| f.p.swap(0, 1));
        assert_eq!(find(&back, true), [false; 2]);
        let wall = quad([0., 12.], [0., 1.], 0., 6.).to_vec();
        let front = quad([5., 6.], [0., 1.], 0.1, 6.);
        assert_eq!(
            super::covers(wall.clone(), &front, &alone(&front), false),
            [false; 2]
        );
        assert_eq!(super::covers(wall, &front, &alone(&front), true), [true; 2]);
    }
}
/// What shows of the result from in front, every 5 cm: lit glass, dark glass,
/// and glass where the source showed the permanent wall, m2.
fn shows(f: &Far, own: &[Face], base: &[Face], at: [f32; 2], end: [f32; 2]) -> [f32; 3] {
    const STEP: f32 = 0.05;
    let count = |a: usize| ((end[a] - at[a]) / STEP).round() as usize;
    // On the nearest face there: its depth and what it is.
    let top = |list: &[(Face, u8)], u: f32, y: f32| {
        let mut best = (f32::NEG_INFINITY, 4);
        for (f, what) in list {
            let p = f.p.map(|p| [p[0] - O[0], p[1] - O[1]]);
            let s =
                |a: [f32; 2], b: [f32; 2]| (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (u - a[0]);
            let (a, b, c) = (s(p[0], p[1]), s(p[1], p[2]), s(p[2], p[0]));
            if (a >= 0. && b >= 0. && c >= 0.) || (a <= 0. && b <= 0. && c <= 0.) {
                let d = f.p[0][2] - O[2];
                if d > best.0 {
                    best = (d, *what);
                }
            }
        }
        best
    };
    let kind = |k: f32, rgb: V| if k != 37. { 2 } else { u8::from(rgb[0] < 0.1) };
    let wall: Vec<(Face, u8)> = base.iter().map(|f| (*f, 3)).collect();
    let mut new = wall.clone();
    for q in &f.quads {
        for i in [[0, 1, 2], [0, 2, 3]] {
            let p = i.map(|i| q.p[i]);
            new.push((
                Face {
                    p,
                    rgb: q.rgb,
                    k: q.k,
                    bent: false,
                },
                kind(q.k, q.rgb),
            ));
        }
    }
    let source = |f: &Face| (*f, kind(f.k, f.rgb));
    new.extend(f.kept.iter().map(|&i| source(&own[i as usize])));
    let mut old = wall;
    old.extend(own.iter().map(source));
    let mut sum = [0.; 3];
    for j in 0..count(1) {
        for i in 0..count(0) {
            let (u, y) = (
                at[0] + (i as f32 + 0.5) * STEP,
                at[1] + (j as f32 + 0.5) * STEP,
            );
            let what = top(&new, u, y).1;
            if what < 2 {
                sum[what as usize] += STEP * STEP;
                sum[2] += f32::from(top(&old, u, y).1 == 3) * STEP * STEP;
            }
        }
    }
    sum
}
#[test]
fn an11_a_lit_window_keeps_its_area_beside_a_dark_one() {
    // Lit and dark glass side by side in one cell, a permanent wall in front of
    // some of either. Sharing the pane by what shows gave the dark one the room
    // of the hidden lit one, and what was left of that lay behind the wall.
    const NIGHT: (V, f32) = ([0.04, 0.05, 0.06], 37.);
    for wall in [[0f32, 1.6], [0.2, 2.2], [1.8, 3.6], [3.8, 5.4]] {
        for y in [[0f32, 2.2], [0.4, 2.4], [0.6, 1.8]] {
            for (first, second) in [(LAMP, NIGHT), (NIGHT, LAMP)] {
                let paint = |i: usize, _: usize| if i % 6 < 3 { first } else { second };
                let own = tiles([0., 21.6], [0., 2.4], 0.9, 2.4, 0., paint);
                let base: Vec<Face> = (0..4)
                    .flat_map(|i| {
                        rect(
                            O,
                            T,
                            wall.map(|u| u + i as f32 * 5.4),
                            y,
                            0.08,
                            [0.5; 3],
                            1.25,
                        )
                    })
                    .collect();
                // Each half 2.7 m wide, less what the wall covers of it.
                let hid = |a: f32| (wall[1].min(a + 2.7) - wall[0].max(a)).max(0.) * (y[1] - y[0]);
                let mut want = [0f32, 2.7].map(|a| 4. * (2.7 * 2.4 - hid(a)));
                if first == NIGHT {
                    want.swap(0, 1);
                }
                for cfg in plans() {
                    let f = build(&own, &base, &cfg);
                    let have = shows(&f, &own, &base, [0., 0.], [21.6, 2.4]);
                    for i in 0..2 {
                        let off = have[i] / want[i] - 1.;
                        assert!(
                            off.abs() < 0.06,
                            "{wall:?} {y:?} {:?}: {have:?} of {want:?}",
                            cfg.form
                        );
                    }
                    assert!(
                        f.stats.veiled < 0.5 && f.stats.veiled_lit < 0.5,
                        "{:?}",
                        f.stats
                    );
                }
            }
        }
    }
}
#[test]
fn an11_joining_paints_no_glass_over_a_wall_beside_it() {
    // Two lit cells. The first reaches a part of a sample lower than the second,
    // where the permanent wall covers the rest, flush or a little in front.
    let mut joined = 0;
    for low in [1.4f32, 2.4, 3.4, 5.4] {
        for d in [0.02f32, 0., 0.05] {
            for flip in [false, true] {
                let place = |u: [f32; 2]| if flip { [10.8 - u[1], 10.8 - u[0]] } else { u };
                let mut own = tiles([0., 10.8], [0.8, 2.4], 0.9, 1.6, 0., |_, _| LAMP);
                own.extend(rect(O, T, place([0., low]), [0.6, 0.8], 0., LAMP.0, LAMP.1));
                own.extend(rect(
                    O,
                    T,
                    place([5.4, 10.8]),
                    [0.6, 0.8],
                    0.,
                    LAMP.0,
                    LAMP.1,
                ));
                let base = rect(O, T, place([5.4, 10.8]), [0.6, 0.8], d, [0.6; 3], 1.25);
                for cfg in plans() {
                    let f = build(&own, &base, &cfg);
                    // A wall in the plane of the glass hides nothing.
                    if d > 0. {
                        let over = shows(&f, &own, &base, [0., 0.4], [10.8, 2.4])[2];
                        assert!(over < 0.03, "{low} {d} {flip} {:?}: {over}", cfg.form);
                        assert!(f.stats.pierced < 0.03);
                    }
                    joined += usize::from(f.quads.len() == 1);
                }
            }
        }
    }
    // With no wall there, cells as uneven as that are still one.
    let mut own = tiles([0., 10.8], [0.8, 2.4], 0.9, 1.6, 0., |_, _| LAMP);
    own.extend(rect(O, T, [0., 2.4], [0.6, 0.8], 0., LAMP.0, LAMP.1));
    assert_eq!(build(&own, &[], &cells()).quads.len(), 1, "{joined}");
}
/// `covers` for loose faces: no two of them are one quad.
fn alone(front: &[Face]) -> Vec<u32> {
    (0..front.len() as u32).collect()
}
#[test]
fn ot7_a_quad_is_kept_and_uncovered_as_a_whole() {
    // A chain of quads, each in front of only the upper left half of the last
    // and the first in front of a pane. Following one half would stop at once.
    let quad = |i: usize, k: f32| {
        let at = |v: f32| v + i as f32 * 0.02;
        let (u, y) = if i % 2 == 0 {
            ([at(0.), at(1.)], [0., 1.])
        } else {
            ([at(0.05), at(0.3)], [0.6, 0.95])
        };
        rect([0.; 3], T, u, y, i as f32 * 0.05, [0.3; 3], k)
    };
    for k in [37., 6.] {
        // Wide and narrow ones in turn: a narrow one lies over the upper half of
        // the wide one behind it, and only over that.
        let list: Vec<Face> = (0..200).flat_map(|i| quad(i, k)).collect();
        let (pane, front) = list.split_at(2);
        let pane = [Face { k: 37., ..pane[0] }, Face { k: 37., ..pane[1] }];
        let pairs = halves(front);
        for all in [false, true] {
            let got = super::covers(pane.to_vec(), front, &pairs, all);
            let kept = got.iter().filter(|v| **v).count();
            // Masonry leads on only with `all`; then the whole chain is there.
            if all || k == 37. {
                assert_eq!(kept, front.len(), "{k} {all}");
            } else {
                assert!((2..40).contains(&kept), "{kept}");
            }
            assert!(got.chunks(2).all(|q| q[0] == q[1]));
            // The order of the list, the halves and repeated faces do not matter.
            let mut turned = front.to_vec();
            turned.reverse();
            let back = super::covers(pane.to_vec(), &turned, &halves(&turned), all);
            assert!(back.iter().rev().eq(&got));
            let twice = [front, front].concat();
            let both = super::covers(pane.to_vec(), &twice, &halves(&twice), all);
            assert!(both[..got.len()] == got && both[got.len()..] == got);
        }
        // Nothing that stays: nothing is needed, whatever hides whatever.
        let none = super::covers(vec![], front, &pairs, true);
        assert!(none.iter().all(|v| !v));
    }
}
/// Bays 5.4 m wide of glass 0.8 to 2.4 m up, `low` metres of the strip below it
/// as well: (depth, paint, low) each.
fn row(list: &[(f32, (V, f32), f32)]) -> Vec<Face> {
    let mut own = vec![];
    for (i, &(d, (rgb, k), low)) in list.iter().enumerate() {
        let u = i as f32 * 5.4;
        for j in 0..6 {
            let u = [u + j as f32 * 0.9, u + (j + 1) as f32 * 0.9];
            own.extend(rect(O, T, u, [0.8, 2.4], d, rgb, k));
        }
        if low > 0. {
            own.extend(rect(O, T, [u, u + low], [0.6, 0.8], d, rgb, k));
        }
    }
    own
}
#[test]
fn an13_a_third_cell_does_not_lift_the_first_two_over_a_wall() {
    // The first two just stay behind the wall in front of the second's lower
    // strip; the third would pull all three through it.
    // Cells join in the order of their lower edges, so the third starts higher.
    let mut joined = 0;
    for deep in [0.045f32, 0.03, 0.] {
        for d in [0.075f32, 0.08, 0.1] {
            for low in [0f32, 2.4, 5.4] {
                for flip in [false, true] {
                    let mut bays = [(0., LAMP, 2.4), (0., LAMP, 5.4), (deep, LAMP, low)];
                    if flip {
                        bays.reverse();
                    }
                    let own = row(&bays);
                    let base = rect(O, T, [5.4, 10.8], [0.6, 0.8], d, [0.6; 3], 1.25);
                    for cfg in plans() {
                        let f = build(&own, &base, &cfg);
                        let over = shows(&f, &own, &base, [0., 0.4], [16.2, 2.4])[2];
                        assert!(
                            over < 0.03,
                            "{deep} {d} {low} {flip} {:?}: {over}",
                            cfg.form
                        );
                        assert!(f.stats.pierced < 0.03);
                        joined += usize::from(f.quads.len() == 2);
                    }
                }
            }
        }
    }
    // Two do join in many of these: the wall lets them, and only them.
    assert!(joined >= 10, "{joined}");
    // Without the wall the three are one, whatever their depth.
    let own = row(&[(0., LAMP, 2.4), (0., LAMP, 2.4), (0.045, LAMP, 2.4)]);
    assert_eq!(build(&own, &[], &cells()).quads.len(), 1);
}
const DIM: (V, f32) = ([0.04, 0.05, 0.06], 37.);
const PALE: (V, f32) = ([0.09; 3], 37.);
#[test]
fn an13_joining_paints_no_glass_over_another_kind_beside_it() {
    // Dark above, lit below and 35 cm back: two groups of one cell. The dark
    // pane of the cell beside it reaches lower by a part of a sample.
    for (one, two) in [(DIM, LAMP), (LAMP, DIM), (DIM, PALE)] {
        for flip in [false, true] {
            let place = |i: usize| if flip { 1 - i } else { i } as f32 * 5.4;
            let mut own = vec![];
            for i in 0..6 {
                let [a, b] = [i as f32 * 0.9, (i + 1) as f32 * 0.9];
                let at = |i: usize| [place(i) + a, place(i) + b];
                own.extend(rect(O, T, at(0), [0.8, 2.4], 0.04, one.0, one.1));
                own.extend(rect(O, T, at(1), [0.8, 2.4], 0., one.0, one.1));
                own.extend(rect(O, T, at(1), [0., 0.8], -0.35, two.0, two.1));
            }
            let u = [place(0), place(0) + 2.4];
            own.extend(rect(O, T, u, [0.6, 0.8], 0.04, one.0, one.1));
            for cfg in plans() {
                let f = build(&own, &[], &cfg);
                let u = [place(1), place(1) + 5.4];
                let have = shows(&f, &own, &[], [u[0], 0.], [u[1], 0.8]);
                // `shows` calls everything under 0.1 dark: compare by that.
                let lit = usize::from(two.0[0] < 0.1);
                if one.0[0] < 0.1 && lit == 1 {
                    let low = f.quads.iter().filter(|q| q.k == 37. && q.rgb[0] < 0.066);
                    let low = low.flat_map(|q| q.p).map(|p| p[1] - O[1]);
                    let low = low.fold(f32::MAX, f32::min);
                    assert!(low > 0.5, "{low}");
                } else {
                    assert!((have[lit] - 4.32).abs() < 0.12, "{flip} {have:?}");
                }
            }
        }
    }
}
#[test]
fn an13_clear_and_dark_glass_keep_their_areas_beside_a_wall() {
    // The scene of AN11 with two tints that emit alike but turn dark at
    // different places in the shader. Neither may take the other's room.
    for wall in [[0f32, 1.6], [0.2, 2.2], [1.8, 3.6], [3.8, 5.4]] {
        for (first, second) in [(PALE, DIM), (DIM, PALE)] {
            let paint = |i: usize, _: usize| if i % 6 < 3 { first } else { second };
            let own = tiles([0., 21.6], [0., 2.4], 0.9, 2.4, 0., paint);
            let base: Vec<Face> = (0..4)
                .flat_map(|i| {
                    let u = wall.map(|u| u + i as f32 * 5.4);
                    rect(O, T, u, [0., 2.2], 0.08, [0.5; 3], 1.25)
                })
                .collect();
            let hid = |a: f32| (wall[1].min(a + 2.7) - wall[0].max(a)).max(0.) * 2.2;
            let want = [0f32, 2.7].map(|a| 4. * (2.7 * 2.4 - hid(a)));
            for cfg in plans() {
                let mut f = build(&own, &base, &cfg);
                // `shows` tells lit from dark: count the first of the two.
                let is = |rgb: &V| (rgb[0] < 0.066) == (first == DIM);
                for q in &mut f.quads {
                    q.rgb = if is(&q.rgb) { LAMP.0 } else { DIM.0 };
                }
                let mut seen = own.clone();
                for s in &mut seen {
                    s.rgb = if is(&s.rgb) { LAMP.0 } else { DIM.0 };
                }
                let have = shows(&f, &seen, &base, [0., 0.], [21.6, 2.4]);
                for i in 0..2 {
                    let off = have[i] / want[i] - 1.;
                    assert!(
                        off.abs() < 0.06,
                        "{wall:?} {:?}: {have:?} {want:?}",
                        cfg.form
                    );
                }
            }
        }
    }
}
#[test]
fn an13_a_wall_kept_in_part_names_what_shows_instead() {
    // One large panel and the few small ones that a verbatim wall leaves out.
    // Behind those stand permanent panels, one of them behind the large one.
    let mut own = rect(O, T, [0., 5.4], [0.4, 2.4], 0., [0.5; 3], 39.).to_vec();
    let (mut back, mut front) = (vec![], vec![]);
    for i in 0..4 {
        let u = [i as f32 * 0.3, (i + 1) as f32 * 0.3];
        own.extend(rect(O, T, u, [0., 0.4], 0., [0.4; 3], 0.));
        back.extend(rect(O, T, u, [0., 0.4], -0.05, [0.4; 3], 0.));
        front.extend(rect(O, T, u, [0., 0.4], 0.05, [0.4; 3], 0.));
    }
    back.extend(rect(O, T, [2., 2.3], [1., 1.4], -0.05, [0.4; 3], 0.));
    let f = build(&own, &back, &cells());
    assert_eq!((f.kept.len(), f.quads.len()), (2, 0));
    assert_eq!(f.relies, (0..8).collect::<Vec<_>>());
    // In front they hide those panels: needed as before, for that reason.
    assert_eq!(build(&own, &front, &cells()).relies.len(), 8);
    // Kept whole, or with nothing left out, the wall needs none of them.
    assert!(build(&own, &back, &cells().full()).relies.is_empty());
    assert!(build(&own[..2], &back, &cells()).relies.is_empty());
}
/// Glass, m2, that lies under the backings of the result.
fn sunk(f: &Far) -> f32 {
    let flat = |q: &Quad| {
        let [a, b] = [0, 2].map(|i| [q.p[i][0], q.p[i][1]]);
        (
            [a[0].min(b[0]), a[1].min(b[1])],
            [a[0].max(b[0]), a[1].max(b[1])],
            q.p[0][2],
        )
    };
    let mut sum = 0.;
    for p in f.quads.iter().filter(|q| class(q.k) == Class::Glass) {
        for q in f.quads.iter().filter(|q| class(q.k) != Class::Glass) {
            let ((a, b, z), (c, d, front)) = (flat(p), flat(q));
            let meet = |i: usize| (b[i].min(d[i]) - a[i].max(c[i])).max(0.);
            sum += if front > z { meet(0) * meet(1) } else { 0. };
        }
    }
    sum
}
#[test]
fn a_joined_backing_stays_behind_every_pane_over_it() {
    // Two bays of one wall, their frames up to 5 cm apart. The panes differ, so
    // only the backings join, as far out as the outer one.
    let mut joined = [0; 2];
    for (i, deep) in [0f32, 0.008, 0.02, 0.035, 0.045].into_iter().enumerate() {
        for (a, b) in [(LAMP, DIM), (DIM, PALE), (LAMP, LAMP)] {
            for flip in [false, true] {
                let mut own = vec![];
                for j in 0..12 {
                    let u = [j as f32 * 0.9, (j + 1) as f32 * 0.9];
                    let first = (j < 6) != flip;
                    let (z, m) = if first { (0., a) } else { (deep, b) };
                    // One pane sits lower: with equal paint they stay apart too.
                    let y = if first { 0.6 } else { 0.9 };
                    for (y, m) in [([0., y], WALL), ([y, y + 1.], m), ([y + 1., 2.4], WALL)] {
                        own.extend(rect(O, T, u, y, z, m.0, m.1));
                    }
                }
                for cfg in plans() {
                    let f = build(&own, &[], &cfg);
                    assert!(
                        sunk(&f) < 1e-3,
                        "{deep} {flip} {:?}: {}",
                        cfg.form,
                        sunk(&f)
                    );
                    assert_eq!(f.stats.sunk, 0.);
                    if cfg.form == Form::Joined {
                        let backs = f.quads.iter().filter(|q| class(q.k) != Class::Glass);
                        joined[usize::from(i > 1)] += usize::from(backs.count() == 1);
                    }
                }
            }
        }
    }
    // Up to a centimetre they do join; farther apart the panes forbid it.
    assert!(joined[0] >= 12 && joined[1] == 0, "{joined:?}");
}
#[test]
fn an15_a_joined_backing_does_not_reach_over_a_window_beside_it() {
    // AN15, 4A: below the second cell's band a lit window, 35 cm back. The
    // first cell's backing reaches down a part of a sample farther.
    for low in [0.85f32, 0.9, 0.94] {
        for flip in [false, true] {
            let place = |i: usize| if flip { 1 - i } else { i } as f32 * 5.4;
            let mut own = vec![];
            for i in 0..6 {
                let [a, b] = [i as f32 * 0.9, (i + 1) as f32 * 0.9];
                let at = |i: usize| [place(i) + a, place(i) + b];
                for (c, y0) in [(0, low), (1, 1.)] {
                    own.extend(rect(O, T, at(c), [y0, 1.6], 0., WALL.0, WALL.1));
                    own.extend(rect(O, T, at(c), [1.6, 2.2], 0.01, DIM.0, DIM.1));
                    own.extend(rect(O, T, at(c), [2.2, 2.4], 0., WALL.0, WALL.1));
                }
                own.extend(rect(O, T, at(1), [0., 1.], -0.35, LAMP.0, LAMP.1));
            }
            for cfg in plans() {
                let f = build(&own, &[], &cfg);
                let u = [place(1), place(1) + 5.4];
                let lit = shows(&f, &own, &[], [u[0], 0.], [u[1], 1.])[0];
                assert!(
                    (lit - 5.4).abs() < 0.12,
                    "{low} {flip} {:?}: {lit}",
                    cfg.form
                );
                assert!(sunk(&f) < 1e-3 && f.stats.sunk == 0.);
            }
        }
    }
}
#[test]
fn an15_four_panes_do_not_climb_over_a_window_beside_them() {
    // AN15, 4B: the first two join under a window of another range, 75 mm out;
    // the next two would lift them over it.
    let mut joined = 0;
    for (three, four) in [(0.045f32, 0.078f32), (0.03, 0.07), (0., 0.)] {
        for d in [0.075f32, 0.08, 0.1] {
            let mut own = vec![];
            for (i, z) in [0., 0., three, four].into_iter().enumerate() {
                let low = if i == 0 { 0.94 } else { 1. };
                for j in 0..6 {
                    let u = (i * 6 + j) as f32 * 0.9;
                    own.extend(rect(O, T, [u, u + 0.9], [low, 2.4], z, DIM.0, DIM.1));
                }
            }
            let count = own.len();
            own.extend(rect(O, T, [5.4, 10.8], [0., 1.], d, LAMP.0, LAMP.1));
            for cfg in plans() {
                let mut f = super::build(&own, count, &[], &cfg);
                joined += usize::from(f.quads.len() < 4 && f.kept.is_empty());
                // The window itself comes with the other range.
                f.kept.extend(count as u32..own.len() as u32);
                let lit = shows(&f, &own, &[], [5.4, 0.], [10.8, 1.])[0];
                assert!(
                    (lit - 5.4).abs() < 0.02,
                    "{three} {four} {d} {:?}: {lit}",
                    cfg.form
                );
            }
        }
    }
    assert!(joined >= 6, "{joined}");
}
#[test]
fn an15_only_what_uncovers_a_window_comes_back() {
    let at = |u: [f32; 2], y: [f32; 2], d: f32, k: f32| rect(O, T, u, y, d, [0.3; 3], k);
    let pane = at([0., 2.], [0., 2.], 0., 37.);
    let ask = |stays: &[Face], lids: &[Face], front: &[[Face; 2]]| -> Vec<bool> {
        let front = front.concat();
        let got = super::guards(stays.to_vec(), lids, &front, &halves(&front));
        assert!(got.chunks(2).all(|p| p[0] == p[1]));
        got.chunks(2).map(|p| p[0]).collect()
    };
    let rail = at([0., 2.], [0., 0.7], 0.88, 33.);
    assert_eq!(ask(&pane, &[], &[rail]), [true]);
    // Beside it, behind it, too far out, or facing the other way: none.
    let mut away = rail;
    away.iter_mut().for_each(|f| f.p.swap(1, 2));
    let not = [
        at([2., 4.], [0., 0.7], 0.88, 33.),
        at([0., 2.], [0., 0.7], -0.1, 33.),
        at([0., 2.], [0., 0.7], 0.95, 33.),
        away,
    ];
    assert_eq!(ask(&pane, &[], &not), [false; 4]);
    // No pane, or only a wall behind it.
    assert_eq!(ask(&[], &[], &[rail]), [false]);
    assert_eq!(ask(&at([0., 2.], [0., 2.], 0., 0.), &[], &[rail]), [false]);
    // Something that stays hides the same part, here or in `lids`.
    let wall = at([0., 2.], [0., 1.], 0.4, 0.);
    assert_eq!(ask(&[pane, wall].concat(), &[], &[rail]), [false]);
    assert_eq!(ask(&pane, &wall, &[rail]), [false]);
    // Half of it only: the rail is needed for the rest.
    assert_eq!(
        ask(&pane, &at([0., 1.], [0., 1.], 0.4, 0.), &[rail]),
        [true]
    );
    // One of two that hide the same part is enough: the one that hides more.
    let more = at([0., 2.], [0., 0.9], 0.5, 33.);
    assert_eq!(ask(&pane, &[], &[rail, more]), [false, true]);
    assert_eq!(ask(&pane, &[], &[more, rail]), [true, false]);
    // Side by side both are.
    let two = [
        at([0., 1.], [0., 0.7], 0.88, 33.),
        at([1., 2.], [0., 0.7], 0.88, 33.),
    ];
    assert_eq!(ask(&pane, &[], &two), [true; 2]);
    // Small glass that comes back is looked after in turn.
    let (small, trim) = (
        at([0.5, 0.9], [0.5, 0.9], 0.3, 32.),
        at([0.6, 0.8], [0.6, 0.8], 0.5, 0.),
    );
    assert_eq!(ask(&pane, &[], &[small, trim]), [true; 2]);
}
#[test]
fn an15_glass_comes_back_only_where_it_was_seen() {
    let at = |u: [f32; 2], d: f32| rect(O, T, u, [0., 0.6], d, [0.03, 0.08, 0.1], 32.25);
    let front = [at([0., 0.6], 0.), at([1., 1.6], 0.), at([2., 2.6], 0.)].concat();
    // The first behind a wall, the second behind half of one.
    let wall = rect(O, T, [0., 1.3], [0., 1.], 0.3, [0.5; 3], 0.);
    let got = |lids: &[&[Face]]| super::shown(&front, &halves(&front), lids);
    assert_eq!(got(&[&wall]), [false, false, true, true, true, true]);
    assert_eq!(got(&[&[], &wall]), got(&[&wall]));
    assert_eq!(got(&[]), [true; 6]);
    // A sloped one as well.
    let roof = Face {
        p: [[0., 9., 0.], [0.6, 9., 0.], [0.6, 9.5, -0.5]],
        rgb: [0.1; 3],
        k: 32.,
        bent: false,
    };
    assert_eq!(super::shown(&[roof], &[0], &[&wall]), [true]);
}
/// OT8: twelve slats before one window, each below the limit, 0.018 m2 in all.
#[test]
fn ot8_slats_count_by_what_they_hide_together() {
    let at = |u: [f32; 2], y: [f32; 2], d: f32, k: f32| rect(O, T, u, y, d, [0.3; 3], k);
    let pane = at([0., 2.], [0., 2.], 0., 37.);
    let ask = |n: usize, w: f32, lids: &[Face]| {
        let slat = |i: usize| {
            let u = 0.8 + i as f32 * 0.08;
            at([u, u + w], [0.05, 0.2], 0.1, 33.)
        };
        let front: Vec<Face> = (0..n).flat_map(slat).collect();
        let kept = super::guards(pane.to_vec(), lids, &front, &halves(&front));
        // What is still uncovered of either half of the pane.
        let gone = front.iter().zip(&kept).filter(|f| !f.1).count();
        (kept.len() - gone, gone as f32 * w * 0.15 * 0.5)
    };
    for w in [0.01, 0.02] {
        let (kept, open) = ask(12, w, &[]);
        // Each half of the pane may keep a rest below the limit, no more.
        assert!(
            kept >= 20 && open <= 2. * super::SLIT as f32,
            "{w}: {kept}, {open}"
        );
    }
    // Too little even together, and nothing where a wall hides it anyway.
    assert_eq!(ask(12, 0.0005, &[]).0, 0);
    assert_eq!(ask(12, 0.01, &at([0., 2.], [0., 1.], 0.05, 0.)).0, 0);
}
