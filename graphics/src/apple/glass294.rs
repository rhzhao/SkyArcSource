//! Dev 294 A3T Solid for the Arc07 dusk/sunset flight main view. Active only
//! with the same non-economy, untracked flight gate as gpu.rs. No changes to
//! mirror, shadow, RT geometry, map, aircraft or any other time of day.
//!
//! Publish this blob together with the two K14 Pack batches that supplied
//! its final vertex addresses. A change to any district geometry, material,
//! bounds, DAG, remap or batch order requires a fresh bake of that snapshot.
//! No camera, visibility, lighting or reflection result is cached here.
use super::pipeline::ModuleError;
use crate::world::{
    survey::{FacadeVertex, FACADE_STRIDE},
    Mesh, Tile,
};
use glam::Vec3;
#[path = "glass294/trim.rs"]
#[allow(dead_code)]
mod original_trim;
use metal::{
    Buffer, DepthStencilDescriptor, DepthStencilState, DepthStencilStateRef, DeviceRef,
    MTLCompareFunction, MTLIndexType, MTLPrimitiveType, RenderCommandEncoderRef as Encoder,
    RenderPipelineState as Pipe, RenderPipelineStateRef as PipeRef,
};
use std::ops::Range;

#[cfg(all(feature = "a1-bake", target_os = "macos"))]
mod bake;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
pub(crate) use bake::Bake;
mod decode;
use decode::{Decoded, Support};

const MAGIC: &[u8; 8] = b"A3TS294\x01";
const OWNERS: [usize; 2] = [1, 12];
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
const PAGES: usize = 22;
const MAX_VERTICES: usize = 1 << 19;
const REACH: f32 = 2500.;
const OUTER: f32 = 4000.;

pub(super) struct Pipes {
    owner: Pipe,
    stable: Pipe,
    solid: Pipe,
}
impl Pipes {
    pub(super) fn verify_k22(&self, d: &DeviceRef) -> Result<(), String> {
        if [&self.owner, &self.stable, &self.solid]
            .iter()
            .any(|p| !std::ptr::eq(p.device(), d))
        {
            return Err("K22 stale Solid programs".into());
        }
        Ok(())
    }
    pub(super) fn new<E>(
        make: impl Fn(&'static str, &'static str) -> Result<Pipe, E>,
    ) -> Result<Self, E> {
        Ok(Self {
            owner: make("a3t_owner_vs", "k14_fs")?,
            stable: make("a3t_stable_vs", "facade_fs")?,
            solid: make("a3t_stable_vs", "a3t_solid_fs")?,
        })
    }
}

fn store(d: &DeviceRef, bytes: &[u8]) -> Result<Buffer, String> {
    super::render::buffer(d, bytes)
        .ok_or_else(|| format!("A3T allocation failed ({} bytes)", bytes.len()))
}

struct Indexed {
    v: Buffer,
    i: Buffer,
    spans: Vec<Tile>,
}
impl Indexed {
    fn upload(d: &DeviceRef, src: Support<'_>) -> Result<Option<Self>, String> {
        if src.i.is_empty() {
            return Ok(None);
        }
        Ok(Some(Self {
            v: store(d, src.v)?,
            i: store(d, src.i)?,
            spans: src.spans,
        }))
    }
    fn draw(&self, e: &Encoder, accept: impl Fn(&Tile) -> bool) {
        e.set_vertex_buffer(0, Some(&self.v), 0);
        super::scene::runs(
            &self.spans,
            |t| !t.far.is_empty() && accept(t),
            |r| {
                e.draw_indexed_primitives(
                    MTLPrimitiveType::Triangle,
                    r.len() as u64,
                    MTLIndexType::UInt32,
                    &self.i,
                    u64::from(r.start) * 4,
                );
            },
        );
    }
}

