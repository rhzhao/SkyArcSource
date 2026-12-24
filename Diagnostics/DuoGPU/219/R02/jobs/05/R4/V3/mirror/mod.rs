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
use audit::{Check, Proof, Snapshot};
use metal::*;
pub(super) struct Pending {
    proof: Proof,
    owner: CommandBuffer,
    images: [Texture; 2],
    words: Buffer,
}
pub(super) fn encode(
    d: &DeviceRef,
    cmd: &CommandBufferRef,
    pipes: &Programs,
    rev: &Uniforms,
    city: &[Geometry],
    proof: Proof,
    a: &TextureRef,
    candidate: &TextureRef,
    bind: impl FnOnce(&RenderCommandEncoderRef, &Uniforms),
) -> Check<Pending> {
    let s = &proof.stamp;
    let [w, h] = s.size.map(u64::from);
    if rev.vp.map(f32::to_bits) != s.reflected_vp
        || rev.origin.map(f32::to_bits) != s.origin
        || std::ptr::eq(a, candidate)
        || [a, candidate].iter().any(|t| {
            t.width() != w || t.height() != h || t.pixel_format() != COLOR || t.sample_count() != 1
        })
    {
        return Err("different view, aliased or incomplete planar pair");
    }
    for parent in &proof.parents {
        let r = &parent.draw;
        let page = city.get(r.page).ok_or("missing page")?;
        if !page.facade
            || page.generation219() != r.upload
            || page.cuts219().is_none()
            || page.scenery.get(parent.tile).is_none_or(|t| t.far != r.ix)
            || page.above_water.scenery.get(parent.tile) != Some(&r.dry)
        {
            return Err("wrong mirror source or material mode");
        }
    }
    let shared = || texture(d, s.size, COLOR, true).ok_or("offscreen capture allocation");
    let images = [shared()?, shared()?];
    let z = texture(d, s.size, DEPTH, false).ok_or("depth allocation")?;
    let color = texture(d, s.size, COLOR, false).ok_or("scratch color allocation")?;
    let words = buffer(d, &vec![0u8; 8 * (proof.parents.len() + 2)]).ok_or("count allocation")?;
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
    for (i, p) in proof.parents.iter().enumerate() {
        let r = &p.draw;
        e.set_render_pipeline_state(if r.dry {
            &pipes.facade
        } else {
            &pipes.facade_mirror
        });
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, 8 * (i as u64 + 1));
        if let Err(why) = city[r.page].witness_draw219(e, r.ix.clone()) {
            e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
            e.end_encoding();
            return Err(why);
        }
    }
    control(proof.parents.len() + 1, 2);
    e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
    e.end_encoding();
    let blit = cmd.new_blit_command_encoder();
    for (from, to) in [a, candidate].into_iter().zip(&images) {
        let zero = MTLOrigin { x: 0, y: 0, z: 0 };
        blit.copy_from_texture(from, 0, 0, zero, MTLSize::new(w, h, 1), to, 0, 0, zero);
    }
    blit.end_encoding();
    Ok(Pending {
        proof,
        owner: cmd.to_owned(),
        images,
        words,
    })
}
impl Pending {
    pub(super) fn finish(self, cmd: &CommandBufferRef, now: &Snapshot) -> Check<usize> {
        if !std::ptr::eq(&*self.owner, cmd)
            || cmd.status() != MTLCommandBufferStatus::Completed
            || &self.proof.stamp != now
        {
            return Err("different or incomplete mirror command");
        }
        let n = self.proof.parents.len() + 2;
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
        self.proof.verify(now, &words, &pixels[0], &pixels[1])
    }
}
