//! render025 · RB · Rust-GPU Q 模块：packet 与 swell 整函数（水面波浪高度与斜率）。
//! 对应 Materials211 A1 baseline/{hardware,clear_dusk,daylight,night,nocturnal}.metal 第 170–197 行
//! （Naga 由 Dev WGSL 生成）。surface_swell 及全部调用方不在本 crate。
//! 运算顺序、括号与常数与基线逐项一致，全程 FP32。sin/cos/sqrt/dot 走 GLSL.std.450 / OpDot
//! 原生向量指令，SPIRV-Cross 回译为 Metal 内建（float4 形式），不做标量拆分。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::glam::{vec2, vec3, vec4, UVec3, Vec2, Vec3, Vec4};
use spirv_std::spirv;

macro_rules! glsl1 {
    ($name:ident, $ty:ty, $op:literal, $zero:expr) => {
        #[inline(always)]
        fn $name(x: $ty) -> $ty {
            let mut r: $ty = $zero;
            unsafe {
                core::arch::asm!(
                    "%glsl = OpExtInstImport \"GLSL.std.450\"",
                    "%x = OpLoad _ {x}",
                    concat!("%r = OpExtInst typeof*{r} %glsl ", $op, " %x"),
                    "OpStore {r} %r",
                    x = in(reg) &x, r = in(reg) &mut r,
                );
            }
            r
        }
    };
}
// GLSL.std.450: Sin 13, Cos 14, Sqrt 31
glsl1!(sin1, f32, "13", 0.0);
glsl1!(cos1, f32, "14", 0.0);
glsl1!(sin4, Vec4, "13", Vec4::ZERO);
glsl1!(cos4, Vec4, "14", Vec4::ZERO);
glsl1!(sqrt4, Vec4, "31", Vec4::ZERO);

macro_rules! dotn {
    ($name:ident, $ty:ty) => {
        #[inline(always)]
        fn $name(a: $ty, b: $ty) -> f32 {
            let mut r = 0.0f32;
            unsafe {
                core::arch::asm!(
                    "%a = OpLoad _ {a}",
                    "%b = OpLoad _ {b}",
                    "%r = OpDot typeof*{r} %a %b",
                    "OpStore {r} %r",
                    a = in(reg) &a, b = in(reg) &b, r = in(reg) &mut r,
                );
            }
            r
        }
    };
}
dotn!(dot2, Vec2);
dotn!(dot4, Vec4);

/// 基线 packet：四个 Gerstner 式分量，返回 (高度, d/dx, d/dz)。
#[inline(never)]
pub fn packet(p: Vec2, t: f32, amplitude: Vec4, kx: Vec4, kz: Vec4, phase: Vec4) -> Vec3 {
    let theta = (((kx * p.x) + (kz * p.y)) - (sqrt4(9.81 * sqrt4((kx * kx) + (kz * kz))) * t)) + phase;
    let s = sin4(theta);
    let d = (amplitude * cos4(theta)) * (Vec4::splat(1.0) + (0.44 * s));
    vec3(
        dot4(amplitude, s + (0.22 * ((s * s) - Vec4::splat(0.5)))),
        dot4(d, kx),
        dot4(d, kz),
    )
}

/// 基线 swell：域扭曲后叠加两组 packet，链式求导修正斜率，统一缩放。
#[inline(never)]
pub fn swell(xz: Vec2, t: f32) -> Vec3 {
    let u = dot2(xz, vec2(0.009, -0.018)) + (0.114 * t);
    let v = dot2(xz, vec2(0.029, 0.013)) - (0.193 * t);
    let p = xz + vec2((7.2 * sin1(u)) + (2.3 * cos1(v)), (4.8 * sin1(v)) - (5.3 * cos1(u)));
    let e52 = packet(p, t, vec4(0.382, 0.222, 0.153, 0.091), vec4(0.07, 0.098, 0.137, 0.178), vec4(0.032, 0.027, -0.024, 0.115), vec4(0.0, 1.36, 3.41, 5.235));
    let e73 = packet(p, t, vec4(0.041, 0.037, 0.026, 0.018), vec4(-0.066, 0.24, 0.169, 0.045), vec4(0.132, 0.042, -0.133, 0.203), vec4(4.68, 1.1, 2.65, 3.92));
    let h = e52 + e73;
    let a = ((7.2 * h.y) * cos1(u)) + ((5.3 * h.z) * sin1(u));
    let b = ((4.8 * h.z) * cos1(v)) - ((2.3 * h.y) * sin1(v));
    vec3(h.x, (h.y + (0.009 * a)) + (0.029 * b), (h.z - (0.018 * a)) + (0.013 * b)) * 2.2432432
}

/// 仅为让 packet、swell 以独立函数进入 SPIR-V 的测试入口；回译补丁不使用它。
/// binding 0: [xz.x, xz.y, t, _]；1..4: amplitude/kx/kz/phase；5: 输出 [swell, packet]。
#[spirv(compute(threads(64)))]
pub fn q_probe(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] pt: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] amp: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 2)] kx: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 3)] kz: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 4)] ph: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 5)] out: &mut [Vec4],
) {
    let i = id.x as usize;
    let v = pt[i];
    let xz = vec2(v.x, v.y);
    out[2 * i] = swell(xz, v.z).extend(1.0);
    out[2 * i + 1] = packet(xz, v.z, amp[i], kx[i], kz[i], ph[i]).extend(1.0);
}
