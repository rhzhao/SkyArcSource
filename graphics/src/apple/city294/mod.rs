//! Dev 295 r57coast. K19 Pack and its original draw streams form one
//! unpublished candidate. The K14 vertex ABI is unchanged. Source identities
//! qualify the entire generation before publication. All visibility queries
//! and lighting decisions still use the frame being encoded.
use super::{geometry::Geometry, glass294, rim294};
use crate::world::Mesh;
use glam::{Mat4, Vec3, Vec4};
use metal::DeviceRef;
mod compute;
mod storage;
use storage::Reader;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
use storage::Writer;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
pub(super) fn bake(dst: &std::path::Path) -> Result<(), String> {
    bake::run(dst)
}
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
mod bake;

#[path = "../../gpu/b261/lens.rs"]
mod lens;
include!("../../gpu/b261/cut294.rs");
#[cfg(not(all(feature = "a1-bake", target_os = "macos")))]
mod loader {
    use super::Mesh;
    type Checked<T> = Result<T, String>;
    pub(super) type Digest = [u8; 32];
    const NPAGES: usize = 23;
    include!("../../gpu/b261/source_identity.rs");
}
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
#[allow(dead_code)]
#[path = "../../gpu/b261/capacity.rs"]
mod capacity;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
#[allow(dead_code)]
#[path = "../../gpu/b261/facade_guard.rs"]
mod facade_guard;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
#[allow(dead_code)]
#[path = "../../gpu/b261/k14_algorithm.rs"]
mod k14_algorithm;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
#[allow(dead_code)]
#[path = "../../gpu/b261/loader.rs"]
mod loader;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
#[allow(dead_code)]
#[path = "../../gpu/b261/pack.rs"]
mod pack;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
#[path = "../../gpu/b261/r57.rs"]
mod r57;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
#[allow(dead_code)]
#[path = "../../gpu/b261/rescue.rs"]
mod rescue;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
mod daily {
    pub(super) const FACADE: Option<usize> = Some(0);
    pub(super) const MEND: Option<bool> = Some(false);
}

use super::trace::TraceBuilder;
use crate::world::{self, lighting::Bake};
pub(super) struct City {
    engine: compute::Engine,
    pub(super) rim: rim294::Rim,
    pub(super) glass: glass294::Overlay,
}
pub(super) struct Prepared {
    pub(super) flight: Option<City>,
    pub(super) pack_rejected: bool,
    pub(super) base: Mesh,
    pub(super) pages: Vec<Geometry>,
    pub(super) terrain: Mesh,
    pub(super) heights: &'static [f32],
    pub(super) builder: Option<TraceBuilder>,
}
impl Prepared {
    pub(super) fn load(d: &DeviceRef, can_trace: bool) -> Result<Self, String> {
        let enabled = !sky_world::plan::studio_attached();
        #[cfg(all(test, target_os = "macos"))]
        let enabled = enabled && std::env::var_os("SKYARC_REFERENCE_CITY").is_none();
        if enabled {
            match Self::build(d, can_trace, true) {
                Ok(data) => {
                    if let Some(city) = &data.flight {
                        let [a, b] = city.cluster_counts();
                        eprintln!("SkyArc A1 Dev295 [K19] ready generation={} pages=22 owners=1,12 clusters={a},{b}",
                            storage::GENERATION);
                        return Ok(data);
                    }
                    eprintln!("SkyArc A1 Dev295 [K19] rejected: missing Pack owners");
                }
                Err(why) => eprintln!("SkyArc A1 Dev295 [K19] rejected: {why}"),
            }
        } else {
            eprintln!("SkyArc A1 Dev295 [K19] disabled");
        }
        // No mixed generations. A rejected candidate has dropped every GPU
        // allocation and RT builder before a new full city can be published.
        let mut data = Self::build(d, can_trace, false)?;
        data.pack_rejected = enabled;
        eprintln!("SkyArc A1 Dev295 [K19] full source fallback ready");
        Ok(data)
    }
    fn build(d: &DeviceRef, can_trace: bool, encoded: bool) -> Result<Self, String> {
        let mut input = if encoded {
            // Reject an incomplete Pack before creating either owner's GPU
            // buffers. No ordinary cluster plan can consume these remaps.
            let mut reader = Reader::open()?;
            let engine = compute::Engine::new(d, &mut reader)?;
            Some((reader, engine))
        } else {
            None
        };
        let mut builder = can_trace.then(|| TraceBuilder::new(d));
        let mut base = world::map_settlements(true, Bake::Survey, Some(127));
        let mut pages = Vec::with_capacity(23);
        let mut error = None;
        world::kovik::districts(&mut base, |m| {
            if error.is_some() {
                return;
            }
            let id = pages.len() + 1;
            let make = || -> Result<Geometry, String> {
                let pooled = if let Some((reader, engine)) = &mut input {
                    reader.verify(id, &m)?;
                    Some(engine.original(d, reader, id, m.indices.len())?)
                } else {
                    None
                };
                if let Some(b) = &mut builder {
                    b.add(&m, false)
                }
                match pooled {
                    Some((v, i)) => Geometry::pooled(m, v, i),
                    None => Geometry::district(d, m),
                }
            };
            match make() {
                Ok(p) => pages.push(p),
                Err(why) => error = Some(why),
            }
        });
        if let Some(why) = error {
            return Err(why);
        }
        if let Some(b) = &mut builder {
            b.add(&base, false)
        }
        let preview = if let Some((reader, engine)) = input {
            if pages.len() != 22 {
                return Err("incomplete native districts".into());
            }
            let lights = std::mem::take(&mut base.lights);
            reader.verify(0, &base)?;
            let rim = rim294::Rim::load(d, &base, &reader.read("rim")?)?;
            base.lights = lights;
            let glass = glass294::Overlay::upload(d, &reader.read("glass")?)?;
            Some((reader, City { engine, rim, glass }))
        } else {
            None
        };
        let (terrain, heights) = world::terrain_for(Bake::Survey);
        let flight = if let Some((reader, city)) = preview {
            reader.verify(99, &terrain)?;
            Some(city)
        } else {
            None
        };
        Ok(Self {
            flight,
            pack_rejected: false,
            base,
            pages,
            builder,
            terrain,
            heights,
        })
    }
}

