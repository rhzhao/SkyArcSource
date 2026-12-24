//! TOOL smoke sample: one vertex + one fragment, uniform buffer + texture/sampler binding.
#![cfg_attr(target_arch = "spirv", no_std)]
#![deny(warnings)]

use spirv_std::glam::{vec4, Vec2, Vec4};
use spirv_std::image::Image2d;
use spirv_std::{spirv, Sampler};

#[repr(C)]
#[derive(Copy, Clone)]
pub struct Params {
    pub tint: Vec4,
    pub exposure: f32,
    // std140: arrays in Uniform blocks need 16-byte stride; pad with scalars instead.
    pub _pad0: f32,
    pub _pad1: f32,
    pub _pad2: f32,
}

#[spirv(vertex)]
pub fn main_vs(
    #[spirv(vertex_index)] vid: i32,
    #[spirv(position)] out_pos: &mut Vec4,
    out_uv: &mut Vec2,
) {
    // Fullscreen triangle.
    let uv = Vec2::new(((vid << 1) & 2) as f32, (vid & 2) as f32);
    *out_uv = uv;
    *out_pos = vec4(uv.x * 2.0 - 1.0, 1.0 - uv.y * 2.0, 0.0, 1.0);
}

#[spirv(fragment)]
pub fn main_fs(
    in_uv: Vec2,
    #[spirv(uniform, descriptor_set = 0, binding = 0)] params: &Params,
    #[spirv(descriptor_set = 0, binding = 1)] tex: &Image2d,
    #[spirv(descriptor_set = 0, binding = 2)] smp: &Sampler,
    output: &mut Vec4,
) {
    let c: Vec4 = tex.sample(*smp, in_uv);
    let rgb = c.truncate() * params.tint.truncate() * params.exposure;
    *output = rgb.extend(c.w * params.tint.w);
}
