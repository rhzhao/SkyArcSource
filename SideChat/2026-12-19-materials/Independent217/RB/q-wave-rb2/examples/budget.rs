//! Independent217 · RB · 分阶段误差预算（宿主 CPU，草案，未编译、未运行）。
//!
//! 用法（由后续负责人执行，见 report.md §7 第 2 阶段）：
//!   cargo run --release --example budget -- POINTS.csv OUT.csv [t1,t2,...]
//! POINTS.csv 每行 `label,x,z`（世界米，217 Arc07 实际航线点由主线程从 Arc07 航线清单填入；
//! 本稿不内置坐标）。默认时间：0,600,3600,36000,139800 秒。
//!
//! 误差分项（全部相对 f64d “理想波形”）：
//!   E0 常数量化     f64q(精确输入) - f64d(精确输入)
//!   Ein 输入量化    f64q(FP32 输入) - f64q(精确输入)。t 按 CPU 实际路径量化：
//!                   t = (tick as f32) / 120，tick = round(t*120)（graphics/src/session.rs:397）
//!   E1 FP32 运算    f32s - f64q(FP32 输入)，含宿主 libm sinf 与 f64 sin 之差
//!   E2 收缩包络     max_mask |f32c(mask) - f32s|，掩码见 sites.rs
//! 传播：
//!   法线角差 δα_n = ∠(n_variant, n_ref)，按 fragment_normal(w, weight, 0) 计算，weight ∈ {1, 0.5, 0.17}
//!   高光：对每个瓣 N∈{41,210,950,5500}，把太阳放在离 reflect(-v, n_ref) 夹角 1/√N 处
//!   （该瓣对角度最敏感的位置），用 f64 pow 计算 sea_fs 四瓣和的变化量。
//! E3（Metal fast-math sin/cos 与 dot 内部顺序）只能在 GPU 探针上测，本程序不涉及。
use q_wave_rb2::{f32c, f32s, f64d, f64q, sites};
use std::io::Write;
use std::sync::atomic::Ordering::Relaxed;

#[derive(Clone, Copy, Default)]
struct Eval {
    theta: [f64; 12],
    swell: [f64; 3],
    ripple: [f64; 3],
}

macro_rules! eval_in {
    ($m:ident, $x:expr, $z:expr, $t:expr) => {{
        use $m::*;
        let xz = v2($x as S, $z as S);
        let t = $t as S;
        let uv = warp_uv(xz, t);
        let p = warp_p(xz, uv);
        let (_a1, x1, z1, f1) = set_main();
        let (_a2, x2_, z2, f2) = set_short();
        let (ar, xr, zr, fr) = set_ripple();
        let th = [theta(p, t, x1, z1, f1), theta(p, t, x2_, z2, f2), theta(xz, t, xr, zr, fr)];
        let w = swell(xz, t);
        let r = packet(xz, t, ar, xr, zr, fr);
        let mut e = Eval::default();
        for g in 0..3 {
            for l in 0..4 {
                e.theta[4 * g + l] = th[g][l] as f64;
            }
        }
        for c in 0..3 {
            e.swell[c] = w[c] as f64;
            e.ripple[c] = r[c] as f64;
        }
        e
    }};
}

fn quantize_time(t: f64) -> f32 {
    let tick = (t * 120.0).round();
    (tick as f32) / 120.0
}

