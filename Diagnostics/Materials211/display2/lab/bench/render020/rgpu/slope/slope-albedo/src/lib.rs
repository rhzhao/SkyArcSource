//! render020 · Rust-GPU slope_albedo 算术段（地形间接光反照率）。
//! 对应 0.10.20 A.metal L1148 slope_albedo 中除 snow_coverage 调用外的全部算术：
//!   inland = mix(sand, grass, smoothstep(1, 19, h))
//!   high   = mix(inland, rock, smoothstep(720, 1090, h))
//!   return mix(high, snow_white, snow)
//! 高度与实际 snow_coverage 结果作为输入；噪声、采样、绑定、光追调用保留在原 MSL。
//! smoothstep/mix 走 GLSL.std.450 SmoothStep/FMix，SPIRV-Cross 回译为 Metal 内建，与原式同语义。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::glam::{vec3, UVec3, Vec2, Vec3, Vec4};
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
fn mix(a: Vec3, b: Vec3, t: f32) -> Vec3 {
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

/// 算术段本体。保持独立函数，SPIRV-Cross 产物中单独成函数，供 patch.py 机械提取。
#[inline(never)]
pub fn slope_mix(height: f32, snow: f32) -> Vec3 {
    let inland = mix(vec3(0.49, 0.355, 0.196), vec3(0.086, 0.158, 0.077), smoothstep(1.0, 19.0, height));
    let high = mix(inland, vec3(0.185, 0.168, 0.156), smoothstep(720.0, 1090.0, height));
    mix(high, vec3(0.76, 0.803, 0.84), snow)
}

/// 仅为让 slope_mix 进入 SPIR-V 的测试入口；patch 不使用它。
#[spirv(compute(threads(64)))]
pub fn slope_probe(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] inp: &[Vec2],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] out: &mut [Vec4],
) {
    let i = id.x as usize;
    let v = inp[i];
    out[i] = slope_mix(v.x, v.y).extend(1.0);
}
