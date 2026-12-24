//! 可能被编译器收缩（乘加合并为 fma）的位置编号。
//!
//! 基线 MSL 由 Naga 生成，Metal 运行时用默认 CompileOptions（fast-math 开），
//! 是否在这些位置合并 fma 由 Metal 编译器决定。GPU 模块忽略编号，逐项发出分开的
//! OpFMul / OpFAdd / OpFSub，让收缩决策与基线同条件；CPU f32c 模块按 MASK 位选择
//! 在对应位置做单次舍入的 fma，用于给“收缩误差”定界（report.md §3 E2）。
//!
//! 两位的位置（PP 型：a*b ± c*d）：bit0 = 是否合并，bit1 = 合并哪一个乘积
//! （0：fma(a,b, ±c*d)；1：fma(±c,d, a*b)）。
pub const K2: u32 = 0; //        kx*kx + kz*kz                          (2 位)
pub const TH_IN: u32 = 2; //     kx*px + kz*pz                          (2 位)
pub const TH_WT: u32 = 4; //     X - omega*t
pub const D1: u32 = 5; //        1 + s*0.44
pub const E_SQ: u32 = 6; //      s*s - 0.5
pub const E_ADD: u32 = 7; //     s + q*0.22
pub const DOT_H: u32 = 8; //     dot(amplitude, e)
pub const DOT_X: u32 = 9; //     dot(d, kx)
pub const DOT_Z: u32 = 10; //    dot(d, kz)
pub const U_DOT: u32 = 11; //    dot(xz, (0.009, -0.018))
pub const U_T: u32 = 12; //      .. + 0.114*t
pub const V_DOT: u32 = 13; //    dot(xz, (0.029, 0.013))
pub const V_T: u32 = 14; //      .. - 0.193*t
pub const WARP_X: u32 = 15; //   7.2*sin(u) + 2.3*cos(v)                (2 位)
pub const WARP_Z: u32 = 17; //   4.8*sin(v) - 5.3*cos(u)                (2 位)
pub const JAC_A: u32 = 19; //    (7.2*h.y)*cos(u) + (5.3*h.z)*sin(u)    (2 位)
pub const JAC_B: u32 = 21; //    (4.8*h.z)*cos(v) - (2.3*h.y)*sin(v)    (2 位)
pub const JY1: u32 = 23; //      h.y + 0.009*a
pub const JY2: u32 = 24; //      .. + 0.029*b
pub const JZ1: u32 = 25; //      h.z - 0.018*a
pub const JZ2: u32 = 26; //      .. + 0.013*b
pub const COUNT_BITS: u32 = 27;

/// 只覆盖 packet 内部（相位 + 载波）的位，供相位误差单独归因。
pub const PACKET_MASK: u32 = 0b111_1111_1111;
/// 只覆盖相位链 theta 的位（K2、TH_IN、TH_WT）。
pub const THETA_MASK: u32 = 0b1_1111;
