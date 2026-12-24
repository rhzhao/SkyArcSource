//! render030 RA · Rust-GPU facade_glass 纯算术核心（Sprint217，B = proof/M03stable 五库）。
//! 源：B 五库 MSL facade_glass（Naga 生成，五库函数体除专用化读取外逐字相同）。
//! facade_glass_tail = 自 `_e169 = sat(abs(dot(eyeRay, n)))` 至两条 return 的全部算术：
//!   fresnel、gloss、back、clear、faceWeight、glass 混合、framed 分支（occupied）、
//!   竖梃 cells/joint/curb_line×2/mullion 与最终混合；内联 sat/sq/curb_line。
//! 胶水（留在 MSL 原位）：eyeRay/ray/exposure、window_sky、云 mass、bed 三次读高度、
//!   city_reflection（硬件求交）、no_direct_sun/twilight/sunColor 时段函数，以及 g.sun / g.sun.w /
//!   g.optics.x 的常量读取（读取文本与次数保留，值作为参数传入）。
//! 仅 FP32。所有 GLSL.std.450 内建用 asm 直发，避免 num_traits 的 fract/abs 等软件实现语义偏差。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::glam::{vec2, vec3, UVec3, Vec2, Vec3, Vec4};
use spirv_std::spirv;

macro_rules! ext1 {
    ($name:ident, $t:ty, $op:literal, $host:expr) => {
        #[inline(always)]
        fn $name(a: $t) -> $t {
            #[cfg(target_arch = "spirv")]
            unsafe {
                let mut r = <$t>::default();
                core::arch::asm!(
                    "%glsl = OpExtInstImport \"GLSL.std.450\"",
                    "%a = OpLoad _ {a}",
                    concat!("%r = OpExtInst typeof*{r} %glsl ", $op, " %a"),
                    "OpStore {r} %r",
                    a = in(reg) &a, r = in(reg) &mut r,
                );
                r
            }
            #[cfg(not(target_arch = "spirv"))]
            {
                let f: fn($t) -> $t = $host;
                f(a)
            }
        }
    };
}
macro_rules! ext2 {
    ($name:ident, $t:ty, $op:literal, $host:expr) => {
        #[inline(always)]
        fn $name(a: $t, b: $t) -> $t {
            #[cfg(target_arch = "spirv")]
            unsafe {
                let mut r = <$t>::default();
                core::arch::asm!(
                    "%glsl = OpExtInstImport \"GLSL.std.450\"",
                    "%a = OpLoad _ {a}",
                    "%b = OpLoad _ {b}",
                    concat!("%r = OpExtInst typeof*{r} %glsl ", $op, " %a %b"),
                    "OpStore {r} %r",
                    a = in(reg) &a, b = in(reg) &b, r = in(reg) &mut r,
                );
                r
            }
            #[cfg(not(target_arch = "spirv"))]
            {
                let f: fn($t, $t) -> $t = $host;
                f(a, b)
            }
        }
    };
}
macro_rules! ext3 {
    ($name:ident, $t:ty, $op:literal, $host:expr) => {
        #[inline(always)]
        fn $name(a: $t, b: $t, c: $t) -> $t {
            #[cfg(target_arch = "spirv")]
            unsafe {
                let mut r = <$t>::default();
                core::arch::asm!(
                    "%glsl = OpExtInstImport \"GLSL.std.450\"",
                    "%a = OpLoad _ {a}",
                    "%b = OpLoad _ {b}",
                    "%c = OpLoad _ {c}",
                    concat!("%r = OpExtInst typeof*{r} %glsl ", $op, " %a %b %c"),
                    "OpStore {r} %r",
                    a = in(reg) &a, b = in(reg) &b, c = in(reg) &c, r = in(reg) &mut r,
                );
                r
            }
            #[cfg(not(target_arch = "spirv"))]
            {
                let f: fn($t, $t, $t) -> $t = $host;
                f(a, b, c)
            }
        }
    };
}

