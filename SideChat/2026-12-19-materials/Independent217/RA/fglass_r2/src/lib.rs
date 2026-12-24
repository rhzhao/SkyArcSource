//! Independent217 · RA 修订草稿 r2 · Rust-GPU facade_glass 尾段（未编译、未运行）。
//!
//! 目标：生成的 MSL 表达式树与 Naga 基线（D/proof/M03stable/*.metal `facade_glass` 尾段）逐节点相同，
//! 乘加是否收缩、pow/clamp 走 fast 还是 precise，全部交还 Metal 编译器，和基线同条件决定。
//!
//! 与 render030/RA b2（K/RA/fglass/src/lib.rs）的差别：
//!   1. 所有算术写成 SPIR-V 指令（OpFAdd/OpFSub/OpFMul/OpFDiv/OpVectorTimesScalar/OpDot/OpSelect），
//!      不用 glam 运算符，避免逐分量标量化改变求值树（b2 的点积变成 z-x-y 的 fma 链）。
//!   2. 必须配合 RUSTGPU_CODEGEN_ARGS=--no-spirv-opt 构建。依 render030/RB 的归因（b1→b2），
//!      显式 Fma 由 spirv-opt 性能通道融合产生，只关它即可清零；向量 asm 只保证树形一致。
//!   3. 竖梃节距回到函数内字面量（OpFDiv 常量）。b1 的倒数折叠来自 spirv-opt，关掉后不再发生；
//!      若生成物中出现 0.392156… 或 0.196078…，补丁拒收，回退 b2 的参数传入写法。签名由 20 参减为 19 参。
//!   4. 三元选择用 OpSelect，SPIRV-Cross 回译为 `c ? a : b`，与基线文本同形。
//!   5. 仍会出现的 `powr` 与 `fast::clamp/min/max` 由补丁做机械改名（见 ../patch_r2_delta.py），
//!      不在 SPIR-V 层改用 NClamp/NMin/NMax（那会译成 precise::，在默认 fast-math 下反而偏离基线）。
//!
//! 主机端（非 spirv）回退路径按 Rust 语义逐运算舍入，相当于 fp-contract=off 的 CPU 参照，
//! 只能作为树形与常量核对，不代表 Metal 的 pow/smoothstep 实现。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::glam::{vec2, vec3, UVec3, Vec2, Vec3, Vec4};
use spirv_std::spirv;

// ---------- GLSL.std.450 扩展指令 ----------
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

