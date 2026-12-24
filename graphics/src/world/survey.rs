//! Static geometry shared by wgpu and the native Metal renderer.
//! No backend handles here. The same layout, material eligibility and
//! ordering must apply to the main image, sun map and planar reflection.
use super::{Mesh, Tile, Vertex};
use bytemuck::{Pod, Zeroable};
use std::ops::Range;

// Static world positions, road UVs and boat offsets keep their full bits.
// 28 B per vertex vs 44 B in the editor. The last signed byte stores the
// material family. A zero normal requests reconstruction on a flat facet.
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
pub(crate) struct SurveyVertex {
    pub(crate) xyz: [f32; 3],
    pub(crate) normal_class: [i8; 4],
    pub(crate) u: f32,
    pub(crate) vw: [i16; 2],
    pub(crate) info: f32,
}
pub(crate) const SURVEY_STRIDE: u64 = std::mem::size_of::<SurveyVertex>() as u64;
const _: () = assert!(
    SURVEY_STRIDE == 28
        && std::mem::offset_of!(SurveyVertex, xyz) == 0
        && std::mem::size_of::<Vertex>() == 44
);
impl SurveyVertex {
    pub(crate) fn quantize(v: &Vertex) -> Self {
        let [nx, ny, nz] = if v.n == [0.6, -0.8, 0.] {
            [0; 3]
        } else {
            v.n.map(|k| (k * 127.).round() as i8)
        };
        let class = if v.part == 3.5 { 127 } else { v.part as i8 };
        let [u, v1, w, info] = v.paint;
        let vw = [v1, w].map(|f| (f * 1024.).round() as i16);
        Self {
            xyz: v.p,
            normal_class: [nx, ny, nz, class],
            u,
            vw,
            info,
        }
    }
}

// Standalone Kovik faces all have part=3.5 and an integer material.
// Use the former class byte for that material. Keep every other bit and
// index in place; no vertex merging, welding or triangle reordering.
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
pub(crate) struct FacadeVertex {
    pub(crate) xyz: [f32; 3],
    pub(crate) normal_material: [i8; 4],
    pub(crate) u: f32,
    pub(crate) vw: [i16; 2],
}
pub(crate) const FACADE_STRIDE: u64 = std::mem::size_of::<FacadeVertex>() as u64;
const _: () = assert!(FACADE_STRIDE == 24);
impl FacadeVertex {
    pub(crate) fn supports(m: &Mesh) -> bool {
        !m.scenery.is_empty()
            && m.tiles.is_empty()
            && !m.vertices.is_empty()
            && m.vertices.iter().all(Self::eligible)
    }
    fn eligible(v: &Vertex) -> bool {
        let k = v.paint[3];
        v.part == 3.5 && (k as i8 as f32).to_bits() == k.to_bits()
    }
    pub(crate) fn encode(v: &Vertex) -> Self {
        let mut packed = SurveyVertex::quantize(v);
        packed.normal_class[3] = packed.info as i8;
        Self {
            xyz: packed.xyz,
            normal_material: packed.normal_class,
            u: packed.u,
            vw: packed.vw,
        }
    }
}

/// Parts that place() and ridge_vs leave at their source position.
pub(super) fn fixed_part(part: f32) -> bool {
    matches!(
        part,
        0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.
    )
}
fn static_dry(v: &Vertex) -> bool {
    v.p[1] > 1.0 && fixed_part(v.part)
}

/// Store a flag per source range. Terrain and scenery can have the same
/// first index, so the first index alone is not a safe identifier.
pub(crate) struct MirrorFlags {
    pub(crate) tiles: Box<[bool]>,
    pub(crate) scenery: Box<[bool]>,
}
impl MirrorFlags {
    pub(crate) fn new(m: &Mesh, facade: bool) -> Self {
        // Check source positions before packing. Moving models, lamps and
        // ray-only exclusions keep the original clip. A one-metre margin
        // avoids roundoff where interpolated positions meet sea level.
        let classify = |t: &Tile| {
            // Preserve early-depth behaviour for distance-limited coplanar
            // details on mixed pages. These can flicker in moving mirrors.
            (facade || !m.tiles.is_empty() || t.reach == f32::INFINITY)
                && !t.far.is_empty()
                && m.indices[t.far.start as usize..t.far.end as usize]
                    .iter()
                    .all(|&i| static_dry(&m.vertices[i as usize]))
        };
        Self {
            tiles: m.tiles.iter().map(classify).collect(),
            scenery: m.scenery.iter().map(classify).collect(),
        }
    }
}

