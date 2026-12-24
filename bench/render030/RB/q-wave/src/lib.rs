//! render030 · RB (Sprint217) · Rust-GPU Q 模块：packet 与 swell 整函数（水面波浪高度与斜率）。
//! 对应 Sprint217 D/proof/M03stable/{hardware,daylight,clear_dusk,nocturnal,night}.metal 的
//! packet/swell（Naga 由 Dev WGSL 生成）。全程 FP32，同算法、同常数、同括号与运算顺序。
//!
//! 与 211 RB（bench/render025/RB/q-wave）的唯一差别：211 用 glam 运算符做 float4 乘加，
//! Rust-GPU 0.9 把 glam 的向量运算降为逐分量标量，并经 libm/fmaf32 内建产生 30 处
//! GLSL.std.450 Fma（无 NoContraction），回译后变成显式 metal::fma，相位 theta 也被收缩为
//! fma(-ω, t, fma(kx, px, kz*pz))。本版所有算术直接写成 SPIR-V 向量指令
//! （OpFAdd/OpFSub/OpFMul/OpVectorTimesScalar/OpDot + GLSL.std.450 Sin/Cos/Sqrt），
//! 让表达式树与 Naga 基线一致，乘加是否收缩交回 Metal 编译器，与基线同条件。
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

/// 二元 SPIR-V 指令：结果类型取自 r。
macro_rules! bin {
    ($name:ident, $a:ty, $b:ty, $r:ty, $op:literal, $zero:expr) => {
        #[inline(always)]
        fn $name(a: $a, b: $b) -> $r {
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
    };
}
bin!(add1, f32, f32, f32, "OpFAdd", 0.0);
bin!(sub1, f32, f32, f32, "OpFSub", 0.0);
bin!(mul1, f32, f32, f32, "OpFMul", 0.0);
bin!(add2, Vec2, Vec2, Vec2, "OpFAdd", Vec2::ZERO);
bin!(add3, Vec3, Vec3, Vec3, "OpFAdd", Vec3::ZERO);
bin!(add4, Vec4, Vec4, Vec4, "OpFAdd", Vec4::ZERO);
bin!(sub4, Vec4, Vec4, Vec4, "OpFSub", Vec4::ZERO);
bin!(mul4, Vec4, Vec4, Vec4, "OpFMul", Vec4::ZERO);
bin!(vts3, Vec3, f32, Vec3, "OpVectorTimesScalar", Vec3::ZERO);
bin!(vts4, Vec4, f32, Vec4, "OpVectorTimesScalar", Vec4::ZERO);
bin!(dot2, Vec2, Vec2, f32, "OpDot", 0.0);
bin!(dot4, Vec4, Vec4, f32, "OpDot", 0.0);

/// 基线 packet（逐项对应 Naga 文本）：
/// theta = (((kx * p.x) + (kz * p.y)) - (sqrt(9.81 * sqrt((kx*kx) + (kz*kz))) * t)) + phase
/// s = sin(theta); d = (amplitude * cos(theta)) * (float4(1.0) + (0.44 * s))
/// return (dot(amplitude, s + (0.22 * ((s*s) - float4(0.5)))), dot(d, kx), dot(d, kz))
#[inline(never)]
pub fn packet(p: Vec2, t: f32, amplitude: Vec4, kx: Vec4, kz: Vec4, phase: Vec4) -> Vec3 {
    let k2 = add4(mul4(kx, kx), mul4(kz, kz));
    let omega = sqrt4(vts4(sqrt4(k2), 9.81));
    let theta = add4(sub4(add4(vts4(kx, p.x), vts4(kz, p.y)), vts4(omega, t)), phase);
    let s = sin4(theta);
    let d = mul4(mul4(amplitude, cos4(theta)), add4(Vec4::splat(1.0), vts4(s, 0.44)));
    let e = add4(s, vts4(sub4(mul4(s, s), Vec4::splat(0.5)), 0.22));
    vec3(dot4(amplitude, e), dot4(d, kx), dot4(d, kz))
}

/// 基线 swell：域扭曲后叠加两组 packet，链式求导修正斜率，统一缩放。
#[inline(never)]
pub fn swell(xz: Vec2, t: f32) -> Vec3 {
    let u = add1(dot2(xz, vec2(0.009, -0.018)), mul1(0.114, t));
    let v = sub1(dot2(xz, vec2(0.029, 0.013)), mul1(0.193, t));
    let p = add2(
        xz,
        vec2(
            add1(mul1(7.2, sin1(u)), mul1(2.3, cos1(v))),
            sub1(mul1(4.8, sin1(v)), mul1(5.3, cos1(u))),
        ),
    );
    let e52 = packet(p, t, vec4(0.382, 0.222, 0.153, 0.091), vec4(0.07, 0.098, 0.137, 0.178), vec4(0.032, 0.027, -0.024, 0.115), vec4(0.0, 1.36, 3.41, 5.235));
    let e73 = packet(p, t, vec4(0.041, 0.037, 0.026, 0.018), vec4(-0.066, 0.24, 0.169, 0.045), vec4(0.132, 0.042, -0.133, 0.203), vec4(4.68, 1.1, 2.65, 3.92));
    let h = add3(e52, e73);
    let a = add1(mul1(mul1(7.2, h.y), cos1(u)), mul1(mul1(5.3, h.z), sin1(u)));
    let b = sub1(mul1(mul1(4.8, h.z), cos1(v)), mul1(mul1(2.3, h.y), sin1(v)));
    vts3(
        vec3(
            h.x,
            add1(add1(h.y, mul1(0.009, a)), mul1(0.029, b)),
            add1(sub1(h.z, mul1(0.018, a)), mul1(0.013, b)),
        ),
        2.2432432,
    )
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
