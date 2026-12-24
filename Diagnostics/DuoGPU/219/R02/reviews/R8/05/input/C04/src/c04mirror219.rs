//! 219 · C04 R5 · J05-R3-01 C04 share, independent source, NOT in 221.
//! Mirror-view tight boxes per parent and real-input validity for a later
//! V1 whole-parent cull inside `reflected_runs`. Pure CPU, no state across
//! frames, nothing borrowed from the main view. It only proves that a whole
//! parent cannot produce a fragment in the planar sea mirror; it never
//! splits, reorders or changes the dry/clipped choice of `mirror_runs`.
//!
//! Facts from the frozen source (identical in 218 and dev221c):
//! - `Uniforms::mirror()` folds the reflection about world y = 0 into
//!   `rev.vp`, so a box is tested in *unreflected* world space against
//!   planes of `rev.vp` (the reflection is already inside the matrix).
//! - Clipped mirror pipelines (`facade_clip_fs`, `mirror_land_fs`) discard
//!   world y < 0. The no-discard (dry) path is used only when every vertex
//!   of the parent is static_dry (y > 1.0), per `MirrorFlags`.
//! - Mirror LOD is `range(t, 0.18)` and selection `visible(&sides, t)`; this
//!   module does not replace either, it only adds a proof after them.
use crate::world::{Tile, Vertex};

pub(crate) type Box3 = [f32; 6];
const WORLD: f32 = 32768.;

/// One parent as the mirror pass sees it.
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct MirrorParent {
    /// Exact AABB of every stored position the parent indexes.
    pub full: Box3,
    /// The part that can survive the mirror pass: above y = 0 for the
    /// clipped path; the full box for the dry path. None: nothing survives
    /// (clipped and entirely below the sea), the mirror never shows it.
    pub tight: Option<Box3>,
    /// `MirrorFlags` state used by `mirror_runs` for this parent.
    pub dry: bool,
}

/// Why a page cannot take part (the whole page then keeps the A mirror path).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Invalid {
    Layout,
    Flags,
    MovingPart,
    NonFinite,
    /// MirrorFlags says dry but some vertex is at or below y = 1.0.
    DryMismatch,
}

pub(crate) struct MirrorTable {
    pub generation: u64,
    pub parents: Vec<MirrorParent>,
}

impl MirrorTable {
    /// Same generation as the page buffers and its MirrorFlags; any other
    /// value makes the caller fall back to the A mirror path.
    pub(crate) fn matches(&self, tiles: &[Tile], generation: u64) -> bool {
        self.generation == generation && self.parents.len() == tiles.len()
    }
}

/// Build from the same immutable Mesh as Geometry::page(), before the
/// vertices are dropped. `dry` is `MirrorFlags::scenery` for this page.
/// Only compact facade pages (every vertex part 3.5) are accepted.
pub(crate) fn mirror_table(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    dry: &[bool],
    generation: u64,
) -> Result<MirrorTable, Invalid> {
    if dry.len() != tiles.len() || tiles.is_empty() {
        return Err(Invalid::Flags);
    }
    let len = u32::try_from(indices.len()).map_err(|_| Invalid::Layout)?;
    let mut at = 0;
    let mut parents = Vec::with_capacity(tiles.len());
    for (t, &dry) in tiles.iter().zip(dry) {
        if t.far.start != at
            || t.far.end > len
            || t.far.is_empty()
            || t.far.start % 3 != 0
            || t.far.end % 3 != 0
        {
            return Err(Invalid::Layout);
        }
        at = t.far.end;
        let mut b = [
            f32::INFINITY,
            f32::INFINITY,
            f32::INFINITY,
            f32::NEG_INFINITY,
            f32::NEG_INFINITY,
            f32::NEG_INFINITY,
        ];
        for &i in &indices[t.far.start as usize..t.far.end as usize] {
            let v = vertices.get(i as usize).ok_or(Invalid::Layout)?;
            if v.part != 3.5 {
                return Err(Invalid::MovingPart);
            }
            if !v.p.iter().all(|x| x.is_finite() && x.abs() <= WORLD) {
                return Err(Invalid::NonFinite);
            }
            for j in 0..3 {
                b[j] = b[j].min(v.p[j]);
                b[j + 3] = b[j + 3].max(v.p[j]);
            }
        }
        if dry && b[1] <= 1.0 {
            return Err(Invalid::DryMismatch);
        }
        let tight = if dry {
            Some(b)
        } else if b[4] < 0. {
            None
        } else {
            let mut c = b;
            c[1] = c[1].max(0.);
            Some(c)
        };
        parents.push(MirrorParent {
            full: b,
            tight,
            dry,
        });
    }
    if at != len {
        return Err(Invalid::Layout);
    }
    Ok(MirrorTable {
        generation,
        parents,
    })
}

