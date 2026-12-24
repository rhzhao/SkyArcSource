//! P · 建筑立面窗格遮罩（手写 Rust GPU）。
//!
//! 逐行移植 `graphics/shaders/district.wgsl`（k∈[1,5] 立面分支）：
//! ```wgsl
//! let aa=clamp(vec2f(.55*fp)/pitch,vec2f(.005),vec2f(.45));
//! let band=1.-smoothstep(w-aa,w+aa,panes);
//! let fade=smoothstep(.75,3.8,fp);
//! let mask=mix(band.x*band.y,w.x*w.y*4.,fade);
//! ```
//! 浮点运算顺序保持与 WGSL 一致；`clamp`/`smoothstep`/`mix` 按 WGSL 规范
//! 的定义式手写，不依赖 glam 或 GLSL.std.450 的同名实现。
#![cfg_attr(target_arch = "spirv", no_std)]

use spirv_std::glam::{Vec2, Vec3, Vec4};
#[cfg(target_arch = "spirv")]
use spirv_std::spirv;

/// WGSL `clamp(e, lo, hi)` = `min(max(e, lo), hi)`。
#[inline(always)]
fn clamp_f(e: f32, lo: f32, hi: f32) -> f32 {
    e.max(lo).min(hi)
}

/// WGSL `smoothstep(e0, e1, x)`：`t = clamp((x-e0)/(e1-e0), 0, 1); t*t*(3-2t)`。
#[inline(always)]
fn smoothstep_f(e0: f32, e1: f32, x: f32) -> f32 {
    let t = clamp_f((x - e0) / (e1 - e0), 0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// WGSL `mix(a, b, t)` = `a*(1-t) + b*t`。
#[inline(always)]
fn mix_f(a: f32, b: f32, t: f32) -> f32 {
    a * (1.0 - t) + b * t
}

/// 立面窗格遮罩。
///
/// * `panes` — `abs(fract(cells)-.5)`
/// * `w`     — 每种立面 k 的窗宽阈值（如 k=1 为 `(.355,.313)`）
/// * `pitch` — 窗格间距（米），`k==3` 为 `(4.25,3.19)`，否则 `(2.45,3.63)`
/// * `fp`    — 像素足迹
///
/// 返回 `mask`，供主线程集成到 glass/surface/lobby 计算。
#[inline(always)]
pub fn pane_mask(panes: Vec2, w: Vec2, pitch: Vec2, fp: f32) -> f32 {
    // aa = clamp(vec2f(.55*fp)/pitch, vec2f(.005), vec2f(.45))
    let s = 0.55 * fp;
    let aa = Vec2::new(
        clamp_f(s / pitch.x, 0.005, 0.45),
        clamp_f(s / pitch.y, 0.005, 0.45),
    );
    // band = 1. - smoothstep(w-aa, w+aa, panes)
    let band = Vec2::new(
        1.0 - smoothstep_f(w.x - aa.x, w.x + aa.x, panes.x),
        1.0 - smoothstep_f(w.y - aa.y, w.y + aa.y, panes.y),
    );
    // fade = smoothstep(.75, 3.8, fp)
    let fade = smoothstep_f(0.75, 3.8, fp);
    // mask = mix(band.x*band.y, w.x*w.y*4., fade)
    mix_f(band.x * band.y, w.x * w.y * 4.0, fade)
}

/// 最小出图/对照入口。输入按声明顺序得到 location 0、1，输出 location 0。
/// * location 0: `Vec4(panes.x, panes.y, w.x, w.y)`
/// * location 1: `Vec3(pitch.x, pitch.y, fp)`
#[cfg_attr(target_arch = "spirv", spirv(fragment))]
pub fn pane_mask_fs(in0: Vec4, in1: Vec3, out: &mut f32) {
    *out = pane_mask(
        Vec2::new(in0.x, in0.y),
        Vec2::new(in0.z, in0.w),
        Vec2::new(in1.x, in1.y),
        in1.z,
    );
}

/// Kovik (district.wgsl 417–427). Reuse the caller's AA, average and blur
/// because the surrounding frame, mullions and plaster also need these.
#[cfg_attr(target_arch = "spirv", spirv(fragment))]
pub fn kovik_mask_fs(pane: Vec4, filter: Vec4, out: &mut f32) {
    let x = 1.0 - smoothstep_f(pane.z - filter.x, pane.z + filter.x, pane.x);
    let y = 1.0 - smoothstep_f(pane.w - filter.y, pane.w + filter.y, pane.y);
    *out = mix_f(x * y, filter.z, filter.w);
}