// Dev296 Plan::take with owns=false, Mode::Solid. Rebuild this only while
// replaying the original source pages. It cannot reference a Pack VBO, mask,
// neighbor set, exterior pane or derived remap.
#[derive(Default)]
pub(super) struct OriginalPlan {
    pages: usize,
    vertices: Vec<FacadeVertex>,
    spans: Vec<Tile>,
    trim: original_trim::Source,
}
impl OriginalPlan {
    pub(super) fn take(plan: &mut Option<Self>, m: &Mesh) {
        if plan.as_mut().is_some_and(|p| p.add(m).is_none()) {
            eprintln!("[K22] original Solid disabled: invalid source or trim budget");
            *plan = None;
        }
    }
    fn add(&mut self, m: &Mesh) -> Option<()> {
        if !FacadeVertex::supports(m) {
            return None;
        }
        self.pages += 1;
        let mut remap = Vec::new();
        let mut used = Vec::new();
        let mut end = 0;
        for t in &m.scenery {
            let r = &t.far;
            if r.start < end
                || r.end < r.start
                || r.end as usize > m.indices.len()
                || r.start % 3 != 0
                || r.end % 3 != 0
            {
                return None;
            }
            end = r.end;
            if t.reach != REACH {
                continue;
            }
            let first = self.vertices.len();
            for ids in m.indices[r.start as usize..r.end as usize].chunks_exact(3) {
                let a = m.vertices.get(ids[0] as usize)?;
                if a.part != 3.5 || a.paint[3] != 37. || a.paint[0] <= 0.103 {
                    continue;
                }
                if !t.center.is_finite()
                    || !t.radius.is_finite()
                    || t.radius <= 0.
                    || self.vertices.len() + 3 > MAX_VERTICES
                {
                    return None;
                }
                for &id in ids {
                    let v = m.vertices.get(id as usize)?;
                    let distance = Vec3::from(v.p).distance(t.center);
                    if v.part != 3.5
                        || v.paint[3] != 37.
                        || v.paint[0] <= 0.103
                        || !distance.is_finite()
                        || distance > t.radius
                        || REACH + t.radius + distance + 1. > 3200.
                        || !v.paint.iter().chain(v.n.iter()).all(|x| x.is_finite())
                    {
                        return None;
                    }
                    self.vertices.push(FacadeVertex::encode(v));
                }
            }
            if first != self.vertices.len() {
                self.trim
                    .add(m, t, &self.vertices[first..], &mut remap, &mut used)?;
                self.spans.push(Tile {
                    center: t.center,
                    radius: t.radius,
                    reach: t.reach,
                    id: t.id,
                    far: first as u32..self.vertices.len() as u32,
                });
            }
        }
        Some(())
    }
    pub(super) fn upload(self, d: &DeviceRef) -> Result<Option<Original>, String> {
        let vertices = bytemuck::cast_slice(&self.vertices);
        let v = bytemuck::cast_slice(&self.trim.v);
        let i = bytemuck::cast_slice(&self.trim.i);
        if self.pages != 22
            || self.spans.is_empty()
            || self.trim.ranges.len() != self.spans.len()
            || [vertices, v, i]
                .iter()
                .any(|b: &&[u8]| b.len() as u64 > d.max_buffer_length())
        {
            eprintln!("[K22] original Solid disabled: incomplete or empty extension");
            return Ok(None);
        }
        let spans = self
            .spans
            .iter()
            .zip(self.trim.ranges)
            .map(|(t, far)| Tile {
                center: t.center,
                radius: t.radius,
                reach: t.reach,
                id: t.id,
                far,
            })
            .collect();
        let trim = Indexed::upload(d, Support { v, i, spans })?;
        let result = Original {
            v: store(d, vertices)?,
            target: self.spans,
            trim,
        };
        eprintln!(
            "[K22] original Solid rebuilt pages=22 panes={} trim_indices={}",
            self.vertices.len() / 3,
            self.trim.i.len()
        );
        Ok(Some(result))
    }
}
pub(super) struct Original {
    v: Buffer,
    target: Vec<Tile>,
    trim: Option<Indexed>,
}
impl Original {
    pub(super) fn draw(
        &self,
        e: &Encoder,
        plain: &PipeRef,
        solid: &PipeRef,
        visible: impl Fn(&Tile) -> bool,
        close: impl Fn(&Tile, f32) -> bool,
    ) {
        if let Some(trim) = &self.trim {
            e.set_render_pipeline_state(plain);
            trim.draw(e, |t| {
                visible(t) && close(t, OUTER / REACH) && !close(t, 1.)
            });
        }
        e.set_vertex_buffer(0, Some(&self.v), 0);
        e.set_render_pipeline_state(solid);
        pane_runs(&self.target, false, visible, close, |_, r| {
            e.draw_primitives(
                MTLPrimitiveType::Triangle,
                u64::from(r.start),
                r.len() as u64,
            )
        });
    }
}

pub(super) struct Overlay {
    owners: [Buffer; 2],
    masks: Vec<(usize, Buffer)>,
    strict: DepthStencilState,
    v: Buffer,
    target: Vec<Tile>,
    exterior: Vec<Tile>,
    trim: Option<Indexed>,
    neighbors: Option<Indexed>,
}

