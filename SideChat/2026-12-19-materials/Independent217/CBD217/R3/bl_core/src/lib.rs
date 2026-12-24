//! CBD217 · R3 · Rust-GPU `building_light` 核心草稿（未编译、未运行、未测试）。
//!
//! 范围：217 Arc07 幕墙/窗格反射射线命中邻楼、且建筑在 scene_ray 中最终胜出之后的纯 FP32 着色。
//! 依据：D/stock/baseline/hardware.metal:1764 `building_light`（217 Arc07），
//!       D/stock/proof/MixFGLlazy/hardware.metal:1988（FGL lazy 的 `if (fgl_pending)` 分支）。
//!       D = /Volumes/SkyArcStorage/Diagnostics/Sprint217。
//!
//! 留在 Metal 的部分（不进本函数）：
//!   * 硬件求交 reflectedHit、共面窄查与平局（同距取小索引）、material() 读 surfaceColors、surface_hit 解码；
//!   * sky_from（落日 afterglow 分支采样 twilight_map / noise_tex），以及它的两个实参 q、reflect(ray, face)；
//!   * 从 Globals 取光照：g.sun.xyz、sunset(g)、sunColor(g)、horizon(g)、g.climate.x（各库特化原样保留在胶水中）。
//!
//! 写法沿用 Independent217/RA/fglass_r2 的规则（未编译）：
//!   1. 所有算术用 SPIR-V 指令 asm 逐条发射，不经 glam 运算符，避免逐分量标量化改变求值树；
//!   2. 必须 RUSTGPU_CODEGEN_ARGS=--no-spirv-opt，防止 FMul+FAdd 融成 Fma、常量除法折成倒数；
//!   3. SPIRV-Cross 产出的 fast::clamp/max 由补丁改名为 metal::（RA r2 R1）；本函数没有 pow，R2 不适用；
//!   4. 生成的辅助函数由补丁改为 static inline always_inline（RA r2 D7）。
//! 每行注释是 217 Arc07 Naga 基线原文（标识符去后缀），实现必须保持同一括号与运算顺序。
//! 主机端（非 spirv）回退按 Rust 逐运算舍入，相当于 fp-contract=off，只用于离线树形与常量核对。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::glam::{vec2, vec3, UVec3, Vec2, Vec3, Vec4};
use spirv_std::spirv;

