// q-wave-rb2 · GPU 算子层（仅 target_arch = "spirv"）。
//
// 每个算子发出一条 SPIR-V 指令，不经 glam 运算符（glam 在 Rust-GPU 0.9 上会降为逐分量
// 标量，再被链接阶段的 spirv-opt 合并成 GLSL.std.450 Fma，见旧 RB 报告 b1→b2 归因）。
// 构建必须带 RUSTGPU_CODEGEN_ARGS=--no-spirv-opt。不加 NoContraction 装饰：
// 基线 Naga 译文也没有，收缩与否留给 Metal 编译器，两臂同条件。
// 收缩位置编号参数（_site）在此层被忽略。
//
// 来源说明：asm 宏写法沿用 bench/render030/RB/q-wave/src/lib.rs（只读参照），
// 新增 FNegate、Normalize、Reflect、NClamp、三维 Dot 与带位置编号的乘加辅助函数。

use spirv_std::glam::{vec2, vec3, vec4, Vec2, Vec3, Vec4};

pub type S = f32;
pub type V2 = Vec2;
pub type V3 = Vec3;
pub type V4 = Vec4;
pub type Lit = f32;

macro_rules! glsl1 {
    ($name:ident, $ty:ty, $rt:ty, $op:literal, $zero:expr) => {
        #[inline(always)]
        pub fn $name(x: $ty) -> $rt {
            let mut r: $rt = $zero;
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
macro_rules! glsl2 {
    ($name:ident, $a:ty, $b:ty, $rt:ty, $op:literal, $zero:expr) => {
        #[inline(always)]
        pub fn $name(a: $a, b: $b) -> $rt {
            let mut r: $rt = $zero;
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
    };
}
macro_rules! bin {
    ($name:ident, $a:ty, $b:ty, $rt:ty, $op:literal, $zero:expr) => {
        #[inline(always)]
        pub fn $name(a: $a, b: $b) -> $rt {
            let mut r: $rt = $zero;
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
macro_rules! un {
    ($name:ident, $ty:ty, $op:literal, $zero:expr) => {
        #[inline(always)]
        pub fn $name(a: $ty) -> $ty {
            let mut r: $ty = $zero;
            unsafe {
                core::arch::asm!(
                    "%a = OpLoad _ {a}",
                    concat!("%r = ", $op, " typeof*{r} %a"),
                    "OpStore {r} %r",
                    a = in(reg) &a, r = in(reg) &mut r,
                );
            }
            r
        }
    };
}

// GLSL.std.450：Sin 13，Cos 14，Sqrt 31，Normalize 69，Reflect 71，NClamp 81。
glsl1!(sin1, f32, f32, "13", 0.0);
glsl1!(cos1, f32, f32, "14", 0.0);
glsl1!(sin4, Vec4, Vec4, "13", Vec4::ZERO);
glsl1!(cos4, Vec4, Vec4, "14", Vec4::ZERO);
glsl1!(sqrt4, Vec4, Vec4, "31", Vec4::ZERO);
glsl1!(normalize3, Vec3, Vec3, "69", Vec3::ZERO);
glsl2!(reflect3, Vec3, Vec3, Vec3, "71", Vec3::ZERO);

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
bin!(odot2, Vec2, Vec2, f32, "OpDot", 0.0);
bin!(odot3, Vec3, Vec3, f32, "OpDot", 0.0);
bin!(odot4, Vec4, Vec4, f32, "OpDot", 0.0);
un!(neg1, f32, "OpFNegate", 0.0);
un!(neg3, Vec3, "OpFNegate", Vec3::ZERO);

/// sat(x) = clamp(x, 0, 1)。用 NClamp 而不是 FClamp：SPIRV-Cross 把 FClamp 译成
/// fast::clamp（RN 对 RA 的发现），NClamp 译成 clamp。仅诊断阶段 E 使用。
#[inline(always)]
pub fn sat1(x: f32) -> f32 {
    let (lo, hi) = (0.0f32, 1.0f32);
    let mut r = 0.0f32;
    unsafe {
        core::arch::asm!(
            "%glsl = OpExtInstImport \"GLSL.std.450\"",
            "%x = OpLoad _ {x}",
            "%lo = OpLoad _ {lo}",
            "%hi = OpLoad _ {hi}",
            "%r = OpExtInst typeof*{r} %glsl 81 %x %lo %hi",
            "OpStore {r} %r",
            x = in(reg) &x, lo = in(reg) &lo, hi = in(reg) &hi, r = in(reg) &mut r,
        );
    }
    r
}

// ── 构造与取分量（不产生算术） ──
#[inline(always)]
pub fn k(x: Lit) -> S { x }
#[inline(always)]
pub fn k4(a: Lit, b: Lit, c: Lit, d: Lit) -> V4 { vec4(a, b, c, d) }
#[inline(always)]
pub fn splat4(x: Lit) -> V4 { Vec4::splat(x) }
#[inline(always)]
pub fn v2(a: S, b: S) -> V2 { vec2(a, b) }
#[inline(always)]
pub fn v3(a: S, b: S, c: S) -> V3 { vec3(a, b, c) }
#[inline(always)]
pub fn x2(p: V2) -> S { p.x }
#[inline(always)]
pub fn y2(p: V2) -> S { p.y }
#[inline(always)]
pub fn x3(p: V3) -> S { p.x }
#[inline(always)]
pub fn y3(p: V3) -> S { p.y }
#[inline(always)]
pub fn z3(p: V3) -> S { p.z }

// ── 带位置编号的算子：GPU 上一律展开为分开的指令 ──
#[inline(always)]
pub fn dot2(_site: u32, a: V2, b: V2) -> S { odot2(a, b) }
#[inline(always)]
pub fn dot3(a: V3, b: V3) -> S { odot3(a, b) }
#[inline(always)]
pub fn dot4(_site: u32, a: V4, b: V4) -> S { odot4(a, b) }
/// a*b + c*d（向量 × 向量）
#[inline(always)]
pub fn pp4v(_site: u32, a: V4, b: V4, c: V4, d: V4) -> V4 { add4(mul4(a, b), mul4(c, d)) }
/// a*sa + c*sc（向量 × 标量）
#[inline(always)]
pub fn pp4s(_site: u32, a: V4, sa: S, c: V4, sc: S) -> V4 { add4(vts4(a, sa), vts4(c, sc)) }
/// x - a*s
#[inline(always)]
pub fn msub4s(_site: u32, x: V4, a: V4, s: S) -> V4 { sub4(x, vts4(a, s)) }
/// x + a*s
#[inline(always)]
pub fn madd4s(_site: u32, x: V4, a: V4, s: S) -> V4 { add4(x, vts4(a, s)) }
/// s*s - c
#[inline(always)]
pub fn msq4(_site: u32, s: V4, c: V4) -> V4 { sub4(mul4(s, s), c) }
/// a*b + c*d
#[inline(always)]
pub fn pp1(_site: u32, a: S, b: S, c: S, d: S) -> S { add1(mul1(a, b), mul1(c, d)) }
/// a*b - c*d
#[inline(always)]
pub fn pm1(_site: u32, a: S, b: S, c: S, d: S) -> S { sub1(mul1(a, b), mul1(c, d)) }
/// x + a*b
#[inline(always)]
pub fn madd1(_site: u32, x: S, a: S, b: S) -> S { add1(x, mul1(a, b)) }
/// x - a*b
#[inline(always)]
pub fn msub1(_site: u32, x: S, a: S, b: S) -> S { sub1(x, mul1(a, b)) }
