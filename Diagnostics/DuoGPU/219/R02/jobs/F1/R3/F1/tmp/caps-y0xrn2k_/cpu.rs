//! Standalone CPU tests. The driver inserts the unmodified 218 mirror_runs.
use std::ops::Range;

mod world {
    use super::*;
    #[derive(Clone)]
    pub struct Tile {
        pub id: usize,
        pub far: Range<u32>,
    }
    #[derive(Clone, Copy)]
    pub struct Vertex {
        pub p: [f32; 3],
        pub n: [f32; 3],
        pub paint: [f32; 4],
        pub part: f32,
    }
}
use world::{Tile, Vertex};
mod jf1_caps;
use jf1_caps::Page;

pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (tile, &dry) in tiles.iter().zip(flags) {
        if tile.far.is_empty() || !visible(tile) {
            continue;
        }
        if let Some((mode, ix)) = &mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end = tile.far.end;
                continue;
            }
        }
        if let Some((prev, ix)) = pending.replace((dry, tile.far.clone())) {
            draw(prev, ix);
        }
    }
    if let Some((mode, ix)) = pending {
        draw(mode, ix);
    }
}



fn vertex(k: f32) -> Vertex {
    Vertex {
        p: [1484., 58., -2975.],
        n: [0.6, -0.8, 0.],
        paint: [0.24, 0.32, 0.57, k],
        part: 3.5,
    }
}

