#[path = "batches219.rs"]
mod batch;
use batch::*;
use std::ops::Range;

fn rows(points: &[([f32; 3], i8)], fine: bool) -> Vec<u8> {
    let stride = if fine { 44 } else { 28 };
    let mut out = vec![0; points.len() * stride];
    for ((p, tag), v) in points.iter().zip(out.chunks_mut(stride)) {
        for (i, &x) in p.iter().enumerate() {
            v[i * 4..i * 4 + 4].copy_from_slice(&x.to_le_bytes());
        }
        if fine {
            v[40..44].copy_from_slice(&f32::from(*tag).to_le_bytes());
        } else {
            v[15] = *tag as u8;
        }
    }
    out
}
fn idx(ids: &[u16]) -> Vec<u8> {
    ids.iter().flat_map(|n| n.to_le_bytes()).collect()
}
fn page<'a>(kind: Source, v: &'a [u8], i: &'a [u8], ranges: &'a [Range<u32>]) -> Upload<'a> {
    Upload {
        key: Key {
            world: 8,
            upload: 41,
            source: kind,
            width: 2,
        },
        vertices: v,
        indices: i,
        parents: ranges,
    }
}
fn frame<'a>(selected: &'a [bool], draws: &'a [Range<u32>]) -> Frame<'a> {
    Frame {
        period: 1,
        library: 3,
        original_main: true,
        serial: 261,
        matrix_serial: 261,
        selection_serial: 261,
        world: 8,
        vp: [
            1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 0., 1., 0., 0., 1., 0.,
        ],
        origin: [0.; 4],
        selected,
        draws,
    }
}
#[test]
fn exact_coalesced_draw_or_retain() {
    let v = rows(
        &[([20., 0., 5.], 3), ([0., 0., 5.], 3), ([-20., 0., 5.], 7)],
        false,
    );
    let i = idx(&[0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 2, 2]);
    let p = [0..6, 6..12, 12..15];
    let u = page(Source::BaseCity, &v, &i, &p);
    let t = Table::build(u).unwrap();
    let full = frame(&[true; 3], &[0..15]);
    assert_eq!(
        t.observe(u, full).unwrap(),
        [Marker {
            ix: 0..15,
            outside: false
        }]
    );
    let gap = frame(&[true, false, true], &[0..6, 12..15]);
    let r = t.observe(u, gap).unwrap();
    assert_eq!(
        r,
        [
            Marker {
                ix: 0..6,
                outside: true
            },
            Marker {
                ix: 12..15,
                outside: true
            }
        ]
    );
    for altered in [&[0..6, 6..15][..], &[0..12], &[6..15], &[12..15, 0..6], &[]] {
        assert!(t
            .observe(
                u,
                Frame {
                    draws: altered,
                    ..full
                }
            )
            .is_none());
    }
    assert!(t
        .observe(
            u,
            Frame {
                draws: &[0..15],
                ..gap
            }
        )
        .is_none());
    assert!(t.observe(u, frame(&[false; 3], &[])).unwrap().is_empty());
}
#[test]
fn animated_invalid_near_and_edges_never_mark() {
    let i = idx(&[0, 1, 2]);
    for class in 0..=127 {
        let v = rows(
            &[
                ([20., 0., 5.], 3),
                ([21., 0., 5.], class),
                ([21., 1., 5.], 3),
            ],
            false,
        );
        let u = page(Source::BaseCity, &v, &i, &[0..3]);
        let r = Table::build(u)
            .unwrap()
            .observe(u, frame(&[true], &[0..3]))
            .unwrap();
        assert_eq!(
            r[0].outside,
            matches!(class, 0 | 1 | 3 | 7 | 8 | 9 | 85 | 86 | 89 | 90 | 127)
        );
    }
    for p in [
        [0., 0., 5.],
        [20., 0., 1.],
        [20., 0., -1.],
        [5., 0., 5.],
        [6., 0., 5.],
        [5., 5., 5.],
    ] {
        let v = rows(&[([20., 0., 5.], 0), (p, 0), ([21., 1., 5.], 0)], false);
        let u = page(Source::RidgeScenery, &v, &i, &[0..3]);
        assert!(
            !Table::build(u)
                .unwrap()
                .observe(u, frame(&[true], &[0..3]))
                .unwrap()[0]
                .outside
        );
    }
    for x in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
        let v = rows(&[([x, 1., 5.], 0); 3], false);
        assert!(Table::build(page(Source::RidgeTiles, &v, &i, &[0..3])).is_none());
    }
}
#[test]
fn never_consume_decoration_or_replace_residency() {
    let v = rows(&[([20., 0., 5.], 0), ([1., 0., 5.], 87)], true);
    let i = idx(&[0, 0, 0, 1, 1, 1]);
    let u = page(Source::Fine { tile: 125, cut: 3 }, &v, &i, &[0..3]);
    let t = Table::build(u).unwrap();
    let f = frame(&[true], &[0..3]);
    assert!(t.observe(u, f).unwrap()[0].outside);
    let v2 = v.clone();
    assert!(t.observe(Upload { vertices: &v2, ..u }, f).is_none());
    for n in 0..11 {
        let mut stale = u;
        let mut bad = f;
        match n {
            0 => stale.key.world += 1,
            1 => stale.key.upload += 1,
            2 => stale.key.source = Source::Fine { tile: 126, cut: 3 },
            3 => bad.serial += 1,
            4 => bad.original_main = false,
            5 => bad.selection_serial += 1,
            6 => bad.vp[4] = f32::NAN,
            7 => bad.period = 2,
            8 => bad.library = 2,
            9 => bad.world += 1,
            _ => bad.origin[3] = 1.,
        }
        assert!(t.observe(stale, bad).is_none());
    }
    assert!(Table::build(Upload {
        parents: &[0..6],
        ..u
    })
    .is_none());
    let v = rows(&[([20., 0., 5.], 87)], true);
    let u = Upload { vertices: &v, ..u };
    assert!(!Table::build(u).unwrap().observe(u, f).unwrap()[0].outside);
}
#[test]
fn widths_alignment_and_unknown_upload() {
    let mut v = rows(&[([20., 0., 5.], 0)], false);
    let i = idx(&[0; 6]);
    let mut u = page(Source::RidgeTiles, &v, &i, &[0..3, 3..6]);
    assert!(Table::build(u)
        .unwrap()
        .observe(u, frame(&[false, true], &[3..6]))
        .is_none());
    for p in [&[0..4][..], &[1..3], &[0..9], &[0..3, 0..3]] {
        assert!(Table::build(Upload { parents: p, ..u }).is_none());
    }
    assert!(Table::build(Upload {
        indices: &idx(&[0, 1, 0]),
        parents: &[0..3],
        ..u
    })
    .is_none());
    u.key.upload = 0;
    assert!(Table::build(u).is_none());
    v.resize(65537 * 28, 0);
    let mut wide = page(Source::BaseCity, &v, &[0; 12], &[0..3]);
    wide.key.width = 4;
    assert!(
        Table::build(wide)
            .unwrap()
            .observe(wide, frame(&[true], &[0..3]))
            .unwrap()[0]
            .outside
    );
}

