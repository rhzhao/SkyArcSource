//! Independent217 · CBD217 R2 · Rust-GPU 窗格前段与反射入口（未编译、未运行、未测试）。
//!
//! 范围：217 Arc07 `district_paving` 中 1–5 号竖直立面分支，从 `tangent` 到 `facade_glass` 入口判定为止。
//! 基线文本：D/stock/baseline/hardware.metal 第 2939–2968 行（前段）、2994、2999 行（两个入口条件），
//! 以及第 2860 行 `k_6 = metal::rint(a_8.w)`。WGSL 源：D/stock/frozen/graphics/shaders/district.wgsl 第 125、169–205 行。
//! （D = /Volumes/SkyArcStorage/Diagnostics/Sprint217。216 Arc49 的 D/frozen 中 district.wgsl 与 217 逐字节相同。）
//!
//! 与 Independent217/RA/fglass_r2（facade_glass 尾段）完全分开：
//!   * 本 crate 不调用、不包含 facade_glass 的任何部分，也不 import RA 的源码。宏是独立复制的。
//!   * 生成物、补丁规则、验收门和回退各自独立。两者都单独通过位级验收之后，才允许讨论组合（report.md §8 第三轮）。
//!
//! 设计原则：
//!   1. **只有产生舍入的节点写成 SPIR-V asm**（OpFAdd/OpFSub/OpFMul/OpFDiv/OpDot 和 GLSL.std.450 扩展指令），
//!      逐条对应基线括号。比较、取反、常量选择、向量拼装不舍入，直接用 Rust 写，允许生成文本形状不同
//!      （例如 if/else 对 `?:`），不允许值不同。
//!   2. **不含任何导数。** fp（来自 landscape 入口的 fwidth）和 n（来自 district_normal 的 dfdx/dfdy）只作参数传入。
//!      本函数位于 landscape 多层非一致分支内，任何 OpDPdx/OpDPdy/OpFwidth/隐式 LOD 采样都会改变导数语义。
//!      生成的 SPIR-V 必须不含这些指令（report.md §4 G0）。
//!   3. **不读 Globals。** 前段只依赖 (k, p, fp, n)，因此六份库（含 clear_dusk 的 sun.w=0.24 特化）共用同一份文本。
//!      反射入口判定另用 `opens_glass(optics_x, mask, k)`，optics_x 由调用方读 g.optics.x 后传入。
//!   4. **k 用 RoundEven。** 基线是 `metal::rint`（偶数舍入）。Rust 的 `f32::round` 与 GLSL.std.450 Round
//!      会走 SPIRV-Cross 的 `round`（远离零舍入），在 x.5 处给出不同的 k。见 cases.csv K1–K4。
//!   5. 主机端（非 spirv）回退只用于核对树形和常量，逐运算舍入，不代表 Metal 的 smoothstep/normalize 实现。
#![cfg_attr(target_arch = "spirv", no_std, feature(asm_experimental_arch))]
#![deny(warnings)]

use spirv_std::glam::{vec2, UVec3, Vec2, Vec3, Vec4};
use spirv_std::spirv;

// ---------- GLSL.std.450 扩展指令（独立复制，与 RA 不共享） ----------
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

// ---------- 主机端参照（仅树形核对） ----------
/// IEEE roundTiesToEven；nightly-2023-05-27 上 `round_ties_even` 仍需特性门，这里手写。
fn host_round_even(a: f32) -> f32 {
    let f = a.floor();
    let d = a - f; // 对有限 a 精确
    if d > 0.5 || (d == 0.5 && (f * 0.5).fract() != 0.0) {
        f + 1.0
    } else {
        f
    }
}
/// Metal `fract`：min(x - floor(x), 0x1.fffffep-1)。极小负数时 x - floor(x) 会舍入成 1.0，Metal 截到 1 以下。
fn host_fract(a: f32) -> f32 {
    (a - a.floor()).min(f32::from_bits(0x3f7f_ffff))
}
fn host_smoothstep(e0: f32, e1: f32, x: f32) -> f32 {
    let t = ((x - e0) / (e1 - e0)).max(0.0).min(1.0);
    t * t * (3.0 - 2.0 * t)
}

