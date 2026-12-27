//! Dev 296 r57guard. K22 Pack and its original draw streams form one
//! unpublished candidate. The K14 vertex ABI is unchanged. Source identities
//! qualify the entire generation before publication. All visibility queries
//! and lighting decisions still use the frame being encoded.
use super::{geometry::Geometry, glass294, rim294};
use crate::world::Mesh;
use glam::{Mat4, Vec3, Vec4};
use metal::DeviceRef;
mod compute;
mod guard;
use super::pipeline::ModuleError;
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
    owners: guard::Owners,
    pub(super) rim: rim294::Rim,
    pub(super) glass: glass294::Overlay,
}
pub(super) struct Prepared {
    pub(super) flight: Option<City>,
    pub(super) pack_rejected: bool,
    pub(super) original_glass: Option<glass294::Original>,
    pub(super) base: Mesh,
    pub(super) pages: Vec<Geometry>,
    pub(super) terrain: Mesh,
    pub(super) heights: &'static [f32],
    pub(super) builder: Option<TraceBuilder>,
}
impl Prepared {
    pub(super) fn load(
        d: &DeviceRef,
        can_trace: bool,
        gate: &super::render::Gate,
    ) -> Result<Self, String> {
        let enabled = !sky_world::plan::studio_attached();
        #[cfg(all(test, target_os = "macos"))]
        let enabled = enabled && std::env::var_os("SKYARC_REFERENCE_CITY").is_none();
        if !enabled {
            eprintln!("SkyArc A1 Dev296 [K22] disabled");
            return Self::build(d, can_trace, false).map_err(|e| e.to_string());
        }
        // A rejected candidate and all its autoreleased temporaries must go
        // out of scope before the original survey starts again.
        match objc::rc::autoreleasepool(|| Self::build(d, can_trace, true)) {
            Ok(data) => {
                if let Some(city) = &data.flight {
                    let [a, b] = city.cluster_counts();
                    eprintln!("SkyArc A1 Dev296 [K22] staged generation={} pages=22 owners=1,12 clusters={a},{b}", city.generation());
                    return Ok(data);
                }
                eprintln!("SkyArc A1 Dev296 [K22] rejected: missing Pack owners");
            }
            Err(ModuleError::Reject(why)) => eprintln!("SkyArc A1 Dev296 [K22] rejected: {why}"),
            Err(ModuleError::Host(why)) => return Err(why),
        }
        // The renderer may have closed while candidate validation ran.
        // Match the late rejection gate before allocating a second city.
        gate.ensure_open()?;
        Self::original(d, can_trace)
    }

    pub(super) fn original(d: &DeviceRef, can_trace: bool) -> Result<Self, String> {
        let mut data = Self::build(d, can_trace, false).map_err(|e| e.to_string())?;
        data.pack_rejected = true;
        eprintln!("SkyArc A1 Dev296 [K22] full source fallback ready");
        Ok(data)
    }

    fn build(d: &DeviceRef, can_trace: bool, encoded: bool) -> Result<Self, ModuleError> {
        let mut input = if encoded {
            let mut reader = Reader::open().map_err(ModuleError::Reject)?;
            let engine = compute::Engine::new(d, &mut reader)?;
            Some((reader, engine, guard::Owners::default()))
        } else {
            None
        };
        let mut extension = (!encoded).then(glass294::OriginalPlan::default);
        let mut builder = can_trace.then(|| TraceBuilder::new(d));
        let mut base = world::map_settlements(true, Bake::Survey, Some(127));
        let mut pages = Vec::with_capacity(23);
        let mut error = None;
        world::kovik::districts(&mut base, |m| {
            if error.is_some() {
                return;
            }
            let id = pages.len() + 1;
            let make = || -> Result<Geometry, ModuleError> {
                let pooled = if let Some((reader, engine, _)) = &input {
                    reader.verify(id, &m).map_err(ModuleError::Reject)?;
                    Some(engine.original(d, reader, id, m.indices.len())?)
                } else {
                    glass294::OriginalPlan::take(&mut extension, &m);
                    None
                };
                if let Some(b) = &mut builder {
                    b.add(&m, false)
                }
                if let Some((v, i)) = pooled {
                    let p = Geometry::pooled(m, v, i).map_err(ModuleError::Reject)?;
                    let (_, _, owners) = input.as_mut().ok_or("K22 lost owner stage")?;
                    owners.district(&p);
                    Ok(p)
                } else {
                    Ok(Geometry::district(d, m)?)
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
        if pages.len() != 22 {
            return Err(ModuleError::Reject("incomplete native districts".into()));
        }
        if let Some(b) = &mut builder {
            b.add(&base, false)
        }
        let preview = if let Some((reader, engine, owners)) = input {
            let lights = std::mem::take(&mut base.lights);
            reader.verify(0, &base).map_err(ModuleError::Reject)?;
            let rim =
                rim294::Rim::load(d, &base, &reader.read("rim").map_err(ModuleError::Reject)?)
                    .map_err(|e| {
                        if e == "rim294 Metal allocation failed" {
                            ModuleError::Host(e)
                        } else {
                            ModuleError::Reject(e)
                        }
                    })?;
            base.lights = lights;
            let glass = glass294::Overlay::upload(
                d,
                &reader.read("glass").map_err(ModuleError::Reject)?,
                engine.owners(),
            )?;
            Some((
                reader,
                City {
                    engine,
                    owners,
                    rim,
                    glass,
                },
            ))
        } else {
            None
        };
        let (terrain, heights) = world::terrain_for(Bake::Survey);
        let flight = if let Some((reader, mut city)) = preview {
            reader.verify(99, &terrain).map_err(ModuleError::Reject)?;
            city.owners.sources(&base, &terrain);
            Some(city)
        } else {
            None
        };
        let original_glass = extension.map(|p| p.upload(d)).transpose()?.flatten();
        Ok(Self {
            flight,
            original_glass,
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
    pub(super) fn generation(&self) -> &'static str {
        storage::GENERATION
    }

    pub(super) fn stage_sources(
        &mut self,
        d: &DeviceRef,
        pages: &[Geometry],
        land: &Geometry,
    ) -> Result<(), String> {
        self.owners.stage(d, self.engine.owners(), pages, land)
    }

    pub(super) fn verify_publish(
        &self,
        d: &DeviceRef,
        pages: &[Geometry],
        land: &Geometry,
    ) -> Result<(), String> {
        self.owners.verify(d, self.engine.owners(), pages, land)?;
        self.engine.verify_publish(d)?;
        self.glass.verify_publish(d, self.engine.owners())
    }

    /// Post-flight only, once all submissions have completed. This snapshot
    /// belongs solely to the accepted scene, in owner order 1, 12.
    pub(super) fn final_args(&self) -> Option<[[u32; 4]; 2]> {
        self.engine.final_args()
    }

    pub(super) fn cluster_counts(&self) -> [u32; 2] {
        self.engine.cluster_counts()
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