#[test]
fn finite_backdrop_vetoes_only_its_original_draw() {
    for width in [2, 4] {
        let mut v = rows(&[([20., 0., 5.], 0), ([-62576., 0., 5.], 0)], false);
        let ids = [0u16, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
        let i = if width == 2 {
            idx(&ids)
        } else {
            v.resize(65537 * 28, 0);
            v.copy_within(28..56, 65536 * 28);
            ids.iter()
                .flat_map(|&id| (u32::from(id) * 65536).to_le_bytes())
                .collect()
        };
        for source in [Source::RidgeTiles, Source::RidgeScenery, Source::BaseCity] {
            let mut u = page(source, &v, &i, &[0..6, 6..12, 12..18]);
            u.key.width = width;
            let t = Table::build(u).unwrap();
            let m = |ix, outside| Marker { ix, outside };
            assert_eq!(
                t.observe(u, frame(&[true; 3], &[0..18])).unwrap(),
                [m(0..18, false)]
            );
            assert_eq!(
                t.observe(u, frame(&[true, false, true], &[0..6, 12..18]))
                    .unwrap(),
                [m(0..6, true), m(12..18, true)]
            );
            assert!(t
                .observe(u, frame(&[true, false, true], &[0..18]))
                .is_none());
            let disjoint = Upload {
                parents: &[6..9, 12..18],
                ..u
            };
            assert_eq!(
                Table::build(disjoint)
                    .unwrap()
                    .observe(disjoint, frame(&[true; 2], &[6..9, 12..18]))
                    .unwrap(),
                [m(6..9, false), m(12..18, true)]
            );
        }
    }
}

#[test]
fn finite_bound_is_inclusive_and_never_clamped() {
    let i = idx(&[0; 3]);
    for axis in 0..3 {
        for sign in [-1., 1.] {
            for value in [
                32768.,
                f32::from_bits(32768f32.to_bits() + 1),
                33000.,
                f32::MAX,
            ] {
                let mut p = [20., 0., 5.];
                p[axis] = sign * value;
                let v = rows(&[(p, 0)], true);
                let u = page(Source::Fine { tile: 0, cut: 3 }, &v, &i, &[0..3]);
                let mut f = frame(&[true], &[0..3]);
                // Keep w positive by moving the depth axis off the boundary axis.
                if axis == 2 {
                    f.vp[11] = 0.;
                    f.vp[3] = 1.;
                    f.vp[0] = 0.;
                    f.vp[8] = 1.;
                }
                assert_eq!(
                    Table::build(u).unwrap().observe(u, f).unwrap()[0].outside,
                    value == 32768.
                );
            }
        }
    }
}

#[test]
fn overrange_never_masks_malformed_tail() {
    for bad in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
        let v = rows(&[([-62576., 0., 5.], 0), ([-62576., bad, 5.], 0)], false);
        for ids in [[1, 0, 0], [0, 0, 1], [0, 0, 2]] {
            assert!(Table::build(page(Source::RidgeTiles, &v, &idx(&ids), &[0..3])).is_none());
        }
        assert!(Table::build(page(
            Source::RidgeTiles,
            &v,
            &idx(&[0, 0, 0, 1, 0, 0]),
            &[0..3, 3..6]
        ))
        .is_none());
    }
}
