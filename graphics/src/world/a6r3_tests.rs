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
            let n = normal(&Face {
                p: [q.p[0], q.p[1], q.p[2]],
                rgb: q.rgb,
                k: q.k,
                bent: false,
            })
            .unwrap()
            .0;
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

// ---- third round: OT2, AN3, AN4. Each also shows the old rule failing. ----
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
fn rounds() -> [Config; 2] {
    let c = Config::cells(5.4, 2.4);
    [Config { round2: true, ..c }, c]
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
    let [old, new] = rounds().map(|c| build(&own, &base, &c));
    assert!(old.quads.iter().any(|q| q.k == 39. && depth(q) > 0.4));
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
        let [old, new] = rounds().map(|c| build(&own, &[], &c));
        assert!(old.kept.is_empty() && new.kept.is_empty());
        assert!(
            (share(&old, other) - 4. / 9.).abs() > 0.4,
            "the old rule used to mix them"
        );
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
    let [old, new] = rounds().map(|c| build(&own, &[], &c));
    assert!(old.kept.is_empty() && new.kept.is_empty());
    assert!(old.stats.lit_src > 0.8 && old.stats.lit_out == 0.);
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
    let [old, new] = rounds().map(|c| build(&own, &[], &c));
    assert!(old.kept.is_empty() && !old.quads.is_empty());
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
    let [old, new] = rounds().map(|c| build(&own, &[], &c));
    assert!(
        worst(&new) < 0.08 && worst(&old) > 0.11,
        "{} {}",
        worst(&old),
        worst(&new)
    );
}