impl City {
    pub(super) fn cluster_counts(&self) -> [u32; 2] {
        self.engine.cluster_counts()
    }
    /// Only after the flight has stopped and every GPU submission completed.
    /// Each generation can supply at most one snapshot, in owner order 1, 12.
    pub(super) fn final_args(&self) -> Option<[[u32; 4]; 2]> {
        self.engine.final_args()
    }
    #[allow(clippy::too_many_arguments)]
    pub(super) fn prepare(
        &self,
        cmd: &metal::CommandBufferRef,
        vp: Mat4,
        dim: [u32; 2],
        planes: [Vec4; 4],
        origin: Vec3,
        eye: Vec3,
        cutoff: f32,
    ) -> bool {
        let Some(cut) = make_cut(vp, dim, planes, origin, eye, cutoff) else {
            return false;
        };
        self.engine.encode(cmd, &cut);
        true
    }
    pub(super) fn draw(&self, e: &metal::RenderCommandEncoderRef, owner: usize) {
        self.engine.draw(e, owner)
    }
    #[cfg(test)]
    pub(super) fn counts(&self, cmd: &metal::CommandBufferRef) -> Result<[u32; 2], String> {
        self.engine.checked_counts(cmd)
    }
}
fn make_cut(
    vp: Mat4,
    dim: [u32; 2],
    planes: [Vec4; 4],
    origin: Vec3,
    eye: Vec3,
    cutoff: f32,
) -> Option<Cut> {
    if dim.contains(&0) {
        return None;
    }
    let m = lens::normalize(vp, None)?;
    // Apple derives the lens from the logical view, then independently
    // rounds each scaled render extent. Accept only that rounding envelope.
    let fx = m.row(0).truncate().length();
    let fy = m.row(1).truncate().length();
    let x = dim[0] as f32 * fx;
    let y = dim[1] as f32 * fy;
    if !x.is_finite() || !y.is_finite() || (x - y).abs() > 0.5 * (fx + fy) + 2e-4 * x.max(y) {
        return None;
    }
    Config {
        gpu: true,
        tau: 10.,
    }
    .cut(m, dim[1], planes, origin, eye, cutoff)
}

#[cfg(all(test, target_os = "macos", not(feature = "a1-bake")))]
mod tests;
