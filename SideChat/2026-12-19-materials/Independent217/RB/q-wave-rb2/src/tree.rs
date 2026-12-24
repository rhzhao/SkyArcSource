// q-wave-rb2 · 唯一一份水波运算树（被 gpu / f32s / f32c / f64q / f64d 各模块 include!）。
//
// 依据：D/frozen/graphics/shaders/waves.wgsl（sha256 6917dc6e…）及其 Naga 译文
// D/baseline/{hardware,daylight,clear_dusk,nocturnal,night,apple}.metal 的 packet / swell
// （六库规范化后文本一致；post.metal 不含水波）。
//
// 规则：
//  1. 每个算子与基线一一对应，括号即求值顺序；不增不减运算，不预计算任何常数。
//     与 Naga 文本的差别只允许是 IEEE 精确的交换律书写（如 `0.44 * s` 写成 `s * 0.44`），
//     由 tools/treecheck.py 规范化后逐树比对。
//  2. 可能被收缩的乘加位置写成带编号的辅助函数（见 sites.rs）。GPU 模块展开成分开的指令，
//     与基线同样交给 Metal 编译器决定。
//  3. 分阶段：A 相位 → B 载波 → C 单包输出 → D 域扭曲与雅可比 → E 法线/高光（仅诊断）。
//     A–D 以 #[inline(always)] 拼接，补丁只提取 packet、swell 两个 #[inline(never)] 函数。
//  4. 常数一律 FP32 字面量。f64d 模块把同一字面量按十进制 f64 读入，用于单列常数量化误差。
use crate::sites::*;

// ───────────── 阶段 A：相位 ─────────────

/// A1 角频率 ω = sqrt(9.81 * sqrt(kx² + kz²))。
/// 基线 packet 被 Metal 内联到常数调用点时，ω 在编译期折叠；两臂同条件。
#[inline(always)]
pub fn omega(kx: V4, kz: V4) -> V4 {
    sqrt4(vts4(sqrt4(pp4v(K2, kx, kx, kz, kz)), k(9.81)))
}

/// A2 相位 θ = ((kx*px + kz*pz) - ω*t) + phase。
#[inline(always)]
pub fn theta(p: V2, t: S, kx: V4, kz: V4, phase: V4) -> V4 {
    add4(msub4s(TH_WT, pp4s(TH_IN, kx, x2(p), kz, y2(p)), omega(kx, kz), t), phase)
}

// ───────────── 阶段 B + C：载波与单包输出 ─────────────

/// B/C 由相位得到 (高度, ∂h/∂x, ∂h/∂z)。
/// s = sin θ；d = (A * cos θ) * (1 + 0.44 s)；
/// h = dot(A, s + 0.22 (s² - 0.5))，斜率 = (dot(d, kx), dot(d, kz))。
#[inline(always)]
pub fn carrier(th: V4, amplitude: V4, kx: V4, kz: V4) -> V3 {
    let s = sin4(th);
    let d = mul4(mul4(amplitude, cos4(th)), madd4s(D1, splat4(1.0), s, k(0.44)));
    let e = madd4s(E_ADD, s, msq4(E_SQ, s, splat4(0.5)), k(0.22));
    v3(dot4(DOT_H, amplitude, e), dot4(DOT_X, d, kx), dot4(DOT_Z, d, kz))
}

/// 基线 packet（签名与参数顺序与 Naga 文本相同，供补丁提取）。
#[inline(never)]
pub fn packet(p: V2, t: S, amplitude: V4, kx: V4, kz: V4, phase: V4) -> V3 {
    carrier(theta(p, t, kx, kz, phase), amplitude, kx, kz)
}

// ───────────── 阶段 D：域扭曲、两组载波与雅可比 ─────────────

/// D1 域扭曲参数 u、v。
#[inline(always)]
pub fn warp_uv(xz: V2, t: S) -> V2 {
    let u = madd1(U_T, dot2(U_DOT, xz, v2(k(0.009), k(-0.018))), k(0.114), t);
    let v = msub1(V_T, dot2(V_DOT, xz, v2(k(0.029), k(0.013))), k(0.193), t);
    v2(u, v)
}

/// D2 扭曲后的采样点 p = xz + (7.2 sin u + 2.3 cos v, 4.8 sin v - 5.3 cos u)。
#[inline(always)]
pub fn warp_p(xz: V2, uv: V2) -> V2 {
    let (u, v) = (x2(uv), y2(uv));
    add2(
        xz,
        v2(
            pp1(WARP_X, k(7.2), sin1(u), k(2.3), cos1(v)),
            pm1(WARP_Z, k(4.8), sin1(v), k(5.3), cos1(u)),
        ),
    )
}

