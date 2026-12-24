// q-wave-rb2 · CPU 算子层（宿主）。同一 tree.rs 在此实例化为四种误差参照：
//
//   f32s  FP32 逐运算舍入，从不合并 fma（= fp-contract=off，基线树的“理想 FP32”）
//   f32c  FP32，按 MASK 位在 sites.rs 编号处做单次舍入 fma（为 Metal 收缩决策定界）
//   f64q  f64 运算，常数取 FP32 量化值（隔离 FP32 运算与 sin/cos 的误差）
//   f64d  f64 运算，常数取十进制字面值（再加上常数量化误差）
//
// rustc 不会自行把 a*b+c 合并为 fma，mul_add 是唯一的合并来源，故 f32s 的每一步都单独舍入。
// sin/cos 用宿主 libm，而 Metal 默认 fast-math 的 sin/cos 精度不同；两者之差归入
// report.md §3 的 E3（硬件/库限制），不能算作 Rust-GPU 候选的误差。
// dot 按 ((a0b0 + a1b1) + a2b2) + a3b3 的顺序求值；GPU 内部顺序由实现决定，也归入 E3。

macro_rules! cpu_ops {
    ($S:ty, $Lit:ty, $fusable:expr) => {
        use core::sync::atomic::{AtomicU32, Ordering::Relaxed};
        pub type S = $S;
        pub type V2 = [S; 2];
        pub type V3 = [S; 3];
        pub type V4 = [S; 4];
        pub type Lit = $Lit;

        /// 收缩位置掩码（仅 f32c 有效）；位定义见 sites.rs。
        pub static MASK: AtomicU32 = AtomicU32::new(0);
        #[inline]
        fn on(site: u32) -> bool { $fusable && (MASK.load(Relaxed) >> site) & 1 == 1 }
        #[inline]
        fn alt(site: u32) -> bool { (MASK.load(Relaxed) >> (site + 1)) & 1 == 1 }
        #[inline]
        fn fma(a: S, b: S, c: S) -> S { a.mul_add(b, c) }
        #[inline]
        fn map4(a: V4, f: impl Fn(S) -> S) -> V4 { [f(a[0]), f(a[1]), f(a[2]), f(a[3])] }
        #[inline]
        fn zip4(a: V4, b: V4, f: impl Fn(S, S) -> S) -> V4 {
            [f(a[0], b[0]), f(a[1], b[1]), f(a[2], b[2]), f(a[3], b[3])]
        }

        pub fn k(x: Lit) -> S { x as S }
        pub fn k4(a: Lit, b: Lit, c: Lit, d: Lit) -> V4 { [a as S, b as S, c as S, d as S] }
        pub fn splat4(x: Lit) -> V4 { [x as S; 4] }
        pub fn v2(a: S, b: S) -> V2 { [a, b] }
        pub fn v3(a: S, b: S, c: S) -> V3 { [a, b, c] }
        pub fn x2(p: V2) -> S { p[0] }
        pub fn y2(p: V2) -> S { p[1] }
        pub fn x3(p: V3) -> S { p[0] }
        pub fn y3(p: V3) -> S { p[1] }
        pub fn z3(p: V3) -> S { p[2] }

        pub fn add1(a: S, b: S) -> S { a + b }
        pub fn sub1(a: S, b: S) -> S { a - b }
        pub fn mul1(a: S, b: S) -> S { a * b }
        pub fn neg1(a: S) -> S { -a }
        pub fn sin1(a: S) -> S { a.sin() }
        pub fn cos1(a: S) -> S { a.cos() }
        pub fn add2(a: V2, b: V2) -> V2 { [a[0] + b[0], a[1] + b[1]] }
        pub fn add3(a: V3, b: V3) -> V3 { [a[0] + b[0], a[1] + b[1], a[2] + b[2]] }
        pub fn neg3(a: V3) -> V3 { [-a[0], -a[1], -a[2]] }
        pub fn vts3(a: V3, s: S) -> V3 { [a[0] * s, a[1] * s, a[2] * s] }
        pub fn add4(a: V4, b: V4) -> V4 { zip4(a, b, |x, y| x + y) }
        pub fn sub4(a: V4, b: V4) -> V4 { zip4(a, b, |x, y| x - y) }
        pub fn mul4(a: V4, b: V4) -> V4 { zip4(a, b, |x, y| x * y) }
        pub fn vts4(a: V4, s: S) -> V4 { map4(a, |x| x * s) }
        pub fn sin4(a: V4) -> V4 { map4(a, |x| x.sin()) }
        pub fn cos4(a: V4) -> V4 { map4(a, |x| x.cos()) }
        pub fn sqrt4(a: V4) -> V4 { map4(a, |x| x.sqrt()) }

        pub fn dot2(site: u32, a: V2, b: V2) -> S {
            if on(site) { fma(a[1], b[1], a[0] * b[0]) } else { a[0] * b[0] + a[1] * b[1] }
        }
        pub fn dot3(a: V3, b: V3) -> S { (a[0] * b[0] + a[1] * b[1]) + a[2] * b[2] }
        pub fn dot4(site: u32, a: V4, b: V4) -> S {
            if on(site) {
                fma(a[3], b[3], fma(a[2], b[2], fma(a[1], b[1], a[0] * b[0])))
            } else {
                ((a[0] * b[0] + a[1] * b[1]) + a[2] * b[2]) + a[3] * b[3]
            }
        }
        pub fn pp4v(site: u32, a: V4, b: V4, c: V4, d: V4) -> V4 {
            let mut r = [0 as S; 4];
            for i in 0..4 { r[i] = pp1(site, a[i], b[i], c[i], d[i]); }
            r
        }
        pub fn pp4s(site: u32, a: V4, sa: S, c: V4, sc: S) -> V4 {
            let mut r = [0 as S; 4];
            for i in 0..4 { r[i] = pp1(site, a[i], sa, c[i], sc); }
            r
        }
        pub fn msub4s(site: u32, x: V4, a: V4, s: S) -> V4 { zip4(x, a, |xi, ai| msub1(site, xi, ai, s)) }
        pub fn madd4s(site: u32, x: V4, a: V4, s: S) -> V4 { zip4(x, a, |xi, ai| madd1(site, xi, ai, s)) }
        pub fn msq4(site: u32, s: V4, c: V4) -> V4 {
            zip4(s, c, |si, ci| if on(site) { fma(si, si, -ci) } else { si * si - ci })
        }
        pub fn pp1(site: u32, a: S, b: S, c: S, d: S) -> S {
            if !on(site) { a * b + c * d } else if alt(site) { fma(c, d, a * b) } else { fma(a, b, c * d) }
        }
        pub fn pm1(site: u32, a: S, b: S, c: S, d: S) -> S {
            if !on(site) { a * b - c * d } else if alt(site) { fma(-c, d, a * b) } else { fma(a, b, -(c * d)) }
        }
        pub fn madd1(site: u32, x: S, a: S, b: S) -> S { if on(site) { fma(a, b, x) } else { x + a * b } }
        pub fn msub1(site: u32, x: S, a: S, b: S) -> S { if on(site) { fma(-a, b, x) } else { x - a * b } }

        pub fn normalize3(a: V3) -> V3 {
            let l = dot3(a, a).sqrt();
            [a[0] / l, a[1] / l, a[2] / l]
        }
        pub fn reflect3(i: V3, n: V3) -> V3 {
            let d = dot3(n, i) * (2 as S);
            [i[0] - d * n[0], i[1] - d * n[1], i[2] - d * n[2]]
        }
        pub fn sat1(x: S) -> S { x.max(0 as S).min(1 as S) }
    };
}
