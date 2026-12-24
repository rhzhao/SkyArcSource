//! Dev-only conservative 1/8 terrain ceilings in an independent read-only
//! storage buffer (384x384 f32 = 589,824 bytes = 576 KiB = 0.5625 MiB).
//!
//! `height_tex` remains single-mip and bit-identical, `bed()` is untouched, and
//! `shaders/reflections.wgsl` is never modified on disk so `apple-native`
//! (`native_shaders.rs`) cannot see or be polluted by this buffer.
//!
//! Cell `(cx, cz)` covers posts `8*cx - 1 ..= 8*(cx + 1) + 1` (clamped to
//! `0..world::NODES`) in X and Z, storing `max(0.0, max(posts)) + 1.0`. Any
//! `relief_hit` march step with `q.y >= relief_ceiling(q.xz)` is strictly above
//! every nearby post and sea level, so skipping `bed(q.xz)` preserves march
//! steps, bisection, hit point, normal, and shading bit-for-bit.

use super::{array, world};
use std::ops::RangeInclusive;
use wgpu as w;

/// Group 0 binding for `relief_ceilings` in Dev (`optional_skin` shifts to 12).
pub(super) const BINDING: u32 = 11;
#[cfg(any())]
pub(super) const ARC49_BINDING: u32 = BINDING + 1;

/// 1/8 grid: 8 posts (128 m) per cell -> 3072 / 8 = 384 cells per axis.
const SHIFT: u32 = 3;
const STEP: usize = 1 << SHIFT;
const SIDE: usize = (world::NODES - 1) >> SHIFT;
/// Metres above the highest covered post (and sea level), far exceeding worst-
/// case f32 / fast-math barycentric rounding (< 2 mm) in `bed()`.
const MARGIN: f32 = 1.0;

const _: () = {
    assert!(world::NODES > STEP);
    assert!((world::NODES - 1) % STEP == 0);
    assert!(SIDE == 384);
};

const RELIEF_FN: &str = "fn relief_hit(p:vec3f,r:vec3f,best:Bounce,water:bool)->Bounce{\n";
const MARCH_OPEN: &str =
    "    let y=bed(q.xz);\n    if q.y<max(y,0.) && (!water || y>p.y+.26) {\n";
const MARCH_CLOSE: &str = "    }\n    if t>=best.d {break;}\n";

const DECL: &str = "\
@group(0) @binding(11) var<storage,read> relief_ceilings:array<f32>;\n\
const RELIEF_CEILING_SHIFT=3u;\n\
const RELIEF_CEILING_SIDE=384u;\n\
fn relief_ceiling(xz:vec2f)->f32{\n\
 let side=f32(RELIEF_CEILING_SIDE);\n\
 let cell=vec2u(clamp(xz*(side/49152.)+.5*side,vec2f(0.),vec2f(side-.001)));\n\
 return relief_ceilings[cell.y*RELIEF_CEILING_SIDE+cell.x];\n\
}\n";

const MARCH_OPEN_PATCHED: &str = "\
    if q.y<relief_ceiling(q.xz) {\n\
    let y=bed(q.xz);\n\
    if q.y<max(y,0.) && (!water || y>p.y+.26) {\n";

const MARCH_CLOSE_PATCHED: &str = "    }\n    }\n    if t>=best.d {break;}\n";

/// Build only the 1/8 conservative ceiling table directly from `posts`.
/// Allocates `n * n` f32s (576 KiB at `NODES = 3073`) plus one scratch row.
fn table(posts: &[f32], side: usize) -> Vec<f32> {
    assert_eq!(posts.len(), side * side);
    assert!(side > STEP && (side - 1) % STEP == 0);
    let n = (side - 1) >> SHIFT;
    let mut out = Vec::with_capacity(n * n);
    let mut row_max = vec![0.0_f32; side];
    for cz in 0..n {
        // The march also stops at sea level, so no ceiling is below 0 + MARGIN.
        row_max.fill(0.0);
        let v_lo = (cz * STEP).saturating_sub(1);
        let v_hi = ((cz + 1) * STEP + 1).min(side - 1);
        for v in v_lo..=v_hi {
            let row = &posts[v * side..][..side];
            for (high, &h) in row_max.iter_mut().zip(row) {
                assert!(h.is_finite(), "non-finite terrain post in row {v}: {h}");
                *high = high.max(h);
            }
        }
        for cx in 0..n {
            let u_lo = (cx * STEP).saturating_sub(1);
            let u_hi = ((cx + 1) * STEP + 1).min(side - 1);
            let high = row_max[u_lo..=u_hi].iter().fold(0.0_f32, |a, &h| a.max(h));
            out.push(high + MARGIN);
        }
    }
    assert_eq!(out.len(), n * n);
    out
}

