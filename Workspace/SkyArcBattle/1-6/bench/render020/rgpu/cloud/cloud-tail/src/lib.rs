//! render020 · Rust-GPU · cloud_density 末段（details → return）。
//! 对应冻结 190 / 0.10.20 A.metal L817–L823（Naga 由 Dev WGSL 生成）。
//! 输入 bulk、h（h_1）、n（_e58，第一次 noise3_）、curl、grit；输出密度。
//! 运算顺序、括号和常数与 A.metal 逐项一致；smoothstep / clamp 走 GLSL.std.450，
//! 不手写展开，SPIRV-Cross 映射回 MSL 内建。噪声采样与前段控制流不在本 crate。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::arch::IndexUnchecked;
use spirv_std::glam::UVec3;
use spirv_std::spirv;

/// GLSL.std.450 SmoothStep (49)
#[inline(always)]
fn smoothstep(e0: f32, e1: f32, x: f32) -> f32 {
    let mut r = 0.0f32;
    unsafe {
        core::arch::asm!(
            "%glsl = OpExtInstImport \"GLSL.std.450\"",
            "%f = OpTypeFloat 32",
            "%r = OpExtInst %f %glsl 49 {a} {b} {x}",
            "OpStore {out} %r",
            a = in(reg) e0, b = in(reg) e1, x = in(reg) x, out = in(reg) &mut r,
        );
    }
    r
}

/// sat(v) = clamp(v, 0, 1)，GLSL.std.450 FClamp (43)
#[inline(always)]
fn sat(v: f32) -> f32 {
    let mut r = 0.0f32;
    let (lo, hi) = (0.0f32, 1.0f32);
    unsafe {
        core::arch::asm!(
            "%glsl = OpExtInstImport \"GLSL.std.450\"",
            "%f = OpTypeFloat 32",
            "%r = OpExtInst %f %glsl 43 {v} {lo} {hi}",
            "OpStore {out} %r",
            v = in(reg) v, lo = in(reg) lo, hi = in(reg) hi, out = in(reg) &mut r,
        );
    }
    r
}

#[inline(always)]
pub fn cloud_tail(bulk: f32, h: f32, n: f32, curl: f32, grit: f32) -> f32 {
    let details = ((0.085 * n) + (0.051 * curl)) + (0.027 * grit);
    let padding = smoothstep(0.27, 0.68, h) * (1.0 - smoothstep(0.74, 0.98, h));
    let d = ((bulk + details) - (((1.0 - padding) * 0.031) * (1.0 - n))) + ((0.021 * padding) * (curl - 0.5));
    let s = sat(d * 7.8);
    (s * smoothstep(0.0, 0.21, h)) * (1.0 - smoothstep(0.69, 1.0, h))
}

/// 外壳：仅为让 SPIR-V 保留算术（输入来自缓冲区，不被常量折叠）。
/// binding 0..4 = bulk, h, n(_e58), curl, grit；binding 5 = 输出。
#[spirv(compute(threads(64)))]
pub fn cloud_tail_cs(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] bulk: &[f32],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] h: &[f32],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 2)] n: &[f32],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 3)] curl: &[f32],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 4)] grit: &[f32],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 5)] out: &mut [f32],
) {
    let i = id.x as usize;
    unsafe {
        *out.index_unchecked_mut(i) = cloud_tail(
            *bulk.index_unchecked(i),
            *h.index_unchecked(i),
            *n.index_unchecked(i),
            *curl.index_unchecked(i),
            *grit.index_unchecked(i),
        );
    }
}