// GLSL.std.450 编号：RoundEven 2, FAbs 4, Fract 10, FMax 40, FClamp 43, FMix 46, SmoothStep 49, Normalize 69。
// 不得用 Round(1)：SPIRV-Cross 把它译成远离零舍入的 `round`，与基线 `rint` 不同。
ext1!(round_even, f32, "2", 0.0, host_round_even);
ext1!(abs1, f32, "4", 0.0, |a| a.abs());
ext1!(abs2, Vec2, "4", Vec2::ZERO, |a| a.abs());
ext1!(fract1, f32, "10", 0.0, host_fract);
ext1!(fract2, Vec2, "10", Vec2::ZERO, |a| vec2(host_fract(a.x), host_fract(a.y)));
ext2!(max1, f32, "40", 0.0, |a, b| a.max(b));
ext3!(clamp1, f32, "43", 0.0, |a, b, c| a.max(b).min(c));
ext3!(clamp2, Vec2, "43", Vec2::ZERO, |a, b, c| a.max(b).min(c));
ext3!(mix1, f32, "46", 0.0, |a, b, t| a + (b - a) * t);
ext3!(smoothstep1, f32, "49", 0.0, host_smoothstep);
ext3!(smoothstep2, Vec2, "49", Vec2::ZERO, |e0, e1, x| vec2(
    host_smoothstep(e0.x, e1.x, x.x),
    host_smoothstep(e0.y, e1.y, x.y)
));
ext1!(normalize2, Vec2, "69", Vec2::ZERO, |a| {
    let l = (a.x * a.x + a.y * a.y).sqrt();
    vec2(a.x / l, a.y / l)
});

// ---------- 舍入算术（逐条发射，不经 glam 运算符） ----------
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
bin!(add2, Vec2, Vec2, Vec2, "OpFAdd", Vec2::ZERO, |a, b| vec2(a.x + b.x, a.y + b.y));
bin!(sub2, Vec2, Vec2, Vec2, "OpFSub", Vec2::ZERO, |a, b| vec2(a.x - b.x, a.y - b.y));
bin!(div2, Vec2, Vec2, Vec2, "OpFDiv", Vec2::ZERO, |a, b| vec2(a.x / b.x, a.y / b.y));
bin!(dot2, Vec2, Vec2, f32, "OpDot", 0.0, |a, b| a.x * b.x + a.y * b.y);

// ---------- 基线辅助（逐式对应 Naga 的 sat、curb_line） ----------
#[inline(always)]
fn sat(v: f32) -> f32 {
    // return metal::clamp(v, 0.0, 1.0);
    clamp1(v, 0.0, 1.0)
}
/// float radius = metal::max(0.012, pixel * 0.5);
/// float _e14 = sat(half_width / radius);
/// return (1.0 - metal::smoothstep(half_width - radius, half_width + radius, metal::abs(distance))) * _e14;
#[inline(always)]
fn curb_line(distance: f32, half_width: f32, pixel: f32) -> f32 {
    let radius = max1(0.012, mul1(pixel, 0.5));
    let s = sat(div1(half_width, radius));
    mul1(
        sub1(1.0, smoothstep1(sub1(half_width, radius), add1(half_width, radius), abs1(distance))),
        s,
    )
}

// ---------- 接口 ----------

/// `float k_6 = metal::rint(a_8.w);`（district_paving 第一行）。
/// 可选接线臂 R2-K：只在单独通过 K1–K4 之后才替换。默认不替换，调用方继续用 Naga 的 rint。
#[inline(never)]
pub fn paving_key(a_w: f32) -> f32 {
    round_even(a_w)
}