impl Overlay {
    pub(super) fn verify_publish(&self, d: &DeviceRef, owners: [&Buffer; 2]) -> Result<(), String> {
        if self
            .owners
            .iter()
            .zip(owners)
            .any(|(v, owner)| !std::ptr::eq(&**v, &**owner))
            || self.masks.is_empty()
            || !std::ptr::eq(self.v.device(), d)
            || self
                .masks
                .iter()
                .any(|(id, mask)| !OWNERS.contains(id) || !std::ptr::eq(mask.device(), d))
            || [&self.trim, &self.neighbors]
                .into_iter()
                .flatten()
                .any(|p| !std::ptr::eq(p.v.device(), d) || !std::ptr::eq(p.i.device(), d))
        {
            return Err("K22 stale Solid overlay".into());
        }
        Ok(())
    }
    pub(super) fn upload(
        d: &DeviceRef,
        bytes: &[u8],
        owners: [&Buffer; 2],
    ) -> Result<Self, ModuleError> {
        let src = Decoded::read(bytes).map_err(ModuleError::Reject)?;
        // The decoder already checked all bounds. It omits the count of
        // vertices when passing the sparse GPU masks; verify both headers
        // against the actual final buffers, including an empty mask.
        let mut cursor = MAGIC.len();
        for (id, owner) in OWNERS.into_iter().zip(owners) {
            let count = u32::from_le_bytes(bytes[cursor..cursor + 4].try_into().unwrap());
            if u64::from(count) * FACADE_STRIDE != owner.length() {
                return Err(ModuleError::Reject(format!("K22 wrong Solid owner {id}")));
            }
            cursor += 4 + src
                .masks
                .iter()
                .find(|(k, _)| *k == id)
                .map_or(4, |(_, b)| b.len());
        }
        let mut masks = Vec::new();
        for (owner, words) in src.masks {
            masks.push((owner, store(d, words)?));
        }
        // Only supplementary opaque trim uses strict reversed Z. Any
        // existing pooled face wins a tie. Panes restore GreaterEqual.
        let z = DepthStencilDescriptor::new();
        z.set_depth_compare_function(MTLCompareFunction::Greater);
        z.set_depth_write_enabled(true);
        Ok(Self {
            owners: owners.map(|v| v.clone()),
            masks,
            strict: d.new_depth_stencil_state(&z),
            v: store(d, src.v)?,
            target: src.target,
            exterior: src.exterior,
            trim: Indexed::upload(d, src.trim)?,
            neighbors: Indexed::upload(d, src.neighbors)?,
        })
    }

    // Call after selecting the regular K14 pipeline for this batch. Batches
    // with no target pane keep their unmodified K14 pipeline.
    pub(super) fn district(&self, e: &Encoder, pipes: &Pipes, owner: usize) {
        if let Some((_, mask)) = self.masks.iter().find(|(id, _)| *id == owner) {
            e.set_render_pipeline_state(&pipes.owner);
            e.set_vertex_buffer(9, Some(mask), 0);
        }
    }

    // Submit after city geometry and before traffic, in Dev source order.
    // An unpooled fallback already owns original near panes and exterior
    // faces. Only its extension band needs extra original glazing and trim.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn draw(
        &self,
        e: &Encoder,
        pipes: &Pipes,
        plain: &PipeRef,
        opaque: &DepthStencilStateRef,
        pooled: bool,
        visible: impl Fn(&Tile) -> bool,
        close: impl Fn(&Tile, f32) -> bool,
    ) {
        let stable = if pooled { &*pipes.stable } else { plain };
        e.set_render_pipeline_state(stable);
        if pooled {
            e.set_depth_stencil_state(&self.strict);
        }
        if let Some(trim) = &self.trim {
            trim.draw(e, |t| {
                visible(t) && (pooled || (close(t, OUTER / REACH) && !close(t, 1.)))
            });
        }
        if pooled {
            if let Some(neighbors) = &self.neighbors {
                neighbors.draw(e, |t| visible(t) && close(t, 1.));
            }
            e.set_depth_stencil_state(opaque);
        }
        e.set_vertex_buffer(0, Some(&self.v), 0);
        let pane = |r: Range<u32>| {
            e.draw_primitives(
                MTLPrimitiveType::Triangle,
                u64::from(r.start),
                r.len() as u64,
            )
        };
        if pooled {
            super::scene::runs(&self.exterior, |t| visible(t) && close(t, 1.), pane);
        }
        // Pooled owners suppress all their warm proxies. Keep the authored
        // glass shell even after its emission reaches zero at 4 km.
        let mut solid = false;
        pane_runs(&self.target, pooled, visible, close, |far, r| {
            if solid != far {
                e.set_render_pipeline_state(if far { &pipes.solid } else { stable });
                solid = far;
            }
            pane(r);
        });
    }
}

// Preserve the original ordering at equal depth. Coalesce only consecutive
// triangles sharing the same mode, never sort visible panes by distance.
fn pane_runs(
    target: &[Tile],
    pooled: bool,
    visible: impl Fn(&Tile) -> bool,
    close: impl Fn(&Tile, f32) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    let mut pending: Option<(bool, Range<u32>)> = None;
    for t in target {
        if !visible(t) {
            continue;
        }
        let far = !close(t, 1.);
        if !pooled && (!far || !close(t, OUTER / REACH)) {
            continue;
        }
        if let Some((solid, run)) = &mut pending {
            if *solid == far && run.end == t.far.start {
                run.end = t.far.end;
                continue;
            }
        }
        if let Some((solid, run)) = pending.replace((far, t.far.clone())) {
            draw(solid, run);
        }
    }
    if let Some((solid, run)) = pending {
        draw(solid, run);
    }
}

#[cfg(all(test, feature = "a1-bake", target_os = "macos"))]
mod tests;