/// Accept only a well-formed mirror view-projection: finite, inside the
/// bounded domain, infinite reverse Z (row 2 has no xyz terms and a positive
/// near constant), unit w row, non-degenerate x/y rows. Same gate as the
/// main-view `View::new` in v219.rs; the mirror reflection keeps these
/// properties (it only touches the y column and translation). R5, N05-R4-04.
pub(crate) fn valid_view(rev_vp: &[f32; 16], origin: &[f32; 4]) -> bool {
    if !rev_vp.iter().all(|x| x.is_finite() && x.abs() <= 65536.)
        || !origin[..3]
            .iter()
            .all(|x| x.is_finite() && x.abs() <= WORLD)
        || [rev_vp[2], rev_vp[6], rev_vp[10]] != [0.; 3]
        || !(0.01..=16.).contains(&rev_vp[14])
    {
        return false;
    }
    let norm = |row: usize| {
        (0..3)
            .map(|j| f64::from(rev_vp[j * 4 + row]).powi(2))
            .sum::<f64>()
    };
    (0.99..=1.01).contains(&norm(3))
        && [0, 1]
            .into_iter()
            .all(|r| (0.001..=4096.).contains(&norm(r)))
}

/// A box is usable only when finite, ordered and inside the static world.
pub(crate) fn valid_box(b: &Box3) -> bool {
    b.iter().all(|x| x.is_finite() && x.abs() <= WORLD) && (0..3).all(|j| b[j] <= b[j + 3])
}

/// Conservative outside test of a box against the four side planes of a
/// mirror view-projection (`rev.vp`, column-major, world-minus-origin
/// frame as in scene.rs). f64 with an explicit error allowance; never
/// rejects on near/far. Returns the plane index 1..=4 or 0 (keep).
/// R5: the error magnitude starts from the *unsigned* constant terms
/// |vp15| + |vp(12+axis)| (R4 used |c| after cancellation, N05-R4-04),
/// and any invalid view or box keeps the parent.
pub(crate) fn outside(rev_vp: &[f32; 16], origin: &[f32; 4], b: &Box3) -> u8 {
    if !valid_view(rev_vp, origin) || !valid_box(b) {
        return 0;
    }
    for (k, (axis, sign)) in [(0usize, 1.0f64), (0, -1.), (1, 1.), (1, -1.)]
        .into_iter()
        .enumerate()
    {
        let mut n = [0f64; 3];
        let mut c = f64::from(rev_vp[15]) + sign * f64::from(rev_vp[12 + axis]);
        let mut mag = f64::from(rev_vp[15]).abs() + f64::from(rev_vp[12 + axis]).abs();
        for j in 0..3 {
            let a = f64::from(rev_vp[4 * j + 3]);
            let s = f64::from(rev_vp[4 * j + axis]);
            n[j] = a + sign * s;
            c -= n[j] * f64::from(origin[j]);
            mag += (a.abs() + s.abs()) * (f64::from(WORLD) + f64::from(origin[j]).abs());
        }
        let allow = 1. + 32. * f64::from(f32::EPSILON) * mag;
        let mut best = c + allow;
        for j in 0..3 {
            best += n[j] * f64::from(if n[j] >= 0. { b[j + 3] } else { b[j] });
        }
        if best < 0. {
            return k as u8 + 1;
        }
    }
    0
}

