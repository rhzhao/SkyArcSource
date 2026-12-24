#!/usr/bin/env python3
"""MB217 layer probe (CPU, numpy float32 emulation). Layers:
 L1 theta (phase)  L2 sin/cos  L3 packet h/slope  L4 swell out (h, gx, gz)
 L5 normal  L6 reflected dir  L7 mirror UV (px)  L8 hit flips at a silhouette edge.
Variants vs original (orig = correctly rounded f32 per op, no FMA):
 const_omega      literal omega (exact equal to f32 chain -> expected 0 on CPU)
 fold_ak          dot(c*g, a*kx) vs dot((a*c)*g, kx)
 omega_pm1ulp     MODEL of runtime GPU sqrt off by 1 ulp vs literal (unverified hw)
 theta_fma        MODEL of fast-math contraction of kx*px + kz*pz (one fma)
 sincos           CPU identical by construction; GPU sincos vs sin/cos UNVERIFIED
L5-L8 use a stated geometry model (not sea_fs verbatim): n=normalize(-gx,1,-gz),
eye 30 m above sea, wall plane 400 m ahead, 2853 px over 90 deg, edge at x=0.
Usage: python3 -B probe.py [N] > out.txt"""
import sys
import numpy as np
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("mb217", Path(__file__).resolve().parent / "patch.py")
mb = importlib.util.module_from_spec(spec); spec.loader.exec_module(mb)
F = np.float32


def f4(t):
    return np.array(t, dtype=F)


def dot4(a, b):  # sequential f32 dot ((x0+x1)+x2)+x3
    p = (a * b).astype(F)
    return ((p[..., 0] + p[..., 1]) + p[..., 2]) + p[..., 3]


def packet(px, pz, t, P, var):
    a, kx, kz, ph = f4(P["a"]), f4(P["kx"]), f4(P["kz"]), f4(P["ph"])
    om = f4(mb.consts(P)["om"])
    if var == "omega_pm1ulp":
        om = np.nextafter(om, F(np.inf))
    if var == "theta_fma":
        lin = (kx.astype(np.float64) * px[:, None].astype(np.float64) + (kz * pz[:, None]).astype(np.float64)).astype(F)
    else:
        lin = (kx * px[:, None]) + (kz * pz[:, None])
    th = (lin - (om * F(t))) + ph
    s = np.sin(th.astype(np.float64)).astype(F)
    c = np.cos(th.astype(np.float64)).astype(F)
    g = F(1.0) + F(0.44) * s
    hx = dot4(a, s + F(0.22) * ((s * s) - F(0.5)))
    if var == "fold_ak":
        d = c * g
        hy, hz = dot4(d, f4(mb.consts(P)["akx"])), dot4(d, f4(mb.consts(P)["akz"]))
    else:
        d = (a * c) * g
        hy, hz = dot4(d, kx), dot4(d, kz)
    return th, s, np.stack([hx, hy, hz], -1)


def swell(x, z, t, var):
    t = F(t)
    u = (x * F(0.009) + z * F(-0.018)) + F(0.114) * t
    v = (x * F(0.029) + z * F(0.013)) - F(0.193) * t
    su, cu = np.sin(u.astype(np.float64)).astype(F), np.cos(u.astype(np.float64)).astype(F)
    sv, cv = np.sin(v.astype(np.float64)).astype(F), np.cos(v.astype(np.float64)).astype(F)
    px = x + ((F(7.2) * su) + (F(2.3) * cv)); pz = z + ((F(4.8) * sv) - (F(5.3) * cu))
    thA, sA, hA = packet(px, pz, t, mb.PKT_A, var)
    thB, sB, hB = packet(px, pz, t, mb.PKT_B, var)
    h = hA + hB
    a9 = ((F(7.2) * h[:, 1]) * cu) + ((F(5.3) * h[:, 2]) * su)
    b2 = ((F(4.8) * h[:, 2]) * cv) - ((F(2.3) * h[:, 1]) * sv)
    out = np.stack([h[:, 0], (h[:, 1] + F(0.009) * a9) + F(0.029) * b2, (h[:, 2] - F(0.018) * a9) + F(0.013) * b2], -1) * F(2.2432432)
    return np.concatenate([thA, thB], 1), np.concatenate([sA, sB], 1), h, out


def downstream(x, z, w):
    n = np.stack([-w[:, 1], np.ones_like(w[:, 0]), -w[:, 2]], -1).astype(F)
    n /= np.linalg.norm(n, axis=1, keepdims=True).astype(F)
    eye = np.array([0, 30, -1000], F)
    p = np.stack([x * F(0) + (x % F(400)) - F(200), w[:, 0], (z % F(300)) - F(300)], -1).astype(F)
    vdir = p - eye; vdir /= np.linalg.norm(vdir, axis=1, keepdims=True).astype(F)
    r = vdir - F(2) * (vdir * n).sum(1, keepdims=True).astype(F) * n
    tt = (F(400) - p[:, 2]) / np.maximum(r[:, 2], F(1e-3))
    hit = p + r * tt[:, None]
    px_per_m = F(2853 / 2 / 400)  # 90 deg FOV at 400 m
    uv = hit[:, :2] * px_per_m
    return n, r, uv


def main():
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
    rng = np.random.default_rng(217)
    print("range_m,t_s,variant,L1_theta_max,L2_sin_max,L3_slope_max,L4_h_max,L4_g_max,L5_n_max,L6_r_max,L7_uv_px_max,L7_uv_px_p999,L8_hit_flips,L8_within_0.5px")
    for R in (2000.0, 20000.0, 60000.0):
        x = rng.uniform(-R, R, N).astype(F); z = rng.uniform(-R, R, N).astype(F)
        for t in (10.0, 1000.0, 10000.0):
            base = swell(x, z, t, "orig"); nb, rb, uvb = downstream(x, z, base[3])
            for var in ("const_omega", "fold_ak", "omega_pm1ulp", "theta_fma", "sincos"):
                vv = "orig" if var in ("const_omega", "sincos") else var
                cur = swell(x, z, t, vv); n, r, uv = downstream(x, z, cur[3])
                d = lambda a, b: float(np.max(np.abs(a.astype(np.float64) - b.astype(np.float64))))
                duv = np.max(np.abs(uv - uvb), 1)
                flips = int(np.sum(np.sign(uv[:, 0]) != np.sign(uvb[:, 0])))
                near = int(np.sum(np.abs(uvb[:, 0]) < 0.5))
                print(f"{R:.0f},{t:.0f},{var},{d(cur[0], base[0]):.3e},{d(cur[1], base[1]):.3e},{d(cur[2][:, 1:], base[2][:, 1:]):.3e},"
                      f"{d(cur[3][:, :1], base[3][:, :1]):.3e},{d(cur[3][:, 1:], base[3][:, 1:]):.3e},{d(n, nb):.3e},{d(r, rb):.3e},"
                      f"{float(duv.max()):.3e},{float(np.quantile(duv, 0.999)):.3e},{flips},{near}")


if __name__ == "__main__":
    main()