/// 第一组 4 个载波（主涌浪）。
#[inline(always)]
pub fn set_main() -> (V4, V4, V4, V4) {
    (
        k4(0.382, 0.222, 0.153, 0.091),
        k4(0.07, 0.098, 0.137, 0.178),
        k4(0.032, 0.027, -0.024, 0.115),
        k4(0.0, 1.36, 3.41, 5.235),
    )
}

/// 第二组 4 个载波（短涌浪）。
#[inline(always)]
pub fn set_short() -> (V4, V4, V4, V4) {
    (
        k4(0.041, 0.037, 0.026, 0.018),
        k4(-0.066, 0.24, 0.169, 0.045),
        k4(0.132, 0.042, -0.133, 0.203),
        k4(4.68, 1.1, 2.65, 3.92),
    )
}

/// landscape 河湖波纹段直接调用 packet 用的 4 个载波（调用点留在基线文本中不改，
/// 这里只供探针与 CPU 参照取同一组常数）。
#[inline(always)]
pub fn set_ripple() -> (V4, V4, V4, V4) {
    (
        k4(0.106, 0.069, 0.043, 0.026),
        k4(0.198, 0.276, 0.236, 0.406),
        k4(-0.144, -0.118, -0.279, 0.082),
        k4(3.24, 1.36, 4.91, 0.77),
    )
}

/// D3 雅可比修正与统一缩放。
#[inline(always)]
pub fn jacobian(h: V3, uv: V2) -> V3 {
    let (u, v) = (x2(uv), y2(uv));
    let a = pp1(JAC_A, mul1(k(7.2), y3(h)), cos1(u), mul1(k(5.3), z3(h)), sin1(u));
    let b = pm1(JAC_B, mul1(k(4.8), z3(h)), cos1(v), mul1(k(2.3), y3(h)), sin1(v));
    vts3(
        v3(
            x3(h),
            madd1(JY2, madd1(JY1, y3(h), k(0.009), a), k(0.029), b),
            madd1(JZ2, msub1(JZ1, z3(h), k(0.018), a), k(0.013), b),
        ),
        k(2.2432432),
    )
}

/// 基线 swell（签名与 Naga 文本相同，供补丁提取）。
#[inline(never)]
pub fn swell(xz: V2, t: S) -> V3 {
    let uv = warp_uv(xz, t);
    let p = warp_p(xz, uv);
    let (a1, x1, z1, f1) = set_main();
    let (a2, x2_, z2, f2) = set_short();
    let h = add3(packet(p, t, a1, x1, z1, f1), packet(p, t, a2, x2_, z2, f2));
    jacobian(h, uv)
}

// ───────────── 阶段 E：法线与高光（仅诊断，不进补丁） ─────────────
//
// sea_fs 的 chop 由多项纹理项组成。这里只保留水波相关的线性部分：
//   chop = w * (-swell.yz) + b
// w 为该像素上 mix(…, ss(90,190)) × (1 - ss(370,2300)) × (1 - 0.85 aerial)
//        × (1 - 0.83 ss(55,690)) × (强浪 1.22) 的合成权重，b 为其余纹理项之和。
// 这是灵敏度模型，不与 sea_fs 逐位相同；逐位等价只对 A–D 承诺。

/// E1 sea_vs 顶点法线（基线：float3(-(w.y), 1.0, -(w.z))，未归一）。
#[inline(always)]
pub fn vertex_normal(w: V3) -> V3 {
    v3(neg1(y3(w)), k(1.0), neg1(z3(w)))
}

/// E2 片元法线 n = normalize(float3(chop.x, 1, chop.y))。
#[inline(always)]
pub fn fragment_normal(w: V3, weight: S, rest: V2) -> V3 {
    let cx = add1(mul1(weight, neg1(y3(w))), x2(rest));
    let cz = add1(mul1(weight, neg1(z3(w))), y2(rest));
    normalize3(v3(cx, k(1.0), cz))
}

/// E3 shine = sat(dot(reflect(-v, n), L))，对应 sea_fs 的 `_e799`。
#[inline(always)]
pub fn shine(n: V3, view: V3, light: V3) -> S {
    sat1(dot3(reflect3(neg3(view), n), light))
}