/// Whole-parent verdict for the mirror pass: true only when the parent
/// cannot produce a mirror fragment (nothing above water on the clipped
/// path, or the tight box strictly outside one side plane of `rev.vp`).
pub(crate) fn skip_parent(p: &MirrorParent, rev_vp: &[f32; 16], origin: &[f32; 4]) -> bool {
    match &p.tight {
        None => true,
        Some(b) => outside(rev_vp, origin, b) != 0,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use glam::Vec3;

    fn v(p: [f32; 3]) -> Vertex {
        Vertex {
            p,
            n: [0.6, -0.8, 0.],
            paint: [0.5, 0.5, 0.5, 1.],
            part: 3.5,
        }
    }
    fn quad(vs: &mut Vec<Vertex>, ix: &mut Vec<u32>, x: f32, y0: f32, y1: f32) {
        let i = vs.len() as u32;
        vs.extend([[x, y0, 0.], [x + 8., y0, 0.], [x + 8., y1, 0.], [x, y1, 0.]].map(v));
        ix.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    fn tile(far: std::ops::Range<u32>) -> Tile {
        Tile {
            center: Vec3::ZERO,
            radius: 1.,
            reach: f32::INFINITY,
            id: 0,
            far,
        }
    }

    #[test]
    fn tight_boxes_follow_the_mirror_clip() {
        let (mut vs, mut ix) = (vec![], vec![]);
        quad(&mut vs, &mut ix, 0., 5., 20.); // dry
        quad(&mut vs, &mut ix, 20., -3., 6.); // crosses the sea: clipped
        quad(&mut vs, &mut ix, 40., -9., -2.); // pier under water: clipped
        let tiles = vec![tile(0..6), tile(6..12), tile(12..18)];
        let t = mirror_table(&vs, &ix, &tiles, &[true, false, false], 7).unwrap();
        assert!(t.matches(&tiles, 7) && !t.matches(&tiles, 8));
        assert_eq!(t.parents[0].tight, Some(t.parents[0].full));
        assert_eq!(t.parents[1].tight.unwrap()[1], 0.);
        assert_eq!(t.parents[2].tight, None);
        let id = Mat4Cols::identity();
        assert!(skip_parent(&t.parents[2], &id, &[0., 0., 0., 1.]));
    }

    #[test]
    fn invalid_inputs_fail_closed() {
        let (mut vs, mut ix) = (vec![], vec![]);
        quad(&mut vs, &mut ix, 0., 0.5, 20.);
        let tiles = vec![tile(0..6)];
        assert_eq!(
            mirror_table(&vs, &ix, &tiles, &[true], 1).err(),
            Some(Invalid::DryMismatch)
        );
        assert_eq!(
            mirror_table(&vs, &ix, &tiles, &[], 1).err(),
            Some(Invalid::Flags)
        );
        let mut moving = vs.clone();
        moving[2].part = 88.;
        assert_eq!(
            mirror_table(&moving, &ix, &tiles, &[false], 1).err(),
            Some(Invalid::MovingPart)
        );
        assert_eq!(
            mirror_table(&vs, &ix, &[tile(0..3)], &[false], 1).err(),
            Some(Invalid::Layout)
        );
        let mut nan = vs.clone();
        nan[0].p[0] = f32::NAN;
        assert_eq!(
            mirror_table(&nan, &ix, &tiles, &[false], 1).err(),
            Some(Invalid::NonFinite)
        );
    }

    #[test]
    fn side_planes_are_conservative() {
        // Perspective-like clip with w = -z: boxes at z = -1 have w = 1, so
        // x/w and y/w must lie in [-1, 1].
        let id = Mat4Cols::identity();
        let o = [0., 0., 0., 1.];
        assert_eq!(outside(&id, &o, &[-0.5, -0.5, -1., 0.5, 0.5, -1.]), 0);
        assert_eq!(outside(&id, &o, &[3., -0.5, -1., 4., 0.5, -1.]), 2);
        assert_eq!(outside(&id, &o, &[-4., -0.5, -1., -3., 0.5, -1.]), 1);
        assert_eq!(outside(&id, &o, &[-0.5, 3., -1., 0.5, 4., -1.]), 4);
        // Touching within the allowance is kept.
        assert_eq!(outside(&id, &o, &[1.5, 0., -1., 2., 0., -1.]), 0);
        // Non-finite matrices never reject.
        let mut bad = id;
        bad[0] = f32::NAN;
        assert_eq!(outside(&bad, &o, &[3., 0., -1., 4., 0., -1.]), 0);
    }

    struct Mat4Cols;
    impl Mat4Cols {
        /// x_clip = x, y_clip = y, w = -z (unit w row), row 2 = near 0.55
        /// with no xyz terms, as an infinite reverse-Z projection has.
        fn identity() -> [f32; 16] {
            let mut m = [0.; 16];
            m[0] = 1.;
            m[5] = 1.;
            m[11] = -1.;
            m[14] = 0.55;
            m
        }
    }

    #[test]
    fn cancellation_and_invalid_inputs_keep() {
        let o = [0., 0., 0., 1.];
        // Equal constants cancel in c for the right plane: R5 still counts
        // both |vp15| and |vp12| in the allowance.
        let mut m = Mat4Cols::identity();
        m[12] = 30000.;
        m[15] = 30000.;
        assert!(valid_view(&m, &o));
        // Right plane value w - x_clip = -z - x; box 0.5 beyond is kept by
        // the allowance (>= 1 clip unit), 3 beyond is rejected.
        assert_eq!(outside(&m, &o, &[1.5, 0., -1., 1.5, 0., -1.]), 0);
        assert_eq!(outside(&m, &o, &[4., 0., -1., 4., 0., -1.]), 2);
        // Invalid boxes and views never reject.
        let id = Mat4Cols::identity();
        assert_eq!(outside(&id, &o, &[4., 0., -1., 3., 0., -1.]), 0); // lo > hi
        assert_eq!(outside(&id, &o, &[3., 0., -1., 40000., 0., -1.]), 0); // beyond WORLD
        assert_eq!(outside(&id, &o, &[3., f32::NAN, -1., 4., 0., -1.]), 0);
        let mut deg = id;
        deg[0] = 0.;
        assert!(!valid_view(&deg, &o));
        let mut zrow = id;
        zrow[10] = 1.;
        assert!(!valid_view(&zrow, &o));
        let mut noz = id;
        noz[14] = 0.;
        assert!(!valid_view(&noz, &o));
        assert!(valid_view(&id, &o));
    }
}