// ── 阶段 E（f64 计算，输入为各变体的 swell 斜率） ──
fn normal(sx: f64, sz: f64, weight: f64) -> [f64; 3] {
    let v = [-weight * sx, 1.0, -weight * sz];
    let l = (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]).sqrt();
    [v[0] / l, v[1] / l, v[2] / l]
}
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
fn angle(a: [f64; 3], b: [f64; 3]) -> f64 { dot(a, b).clamp(-1.0, 1.0).acos() }
fn reflect(i: [f64; 3], n: [f64; 3]) -> [f64; 3] {
    let d = 2.0 * dot(n, i);
    [i[0] - d * n[0], i[1] - d * n[1], i[2] - d * n[2]]
}
fn lobes(shine: f64) -> f64 {
    let s = shine.clamp(0.0, 1.0);
    0.22 * s.powf(41.0) + 0.63 * s.powf(210.0) + 4.78 * s.powf(950.0) + 14.0 * s.powf(5500.0)
}
/// 解析上界：Σ c_N · √N · e^{-1/2}，sunpath 取 1。单位：每弧度（乘 sunColor·direct·(1-blocked)）。
fn lobe_gain() -> f64 {
    [(0.22, 41.0), (0.63, 210.0), (4.78, 950.0), (14.0, 5500.0)]
        .iter()
        .map(|&(c, n): &(f64, f64)| c * n.sqrt() * (-0.5f64).exp())
        .sum()
}
/// 最坏高光：太阳放在离理想反射方向 1/√N 处，比较 n_ref 与 n_var 的四瓣和。
fn spec_delta(n_ref: [f64; 3], n_var: [f64; 3]) -> f64 {
    let elev = 10f64.to_radians(); // 低视角（黄昏/港口机位常见）
    let view = [elev.cos(), elev.sin(), 0.0];
    let r = reflect([-view[0], -view[1], -view[2]], n_ref);
    let up = [0.0, 1.0, 0.0];
    let c = [r[1] * up[2] - r[2] * up[1], r[2] * up[0] - r[0] * up[2], r[0] * up[1] - r[1] * up[0]];
    let cl = dot(c, c).sqrt();
    let perp = [c[0] / cl, c[1] / cl, c[2] / cl];
    let mut worst = 0.0f64;
    for n in [41.0f64, 210.0, 950.0, 5500.0] {
        let a = 1.0 / n.sqrt();
        let l = [a.cos() * r[0] + a.sin() * perp[0], a.cos() * r[1] + a.sin() * perp[1], a.cos() * r[2] + a.sin() * perp[2]];
        let s_ref = dot(reflect([-view[0], -view[1], -view[2]], n_ref), l);
        let s_var = dot(reflect([-view[0], -view[1], -view[2]], n_var), l);
        worst = worst.max((lobes(s_var) - lobes(s_ref)).abs());
    }
    worst
}

#[derive(Default)]
struct Stat {
    max: f64,
    sum2: f64,
    n: u64,
    all: Vec<f64>,
}
impl Stat {
    fn push(&mut self, v: f64) {
        let a = v.abs();
        self.max = self.max.max(a);
        self.sum2 += a * a;
        self.n += 1;
        self.all.push(a);
    }
    fn row(&mut self) -> String {
        self.all.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let p99 = if self.all.is_empty() { 0.0 } else { self.all[((self.all.len() - 1) as f64 * 0.99) as usize] };
        let rms = if self.n == 0 { 0.0 } else { (self.sum2 / self.n as f64).sqrt() };
        format!("{:.6e},{:.6e},{:.6e},{}", self.max, rms, p99, self.n)
    }
}

