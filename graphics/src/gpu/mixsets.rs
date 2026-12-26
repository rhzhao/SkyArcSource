//! Run-preserving `part == 3.5` routing for mixed city pages (`places[0]`) on Dev.
//!
//! Each tile in `m.scenery` is checked directly on its source vertices before
//! packing: a tile is marked `pure35` iff its index range is non-empty and every
//! indexed vertex has exact `v.part == 3.5` (which `SurveyVertex::quantize` maps
//! to `class = 127` and `unpack_survey` restores to exact flat-interpolated
//! `3.5`). At draw time, existing contiguous runs produced by `runs()` /
//! `survey::mirror_runs()` are NEVER split (avoiding the 231 D3 draw-split
//! counterexample): a run switches to `settlement_vs + page_fs` /
//! `mirror_page_fs` only when every tile already coalesced into that run is
//! `pure35`. Night and twilight renderers (`night_only`) keep the original path.

use crate::world::{Mesh, Tile};
use std::ops::Range;

/// Exact per-tile check on source vertices before quantization.
pub(super) fn classify_scenery(m: &Mesh) -> Box<[bool]> {
    m.scenery
        .iter()
        .map(|t| {
            !t.far.is_empty()
                && t.far.start < t.far.end
                && (t.far.end as usize) <= m.indices.len()
                && m.indices[t.far.start as usize..t.far.end as usize]
                    .iter()
                    .all(|&i| m.vertices.get(i as usize).is_some_and(|v| v.part == 3.5))
        })
        .collect()
}

/// Coalesce contiguous accepted tiles identically to `gpu::runs`, reporting
/// whether every tile inside each resulting run is `pure35`. Never splits a run.
pub(super) fn runs<'a>(
    tiles: &'a [Tile],
    pure35: &[bool],
    mut accept: impl FnMut(&'a Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), pure35.len());
    let mut range = 0..0;
    let mut all_pure = true;
    for (t, &p35) in tiles.iter().zip(pure35) {
        if !accept(t) {
            continue;
        }
        if range.is_empty() {
            range = t.far.clone();
            all_pure = p35;
        } else if range.end != t.far.start {
            draw(all_pure, range);
            range = t.far.clone();
            all_pure = p35;
        } else {
            range.end = t.far.end;
            all_pure &= p35;
        }
    }
    if !range.is_empty() {
        draw(all_pure, range);
    }
}

