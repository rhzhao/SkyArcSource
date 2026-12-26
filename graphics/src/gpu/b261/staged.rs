//! Keep only immutable source metadata while a district batch is open. A
//! pending district has no bindings and cannot be passed to a render pass.
//! The constructor still calls finish, publish and settle, in that order.
use super::super::{crowns, Geometry, MirrorFlags, Tile};
use super::{Mesh, Scene};
use std::ops::Range;
use wgpu as w;

pub(in super::super) fn requested(scene: &Scene) -> bool {
    scene.batches.is_some()
        && scene.memory.share
        && scene.memory.leaf
        && !scene.direct
        && scene.compute.as_ref().is_some_and(|c| c.packed)
        && !(cfg!(test) && ["ATLAS_REFERENCE", "ATLAS_DISTRICTS"].iter()
            .any(|k| std::env::var_os(k).is_some()))
        && std::env::var("SKY261_B_STAGE").as_deref() == Ok("1")
}

pub(super) fn bytes(id: usize, m: &Mesh) -> u64 {
    let stride = if id == 0 { 28 } else { 24 };
    let index_size = if crate::world::stream::small_indices(m) {
        2
    } else {
        4
    };
    m.vertices.len() as u64 * stride
        + (m.indices.len() as u64 * index_size).next_multiple_of(w::COPY_BUFFER_ALIGNMENT)
}

pub(in super::super) fn base(scene: &Scene, m: &Mesh) -> Option<(w::Buffer, w::Buffer)> {
    scene.base_span.as_ref()?;
    scene.shared_binding(0, bytes(0, m))
}

pub(in super::super) enum District {
    Ready(Geometry),
    Pending {
        above_water: MirrorFlags,
        e2_bounds: super::super::e2_mirror::Bounds,
        stems: crowns::Stems,
        len: u32,
        cut: u32,
        glass_start: u32,
        casters: Range<u32>,
        tiles: Vec<Tile>,
        scenery: Vec<Tile>,
        ordinary_bytes: u64,
    },
    Aborted,
}

impl District {
    pub(in super::super) fn hold(m: Mesh, valid: bool) -> Self {
        if !valid {
            return Self::Aborted;
        }
        // Scene::add just verified FacadeVertex::supports and all source
        // records. Use the same prepack classifiers as Geometry::prepared.
        let ordinary_bytes = bytes(1, &m);
        let above_water = MirrorFlags::new(&m, true);
        let e2_bounds = super::super::e2_mirror::Bounds::held(&m);
        let stems = crowns::stems(&m);
        Self::Pending {
            above_water,
            e2_bounds,
            stems,
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,
            tiles: m.tiles,
            scenery: m.scenery,
            ordinary_bytes,
        }
    }

    fn bind(self, id: usize, scene: Option<&Scene>) -> Option<Geometry> {
        match self {
            Self::Ready(g) => Some(g),
            Self::Aborted => None,
            Self::Pending {
                above_water,
                e2_bounds,
                stems,
                len,
                cut,
                glass_start,
                casters,
                tiles,
                scenery,
                ordinary_bytes,
            } => {
                let (v, i) = scene?.shared_binding(id, ordinary_bytes)?;
                if i.size() != u64::from(len) * 4 || v.size() == 0 || v.size() % 24 != 0 {
                    return None;
                }
                Some(Geometry {
                    facade: true,
                    pure35: Box::new([]),
                    above_water,
                    e2_bounds,
                    stems,
                    v,
                    i,
                    index_format: w::IndexFormat::Uint32,
                    len,
                    cut,
                    glass_start,
                    casters,
                    tiles,
                    scenery,
                })
            }
        }
    }
}

pub(in super::super) fn resolve(
    scene: Option<Scene>,
    districts: Vec<District>,
) -> (Option<Scene>, Vec<Geometry>) {
    let mut ready = Vec::with_capacity(districts.len());
    for (id, district) in districts.into_iter().enumerate() {
        let Some(geometry) = district.bind(id + 1, scene.as_ref()) else {
            // Pending and Aborted are created only after district_direct
            // is armed. settle will discard the partial generation and
            // replay the embedded source with the ordinary bindings.
            eprintln!(
                "[B261] unpublished district {}, reverting to original city",
                id + 1
            );
            return (None, Vec::new());
        };
        ready.push(geometry);
    }
    (scene, ready)
}