// GLSL.std.450: FAbs 4, Fract 10, Pow 26, FMin 37, FMax 40, FClamp 43, FMix 46, SmoothStep 49。
ext1!(abs1, f32, "4", |a| a.abs());
ext1!(fract2, Vec2, "10", |a| a - a.floor());
ext1!(abs2, Vec2, "4", |a| a.abs());
ext2!(pow1, f32, "26", |a, b| a.powf(b));
ext2!(min1, f32, "37", |a, b| a.min(b));
ext2!(max1, f32, "40", |a, b| a.max(b));
ext3!(clamp1, f32, "43", |a, b, c| a.max(b).min(c));
ext3!(mix1, f32, "46", |a, b, t| a + (b - a) * t);
ext3!(mix3v, Vec3, "46", |a, b, t| a + (b - a) * t);
ext3!(smoothstep, f32, "49", |e0, e1, x| {
    let t = ((x - e0) / (e1 - e0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
});

#[inline(always)]
fn mix3(a: Vec3, b: Vec3, t: f32) -> Vec3 {
    mix3v(a, b, Vec3::splat(t))
}
#[inline(always)]
fn sat(v: f32) -> f32 {
    clamp1(v, 0.0, 1.0)
}
#[inline(always)]
fn sq(v: f32) -> f32 {
    v * v
}
#[inline(always)]
fn curb_line(distance: f32, half_width: f32, pixel: f32) -> f32 {
    let radius = max1(0.012, pixel * 0.5);
    let s = sat(half_width / radius);
    (1.0 - smoothstep(half_width - radius, half_width + radius, abs1(distance))) * s
}

/// facade_glass 尾段。参数次序即 MSL 胶水调用次序。sun_a=_e180.xyz（gloss 用），sun_b=_e257.xyz（受光面用），
/// pitch=竖梃节距 float2(2.55, 3.35)，由胶水以原字面量传入：避免 spirv-opt 把 x/2.55 折成乘倒数（实测仿真差 1.1e-3），
/// 除法是否折叠交由 Metal 编译器，与原 Naga 式同等对待。sunw_back=_e198，sunw_frame=_e276（两者原式都是 g.sun.w 或时段常量），optx=_e226=g.optics.x。
#[inline(never)]
#[allow(clippy::too_many_arguments)]
pub fn facade_glass_tail(
    eye_ray: Vec3,
    n: Vec3,
    ray: Vec3,
    p: Vec3,
    tint: Vec3,
    light: f32,
    fp: f32,
    framed: bool,
    exposure: f32,
    refl: Vec3,
    nds: bool,
    sun_a: Vec3,
    sunw_back: f32,
    optx: f32,
    tw: f32,
    sun_col: Vec3,
    sun_b: Vec3,
    sunw_frame: f32,
    blend: f32,
    pitch: Vec2,
) -> Vec3 {
    let c169 = sat(abs1(eye_ray.dot(n)));
    let fresnel = 0.055 + 0.945 * pow1(1.0 - c169, 5.0);
    let c183 = sat(ray.dot(sun_a));
    let gloss = if nds { 0.0 } else { pow1(c183, 1650.0 / (1.0 + min1(fp, 3.0) * 2.0)) };
    let back = tint * (0.28 + 0.23 * sunw_back) + vec3(0.009, 0.016, 0.021);
    let clear = 1.0 - smoothstep(0.049, 0.084, tint.x);
    let face_weight = if optx > 0.5 { 0.25 + 0.39 * clear } else { 0.15 + 0.18 * clear };
    let glass = mix3(
        back * (0.5 + 0.71 * exposure),
        refl * (1.0 - tw * (0.43 - 0.52 * smoothstep(0.0, 0.46, exposure))),
        mix1(face_weight, 0.965, fresnel),
    ) + sun_col * gloss * light * smoothstep(0.0, 0.07, n.dot(sun_b)) * (0.69 + 1.6 * fresnel) * blend;
    if framed {
        let occupied = smoothstep(0.103, 0.131, tint.x) * sq(1.0 - sunw_frame);
        return glass + vec3(0.63, 0.34, 0.14) * occupied * (1.0 - fresnel);
    }
    let cells = vec2(if abs1(n.x) > abs1(n.z) { p.z } else { p.x }, p.y) / pitch;
    let joint = abs2(fract2(cells) - Vec2::splat(0.5));
    let mullion = max1(curb_line(joint.x, 0.009, fp / pitch.x), curb_line(joint.y, 0.009, fp / pitch.y));
    mix3(glass, vec3(0.024, 0.036, 0.051), 0.67 * mullion * (1.0 - smoothstep(0.15, 0.56, fp)))
}

/// 仅为让函数进入 SPIR-V 的测试入口；patch 不使用它。
#[spirv(compute(threads(64)))]
pub fn fglass_probe(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] inp: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] out: &mut [Vec4],
) {
    let i = id.x as usize;
    let a = inp[7 * i];
    let b = inp[7 * i + 1];
    let c = inp[7 * i + 2];
    let d = inp[7 * i + 3];
    let e = inp[7 * i + 4];
    let f = inp[7 * i + 5];
    let h = inp[7 * i + 6];
    out[i] = facade_glass_tail(
        a.truncate(), b.truncate(), c.truncate(), d.truncate(), e.truncate(),
        a.w, b.w, c.w > 0.5, d.w, f.truncate(), e.w > 0.5, h.truncate(),
        f.w, h.w, inp[0].w, vec3(inp[1].w, inp[2].w, inp[3].w), vec3(c.x, c.z, c.y), inp[4].w, inp[5].w,
        vec2(inp[6].w, inp[7].w),
    )
    .extend(1.0);
}
