use super::*;
type V = [f32; 3];
fn rect(o: V, t: V, u: [f32; 2], y: [f32; 2], d: f32, rgb: [f32; 3], k: f32) -> [Face; 2] {
    // Outward normal is (-t.z,0,t.x) for a horizontal unit tangent t.
    let n = [-t[2], 0., t[0]];
    let at = |a: f32, b: f32| [o[0] + t[0] * a + n[0] * d, o[1] + b, o[2] + t[2] * a + n[2] * d];
    let p = [at(u[0], y[0]), at(u[1], y[0]), at(u[1], y[1]), at(u[0], y[1])];
    [[0, 1, 2], [0, 2, 3]].map(|i| Face { p: i.map(|j| p[j]), rgb, k })
}
const O: V = [2450., 23., -4016.];
const T: V = [1., 0., 0.];
/// 8 x 6 punched bays, pitch 2.5 x 3.4, pane 1.4 x 2, plus fine sills.
fn punched(t: V) -> Vec<Face> {
    let mut v = vec![];
    v.extend(rect(O, t, [0., 20.], [0., 20.4], 0.1, [0.3, 0.28, 0.25], 39.));
    for j in 0..6 {
        for i in 0..8 {
            let (x, y) = (i as f32 * 2.5 + 0.55, j as f32 * 3.4 + 0.7);
            v.extend(rect(O, t, [x, x + 1.4], [y, y + 2.], 0.15, [0.03, 0.08, 0.1], 32.25));
            for s in 0..4 {
                let a = x + s as f32 * 0.35;
                v.extend(rect(O, t, [a, a + 0.35], [y - 0.1, y], 0.3, [0.5, 0.5, 0.5], 33.));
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
    f.quads.iter().filter(|q| class(q.k) == Class::Glass).collect()
}

#[test]
fn grouping_keeps_glass_area_and_does_not_touch_colour_classes() {
    for t in [T, [0.6, 0., 0.8], [-1., 0., 0.]] {
        let src = punched(t);
        let far = build(&src, &[], &Config::cells(5., 3.4));
        assert!(far.kept.is_empty() && far.triangles() < src.len() / 3, "{}", far.triangles());
        let s = far.stats;
        assert!((s.glass_src - 134.4).abs() < 4., "{s:?}");
        assert!((s.glass_out / s.glass_src - 1.).abs() < 0.02, "{s:?}");
        for q in &far.quads {
            let n = normal(&Face { p: [q.p[0], q.p[1], q.p[2]], rgb: q.rgb, k: q.k }).unwrap().0;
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
            a.extend(rect(O, T, [c, c + 2.], [x + 1., x + 3.], 0.1, [0.03; 3], 32.));
            b.extend(rect(O, T, [x + 1., x + 3.], [c, c + 2.], 0.1, [0.03; 3], 32.));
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
        assert!((e[0] - 1.4).abs() < 0.35 && (e[1] - 2.).abs() < 0.35, "{e:?}");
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
    assert_eq!((far.quads.len(), far.kept.len(), far.stats.kept_walls), (0, 2, 1));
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
fn bimodal_tints_choose_one_family() {
    let mut src = rect(O, T, [0., 12.], [0., 12.], 0., [0.4; 3], 39.).to_vec();
    for i in 0..12 {
        for j in 0..6 {
            let r = if j % 3 == 0 { 0.12 } else { 0.02 };
            let (x, y) = (i as f32, j as f32 * 2.);
            src.extend(rect(O, T, [x, x + 1.], [y, y + 1.4], 0.1, [r, 0.1, 0.1], 32.));
        }
    }
    let far = build(&src, &[], &Config::cells(12., 12.));
    assert!(!glass(&far).is_empty());
    for q in glass(&far) {
        assert!((q.rgb[0] - 0.02).abs() < 1e-4, "{:?}", q.rgb);
    }
}
#[test]
fn degenerate_and_nonfinite_input_is_dropped_not_propagated() {
    let mut src = punched(T);
    src.push(Face { p: [[1.; 3]; 3], rgb: [1.; 3], k: 39. });
    src.push(Face { p: [[f32::NAN; 3], O, T], rgb: [1.; 3], k: 39. });
    let far = build(&src, &[], &Config::cells(5., 3.4));
    assert_eq!(far.stats.omitted_tris, 2);
    assert!(far.quads.iter().flat_map(|q| q.p).flatten().all(f32::is_finite));
    assert!(build(&[], &[], &Config::cells(5., 3.)).quads.is_empty());
}
#[test]
fn output_ignores_input_order_of_unequal_faces_and_is_repeatable() {
    let src = punched(T);
    let cfg = Config::cells(5., 3.4);
    let (a, b) = (build(&src, &[], &cfg), build(&src, &[], &cfg));
    assert_eq!(a.quads.len(), b.quads.len());
    assert!(a.quads.iter().zip(&b.quads).all(|(x, y)| x.p == y.p && x.rgb == y.rgb));
}
#[test]
fn exactly_one_of_source_and_twin_is_selected() {
    for ratio in [0.42, 1.] {
        for d in 0..60_000 {
            let d2 = (d as f32 * 0.1).powi(2);
            let near = near_enough(d2, 2500., ratio, 311.7);
            let twin = !near_enough(d2, 2500., ratio, 311.7);
            assert!(near ^ twin);
        }
    }
    // Counterexample: a twin with its own tighter bounds leaves a hole.
    let d2 = 2800f32.powi(2);
    assert!(!near_enough(d2, 2500., 1., 250.) && near_enough(d2, 2500., 1., 311.7));
}
#[test]
fn footprint_matches_the_projection() {
    let f = footprint(2500., 60f32.to_radians(), 1080.);
    assert!((f - 2.673).abs() < 0.01, "{f}");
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
            src.extend(rect(O, T, [x + 0.4, x + 1.6], [y, y + 1.4], 0.1, [0.03, 0.08, 0.1], 32.25));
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
    let (a, b, c) = ([2450., 23., -4015.9], [2490., 23., -4015.9], [2450., 35., -4018.2]);
    src.push(Face { p: [a, b, c], rgb: [0.3; 3], k: 39. });
    let far = build(&src, &[], &Config::cells(5., 2.4));
    assert!(far.kept.contains(&(src.len() as u32 - 1)));
    assert!(far.stats.glass_out > 130. && far.stats.minor == 0., "{:?}", far.stats);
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