/// 前段输出。全部是 f32/Vec2，不放 bool，避免结构体内 bool 的存储表示问题。
/// 字段与基线临时变量一一对应，调用方按原位置读取，不改变后续任何表达式。
#[derive(Copy, Clone)]
pub struct PanePre {
    /// pitch_2：(k==3) ? (4.25,3.19) : (2.45,3.63)，单位 m/格。
    pub pitch: Vec2,
    /// cells_1 = float2(u, p.y) / pitch，世界锁定的格坐标。room/lamps 的 noise(floor(cells)) 也用它。
    pub cells: Vec2,
    /// panes = abs(fract(cells) - 0.5)，到格中心的距离（0 为格中心，0.5 为格线）。sill/mullion 用。
    pub panes: Vec2,
    /// w：窗洞半宽（格单位），按 k 选常量。
    pub w: Vec2,
    /// fade_1 = smoothstep(0.75, 3.8, fp)：远距由逐像素窗洞过渡到平均覆盖率。room、lit 也用它。
    pub fade: f32,
    /// mask_1 = mix(band.x*band.y, (w.x*w.y)*4.0, fade)：玻璃覆盖率，同时是反射入口的门槛量。
    pub mask: f32,
    /// _e366：14.3 m 楼层带（窗框类，亚像素宽度 fp/14.3）。
    pub floor_bands: f32,
    /// _e379：每两格一根竖肋（窗框类，亚像素宽度 fp/(2·pitch.x)）。
    pub ribs: f32,
}

/// 基线第 2939–2968 行，不含 masonry/c_19 的颜色混合（不参与门槛，留在调用方原位）。
///
/// 参数：k = 调用方已算出的 rint(a.w)；p = p_42（part 3.5 时为 local+eye+origin 的世界坐标）；
/// fp = footprint_1 = max(0.01, length(fwidth(local)))；n = n_27（district_normal 结果，可能被 53.9–60.1 翻面）。
/// 调用前提（由调用方保证，本函数不再判断）：1 ≤ k ≤ 5 且 |n.y| < 0.58。
#[inline(never)]
pub fn pane_preamble(k: f32, p: Vec3, fp: f32, n: Vec3) -> PanePre {
    // metal::float2 tangent = metal::normalize(metal::float2(n_12.z, -(n_12.x)) + metal::float2(0.00001));
    let tangent = normalize2(add2(vec2(n.z, -n.x), Vec2::splat(0.00001)));
    // float u_7 = metal::dot(p_42.xz, tangent);
    let u = dot2(vec2(p.x, p.z), tangent);
    // metal::float2 pitch_2 = (k_6 == 3.0) ? metal::float2(4.25, 3.19) : metal::float2(2.45, 3.63);
    // 常量选择，不舍入；按分量写，避开 SPIR-V 1.3 下标量条件选向量的限制。
    let k3 = k == 3.0;
    let pitch = vec2(if k3 { 4.25 } else { 2.45 }, if k3 { 3.19 } else { 3.63 });
    // float _e366 = curb_line(metal::fract((p_42.y / 14.3) + 0.028) - 0.5, 0.058, fp_6 / 14.3);
    let floor_bands = curb_line(sub1(fract1(add1(div1(p.y, 14.3), 0.028)), 0.5), 0.058, div1(fp, 14.3));
    // float _e379 = curb_line(metal::fract(u_7 / (pitch_2.x * 2.0)) - 0.5, 0.071, fp_6 / (pitch_2.x * 2.0));
    // 两处 pitch.x*2.0 各算一次（基线文本如此；值相同，Metal 会合并）。
    let ribs = curb_line(
        sub1(fract1(div1(u, mul1(pitch.x, 2.0))), 0.5),
        0.071,
        div1(fp, mul1(pitch.x, 2.0)),
    );
    // metal::float2 cells_1 = metal::float2(u_7, p_42.y) / pitch_2;
    let cells = div2(vec2(u, p.y), pitch);
    // metal::float2 panes = metal::abs(metal::fract(cells_1) - metal::float2(0.5));
    let panes = abs2(sub2(fract2(cells), Vec2::splat(0.5)));
    // w：初值 (0.355, 0.313)，k==2/3/4/5 依次覆盖。常量选择，不舍入。
    let w = if k == 5.0 {
        vec2(0.401, 0.362)
    } else if k == 4.0 {
        vec2(0.286, 0.32)
    } else if k == 3.0 {
        vec2(0.211, 0.246)
    } else if k == 2.0 {
        vec2(0.332, 0.31)
    } else {
        vec2(0.355, 0.313)
    };
    // （基线此处为 masonry 与 c_19 = mix(c_19, masonry, ...)，留在调用方。）
    // metal::float2 aa_1 = metal::clamp(metal::float2(0.55 * fp_6) / pitch_2, metal::float2(0.005), metal::float2(0.45));
    let aa = clamp2(div2(Vec2::splat(mul1(0.55, fp)), pitch), Vec2::splat(0.005), Vec2::splat(0.45));
    // metal::float2 band_2 = metal::float2(1.0) - metal::smoothstep(_e439 - aa_1, _e441 + aa_1, panes);
    let band = sub2(Vec2::splat(1.0), smoothstep2(sub2(w, aa), add2(w, aa), panes));
    // float fade_1 = metal::smoothstep(0.75, 3.8, fp_6);
    let fade = smoothstep1(0.75, 3.8, fp);
    // float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0, fade_1);
    // 注意：(w.x*w.y)*4.0 必须现算，不得替换成十进制字面量 0.44446 等（cases.csv M5）。
    let mask = mix1(mul1(band.x, band.y), mul1(mul1(w.x, w.y), 4.0), fade);
    PanePre { pitch, cells, panes, w, fade, mask, floor_bands, ribs }
}