fn main() {
    let tiles: Vec<_> = (0..5)
        .map(|i| Tile {
            id: i,
            far: (6 * i as u32)..(6 * i as u32 + 6),
        })
        .collect();
    let ix: Vec<u32> = (0..30).collect();
    let mut v = vec![vertex(0.); 30];
    let ok = [
        0, 33, 34, 35, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 53, 61, 64, 65, 66, 67,
    ];
    for k in -128..=127 {
        v[..6].fill(vertex(k as f32));
        let p = Page::build(1, &v, &ix, &tiles).unwrap();
        assert_eq!(p.flags(1, &tiles, 30).unwrap()[0], ok.contains(&k));
    }
    for k in [
        -0.,
        32.25,
        38.01,
        -1.,
        48.5,
        f32::NAN,
        f32::INFINITY,
        f32::NEG_INFINITY,
    ] {
        v[..6].fill(vertex(k));
        assert!(
            !Page::build(1, &v, &ix, &tiles)
                .unwrap()
                .flags(1, &tiles, 30)
                .unwrap()[0]
        );
    }
    for bad in [
        Vertex {
            part: 3.51,
            ..vertex(0.)
        },
        Vertex {
            n: [0., 1., 0.],
            ..vertex(0.)
        },
        Vertex {
            p: [0., f32::NAN, 1.],
            ..vertex(0.)
        },
        Vertex {
            paint: [0., f32::INFINITY, 1., 0.],
            ..vertex(0.)
        },
        vertex(37.),
        vertex(35.), // safe corners but heterogeneous triangle
    ] {
        v[..6].fill(vertex(38.));
        for j in 0..6 {
            v[j] = bad;
            let p = Page::build(1, &v, &ix, &tiles).unwrap();
            assert_eq!(
                p.flags(1, &tiles, 30).unwrap(),
                &[false, true, true, true, true]
            );
            v[j] = vertex(38.);
        }
    }
    // An immutable page retains its original flags across a replacement.
    let old = Page::build(1, &v, &ix, &tiles).unwrap();
    v[6..12].fill(vertex(37.));
    v[18..24].fill(vertex(59.));
    let new = Page::build(1, &v, &ix, &tiles).unwrap();
    assert_eq!(old.flags(1, &tiles, 30).unwrap(), &[true; 5]);
    assert_eq!(
        new.flags(1, &tiles, 30).unwrap(),
        &[true, false, true, false, true]
    );
    assert!(new.flags(1, &tiles[..4], 30).is_none());
    assert!(new.flags(1, &tiles, 33).is_none());
    for changed in [0, 1, 2, 3, 4] {
        let mut wrong = tiles.clone();
        wrong[changed].id = 99;
        assert!(new.flags(1, &wrong, 30).is_none() && Page::build(1, &v, &ix, &wrong).is_none());
        wrong[changed].id = changed;
        wrong[changed].far.end -= 1;
        assert!(new.flags(1, &wrong, 30).is_none() && Page::build(1, &v, &ix, &wrong).is_none());
    }
    let odd = [Tile { id: 0, far: 0..3 }, Tile { id: 1, far: 3..6 }];
    let g = jf1_caps::generation();
    assert!(g > 0 && jf1_caps::generation() > g);
    assert!(old.flags(0, &tiles, 30).is_none() && old.flags(2, &tiles, 30).is_none());
    assert!(Page::build(0, &v, &ix, &tiles).is_none());
    let good = Page::build(g, &v, &ix[..6], &odd).unwrap();
    assert_eq!(good.flags(g, &odd, 6).unwrap(), &[true, true]);
    let mut changed = v.clone();
    changed[3] = vertex(37.);
    assert!(Page::build(g, &changed, &ix[..6], &odd).is_none());
    let joined = [odd[0].clone(), odd[1].clone(), Tile { id: 2, far: 6..12 }];
    changed[6..12].fill(vertex(0.));
    let joined_page = Page::build(g, &changed, &ix[..12], &joined).unwrap();
    assert_eq!(
        joined_page.flags(g, &joined, 12).unwrap(),
        &[false, false, true]
    );
    for mask in 0..256 {
        let mut vertices = vec![vertex(0.); 24];
        let pair_tiles: Vec<_> = (0..8)
            .map(|i| Tile {
                id: i,
                far: (i as u32 * 3)..(i as u32 * 3 + 3),
            })
            .collect();
        for i in 0..8 {
            if mask & (1 << i) == 0 {
                vertices[i * 3] = vertex(37.);
            }
        }
        if let Some(page) = Page::build(g, &vertices, &ix[..24], &pair_tiles) {
            let flags = page.flags(g, &pair_tiles, 24).unwrap();
            for i in 0..8 {
                assert_eq!(flags[i], flags[i ^ 1]);
                assert_eq!(flags[i], (mask >> (i & !1)) & 3 == 3);
            }
        }
    }
    assert!(Page::build(1, &v, &ix[..29], &tiles).is_none());
    assert!(Page::build(1, &v, &ix, &tiles[..4]).is_none());
    assert!(Page::build(1, &v[..29], &ix, &tiles).is_none());
    assert!(Page::build(1, &[], &[], &[]).is_none());
    assert!(Page::build(1, &[vertex(59.); 30], &ix, &tiles).is_none());
    let mut runs = 0;
    for mask in 0..32 {
        let mut v = vec![vertex(33.); 30];
        for i in 0..5 {
            if mask & (1 << i) == 0 {
                v[(i * 6)..(i * 6 + 6)].fill(vertex(32.));
            }
        }
        let page = Page::build(1, &v, &ix, &tiles);
        for vis in 0..32 {
            let flags = page
                .as_ref()
                .and_then(|p| p.flags(1, &tiles, 30))
                .unwrap_or(&[false; 5]);
            let visible = |t: &Tile| vis & (1 << t.id) != 0;
            let expected: Vec<_> = tiles
                .iter()
                .filter(|t| visible(t))
                .flat_map(|t| t.far.clone().map(move |i| (i, mask & (1 << t.id) != 0)))
                .collect();
            let mut order = Vec::new();
            let mut prev = None;
            mirror_runs(&tiles, flags, visible, |short, r| {
                assert_ne!(prev, Some((short, r.start)));
                prev = Some((short, r.end));
                order.extend(r.map(|i| (i, short)));
                runs += 1;
            });
            assert_eq!(order, expected);
            let mut receipt = jf1_caps::Frame {
                quality: 2,
                library: 1,
                companion_sha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                ..Default::default()
            };
            let mut got = Vec::new();
            let mut segments = Vec::new();
            receipt.encode(
                &tiles,
                page.as_ref().and_then(|p| p.flags(1, &tiles, 30)),
                visible,
                |short, r| {
                    segments.push((short, r.clone()));
                    got.extend(r.map(|i| (i, short)));
                },
            );
            assert_eq!(got, expected);
            assert_eq!(receipt.qualified(), mask & vis != 0);
            assert_eq!(receipt.visible_tiles, expected.len() as u64 / 6);
            assert_eq!(
                receipt.short_tiles,
                expected.iter().filter(|p| p.1).count() as u64 / 6
            );
            assert_eq!(receipt.visible_triangles, receipt.visible_tiles * 2);
            assert_eq!(receipt.short_triangles, receipt.short_tiles * 2);
            assert_eq!(receipt.runs, segments.len() as u64);
            assert_eq!(
                receipt.short_runs,
                segments.iter().filter(|p| p.0).count() as u64
            );
            assert_eq!(
                receipt.baseline_runs,
                (0..5)
                    .filter(|i| vis & (1 << i) != 0 && (i == &0 || vis & (1 << (i - 1)) == 0))
                    .count() as u64
            );
            receipt.quality = 1;
            receipt.library = 3;
            assert_eq!(receipt.qualified(), mask & vis != 0);
            receipt.quality = 2;
            assert!(!receipt.qualified());
            receipt.quality = 1;
            receipt.library = 4;
            assert!(!receipt.qualified());
        }
    }
    println!("PASS 256 integer tags, 8 noncanonical, edits, invalid evidence, odd UInt16, 1024 visibility x material masks, {runs} runs");
}
