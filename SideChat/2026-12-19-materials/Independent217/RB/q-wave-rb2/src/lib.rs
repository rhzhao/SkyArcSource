//! Independent217 · RB · q-wave-rb2（Rust-GPU 水波新稿，草案，未编译、未运行）
//!
//! 目的：与基线 Naga MSL 的 packet / swell 同算法、同常数、同运算树（FP32），并把误差链
//! 拆成 相位 → 斜率 → 法线 → 高光 四段，GPU 探针与 CPU 参照共用同一份 tree.rs。
//!
//! 对旧 RB（bench/render030/RB/q-wave）的更正：
//!   旧 lib.rs 第 6–10 行把 211 的 30 处 Fma 归因于 “libm/fmaf32 内建”。按旧 RB 自己的
//!   b1→b2 实验，Fma 来自 rust-gpu 链接阶段的 spirv-opt 性能通道（glam 运算被降为逐分量标量后
//!   被合并），关闭 spirv-opt 即清零；fmaf32 内建在此 crate 中并未被调用。本稿沿用
//!   “向量 asm + --no-spirv-opt” 的做法，并把这一归因写在 ops_gpu.rs 顶部。
//!
//! 模块：
//!   gpu   (spirv)  packet / swell 供补丁提取；q_stage_probe 供分阶段误差测量
//!   f32s / f32c / f64q / f64d (宿主)  误差参照，见 ops_cpu.rs
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

pub mod sites;

#[cfg(not(target_arch = "spirv"))]
#[macro_use]
mod ops_cpu;

#[cfg(target_arch = "spirv")]
#[allow(dead_code)]
pub mod gpu {
    include!("ops_gpu.rs");
    include!("tree.rs");
}

#[cfg(not(target_arch = "spirv"))]
#[allow(dead_code)]
pub mod f32s {
    cpu_ops!(f32, f32, false);
    include!("tree.rs");
}
#[cfg(not(target_arch = "spirv"))]
#[allow(dead_code)]
pub mod f32c {
    cpu_ops!(f32, f32, true);
    include!("tree.rs");
}
#[cfg(not(target_arch = "spirv"))]
#[allow(dead_code)]
pub mod f64q {
    cpu_ops!(f64, f32, false);
    include!("tree.rs");
}
#[cfg(not(target_arch = "spirv"))]
#[allow(dead_code)]
pub mod f64d {
    cpu_ops!(f64, f64, false);
    include!("tree.rs");
}

#[cfg(target_arch = "spirv")]
use spirv_std::{glam::{vec2, vec3, UVec3, Vec4}, spirv};

/// 分阶段探针（只用于测量，补丁不使用）。
///
/// 输入 binding 0，每样本 4 个 float4：
///   [0] = (x, z, t, weight)      世界坐标 xz（与 sea_vs 的 xy_2 同为 eye+origin 之后的世界米）、时间、阶段 E 权重
///   [1] = (rest.x, rest.y, _, _) 阶段 E 的其余 chop 项
///   [2] = (view.xyz, _)          指向相机的单位向量 v
///   [3] = (light.xyz, _)         太阳方向 L
/// 输出 binding 1，每样本 6 个 float4：
///   [0] θ 主涌浪 4 载波（以 swell 扭曲后的 p 计算）
///   [1] θ 短涌浪 4 载波
///   [2] θ 河湖波纹 4 载波（以原始 xz 计算，对应 landscape 调用点）
///   [3] (swell.h, swell.sx, swell.sz, shine)
///   [4] (ripple.h, ripple.sx, ripple.sz, 0)
///   [5] (n.xyz, 0)               阶段 E 片元法线
///
/// 注意：[0]–[2] 的 θ 在核函数内联计算，与 packet 内部是同一棵树，但所处上下文不同，Metal
/// 的收缩决策可能不同（report.md 反例 R4）。权威输出是 [3]、[4]。
#[cfg(target_arch = "spirv")]
#[spirv(compute(threads(64)))]
pub fn q_stage_probe(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] input: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] out: &mut [Vec4],
) {
    use gpu::*;
    let i = id.x as usize;
    let s0 = input[4 * i];
    let s1 = input[4 * i + 1];
    let s2 = input[4 * i + 2];
    let s3 = input[4 * i + 3];
    let xz = vec2(s0.x, s0.y);
    let t = s0.z;

    let uv = warp_uv(xz, t);
    let p = warp_p(xz, uv);
    let (_a1, x1, z1, f1) = set_main();
    let (_a2, x2_, z2, f2) = set_short();
    let (ar, xr, zr, fr) = set_ripple();
    out[6 * i] = theta(p, t, x1, z1, f1);
    out[6 * i + 1] = theta(p, t, x2_, z2, f2);
    out[6 * i + 2] = theta(xz, t, xr, zr, fr);

    let w = swell(xz, t);
    let n = fragment_normal(w, s0.w, vec2(s1.x, s1.y));
    let sh = shine(n, vec3(s2.x, s2.y, s2.z), vec3(s3.x, s3.y, s3.z));
    out[6 * i + 3] = w.extend(sh);
    out[6 * i + 4] = packet(xz, t, ar, xr, zr, fr).extend(0.0);
    out[6 * i + 5] = n.extend(0.0);
}
