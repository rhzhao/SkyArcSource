//! Dev 294 A3T Solid for the Arc07 dusk/sunset flight main view. Active only
//! with the same non-economy, untracked flight gate as gpu.rs. No changes to
//! mirror, shadow, RT geometry, map, aircraft or any other time of day.
//!
//! Publish this blob together with the two K14 Pack batches that supplied
//! its final vertex addresses. A change to any district geometry, material,
//! bounds, DAG, remap or batch order requires a fresh bake of that snapshot.
//! No camera, visibility, lighting or reflection result is cached here.
use crate::world::{survey::FacadeVertex, Tile};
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

#[cfg_attr(skyarc_t2,derive(Clone))]
pub(super) struct Pipes {
    owner: Pipe,
    stable: Pipe,
    solid: Pipe,
}
impl Pipes {
    pub(super) fn new(
        make: impl Fn(&'static str, &'static str) -> Result<Pipe, String>,
    ) -> Result<Self, String> {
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

pub(super) struct Overlay {
    masks: Vec<(usize, Buffer)>,
    strict: DepthStencilState,
    v: Buffer,
    target: Vec<Tile>,
    exterior: Vec<Tile>,
    trim: Option<Indexed>,
    neighbors: Option<Indexed>,
}

impl Overlay {
    pub(super) fn upload(d: &DeviceRef, bytes: &[u8]) -> Result<Self, String> {
        let src = Decoded::read(bytes)?;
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
    pub(super) fn district(&self, e: &Encoder, pipes: &Pipes, owner: usize,
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))] masked: &mut bool,
    ) {
        if let Some((_, mask)) = self.masks.iter().find(|(id, _)| *id == owner) {
            e.set_render_pipeline_state(&pipes.owner);
            e.set_vertex_buffer(9, Some(mask), 0);
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            { *masked = true; }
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