/// 掩码集合：全关、逐位单开（两位位置含两种合并方向）、相位链全开、packet 全开、全开、64 个伪随机。
fn masks() -> Vec<(String, u32)> {
    let mut v = vec![("none".to_string(), 0u32)];
    let pairs = [sites::K2, sites::TH_IN, sites::WARP_X, sites::WARP_Z, sites::JAC_A, sites::JAC_B];
    for b in 0..sites::COUNT_BITS {
        if pairs.iter().any(|&p| p + 1 == b) {
            continue;
        }
        v.push((format!("bit{b}"), 1 << b));
        if pairs.contains(&b) {
            v.push((format!("bit{b}alt"), (1 << b) | (1 << (b + 1))));
        }
    }
    v.push(("theta".into(), sites::THETA_MASK));
    v.push(("packet".into(), sites::PACKET_MASK));
    v.push(("all".into(), (1u32 << sites::COUNT_BITS) - 1));
    let mut s = 0x2545_F491u32;
    for i in 0..64 {
        s ^= s << 13;
        s ^= s >> 17;
        s ^= s << 5;
        v.push((format!("rnd{i}"), s & ((1u32 << sites::COUNT_BITS) - 1)));
    }
    v
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert!(args.len() >= 3, "usage: budget POINTS.csv OUT.csv [t1,t2,...]");
    let points: Vec<(String, f64, f64)> = std::fs::read_to_string(&args[1])
        .expect("points")
        .lines()
        .filter(|l| !l.trim().is_empty() && !l.starts_with('#'))
        .map(|l| {
            let f: Vec<&str> = l.split(',').map(str::trim).collect();
            (f[0].to_string(), f[1].parse().unwrap(), f[2].parse().unwrap())
        })
        .collect();
    let times: Vec<f64> = args
        .get(3)
        .map(|s| s.split(',').map(|x| x.parse().unwrap()).collect())
        .unwrap_or_else(|| vec![0.0, 600.0, 3600.0, 36000.0, 139800.0]);
    let masks = masks();
    let mut out = std::fs::File::create(&args[2]).expect("out");
    writeln!(out, "# lobe_gain_per_rad,{:.4}", lobe_gain()).unwrap();
    writeln!(out, "label,t,term,quantity,max,rms,p99,n").unwrap();

    // 每个点周围 ±25 m 的 32×32 抖动网格（确定性）。
    for (label, cx, cz) in &points {
        for &t in &times {
            let tq = quantize_time(t) as f64;
            let mut st: std::collections::BTreeMap<(String, String), Stat> = Default::default();
            let mut put = |term: &str, q: &str, v: f64| st.entry((term.into(), q.into())).or_default().push(v);
            for gi in 0..32 {
                for gj in 0..32 {
                    let jx = (((gi * 7919 + gj * 104729) % 1000) as f64) / 1000.0;
                    let x = cx + (gi as f64 - 16.0) * 1.5625 + jx;
                    let z = cz + (gj as f64 - 16.0) * 1.5625 + 0.37 * jx;
                    let (xf, zf) = (x as f32, z as f32);

                    let d = eval_in!(f64d, x, z, t);
                    let q_exact = eval_in!(f64q, x, z, t);
                    let q_in = eval_in!(f64q, xf as f64, zf as f64, tq);
                    let s = eval_in!(f32s, xf, zf, tq as f32);

                    for l in 0..12 {
                        put("E0_const", &format!("theta{l}"), q_exact.theta[l] - d.theta[l]);
                        put("Ein_input", &format!("theta{l}"), q_in.theta[l] - q_exact.theta[l]);
                        put("E1_fp32", &format!("theta{l}"), s.theta[l] - q_in.theta[l]);
                    }
                    for c in 0..3 {
                        let nm = ["h", "sx", "sz"][c];
                        put("E0_const", &format!("swell_{nm}"), q_exact.swell[c] - d.swell[c]);
                        put("Ein_input", &format!("swell_{nm}"), q_in.swell[c] - q_exact.swell[c]);
                        put("E1_fp32", &format!("swell_{nm}"), s.swell[c] - q_in.swell[c]);
                        put("E1_fp32", &format!("ripple_{nm}"), s.ripple[c] - q_in.ripple[c]);
                    }
                    for &wgt in &[1.0f64, 0.5, 0.17] {
                        let n_d = normal(d.swell[1], d.swell[2], wgt);
                        let n_q = normal(q_in.swell[1], q_in.swell[2], wgt);
                        let n_s = normal(s.swell[1], s.swell[2], wgt);
                        put("E1_fp32", &format!("normal_rad_w{wgt}"), angle(n_s, n_q));
                        put("E1_fp32", &format!("spec_w{wgt}"), spec_delta(n_q, n_s));
                        put("Eall_vs_ideal", &format!("normal_rad_w{wgt}"), angle(n_s, n_d));
                        put("Eall_vs_ideal", &format!("spec_w{wgt}"), spec_delta(n_d, n_s));
                    }

                    // E2：收缩包络（逐掩码相对 f32s）。
                    let mut env_theta = 0.0f64;
                    let mut env_h = 0.0f64;
                    let mut env_n = 0.0f64;
                    let mut env_spec = 0.0f64;
                    for (_name, m) in &masks {
                        f32c::MASK.store(*m, Relaxed);
                        let c = eval_in!(f32c, xf, zf, tq as f32);
                        for l in 0..12 {
                            env_theta = env_theta.max((c.theta[l] - s.theta[l]).abs());
                        }
                        env_h = env_h.max((c.swell[0] - s.swell[0]).abs());
                        let n_c = normal(c.swell[1], c.swell[2], 1.0);
                        let n_s = normal(s.swell[1], s.swell[2], 1.0);
                        env_n = env_n.max(angle(n_c, n_s));
                        env_spec = env_spec.max(spec_delta(n_s, n_c));
                    }
                    f32c::MASK.store(0, Relaxed);
                    put("E2_contract", "theta_env", env_theta);
                    put("E2_contract", "swell_h_env", env_h);
                    put("E2_contract", "normal_rad_env_w1", env_n);
                    put("E2_contract", "spec_env_w1", env_spec);
                }
            }
            for ((term, q), s) in st.iter_mut() {
                writeln!(out, "{label},{t},{term},{q},{}", s.row()).unwrap();
            }
        }
    }
}