// GLSL.std.450 编号：FAbs 4, Fract 10, Pow 26, FMin 37, FMax 40, FClamp 43, FMix 46, SmoothStep 49。
ext1!(abs1, f32, "4", 0.0, |a| a.abs());
ext1!(abs2, Vec2, "4", Vec2::ZERO, |a| a.abs());
ext1!(fract2, Vec2, "10", Vec2::ZERO, |a| a - a.floor());
ext2!(pow1, f32, "26", 0.0, |a, b| a.powf(b));
ext2!(min1, f32, "37", 0.0, |a, b| a.min(b));
ext2!(max1, f32, "40", 0.0, |a, b| a.max(b));
ext3!(clamp1, f32, "43", 0.0, |a, b, c| a.max(b).min(c));
ext3!(mix1, f32, "46", 0.0, |a, b, t| a + (b - a) * t);
ext3!(mix3v, Vec3, "46", Vec3::ZERO, |a, b, t| a + (b - a) * t);
ext3!(smoothstep, f32, "49", 0.0, |e0, e1, x| {
    let t = ((x - e0) / (e1 - e0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
});

// ---------- 核心 SPIR-V 算术指令（逐条发射，不经 glam 运算符） ----------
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
bin!(sub1, f32, f32, f32, "OpFSub", 0.0, |a, b| a - b);
bin!(mul1, f32, f32, f32, "OpFMul", 0.0, |a, b| a * b);
bin!(div1, f32, f32, f32, "OpFDiv", 0.0, |a, b| a / b);
bin!(sub2, Vec2, Vec2, Vec2, "OpFSub", Vec2::ZERO, |a, b| a - b);
bin!(div2, Vec2, Vec2, Vec2, "OpFDiv", Vec2::ZERO, |a, b| a / b);
bin!(add3, Vec3, Vec3, Vec3, "OpFAdd", Vec3::ZERO, |a, b| a + b);
bin!(vts3, Vec3, f32, Vec3, "OpVectorTimesScalar", Vec3::ZERO, |a, b| a * b);
bin!(dot3, Vec3, Vec3, f32, "OpDot", 0.0, |a, b| a.x * b.x + a.y * b.y + a.z * b.z);

/// OpSelect：SPIRV-Cross 回译为 `c ? a : b`，与 Naga 三元式同形。两侧都会被求值（均无副作用）。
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

// ---------- 基线辅助函数（逐式对应 Naga：sat、sq、curb_line） ----------
#[inline(always)]
fn sat(v: f32) -> f32 {
    clamp1(v, 0.0, 1.0)
}
#[inline(always)]
fn sq(v: f32) -> f32 {
    mul1(v, v)
}
/// radius = max(0.012, pixel * 0.5); s = sat(hw / radius);
/// return (1.0 - smoothstep(hw - radius, hw + radius, abs(distance))) * s
#[inline(always)]
fn curb_line(distance: f32, half_width: f32, pixel: f32) -> f32 {
    let radius = max1(0.012, mul1(pixel, 0.5));
    let s = sat(div1(half_width, radius));
    mul1(sub1(1.0, smoothstep(sub1(half_width, radius), add1(half_width, radius), abs1(distance))), s)
}

/// facade_glass 尾段（自 `_e169 = sat(abs(dot(eyeRay, n)))` 至两条 return）。
/// 每一行注释是对应的 Naga 基线文本（标识符去后缀）；实现必须保持同一括号与运算顺序。
///
/// 参数次序即 MSL 胶水调用次序：sun_a=_e180.xyz（gloss），sunw_back=_e198，optx=_e226，tw=_e235，
/// sun_col=_e250，sun_b=_e257.xyz（受光面），sunw_frame=_e276（framed 分支读取，上提为无条件读），blend=blend_1。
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
) -> Vec3 {
    // float _e169 = sat(metal::abs(metal::dot(eyeRay, n)));
    let c169 = sat(abs1(dot3(eye_ray, n)));
    // float fresnel = 0.055 + (0.945 * metal::pow(1.0 - _e169, 5.0));
    let fresnel = add1(0.055, mul1(0.945, pow1(sub1(1.0, c169), 5.0)));
    // float _e183 = sat(metal::dot(ray, _e180.xyz));
    let c183 = sat(dot3(ray, sun_a));
    // float gloss = _e18 ? 0.0 : metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp, 3.0) * 2.0)));
    let gloss = sel1(nds, 0.0, pow1(c183, div1(1650.0, add1(1.0, mul1(min1(fp, 3.0), 2.0)))));
    // metal::float3 back = (tint * (0.28 + (0.23 * _e198))) + metal::float3(0.009, 0.016, 0.021);
    let back = add3(vts3(tint, add1(0.28, mul1(0.23, sunw_back))), vec3(0.009, 0.016, 0.021));
    // float clear = 1.0 - metal::smoothstep(0.049, 0.084, tint.x);
    let clear = sub1(1.0, smoothstep(0.049, 0.084, tint.x));
    // float faceWeight = (_e226 > 0.5) ? (0.25 + (0.39 * clear)) : (0.15 + (0.18 * clear));
    let face_weight = sel1(optx > 0.5, add1(0.25, mul1(0.39, clear)), add1(0.15, mul1(0.18, clear)));
    // metal::float3 glass = metal::mix(back * (0.5 + (0.71 * exposure)),
    //     _e166 * (1.0 - (_e235 * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure))))),
    //     metal::mix(faceWeight, 0.965, fresnel))
    //   + (((((_e250 * gloss) * light) * metal::smoothstep(0.0, 0.07, metal::dot(n, _e257.xyz))) * (0.69 + (1.6 * fresnel))) * blend);
    let base = mix3v(
        vts3(back, add1(0.5, mul1(0.71, exposure))),
        vts3(refl, sub1(1.0, mul1(tw, sub1(0.43, mul1(0.52, smoothstep(0.0, 0.46, exposure)))))),
        Vec3::splat(mix1(face_weight, 0.965, fresnel)),
    );
    let lit = smoothstep(0.0, 0.07, dot3(n, sun_b));
    let spec = vts3(vts3(vts3(vts3(vts3(sun_col, gloss), light), lit), add1(0.69, mul1(1.6, fresnel))), blend);
    let glass = add3(base, spec);
    if framed {
        // float _e279 = sq(1.0 - _e276);
        // float occupied = metal::smoothstep(0.103, 0.131, tint.x) * _e279;
        // return glass + ((metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel));
        let e279 = sq(sub1(1.0, sunw_frame));
        let occupied = mul1(smoothstep(0.103, 0.131, tint.x), e279);
        return add3(glass, vts3(vts3(vec3(0.63, 0.34, 0.14), occupied), sub1(1.0, fresnel)));
    }
    // metal::float2 cells = metal::float2((metal::abs(n.x) > metal::abs(n.z)) ? p.z : p.x, p.y) / metal::float2(2.55, 3.35);
    let cells = div2(vec2(sel1(abs1(n.x) > abs1(n.z), p.z, p.x), p.y), vec2(2.55, 3.35));
    // metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
    let joint = abs2(sub2(fract2(cells), Vec2::splat(0.5)));
    // float _e313 = curb_line(joint.x, 0.009, fp / 2.55);
    // float _e318 = curb_line(joint.y, 0.009, fp / 3.35);
    let e313 = curb_line(joint.x, 0.009, div1(fp, 2.55));
    let e318 = curb_line(joint.y, 0.009, div1(fp, 3.35));
    // float mullion = metal::max(_e313, _e318);
    let mullion = max1(e313, e318);
    // return metal::mix(glass, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp)));
    mix3v(
        glass,
        vec3(0.024, 0.036, 0.051),
        Vec3::splat(mul1(mul1(0.67, mullion), sub1(1.0, smoothstep(0.15, 0.56, fp)))),
    )
}

/// 只为让函数进入 SPIR-V 的测试入口；补丁不使用它。布局与 b2 相同，但去掉节距两槽。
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
    )
    .extend(1.0);
}
