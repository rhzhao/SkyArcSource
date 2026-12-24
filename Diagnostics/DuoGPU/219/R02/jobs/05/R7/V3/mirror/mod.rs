//! Standalone 05/J05-R3-01 experiment. No selector or registration.
//! Encode on the same retained command as two complete private planar passes.
//! The caller binds exactly Scene::bind(e,rev,t) on the private counter pass.
//! Never bind a main depth texture or the live mirror as a render target here.
pub mod audit;
pub mod v1;
use super::{
    frame::Uniforms,
    geometry::Geometry,
    pipeline::{Programs, COLOR, DEPTH},
    render::{buffer, texture},
};
use audit::{Check, Snapshot};
use metal::*;
use v1::Record;
// Owned by the mirror upload, independently of main-view diagnostic arms.
// Upload.vertices/indices are the two immutable shared data addresses.
pub(super) struct Source<'a> {
    pub geometry: &'a Geometry,
    pub upload: super::mirror_parent::Upload,
}
pub(super) struct Pending {
    record: Record,
    owner: CommandBuffer,
    images: [Texture; 2],
    words: Buffer,
}
fn sources(record: &Record, pages: &[Source<'_>]) -> Check<()> {
    for parent in &record.proof.parents {
        let r = &parent.draw;
        let src = pages.get(r.page - 1).ok_or("missing page")?;
        let page = src.geometry;
        let u = src.upload;
        let (width, indices) = page.mirror_original();
        if record.uploads.get(&r.page) != Some(&u)
            || width != u.width
            || !page.facade
            || u.page != r.page
            || u.generation != r.upload
            || u.vertices == 0
            || u.indices == 0
            || u.width != if r.page == 3 { 2 } else { 4 }
            || u.vertices != page.v.contents() as usize
            || u.indices != indices.contents() as usize
            || u.vertex_bytes != page.v.length()
            || u.vertex_bytes < 24
            || u.vertex_bytes % 24 != 0
            || u.index_bytes != indices.length()
            || u.index_bytes != u64::from(page.len) * u64::from(u.width)
            || r.ix.end > page.len
            || page.scenery.get(parent.tile).is_none_or(|t| t.far != r.ix)
            || page.above_water.scenery.get(parent.tile) != Some(&r.dry)
        {
            return Err("wrong mirror source or material mode");
        }
    }
    Ok(())
}
pub(super) fn encode(
    d: &DeviceRef,
    cmd: &CommandBufferRef,
    pipes: &Programs,
    rev: &Uniforms,
    pages: &[Source<'_>],
    record: Record,
    a: &TextureRef,
    observed: &TextureRef,
    bind: impl FnOnce(&RenderCommandEncoderRef, &Uniforms),
) -> Check<Pending> {
    sources(&record, pages)?;
    let proof = &record.proof;
    let s = &proof.stamp;
    let [w, h] = s.size.map(u64::from);
    if rev.vp.map(f32::to_bits) != s.reflected_vp
        || rev.origin.map(f32::to_bits) != s.origin
        || std::ptr::eq(a, observed)
        || [a, observed].iter().any(|t| {
            t.width() != w || t.height() != h || t.pixel_format() != COLOR || t.sample_count() != 1
        })
    {
        return Err("different view, aliased or incomplete planar pair");
    }
    let shared = || texture(d, s.size, COLOR, true).ok_or("offscreen capture allocation");
    let images = [shared()?, shared()?];
    let z = texture(d, s.size, DEPTH, false).ok_or("depth allocation")?;
    let color = texture(d, s.size, COLOR, false).ok_or("scratch color allocation")?;
    let n = proof.proposals.iter().filter(|&&s| s).count();
    let vertex = |x: f32, y: f32| {
        [
            x.to_bits(),
            (y + 4.).to_bits(),
            0.5f32.to_bits(),
            u32::from_ne_bytes([0, 127, 0, 33]),
            0,
            0,
        ]
    };
    let tri = [vertex(-1., -1.), vertex(3., -1.), vertex(-1., 3.)];
    let v = buffer(d, bytemuck::cast_slice(&tri)).ok_or("control vertices")?;
    let ix = buffer(d, bytemuck::cast_slice(&[0u32, 1, 2])).ok_or("control indices")?;
    let mut u = *rev;
    u.origin = [0., 4., 0., 0.];
    u.vp = glam::Mat4::IDENTITY.to_cols_array();
    let words = buffer(d, &vec![0u8; 8 * (n + 4)]).ok_or("count allocation")?;
    let depth = |write: bool| {
        let state = DepthStencilDescriptor::new();
        state.set_depth_compare_function(MTLCompareFunction::GreaterEqual);
        state.set_depth_write_enabled(write);
        d.new_depth_stencil_state(&state)
    };
    let cover = depth(true);
    let readonly = depth(false);
    let pass = RenderPassDescriptor::new();
    let c = pass
        .color_attachments()
        .object_at(0)
        .ok_or("color attachment")?;
    c.set_texture(Some(&color));
    c.set_load_action(MTLLoadAction::Clear);
    c.set_store_action(MTLStoreAction::DontCare);
    let depth = pass.depth_attachment().ok_or("depth attachment")?;
    depth.set_texture(Some(&z));
    depth.set_clear_depth(0.);
    depth.set_load_action(MTLLoadAction::Clear);
    depth.set_store_action(MTLStoreAction::DontCare);
    pass.set_visibility_result_buffer(Some(&words));
    let e = cmd.new_render_command_encoder(pass);
    bind(e, rev);
    e.set_depth_stencil_state(&cover);
    let draw_rects = |group: &[[u32; 4]]| {
        e.set_render_pipeline_state(&pipes.covered);
        let bytes = bytemuck::cast_slice::<_, u8>(group);
        e.set_vertex_bytes(0, bytes.len() as u64, bytes.as_ptr().cast());
        e.draw_primitives_instanced(MTLPrimitiveType::Triangle, 0, 6, group.len() as u64);
    };
    for group in s.rects.chunks(200) {
        draw_rects(group)
    }
    e.set_depth_stencil_state(&readonly);
    let control = |index: usize, width: u64| {
        e.set_scissor_rect(MTLScissorRect {
            x: 0,
            y: 0,
            width,
            height: 1,
        });
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, index as u64 * 8);
        draw_rects(&[[-1., -1., 1., 1.].map(f32::to_bits)]);
    };
    control(0, 1);
    e.set_scissor_rect(MTLScissorRect {
        x: 0,
        y: 0,
        width: w,
        height: h,
    });
    for (i, (parent, _)) in proof
        .parents
        .iter()
        .zip(&proof.proposals)
        .filter(|(_, skip)| **skip)
        .enumerate()
    {
        let r = &parent.draw;
        let src = &pages[r.page - 1];
        e.set_render_pipeline_state(if r.dry {
            &pipes.facade
        } else {
            &pipes.facade_mirror
        });
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, 8 * (i as u64 + 1));
        e.set_vertex_buffer(0, Some(&src.geometry.v), 0);
        e.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            r.ix.len() as u64,
            MTLIndexType::UInt32,
            src.geometry.mirror_original().1,
            4 * u64::from(r.ix.start),
        );
    }
    // Draw positive controls after the proposals. Private globals only.
    e.set_scissor_rect(MTLScissorRect {
        x: 0,
        y: 0,
        width: 1,
        height: 1,
    });
    e.set_viewport(MTLViewport {
        originX: 0.,
        originY: 0.,
        width: w as f64,
        height: h as f64,
        znear: 1.,
        zfar: 1.,
    });
    let bytes = bytemuck::bytes_of(&u);
    e.set_vertex_bytes(1, bytes.len() as u64, bytes.as_ptr().cast());
    e.set_fragment_bytes(1, bytes.len() as u64, bytes.as_ptr().cast());
    e.set_vertex_buffer(0, Some(&v), 0);
    for (i, pipe) in [&pipes.facade, &pipes.facade_mirror].iter().enumerate() {
        e.set_render_pipeline_state(pipe);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, 8 * (n + i + 1) as u64);
        e.draw_indexed_primitives(MTLPrimitiveType::Triangle, 3, MTLIndexType::UInt32, &ix, 0);
    }
    control(n + 3, 2);
    e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
    e.end_encoding();
    let blit = cmd.new_blit_command_encoder();
    for (from, to) in [a, observed].into_iter().zip(&images) {
        let zero = MTLOrigin { x: 0, y: 0, z: 0 };
        blit.copy_from_texture(from, 0, 0, zero, MTLSize::new(w, h, 1), to, 0, 0, zero);
    }
    blit.end_encoding();
    Ok(Pending {
        record,
        owner: cmd.to_owned(),
        images,
        words,
    })
}
impl Pending {
    pub(super) fn finish(
        self,
        cmd: &CommandBufferRef,
        now: &Snapshot,
        pages: &[Source<'_>],
    ) -> Check<usize> {
        sources(&self.record, pages)?;
        if !std::ptr::eq(&*self.owner, cmd)
            || cmd.status() != MTLCommandBufferStatus::Completed
            || &self.record.proof.stamp != now
        {
            return Err("different or incomplete mirror command");
        }
        let n = self.record.proof.proposals.iter().filter(|&&s| s).count() + 4;
        if self.words.length() != 8 * n as u64 || self.words.contents().is_null() {
            return Err("lost mirror counts");
        }
        // SAFETY: host-visible private witness buffer, matching command finished.
        let words: Vec<_> = (0..n)
            .map(|i| unsafe { self.words.contents().cast::<u64>().add(i).read_unaligned() })
            .collect();
        let [w, h] = now.size.map(u64::from);
        let pixels = self.images.map(|t| {
            let mut bytes = vec![0u8; (w * h * 4) as usize];
            t.get_bytes(
                bytes.as_mut_ptr().cast(),
                w * 4,
                MTLRegion::new_2d(0, 0, w, h),
                0,
            );
            bytes
        });
        self.record
            .proof
            .verify(now, &words, &pixels[0], &pixels[1])
    }
}