/// Compute one 1/8 ceiling cell directly from `posts`.
#[allow(dead_code)]
fn cell_ceiling(posts: &[f32], side: usize, cx: usize, cz: usize) -> f32 {
    let v_lo = (cz * STEP).saturating_sub(1);
    let v_hi = ((cz + 1) * STEP + 1).min(side - 1);
    let u_lo = (cx * STEP).saturating_sub(1);
    let u_hi = ((cx + 1) * STEP + 1).min(side - 1);
    let mut high = 0.0_f32;
    for v in v_lo..=v_hi {
        let row = &posts[v * side..][..side];
        for &h in &row[u_lo..=u_hi] {
            assert!(h.is_finite(), "non-finite terrain post in row {v}: {h}");
            high = high.max(h);
        }
    }
    high + MARGIN
}

/// Inverse dependency mapping for dynamic terrain edits: given inclusive post
/// index ranges `u_range` (X) and `v_range` (Z) on a `side x side` grid,
/// return the inclusive ceiling cell ranges `(cx_range, cz_range)` that read
/// any modified post.
#[allow(dead_code)]
pub(super) fn affected_cells(
    u_range: RangeInclusive<usize>,
    v_range: RangeInclusive<usize>,
    side: usize,
) -> (RangeInclusive<usize>, RangeInclusive<usize>) {
    assert!(side > STEP && (side - 1) % STEP == 0);
    let n = (side - 1) >> SHIFT;
    let span = |r: RangeInclusive<usize>| {
        let (&lo, &hi) = (r.start(), r.end());
        assert!(lo <= hi && hi < side);
        let c_lo = lo.saturating_sub(2) >> SHIFT;
        let c_hi = ((hi + 1) >> SHIFT).min(n - 1);
        c_lo..=c_hi
    };
    (span(u_range), span(v_range))
}

/// Incrementally recompute only the ceiling cells affected by a dynamic
/// terrain edit in `u_range x v_range`. Any future partial `height_tex` update
/// must upload the updated cell rows before the next reflection draw.
#[allow(dead_code)]
pub(super) fn update_region(
    ceilings: &mut [f32],
    posts: &[f32],
    side: usize,
    u_range: RangeInclusive<usize>,
    v_range: RangeInclusive<usize>,
) -> (RangeInclusive<usize>, RangeInclusive<usize>) {
    assert_eq!(posts.len(), side * side);
    let n = (side - 1) >> SHIFT;
    assert_eq!(ceilings.len(), n * n);
    let (cx_range, cz_range) = affected_cells(u_range, v_range, side);
    for cz in cz_range.clone() {
        for cx in cx_range.clone() {
            ceilings[cz * n + cx] = cell_ceiling(posts, side, cx, cz);
        }
    }
    (cx_range, cz_range)
}

/// Independent read-only storage buffer built from the same `heights` slice as
/// `height_tex`, `ridge_mask`, and the terrain mesh.
pub(super) fn buffer(d: &w::Device, posts: &[f32]) -> w::Buffer {
    let data = table(posts, world::NODES);
    array(d, "Terrain relief ceilings", &data, w::BufferUsages::STORAGE)
}