/// 第 2994 行 `if ((a_8.w - k_6) > 0.3125)`：低反光幕墙（LOW_GLARE=0.375）对普通窗（ORDINARY=0.25）。
/// 这是逐网格的静态标记，不是距离判断。减法在 k ≤ a.w < k+0.5 时精确（Sterbenz），比较必须严格大于。
#[inline(never)]
pub fn low_glare(a_w: f32, k: f32) -> bool {
    sub1(a_w, k) > 0.3125
}

/// 第 2999 行 `if (((_e622 > 0.5) && (mask_1 > 0.025)) && (k_6 != 3.0))`：facade_glass 入口。
/// 门槛 0.025 与 0.5 原样保留，严格大于；`!=` 取 C 语义（NaN 时为真），对应 OpFUnordNotEqual。
/// 用不短路的 `&`，避免引入额外分支；比较不舍入，值与短路写法相同。
#[inline(never)]
pub fn opens_glass(optics_x: f32, mask: f32, k: f32) -> bool {
    (optics_x > 0.5) & (mask > 0.025) & (k != 3.0)
}

/// 只供位级夹具使用的计算入口；补丁不接它。
/// 每例输入 3 个 Vec4：[p.xyz, a_w]、[n.xyz, fp]、[optics_x, k_override, use_override, 0]。
///   use_override > 0.5 时直接用 k_override（用于单测前段），否则 k = paving_key(a_w)。
/// 每例输出 4 个 Vec4：[k, low_glare, opens_glass, mask]、[pitch, cells]、[panes, w]、[fade, floor_bands, ribs, in_branch]。
/// in_branch = (1 ≤ k ≤ 5 且 |n.y| < 0.58)；不在分支内时前段仍照算，便于看边界，但比较只计 in_branch=1 的例。
#[spirv(compute(threads(64)))]
pub fn pane_gate_probe(
    #[spirv(global_invocation_id)] id: UVec3,
    #[spirv(storage_buffer, descriptor_set = 0, binding = 0)] inp: &[Vec4],
    #[spirv(storage_buffer, descriptor_set = 0, binding = 1)] out: &mut [Vec4],
) {
    let i = id.x as usize;
    let a = inp[3 * i];
    let b = inp[3 * i + 1];
    let c = inp[3 * i + 2];
    let k = if c.z > 0.5 { c.y } else { paving_key(a.w) };
    let n = b.truncate();
    let q = pane_preamble(k, a.truncate(), b.w, n);
    let lg = low_glare(a.w, k);
    let og = opens_glass(c.x, q.mask, k);
    let in_branch = (k >= 1.0) & (k <= 5.0) & (abs1(n.y) < 0.58);
    out[4 * i] = Vec4::new(k, if lg { 1.0 } else { 0.0 }, if og { 1.0 } else { 0.0 }, q.mask);
    out[4 * i + 1] = Vec4::new(q.pitch.x, q.pitch.y, q.cells.x, q.cells.y);
    out[4 * i + 2] = Vec4::new(q.panes.x, q.panes.y, q.w.x, q.w.y);
    out[4 * i + 3] = Vec4::new(q.fade, q.floor_bands, q.ribs, if in_branch { 1.0 } else { 0.0 });
}