/// Coalesce contiguous visible mirror tiles identically to
/// `world::survey::mirror_runs`, reporting whether every tile in each resulting
/// run is `pure35`. Never splits a run.
pub(super) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    pure35: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    mut draw: impl FnMut(bool, bool, Range<u32>),
) {
    if pure35.is_empty() {
        crate::world::survey::mirror_runs(tiles, flags, visible, |dry, ix| draw(dry, false, ix));
        return;
    }
    assert_eq!(tiles.len(), flags.len());
    assert_eq!(tiles.len(), pure35.len());
    let mut pending: Option<(bool, bool, Range<u32>)> = None;
    for (idx, (tile, &dry)) in tiles.iter().zip(flags).enumerate() {
        if tile.far.is_empty() || !visible(tile) {
            continue;
        }
        let tile_pure = pure35[idx];
        if let Some((mode, all_pure, ix)) = &mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end = tile.far.end;
                *all_pure &= tile_pure;
                continue;
            }
        }
        if let Some((prev, prev_pure, ix)) = pending.replace((dry, tile_pure, tile.far.clone())) {
            draw(prev, prev_pure, ix);
        }
    }
    if let Some((mode, all_pure, ix)) = pending {
        draw(mode, all_pure, ix);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::{survey::SurveyVertex, Vertex};
    use glam::Vec3;

    fn tile(id: usize, far: Range<u32>) -> Tile {
        Tile {
            id,
            center: Vec3::ZERO,
            radius: 1.,
            reach: f32::INFINITY,
            far,
        }
    }

    fn vert(part: f32, info: f32) -> Vertex {
        Vertex {
            p: [100., 20., -200.],
            n: [0., 1., 0.],
            paint: [0.5, 0.5, 0.5, info],
            part,
        }
    }

    #[test]
    fn classify_scenery_requires_exact_part_3_5_on_every_indexed_vertex() {
        let mut m = Mesh::default();
        // Tile 0: pure 3.5 with fractional paint.w (must be accepted for SurveyVertex + page_fs).
        m.vertices
            .extend([vert(3.5, 32.25), vert(3.5, 37.25), vert(3.5, 1.375)]);
        // Tile 1: mixed with part=3.0.
        m.vertices
            .extend([vert(3.5, 0.), vert(3.0, 0.), vert(3.5, 0.)]);
        // Tile 2: mixed with part=3.51 (unrestored).
        m.vertices
            .extend([vert(3.5, 0.), vert(3.51, 0.), vert(3.5, 0.)]);
        // Tile 3: NaN part.
        m.vertices
            .extend([vert(3.5, 0.), vert(f32::NAN, 0.), vert(3.5, 0.)]);
        // Tile 4: part=7.0 water.
        m.vertices
            .extend([vert(7.0, 0.), vert(7.0, 0.), vert(7.0, 0.)]);
        m.indices = (0..15).collect();
        m.scenery = vec![
            tile(0, 0..3),
            tile(1, 3..6),
            tile(2, 6..9),
            tile(3, 9..12),
            tile(4, 12..15),
            tile(5, 15..15), // empty
            tile(6, 12..18), // out of bounds
        ];
        assert_eq!(
            &*classify_scenery(&m),
            &[true, false, false, false, false, false, false]
        );
    }

    #[test]
    fn runs_preserve_exact_ranges_and_never_split_mixed_runs() {
        let tiles = vec![
            tile(0, 0..6),
            tile(1, 6..12),
            tile(2, 12..18),
            tile(3, 18..24),
            tile(4, 24..30),
            tile(5, 30..36),
        ];
        let pure = [false, true, true, true, false, true];
        for mask in 0u32..(1 << 6) {
            let mut base = Vec::new();
            super::super::runs(&tiles, |t| (mask & (1 << t.id)) != 0, |r| base.push(r));
            let mut got = Vec::new();
            runs(
                &tiles,
                &pure,
                |t| (mask & (1 << t.id)) != 0,
                |p, r| got.push((p, r)),
            );
            let ranges: Vec<_> = got.iter().map(|(_, r)| r.clone()).collect();
            assert_eq!(
                ranges, base,
                "mask={mask:#b} must never split or alter runs"
            );
            for (is_pure, r) in got {
                let expected = tiles
                    .iter()
                    .enumerate()
                    .filter(|(_, t)| {
                        (mask & (1 << t.id)) != 0 && t.far.start >= r.start && t.far.end <= r.end
                    })
                    .all(|(i, _)| pure[i]);
                assert_eq!(is_pure, expected, "mask={mask:#b} range={r:?}");
            }
        }
    }

    #[test]
    fn mirror_runs_preserve_exact_ranges_and_dry_flags() {
        let tiles = vec![
            tile(0, 0..6),
            tile(1, 6..12),
            tile(2, 12..18),
            tile(3, 18..24),
            tile(4, 24..30),
        ];
        let flags = [true, true, false, false, false];
        let pure = [false, true, true, true, false];
        for mask in 0u32..(1 << 5) {
            let mut base = Vec::new();
            crate::world::survey::mirror_runs(
                &tiles,
                &flags,
                |t| (mask & (1 << t.id)) != 0,
                |dry, r| base.push((dry, r)),
            );
            let mut got = Vec::new();
            mirror_runs(
                &tiles,
                &flags,
                &pure,
                |t| (mask & (1 << t.id)) != 0,
                |dry, p, r| got.push((dry, p, r)),
            );
            let stripped: Vec<_> = got.iter().map(|(d, _, r)| (*d, r.clone())).collect();
            assert_eq!(
                stripped, base,
                "mask={mask:#b} mirror runs must match exactly"
            );
            for (_, is_pure, r) in got {
                let expected = tiles
                    .iter()
                    .enumerate()
                    .filter(|(_, t)| {
                        (mask & (1 << t.id)) != 0 && t.far.start >= r.start && t.far.end <= r.end
                    })
                    .all(|(i, _)| pure[i]);
                assert_eq!(is_pure, expected, "mask={mask:#b} mirror range={r:?}");
            }
        }
    }

    #[cfg(not(feature = "survey143"))]
    #[test]
    fn real_settlement_pure35_tiles_only_carry_part_3_5_class_127() {
        let m =
            crate::world::map_settlements(true, crate::world::lighting::Bake::Survey, Some(127));
        let pure = classify_scenery(&m);
        assert_eq!(pure.len(), m.scenery.len());
        let mut pure_tiles = 0usize;
        let mut mixed_tiles = 0usize;
        let mut pure_tris = 0usize;
        for (t, &is_pure) in m.scenery.iter().zip(pure.iter()) {
            if is_pure {
                pure_tiles += 1;
                pure_tris += (t.far.end - t.far.start) as usize / 3;
                for &idx in &m.indices[t.far.start as usize..t.far.end as usize] {
                    let v = &m.vertices[idx as usize];
                    assert_eq!(v.part, 3.5);
                    assert_eq!(SurveyVertex::quantize(v).normal_class[3], 127);
                }
            } else {
                mixed_tiles += 1;
            }
        }
        assert!(
            pure_tiles >= 250,
            "expected >=250 pure35 tiles, got {pure_tiles}"
        );
        assert!(
            mixed_tiles >= 50,
            "expected >=50 mixed tiles, got {mixed_tiles}"
        );
        assert!(
            pure_tris >= 3_000_000,
            "expected >=3M pure35 tris, got {pure_tris}"
        );
    }
}