// ---------- GLSL.std.450 扩展指令（宏体与 RA r2 相同） ----------
macro_rules! ext1 {
    ($name:ident, $t:ty, $op:literal, $zero:expr, $host:expr) => {
        #[inline(always)]
        fn $name(a: $t) -> $t {
            #[cfg(target_arch = "spirv")]
            {
                let mut r: $t = $zero;
                unsafe {
                    core::arch::asm!(
                        "%glsl = OpExtInstImport \"GLSL.std.450\"",
                        "%a = OpLoad _ {a}",
                        concat!("%r = OpExtInst typeof*{r} %glsl ", $op, " %a"),
                        "OpStore {r} %r",
                        a = in(reg) &a, r = in(reg) &mut r,
                    );
                }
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
    ($name:ident, $t:ty, $op:literal, $zero:expr, $host:expr) => {
        #[inline(always)]
        fn $name(a: $t, b: $t) -> $t {
            #[cfg(target_arch = "spirv")]
            {
                let mut r: $t = $zero;
                unsafe {
                    core::arch::asm!(
                        "%glsl = OpExtInstImport \"GLSL.std.450\"",
                        "%a = OpLoad _ {a}",
                        "%b = OpLoad _ {b}",
                        concat!("%r = OpExtInst typeof*{r} %glsl ", $op, " %a %b"),
                        "OpStore {r} %r",
                        a = in(reg) &a, b = in(reg) &b, r = in(reg) &mut r,
                    );
                }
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
    ($name:ident, $t:ty, $op:literal, $zero:expr, $host:expr) => {
        #[inline(always)]
        fn $name(a: $t, b: $t, c: $t) -> $t {
            #[cfg(target_arch = "spirv")]
            {
                let mut r: $t = $zero;
                unsafe {
                    core::arch::asm!(
                        "%glsl = OpExtInstImport \"GLSL.std.450\"",
                        "%a = OpLoad _ {a}",
                        "%b = OpLoad _ {b}",
                        "%c = OpLoad _ {c}",
                        concat!("%r = OpExtInst typeof*{r} %glsl ", $op, " %a %b %c"),
                        "OpStore {r} %r",
                        a = in(reg) &a, b = in(reg) &b, c = in(reg) &c, r = in(reg) &mut r,
                    );
                }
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

fn host_smooth(e0: f32, e1: f32, x: f32) -> f32 {
    let t = ((x - e0) / (e1 - e0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

// GLSL.std.450：FAbs 4, Fract 10, Exp 27, FMax 40, FClamp 43, FMix 46, SmoothStep 49。
ext1!(abs1, f32, "4", 0.0, |a| a.abs());
ext1!(abs2, Vec2, "4", Vec2::ZERO, |a| a.abs());
ext1!(fract2, Vec2, "10", Vec2::ZERO, |a| a - a.floor());
ext1!(exp1, f32, "27", 0.0, |a| a.exp());
ext2!(max1, f32, "40", 0.0, |a, b| a.max(b));
ext3!(clamp1, f32, "43", 0.0, |a, b, c| a.max(b).min(c));
ext3!(mix1, f32, "46", 0.0, |a, b, t| a + (b - a) * t);
ext3!(mix3v, Vec3, "46", Vec3::ZERO, |a, b, t| a + (b - a) * t);
ext3!(smoothstep, f32, "49", 0.0, host_smooth);
ext3!(smoothstep2, Vec2, "49", Vec2::ZERO, |e0, e1, x| vec2(
    host_smooth(e0.x, e1.x, x.x),
    host_smooth(e0.y, e1.y, x.y)
));

// ---------- 核心 SPIR-V 算术指令（逐条发射） ----------
macro_rules! bin {
    ($name:ident, $a:ty, $b:ty, $r:ty, $op:literal, $zero:expr, $host:expr) => {
        #[inline(always)]
        fn $name(a: $a, b: $b) -> $r {
            #[cfg(target_arch = "spirv")]
            {
                let mut r: $r = $zero;
                unsafe {
                    core::arch::asm!(
                        "%a = OpLoad _ {a}",
                        "%b = OpLoad _ {b}",
                        concat!("%r = ", $op, " typeof*{r} %a %b"),
                        "OpStore {r} %r",
                        a = in(reg) &a, b = in(reg) &b, r = in(reg) &mut r,
                    );
                }
                r
            }
            #[cfg(not(target_arch = "spirv"))]
            {
                let f: fn($a, $b) -> $r = $host;
                f(a, b)
            }
        }
    };
}
bin!(add1, f32, f32, f32, "OpFAdd", 0.0, |a, b| a + b);
bin!(mul1, f32, f32, f32, "OpFMul", 0.0, |a, b| a * b);
bin!(div1, f32, f32, f32, "OpFDiv", 0.0, |a, b| a / b);
bin!(sub2, Vec2, Vec2, Vec2, "OpFSub", Vec2::ZERO, |a, b| a - b);
bin!(div2, Vec2, Vec2, Vec2, "OpFDiv", Vec2::ZERO, |a, b| a / b);
bin!(add3, Vec3, Vec3, Vec3, "OpFAdd", Vec3::ZERO, |a, b| a + b);
bin!(mul3, Vec3, Vec3, Vec3, "OpFMul", Vec3::ZERO, |a, b| a * b);
bin!(vts3, Vec3, f32, Vec3, "OpVectorTimesScalar", Vec3::ZERO, |a, b| a * b);
bin!(dot2, Vec2, Vec2, f32, "OpDot", 0.0, |a, b| a.x * b.x + a.y * b.y);
bin!(dot3, Vec3, Vec3, f32, "OpDot", 0.0, |a, b| a.x * b.x + a.y * b.y + a.z * b.z);

/// OpFNegate：回译为 `-(x)`，对应 Naga 的 `-(hit_2.face.x)` 与 `-(hit_2.d)`。
#[inline(always)]
fn neg1(a: f32) -> f32 {
    #[cfg(target_arch = "spirv")]
    {
        let mut r = 0.0f32;
        unsafe {
            core::arch::asm!(
                "%a = OpLoad _ {a}",
                "%r = OpFNegate typeof*{r} %a",
                "OpStore {r} %r",
                a = in(reg) &a, r = in(reg) &mut r,
            );
        }
        r
    }
    #[cfg(not(target_arch = "spirv"))]
    {
        -a
    }
}

/// OpSelect（标量）：回译为 `c ? a : b`。两侧都是常量或已算出的值，无副作用。
#[inline(always)]
fn sel1(c: bool, a: f32, b: f32) -> f32 {
    #[cfg(target_arch = "spirv")]
    {
        let mut r = 0.0f32;
        unsafe {
            core::arch::asm!(
                "%c = OpLoad _ {c}",
                "%a = OpLoad _ {a}",
                "%b = OpLoad _ {b}",
                "%r = OpSelect typeof*{r} %c %a %b",
                "OpStore {r} %r",
                c = in(reg) &c, a = in(reg) &a, b = in(reg) &b, r = in(reg) &mut r,
            );
        }
        r
    }
    #[cfg(not(target_arch = "spirv"))]
    {
        if c { a } else { b }
    }
}

/// 向量 OpSelect，标量条件。SPIR-V 1.4 起允许标量条件配向量操作数；
/// 若锁定的 rust-gpu 目标低于 1.4，改用下方 `if` 写法（两侧都是常量，无浮点差异），见 report.md §6 H9。
#[inline(always)]
fn sel3(c: bool, a: Vec3, b: Vec3) -> Vec3 {
    #[cfg(target_arch = "spirv")]
    {
        let mut r = Vec3::ZERO;
        unsafe {
            core::arch::asm!(
                "%c = OpLoad _ {c}",
                "%a = OpLoad _ {a}",
                "%b = OpLoad _ {b}",
                "%r = OpSelect typeof*{r} %c %a %b",
                "OpStore {r} %r",
                c = in(reg) &c, a = in(reg) &a, b = in(reg) &b, r = in(reg) &mut r,
            );
        }
        r
    }
    #[cfg(not(target_arch = "spirv"))]
    {
        if c { a } else { b }
    }
}

/// float sat(float v) { return metal::clamp(v, 0.0, 1.0); }
#[inline(always)]
fn sat(v: f32) -> f32 {
    clamp1(v, 0.0, 1.0)
}

/// `building_light` 的纯 FP32 核心。
///
/// 参数次序即 MSL 胶水的实参次序（见 ../glue_r3.metal）：
///   q         = o + ray * hit.d               （胶水算，供 sky_from 共用）
///   d, face, color                             （CityHit，求交与解码后的值，平局已在 Metal 内决出）
///   fp, dist                                   （scene_ray 的 fp_1、dist_3）
///   sun_dir   = g.sun.xyz
///   sunset    = sunset(g)                      （各库特化：daylight/clear_dusk/nocturnal 恒 false）
///   sun_col   = sunColor(g)                    （原文调用两次，值相同）
///   horizon   = horizon(g)
///   climate_x = g.climate.x                    （clear_dusk 中为字面量 0.0f，由库不变量替换）
///   sky       = sky_from(q, reflect(ray, face))，仅当 !(color.w < 0) && abs(face.y) < 0.5 时由胶水求值，否则为 0
#[inline(never)]
#[allow(clippy::too_many_arguments)]
pub fn building_light_core(
    q: Vec3,
    d: f32,
    face: Vec3,
    color: Vec4,
    fp: f32,
    dist: f32,
    sun_dir: Vec3,
    sunset: bool,
    sun_col: Vec3,
    horizon: Vec3,
    climate_x: f32,
    sky: Vec3,
) -> Vec3 {
    // float _e14 = sat(metal::dot(hit_2.face, _e11.xyz));
    let e14 = sat(dot3(face, sun_dir));
    // float sun_4 = _e16 ? 0.0 : _e14;
    let sun4 = sel1(sunset, 0.0, e14);
    // metal::float3 wall_1 = hit_2.color.xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun_4) * _e26));
    //   注：(0.95*sun_4)*_e26 发射为 OpVectorTimesScalar(_e26, 0.95*sun_4)，交换律乘法，允许类 C。
    let wall = mul3(
        color.truncate(),
        add3(vec3(0.135, 0.167, 0.215), vts3(sun_col, mul1(0.95, sun4))),
    );
    // if (hit_2.color.w < 0.0) { return wall_1; }        ← 不加雾，保持原文（cases.csv C01/C02）
    if color.w < 0.0 {
        return wall;
    }
    let mut result = wall;
    // if (metal::abs(hit_2.face.y) < 0.5) {
    if abs1(face.y) < 0.5 {
        // metal::float2 uv_10 = metal::float2(metal::dot(q_14.xz, metal::float2(hit_2.face.z, -(hit_2.face.x))), q_14.y)
        //                       / metal::float2(3.4, 3.65);
        //   注：必须保持 OpFDiv 常量向量；出现 0.29411… / 0.27397… 倒数常量即拒收（report.md §6 H1）。
        let uv = div2(
            vec2(dot2(vec2(q.x, q.z), vec2(face.z, neg1(face.x))), q.y),
            vec2(3.4, 3.65),
        );
        // metal::float2 window = metal::abs(metal::fract(uv_10) - metal::float2(0.5));
        let window = abs2(sub2(fract2(uv), Vec2::splat(0.5)));
        // metal::float2 band_1 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
        let band = sub2(
            Vec2::splat(1.0),
            smoothstep2(vec2(0.245, 0.232), vec2(0.351, 0.37), window),
        );
        // if ((hit_2.color.w >= 1.0) && (hit_2.color.w <= 5.0)) {
        if (color.w >= 1.0) && (color.w <= 5.0) {
            // metal::float3 finish_1 = (hit_2.color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            let finish = sel3(color.w == 3.0, vec3(0.293, 0.124, 0.073), vec3(0.35, 0.323, 0.275));
            // result = metal::mix(wall_1, finish_1 * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun_4) * _e97)), 0.64);
            //   注：FMix 要求同型，0.64 发射为 float3(0.64)，允许类 S（需 AIR 核对，§6 H8）。
            result = mix3v(
                wall,
                mul3(finish, add3(vec3(0.15, 0.167, 0.215), vts3(sun_col, mul1(0.95, sun4)))),
                Vec3::splat(0.64),
            );
        }
        // float filtered = metal::mix(band_1.x * band_1.y, 0.35,
        //     metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2)))));
        let filtered = mix1(
            mul1(band.x, band.y),
            0.35,
            smoothstep(0.48, 2.7, mul1(fp, add1(1.0, div1(d, max1(12.0, dist))))),
        );
        // metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), ...);   ← 胶水（Metal）
        // metal::float3 glazing = metal::float3(0.022, 0.048, 0.072) + (_e124 * 0.19);
        let glazing = add3(vec3(0.022, 0.048, 0.072), vts3(sky, 0.19));
        // result = metal::mix(result, glazing, filtered * ((hit_2.color.w > 0.0) ? 0.91 : 0.51));
        result = mix3v(
            result,
            glazing,
            Vec3::splat(mul1(filtered, sel1(color.w > 0.0, 0.91, 0.51))),
        );
    } else {
        // result = metal::mix(wall_1, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun_4)), 0.51);
        result = mix3v(
            wall,
            vts3(vec3(0.21, 0.236, 0.247), add1(0.29, mul1(0.69, sun4))),
            Vec3::splat(0.51),
        );
    }
    // float haze_3 = metal::exp(-(hit_2.d) * (0.00075 + (0.0006 * _e154)));
    let haze = exp1(mul1(neg1(d), add1(0.00075, mul1(0.0006, climate_x))));
    // return metal::mix(_e161, _e162, haze_3);
    mix3v(horizon, result, Vec3::splat(haze))
}

/// 仅为让核心进入 SPIR-V 的测试入口，同时作为离线回放夹具（roadmap.md R3-T0）的计算核。
/// 补丁不使用它。每条记录 7 个 Vec4：
///   r0 = (q.xyz, d)      r1 = (face.xyz, fp)        r2 = color
///   r3 = (sun_dir, dist) r4 = (sun_col, climate_x)  r5 = (horizon, sunset ? 1 : 0)
///   r6 = (sky.xyz, 0)
#[spirv(compute(threads(64)))]
pub fn bl_probe(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] inp: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] out: &mut [Vec4],
) {
    let i = id.x as usize;
    let r0 = inp[7 * i];
    let r1 = inp[7 * i + 1];
    let r2 = inp[7 * i + 2];
    let r3 = inp[7 * i + 3];
    let r4 = inp[7 * i + 4];
    let r5 = inp[7 * i + 5];
    let r6 = inp[7 * i + 6];
    out[i] = building_light_core(
        r0.truncate(), r0.w, r1.truncate(), r2, r1.w, r3.w,
        r3.truncate(), r5.w > 0.5, r4.truncate(), r5.truncate(), r4.w, r6.truncate(),
    )
    .extend(1.0);
}