/// Coalesce only adjacent ranges with the same clip state. Changing their
/// order changes which fragment wins an equal depth test.
#[cfg_attr(not(feature = "apple-native"), allow(dead_code))]
pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    draw: impl FnMut(bool, Range<u32>),
) {
    mirror_runs_at(tiles, flags, |_, t| visible(t), draw)
}
/// As above, with the position in `tiles` for parallel per-tile data.
pub(crate) fn mirror_runs_at(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(usize, &Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (i, (tile, &dry)) in tiles.iter().zip(flags).enumerate() {
        if tile.far.is_empty() || !visible(i, tile) {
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

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn packed_vertices_preserve_survey_positions_and_custom_materials() {
        for (part, tag) in [(3.5, 127), (85., 85), (83., 83), (93., 93)] {
            let v = Vertex {
                p: [24339.074, 99.29, -17820.],
                n: [0.6, -0.8, 0.],
                paint: [7545.564, -4.391, 19.6, 16777215.],
                part,
            };
            let p = SurveyVertex::quantize(&v);
            assert_eq!(p.xyz, v.p);
            assert_eq!(p.normal_class, [0, 0, 0, tag]);
            assert_eq!((p.u, p.info), (v.paint[0], v.paint[3]));
            for i in 0..2 {
                assert!((f32::from(p.vw[i]) / 1024. - v.paint[i + 1]).abs() <= 0.00049);
            }
        }
    }

    #[test]
    fn compact_facades_keep_every_input_bit_the_shader_consumes() {
        let mut v = Vertex {
            p: [24_339.074, 99.29, -17_820.],
            n: [0.143, -0.81, 0.560],
            paint: [7545.564, -4.391, 19.6, 0.],
            part: 3.5,
        };
        for k in i8::MIN..=i8::MAX {
            v.paint[3] = f32::from(k);
            assert!(FacadeVertex::eligible(&v));
            let old = SurveyVertex::quantize(&v);
            let f = FacadeVertex::encode(&v);
            assert_eq!(old.xyz, f.xyz);
            assert_eq!(old.normal_class[3], 127);
            assert_eq!(&old.normal_class[..3], &f.normal_material[..3]);
            assert_eq!(
                (old.u, old.vw, old.info),
                (f.u, f.vw, f32::from(f.normal_material[3]))
            );
        }
        for k in [-129., -0., 0.5, 128., f32::NAN] {
            v.paint[3] = k;
            assert!(!FacadeVertex::eligible(&v));
        }
        v.paint[3] = 0.;
        v.part = 3.;
        assert!(!FacadeVertex::eligible(&v));
    }

    #[test]
    fn mirror_fast_path_excludes_moving_and_waterline_vertices() {
        let mut v = Vertex {
            p: [0., 1.01, 0.],
            n: [0.; 3],
            paint: [0.; 4],
            part: 3.5,
        };
        assert!(static_dry(&v));
        for part in [4., 6., 10., 57., 70., 83., 87., 88., 91., 101.] {
            v.part = part;
            assert!(!static_dry(&v));
        }
        v.part = 0.;
        for y in [-1., 0., 1., f32::NAN] {
            v.p[1] = y;
            assert!(!static_dry(&v));
        }
    }

    fn tile(id: usize) -> Tile {
        let start = 3 * id as u32;
        Tile {
            id,
            center: glam::Vec3::ZERO,
            radius: 1.,
            reach: 100.,
            far: start..start + 3,
        }
    }

    #[test]
    fn reflection_keeps_gaps_order_and_state_changes() {
        let tiles = (0..7).map(tile).collect::<Vec<_>>();
        let mut draws = vec![];
        mirror_runs(
            &tiles,
            &[true, true, true, true, false, false, true],
            |t| t.id != 2,
            |mode, r| draws.push((mode, r)),
        );
        assert_eq!(
            draws,
            [(true, 0..6), (true, 9..12), (false, 12..18), (true, 18..21)]
        );
    }
    #[test]
    fn mixed_detail_and_partial_submersion_keep_original_clip() {
        let mut m = Mesh::default();
        m.vertices = vec![
            Vertex {
                p: [0., 2., 0.],
                n: [0.; 3],
                part: 3.5,
                paint: [0.; 4]
            };
            6
        ];
        m.indices = (0..6).collect();
        m.scenery = vec![tile(0), tile(1)];
        m.vertices[4].p[1] = 0.;
        assert!(FacadeVertex::supports(&m));
        assert_eq!(&*MirrorFlags::new(&m, true).scenery, [true, false]);
        m.vertices[4].part = 4.;
        assert!(!FacadeVertex::supports(&m));
        assert_eq!(&*MirrorFlags::new(&m, false).scenery, [false, false]);
        m.scenery[0].reach = f32::INFINITY;
        assert_eq!(&*MirrorFlags::new(&m, false).scenery, [true, false]);
        m.tiles.push(tile(0));
        m.scenery[0].far = 0..6;
        let flags = MirrorFlags::new(&m, false);
        assert_eq!(&*flags.tiles, [true]);
        assert_eq!(&*flags.scenery, [false, false]);
    }
}