/// Safe Dev-only WGSL assembly: adds the binding, `relief_ceiling()`, and the
/// conservative pre-check inside `relief_hit()` without modifying any shared
/// `.wgsl` file read by `apple-native`.
pub(super) fn source(scene: &str) -> String {
    for (name, anchor) in [
        ("relief_hit signature", RELIEF_FN),
        ("relief_hit march body", MARCH_OPEN),
        ("relief_hit march close", MARCH_CLOSE),
    ] {
        assert_eq!(
            scene.matches(anchor).count(),
            1,
            "relief ceilings: expected 1 match for {name}"
        );
    }
    let out = scene.replacen(RELIEF_FN, &format!("{DECL}{RELIEF_FN}"), 1);
    let out = out.replacen(MARCH_OPEN, MARCH_OPEN_PATCHED, 1);
    out.replacen(MARCH_CLOSE, MARCH_CLOSE_PATCHED, 1)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn table_matches_brute_force_and_exact_size() {
        assert_eq!(world::NODES, 3073);
        assert_eq!(world::SPAN, 24576.0);
        assert_eq!(SIDE * SIDE * std::mem::size_of::<f32>(), 589_824);

        const TEST_SIDE: usize = 65;
        let mut posts = vec![-240.0_f32; TEST_SIDE * TEST_SIDE];
        for (i, at) in [
            0,
            7,
            8,
            9,
            15,
            16,
            17,
            64,
            31 * TEST_SIDE + 32,
            40 * TEST_SIDE + 41,
            TEST_SIDE * TEST_SIDE - 1,
        ]
        .into_iter()
        .enumerate()
        {
            posts[at] = 300.0 + 170.0 * i as f32;
        }
        let got = table(&posts, TEST_SIDE);
        let n = (TEST_SIDE - 1) >> SHIFT;
        assert_eq!(got.len(), n * n);
        for cz in 0..n {
            for cx in 0..n {
                let mut high = 0.0_f32;
                for v in (cz * STEP).saturating_sub(1)..=((cz + 1) * STEP + 1).min(TEST_SIDE - 1) {
                    for u in
                        (cx * STEP).saturating_sub(1)..=((cx + 1) * STEP + 1).min(TEST_SIDE - 1)
                    {
                        high = high.max(posts[v * TEST_SIDE + u]);
                    }
                }
                assert_eq!(got[cz * n + cx], high + MARGIN, "cell ({cx}, {cz})");
            }
        }
    }

    #[test]
    fn table_matches_three_level_pyramid_level3() {
        const TEST_SIDE: usize = 65;
        let mut posts = vec![-120.0_f32; TEST_SIDE * TEST_SIDE];
        for v in 0..TEST_SIDE {
            for u in 0..TEST_SIDE {
                let h = ((u * 37 + v * 91) % 211) as f32 * 13.5 - 600.0;
                posts[v * TEST_SIDE + u] = h;
            }
        }
        // Reference: Opus v1 3-level mip pyramid, level 3 only.
        let mut half = (TEST_SIDE - 1) / 2;
        let mut cur = Vec::with_capacity(half * half);
        let mut rows = vec![0.0_f32; TEST_SIDE];
        for z in 0..half {
            rows.fill(0.0);
            for row in (2 * z).saturating_sub(1)..=(2 * z + 3).min(TEST_SIDE - 1) {
                for (hi, &h) in rows.iter_mut().zip(&posts[row * TEST_SIDE..][..TEST_SIDE]) {
                    *hi = hi.max(h);
                }
            }
            for x in 0..half {
                let near = &rows[(2 * x).saturating_sub(1)..=(2 * x + 3).min(TEST_SIDE - 1)];
                cur.push(near.iter().fold(0.0_f32, |a, &h| a.max(h)) + MARGIN);
            }
        }
        for _ in 1..SHIFT {
            let from = half;
            half /= 2;
            let mut next = Vec::with_capacity(half * half);
            for z in 0..half {
                for x in 0..half {
                    let at = 2 * z * from + 2 * x;
                    next.push(
                        cur[at]
                            .max(cur[at + 1])
                            .max(cur[at + from])
                            .max(cur[at + from + 1]),
                    );
                }
            }
            cur = next;
        }
        let direct = table(&posts, TEST_SIDE);
        assert_eq!(direct.len(), cur.len());
        for (i, (&a, &b)) in direct.iter().zip(&cur).enumerate() {
            assert_eq!(a.to_bits(), b.to_bits(), "cell {i}: {a} vs {b}");
        }
    }

    #[test]
    fn cell_coordinate_matches_bed_index_across_boundaries() {
        let edge = (world::NODES - 1) as f32;
        let side = SIDE as f32;
        let mut samples = vec![-24576.0_f32, -24574.0, -0.001, 0.0, 0.001, 24574.0, 24576.0];
        for c in 0..=SIDE {
            let x = c as f32 * 128.0 - 24576.0;
            samples.push(x - 1e-3);
            samples.push(f32::from_bits(x.to_bits().saturating_sub(1)));
            samples.push(x);
            samples.push(f32::from_bits(x.to_bits().saturating_add(1)));
            samples.push(x + 1e-3);
        }
        for x in samples {
            if !x.is_finite() {
                continue;
            }
            let uv_bed = (x * (edge / 49152.0) + 0.5 * edge).clamp(0.0, edge - 0.001);
            let m = uv_bed as usize;
            let uv_ceil = (x * (side / 49152.0) + 0.5 * side).clamp(0.0, side - 0.001);
            let c = uv_ceil as usize;
            assert!(c < SIDE);
            let u_lo = (c * STEP).saturating_sub(1);
            let u_hi = ((c + 1) * STEP + 1).min(world::NODES - 1);
            assert!(
                m >= u_lo && m + 1 <= u_hi,
                "x={x}: bed posts [{m}, {}] outside cell {c} window [{u_lo}, {u_hi}]",
                m + 1
            );
        }
    }

    #[test]
    fn source_binds_dev_slots_and_preserves_original_when_stripped() {
        let patched = source(super::super::SCENE);
        assert!(patched.contains(&format!(
            "@group(0) @binding({BINDING}) var<storage,read> relief_ceilings:array<f32>;"
        )));
        assert!(patched.contains(&format!("const RELIEF_CEILING_SHIFT={SHIFT}u;")));
        assert!(patched.contains(&format!("const RELIEF_CEILING_SIDE={SIDE}u;")));
        assert!(patched.contains("q.y<relief_ceiling(q.xz) {"));
        let restored = patched
            .replacen(DECL, "", 1)
            .replacen(MARCH_OPEN_PATCHED, MARCH_OPEN, 1)
            .replacen(MARCH_CLOSE_PATCHED, MARCH_CLOSE, 1);
        assert_eq!(restored, super::super::SCENE);

        let full = super::super::scene_source();
        assert!(full.contains("@group(0) @binding(11) var<storage,read> relief_ceilings:array<f32>;"));
        #[cfg(any())]
        {
            assert_eq!(ARC49_BINDING, 12);
            assert!(full.contains("@group(0) @binding(12) var optional_skin:texture_2d<f32>;"));
            assert!(!full.contains("@group(0) @binding(11) var optional_skin"));
        }
    }

    #[test]
    fn partial_update_matches_full_rebuild_for_raise_and_lower() {
        const TEST_SIDE: usize = 65;
        let mut posts = vec![-50.0_f32; TEST_SIDE * TEST_SIDE];
        let mut cur = table(&posts, TEST_SIDE);

        // 1. Raise a single peak right on a cell border (u=8, v=9).
        posts[9 * TEST_SIDE + 8] = 1450.0;
        update_region(&mut cur, &posts, TEST_SIDE, 8..=8, 9..=9);
        assert_eq!(cur, table(&posts, TEST_SIDE));

        // 2. Raise a multi-cell ridge touching map edges.
        for v in 0..=19 {
            for u in 54..=64 {
                posts[v * TEST_SIDE + u] = 2200.0 - (u as f32);
            }
        }
        update_region(&mut cur, &posts, TEST_SIDE, 54..=64, 0..=19);
        assert_eq!(cur, table(&posts, TEST_SIDE));

        // 3. Lower the border peak back below sea level; ceiling must shrink too.
        posts[9 * TEST_SIDE + 8] = -20.0;
        update_region(&mut cur, &posts, TEST_SIDE, 8..=8, 9..=9);
        assert_eq!(cur, table(&posts, TEST_SIDE));
    }

    #[test]
    #[should_panic(expected = "non-finite terrain post")]
    fn non_finite_post_panics() {
        const TEST_SIDE: usize = 17;
        let mut posts = vec![0.0_f32; TEST_SIDE * TEST_SIDE];
        posts[5 * TEST_SIDE + 7] = f32::NAN;
        let _ = table(&posts, TEST_SIDE);
    }
}
