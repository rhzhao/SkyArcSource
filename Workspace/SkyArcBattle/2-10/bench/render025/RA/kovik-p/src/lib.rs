//! render025 RA · Rust-GPU P 模块（kovik 窗格与夜间房间着色）。
//! 源：frozen graphics/shaders/district.wgsl kovik_pane / kovik_rooms（Materials211 冻结输入）。
//!   kovik_pane       整函数：窗格节距与半宽，按 k 选择。
//!   kovik_rooms_tail kovik_rooms 中最后两次 noise 之后的着色混合（level 至返回）。
//! noise 纹理采样、窗格坐标 uv、导数相关 aa/cover/mean/blur 仍在原 MSL 中计算，作为输入传入。
//! 仅 FP32。smoothstep/mix 走 GLSL.std.450 SmoothStep(49)/FMix(46)，SPIRV-Cross 回译为 Metal 内建。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::glam::{vec2, vec3, vec4, UVec3, Vec2, Vec3, Vec4};
use spirv_std::spirv;

#[inline(always)]
fn smoothstep(e0: f32, e1: f32, x: f32) -> f32 {
    #[cfg(target_arch = "spirv")]
    unsafe {
        let mut r = 0.0f32;
        core::arch::asm!(
            "%glsl = OpExtInstImport \"GLSL.std.450\"",
            "%e0 = OpLoad _ {e0}",
            "%e1 = OpLoad _ {e1}",
            "%x = OpLoad _ {x}",
            "%r = OpExtInst typeof*{r} %glsl 49 %e0 %e1 %x",
            "OpStore {r} %r",
            e0 = in(reg) &e0, e1 = in(reg) &e1, x = in(reg) &x, r = in(reg) &mut r,
        );
        r
    }
    #[cfg(not(target_arch = "spirv"))]
    {
        let t = ((x - e0) / (e1 - e0)).clamp(0.0, 1.0);
        t * t * (3.0 - 2.0 * t)
    }
}

#[inline(always)]
fn mix1(a: f32, b: f32, t: f32) -> f32 {
    #[cfg(target_arch = "spirv")]
    unsafe {
        let mut r = 0.0f32;
        core::arch::asm!(
            "%glsl = OpExtInstImport \"GLSL.std.450\"",
            "%a = OpLoad _ {a}",
            "%b = OpLoad _ {b}",
            "%t = OpLoad _ {t}",
            "%r = OpExtInst typeof*{r} %glsl 46 %a %b %t",
            "OpStore {r} %r",
            a = in(reg) &a, b = in(reg) &b, t = in(reg) &t, r = in(reg) &mut r,
        );
        r
    }
    #[cfg(not(target_arch = "spirv"))]
    {
        a + (b - a) * t
    }
}

#[inline(always)]
fn mix3(a: Vec3, b: Vec3, t: f32) -> Vec3 {
    let tv = Vec3::splat(t);
    #[cfg(target_arch = "spirv")]
    unsafe {
        let mut r = Vec3::ZERO;
        core::arch::asm!(
            "%glsl = OpExtInstImport \"GLSL.std.450\"",
            "%a = OpLoad _ {a}",
            "%b = OpLoad _ {b}",
            "%t = OpLoad _ {t}",
            "%r = OpExtInst typeof*{r} %glsl 46 %a %b %t",
            "OpStore {r} %r",
            a = in(reg) &a, b = in(reg) &b, t = in(reg) &tv, r = in(reg) &mut r,
        );
        r
    }
    #[cfg(not(target_arch = "spirv"))]
    {
        a + (b - a) * tv
    }
}

/// 窗格节距 (xy) 与半宽 (zw)。与 WGSL 原式同常量、同覆盖次序（后写者胜；各 k 互斥）。
#[inline(never)]
pub fn kovik_pane(k: f32) -> Vec4 {
    let mut pitch = vec2(2.39, 3.36);
    let mut half = vec2(0.285, 0.295);
    if k == 54.0 {
        pitch = vec2(2.08, 3.32);
        half = vec2(0.282, 0.325);
    }
    if k == 55.0 {
        pitch = vec2(2.66, 3.32);
        half = vec2(0.226, 0.283);
    }
    if k == 57.0 {
        pitch.x = 3.64;
        half = vec2(0.385, 0.31);
    }
    if k == 58.0 {
        pitch = vec2(3.24, 4.48);
        half = vec2(0.377, 0.35);
    }
    if k == 59.0 {
        pitch = vec2(1.62, 4.06);
        half = vec2(0.455, 0.363);
    }
    vec4(pitch.x, pitch.y, half.x, half.y)
}

/// kovik_rooms 尾段：suite/bulb 为原两次 noise 结果，cover/mean/blur 为原式中已算好的覆盖与模糊量。
#[inline(never)]
pub fn kovik_rooms_tail(k: f32, suite: f32, bulb: f32, cover: Vec2, mean: f32, blur: f32) -> Vec3 {
    let level = smoothstep(0.46, 0.69, 0.71 * suite + 0.29 * bulb);
    let tint = if k >= 57.0 { 0.94 } else { 0.26 };
    let shade = mix3(vec3(1.0, 0.512, 0.213), vec3(0.52, 0.72, 1.0), smoothstep(0.48, 0.86, bulb) * tint);
    let mask = mix1(cover.x * cover.y, mean, blur);
    mix3(shade * level, vec3(0.34, 0.227, 0.163), blur) * mask * mix1(1.04, 0.21, blur)
}

/// 仅为让两个函数进入 SPIR-V 的测试入口；patch 不使用它。
#[spirv(compute(threads(64)))]
pub fn kovik_probe(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] inp: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] out: &mut [Vec4],
) {
    let i = id.x as usize;
    let a = inp[2 * i];
    let b = inp[2 * i + 1];
    out[2 * i] = kovik_pane(a.x);
    out[2 * i + 1] = kovik_rooms_tail(a.x, a.y, a.z, vec2(b.x, b.y), b.z, b.w).extend(a.w);
}
