//! O5: Metal side of j_still. One extra 3072 depth texture, two encoders.
//! Everything is encoded into the frame's own command buffer on the render
//! thread. There is no worker, no readback and no publication of its own.
use super::{
    geometry::Geometry,
    inputs::Inputs,
    j_still::{self, Decision, Piece, Planner, Tall, Work, SIDE},
    pipeline::{self, Pipe},
    render::buffer,
};
use crate::world::{Vertex, TILE_COUNT};
use metal::*;
use std::collections::BTreeMap;

pub(super) struct Still {
    torus: Texture,
    tall: Pipe,
    cover: Pipe,
    resolve: Pipe,
    always: DepthStencilState,
    nearest: DepthStencilState,
    /// Street trees, regrouped by 1024 m cell so that bounds are compact.
    /// The renderer's own buffer and its order are untouched.
    streets: Option<Buffer>,
    cells: Vec<(Tall, u64, u64)>,
    pub(super) planner: Planner,
    sun: [f32; 3],
}

impl Still {
    pub(super) fn create(d: &DeviceRef, sun: [f32; 3], trees: &[Vertex]) -> Option<Self> {
        if !j_still::enabled() {
            return None;
        }
        let [tall, cover, resolve] = match pipeline::still(d) {
            Ok(p) => p,
            Err(e) => {
                eprintln!("SkyArc j-still unavailable, original path: {e}");
                return None;
            }
        };
        let desc = TextureDescriptor::new();
        desc.set_pixel_format(pipeline::DEPTH);
        desc.set_width(SIDE as u64);
        desc.set_height(SIDE as u64);
        desc.set_storage_mode(MTLStorageMode::Private);
        desc.set_usage(MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead);
        let Some(torus) = super::render::allocate_texture(d, &desc) else {
            eprintln!("SkyArc j-still unavailable, original path: texture allocation");
            return None;
        };
        if torus.width() != SIDE as u64 {
            eprintln!("SkyArc j-still unavailable, original path: allocation");
            return None;
        }
        torus.set_label("Still foliage sunlight");
        let z = DepthStencilDescriptor::new();
        z.set_depth_compare_function(MTLCompareFunction::Always);
        z.set_depth_write_enabled(true);
        let always = d.new_depth_stencil_state(&z);
        z.set_depth_compare_function(MTLCompareFunction::LessEqual);
        let nearest = d.new_depth_stencil_state(&z);
        let mut groups = BTreeMap::<([i32; 2], bool), Vec<Vertex>>::new();
        for v in trees {
            groups
                .entry(([v.p[0], v.p[2]].map(|a| (a / 1024.).floor() as i32),
                    v.n[0] < j_still::TALL))
                .or_default()
                .push(*v);
        }
        let (mut sorted, mut cells) = (Vec::with_capacity(trees.len()), Vec::new());
        for ((_, low), g) in groups {
            // Street groups have no separate low tail. Draw all shrubs directly.
            let bounds = if low { Tall::unsupported() } else {
                Tall::scan(sun, g.len(), g.iter().map(|v| (v.p, v.n)))
            };
            cells.push((bounds, sorted.len() as u64, g.len() as u64));
            sorted.extend(g);
        }
        let streets = buffer(d, bytemuck::cast_slice(&sorted));
        if streets.is_none() {
            cells.clear();
            if !trees.is_empty() {
                eprintln!("SkyArc j-still unavailable, original path: street trees");
                return None;
            }
        }
        eprintln!(
            "SkyArc j-still ready bytes={} street_groups={} street_trees={}",
            torus.allocated_size(),
            cells.len(), trees.len()
        );
        Some(Self {
            torus,
            tall,
            cover,
            resolve,
            always,
            nearest,
            streets,
            cells,
            planner: Planner::new(TILE_COUNT),
            sun,
        })
    }
    pub(super) fn sun(&self) -> [f32; 3] {
        self.sun
    }
    pub(super) fn begin(
        &mut self,
        measured: bool,
        eligible: bool,
        raw_changed: bool,
        light: [f32; 4],
        center: [f32; 4],
        tiles: impl Iterator<Item = (usize, Tall)>,
    ) -> Decision {
        let groups = self
            .cells
            .iter()
            .enumerate()
            .map(|(i, c)| (TILE_COUNT + i, c.0));
        self.planner.begin(
            measured,
            eligible,
            raw_changed,
            light,
            center,
            tiles,
            groups,
        )
    }
    fn street(&self, e: &RenderCommandEncoderRef, id: usize) {
        if let (Some(b), Some(&(_, first, count))) =
            (&self.streets, self.cells.get(id - TILE_COUNT))
        {
            e.set_vertex_buffer(0, Some(b), first * std::mem::size_of::<Vertex>() as u64);
            e.draw_primitives_instanced(MTLPrimitiveType::Triangle, 0, 12, count);
        }
    }
    // Warm all three PSOs and the load/store transition without a scissor.
    // Only scratch is written. The primary map and planner state are untouched.
    pub(super) fn prime(&self, cmd: &CommandBufferRef, inputs: &Inputs, primary: &TextureRef) {
        for clear in [true, false] {
            let pass = RenderPassDescriptor::new();
            let z = pass.depth_attachment().unwrap();
            z.set_texture(Some(&self.torus));
            z.set_clear_depth(1.);
            z.set_load_action(if clear { MTLLoadAction::Clear } else { MTLLoadAction::Load });
            z.set_store_action(MTLStoreAction::Store);
            let e = cmd.new_render_command_encoder(pass);
            e.set_label("Initialize still");
            e.set_depth_stencil_state(&self.always);
            e.set_render_pipeline_state(&self.cover);
            e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
            if clear {
                if let Some((i, rect)) = self.cells.iter().enumerate().find_map(|(i,c)| {
                    if let Tall::Cards { rect, .. } = c.0 { Some((i, rect)) } else { None }
                }) {
                    inputs.bind(e);
                    let s = self.sun;
                    let mid = |k: usize| (rect.lo[k] + rect.hi[k]) as f32 * 0.5;
                    let data = [s[0], s[1], s[2], 0., mid(0), mid(1), 0., 0.];
                    e.set_vertex_bytes(1, 32, data.as_ptr().cast());
                    e.set_render_pipeline_state(&self.tall);
                    e.set_depth_stencil_state(&self.nearest);
                    self.street(e, TILE_COUNT + i);
                }
            } else {
                self.copy(e, primary, [0; 4]);
            }
            e.end_encoding();
        }
    }
    // The first draw covers the whole attachment at Always, with no discard.
    pub(super) fn resolve_pass<'a>(
        &self, cmd: &'a CommandBufferRef, primary: &TextureRef, measured: bool,
    ) -> &'a RenderCommandEncoderRef {
        const NAME: &str = "Foliage sunlight";
        let pass = RenderPassDescriptor::new();
        let z = pass.depth_attachment().unwrap();
        z.set_texture(Some(primary));
        z.set_load_action(MTLLoadAction::DontCare);
        z.set_store_action(MTLStoreAction::Store);
        if measured {
            #[cfg(all(test, target_os = "macos"))]
            super::review::observe(pass, NAME);
            super::stages::attach(pass, NAME);
            super::j_stages::attach(cmd, pass, NAME);
        }
        let e = cmd.new_render_command_encoder(pass);
        e.set_label(NAME);
        e
    }
    /// Bring the torus up to date. Loads the rest, so a skipped or cancelled
    /// command buffer must be followed by `invalidate`.
    pub(super) fn strips<'a>(
        &mut self,
        cmd: &CommandBufferRef,
        measured: bool,
        work: &Work,
        inputs: &Inputs,
        page: impl Fn(usize) -> &'a Geometry,
    ) {
        if work.rects.is_empty() {
            return;
        }
        let started = std::time::Instant::now();
        const NAME: &str = "Still foliage sunlight";
        let pass = RenderPassDescriptor::new();
        let z = pass.depth_attachment().unwrap();
        z.set_texture(Some(&self.torus));
        z.set_clear_depth(1.);
        z.set_load_action(if work.full {
            MTLLoadAction::Clear
        } else {
            MTLLoadAction::Load
        });
        z.set_store_action(MTLStoreAction::Store);
        if measured {
            #[cfg(all(test, target_os = "macos"))]
            super::review::observe(pass, NAME);
            super::stages::attach(pass, NAME);
            // No fragment shader on a cover-only pass. Report its count in
            // clear_only, never invent an interval in the stage recorder.
            if work.rects.iter().any(|r| self.planner.members().iter()
                .any(|m| m.rect.meet(*r).is_some())) {
                super::j_stages::attach(cmd, pass, NAME);
            }
        }
        let e = cmd.new_render_command_encoder(pass);
        e.set_label(NAME);
        inputs.bind(e);
        let mut drawn = 0;
        let mut pieces = 0;
        for p in work.rects.iter().flat_map(|r| r.pieces()) {
            pieces += 1;
            self.piece(e, p, work.full);
            for m in self
                .planner
                .members()
                .iter()
                .filter(|m| m.rect.meet(p.at).is_some())
            {
                drawn += 1;
                if m.id >= TILE_COUNT {
                    self.street(e, m.id);
                } else {
                    page(m.id).shadow_stems(e, true);
                }
            }
        }
        e.end_encoding();
        if measured {
            self.planner.encoded(pieces, drawn, started.elapsed().as_nanos() as u64);
        }
    }
    fn piece(&self, e: &RenderCommandEncoderRef, p: Piece, cleared: bool) {
        let [x, y, width, height] = p.scissor();
        e.set_scissor_rect(MTLScissorRect {
            x,
            y,
            width,
            height,
        });
        if !cleared {
            e.set_depth_stencil_state(&self.always);
            e.set_render_pipeline_state(&self.cover);
            e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
        }
        let (s, o) = (self.sun, p.origin());
        let data = [s[0], s[1], s[2], 0., o[0], o[1], 0., 0.];
        e.set_vertex_bytes(1, 32, data.as_ptr().cast());
        e.set_render_pipeline_state(&self.tall);
        e.set_depth_stencil_state(&self.nearest);
    }
    /// First draw of the original pass: every texel, in the original layout.
    pub(super) fn resolve(&self, e: &RenderCommandEncoderRef, work: &Work, center: [f32; 4]) {
        let [x, y] = work.window.torus();
        self.copy(e, &self.torus, [x, y, center[2].to_bits(), 0]);
    }
    fn copy(&self, e: &RenderCommandEncoderRef, source: &TextureRef, data: [u32; 4]) {
        e.set_depth_stencil_state(&self.always);
        e.set_render_pipeline_state(&self.resolve);
        e.set_fragment_bytes(0, 16, data.as_ptr().cast());
        e.set_fragment_texture(0, Some(source));
        e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
    }
    /// Street cells near the original clip plane, with the original PSO bound.
    pub(super) fn direct_streets(&self, e: &RenderCommandEncoderRef, work: &Work) {
        for &id in work.direct.iter().filter(|&&id| id >= TILE_COUNT) {
            self.street(e, id);
        }
    }
}
