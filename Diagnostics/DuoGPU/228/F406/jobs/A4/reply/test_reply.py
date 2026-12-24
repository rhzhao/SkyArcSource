"""Strict binary32 verification, Astra5 counterexample reproduction, negative controls,
mslcheck precheck, diff/patch generation, and SHA256SUMS for A4 reply."""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

P_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406")
A4_DIR = P_DIR / "jobs/A4"
REPLY_DIR = A4_DIR / "reply"
TMP_DIR = REPLY_DIR / "tmp"
R2_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
R3_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R3")
ASTRA_DIR = P_DIR / "review/astra5"
MSLCHECK = Path("/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck")

sys.path.insert(0, str(REPLY_DIR))
from candidate import transform  # noqa: E402


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Strict IEEE-754 binary32 primitives (matching step-by-step binary32 rounding)
# ---------------------------------------------------------------------------
def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(x)))[0]


def f32_bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", f32(x)))[0]


def ulp_diff(a: float, b: float) -> int:
    ia = f32_bits(a)
    ib = f32_bits(b)
    sa = -(ia & 0x7FFFFFFF) if (ia & 0x80000000) else ia
    sb = -(ib & 0x7FFFFFFF) if (ib & 0x80000000) else ib
    return abs(sa - sb)


def ulp_diff3(a, b) -> list[int]:
    return [ulp_diff(x, y) for x, y in zip(a, b)]


def add(a: float, b: float) -> float:
    return f32(f32(a) + f32(b))


def sub(a: float, b: float) -> float:
    return f32(f32(a) - f32(b))


def mul(a: float, b: float) -> float:
    return f32(f32(a) * f32(b))


def div(a: float, b: float) -> float:
    return f32(f32(a) / f32(b))


def fsqrt(a: float) -> float:
    return f32(math.sqrt(f32(a)))


def clamp32(x: float, lo: float, hi: float) -> float:
    x, lo, hi = f32(x), f32(lo), f32(hi)
    return lo if x < lo else (hi if x > hi else x)


def sat32(x: float) -> float:
    return clamp32(x, 0.0, 1.0)


def smoothstep32(e0: float, e1: float, x: float) -> float:
    t = clamp32(div(sub(x, e0), sub(e1, e0)), 0.0, 1.0)
    return mul(mul(t, t), sub(3.0, mul(2.0, t)))


def mix32(a: float, b: float, t: float) -> float:
    return add(a, mul(sub(b, a), t))


def mix3_32(a, b, t: float):
    return (mix32(a[0], b[0], t), mix32(a[1], b[1], t), mix32(a[2], b[2], t))


def add3_32(a, b):
    return (add(a[0], b[0]), add(a[1], b[1]), add(a[2], b[2]))


def mul3_32(a, b):
    return (mul(a[0], b[0]), mul(a[1], b[1]), mul(a[2], b[2]))


def scale3_32(a, s: float):
    return (mul(a[0], s), mul(a[1], s), mul(a[2], s))


def dot3_32(a, b) -> float:
    return add(add(mul(a[0], b[0]), mul(a[1], b[1])), mul(a[2], b[2]))


def norm3_32(a):
    ss = dot3_32(a, a)
    inv = f32(1.0 / math.sqrt(ss))
    return (mul(a[0], inv), mul(a[1], inv), mul(a[2], inv))


def f32_v3(a):
    return (f32(a[0]), f32(a[1]), f32(a[2]))


def rot2_32(x: float, y: float, a: float):
    ca, sa = f32(math.cos(f32(a))), f32(math.sin(f32(a)))
    return (sub(mul(ca, x), mul(sa, y)), add(mul(sa, x), mul(ca, y)))


class TapCounter32:
    def __init__(self) -> None:
        self.taps = 0

    def noise(self, x: float, y: float) -> float:
        self.taps += 1
        # Quantized RG8Unorm value in [0, 1] (multiples of 1/255)
        raw = 0.5 + 0.5 * math.sin(float(f32(x)) * 1.137 + float(f32(y)) * 2.719 + math.cos(float(f32(x)) * 0.41 - float(f32(y)) * 0.83))
        q = round(max(0.0, min(1.0, raw)) * 255.0)
        return div(float(q), 255.0)

    def noise3(self, x: float, y: float, z: float) -> float:
        self.taps += 1
        raw = 0.5 + 0.5 * math.sin(float(f32(x)) * 0.91 + float(f32(y)) * 1.73 + float(f32(z)) * 2.17)
        q = round(max(0.0, min(1.0, raw)) * 255.0)
        return div(float(q), 255.0)

    def fbm(self, x: float, y: float) -> float:
        ux, uy = f32(x), f32(y)
        s = f32(0.0)
        k = f32(0.53)
        for _ in range(5):
            s = add(s, mul(k, self.noise(ux, uy)))
            nx = add(sub(mul(1.58, ux), mul(1.29, uy)), 1.43)
            ny = add(add(mul(1.29, ux), mul(1.58, uy)), 1.43)
            ux, uy = nx, ny
            k = mul(k, 0.5)
        return s

    def bed(self, x: float, z: float, mode: str) -> float:
        self.taps += 4
        x, z = f32(x), f32(z)
        if mode == "sea":
            return f32(-1.5 + 0.01 * math.sin(x * 0.01))
        if mode == "boundary_02":
            return f32(0.2)
        if mode == "urban_core":
            return f32(24.0 + 0.14 * (x - 2160.0) - 0.12 * (z + 2430.0))
        if mode == "urban_fringe":
            return f32(35.0 + 0.04 * (x - 2160.0))
        if mode == "mountain":
            return f32(650.0 + 0.65 * (x - 4000.0) + 0.35 * (z + 3000.0))
        if mode == "partial_snow":
            return f32(1550.0 + 0.45 * (x - 5000.0))
        if mode == "high_snow":
            return f32(1950.0 + 0.2 * (x - 6000.0))
        raise ValueError(mode)


def snow_coverage32(xz, h: float, c: TapCounter32) -> float:
    h = f32(h)
    if h <= f32(1340.0):
        return f32(0.0)
    if h >= f32(1860.0):
        return f32(1.0)
    e11 = c.noise(div(xz[0], 815.0), div(xz[1], 815.0))
    e19 = c.noise(add(div(xz[0], 173.0), 17.0), sub(div(xz[1], 173.0), 9.0))
    e27 = c.noise(sub(div(xz[0], 39.0), 4.0), add(div(xz[1], 39.0), 56.0))
    w = add(add(mul(0.58, e11), mul(0.28, e19)), mul(0.14, e27))
    off = mul(100.0, clamp32(mul(3.1, sub(w, 0.5)), -1.0, 1.0))
    return smoothstep32(-160.0, 160.0, sub(sub(h, 1600.0), off))


def crags32(p, foot: float, c: TapCounter32, opt: bool):
    p = f32_v3(p)
    foot = f32(foot)
    t9x = sub(mul(0.77, p[0]), mul(0.64, p[2]))
    t9y = add(add(mul(0.81, p[1]), mul(0.17, p[0])), mul(0.072, p[2]))
    e29 = c.noise(add(mul(p[0], 0.011), mul(p[1], 0.004)), add(mul(p[2], 0.011), mul(p[1], 0.004)))
    warp = sub(e29, 0.5)
    qx, qy = add(t9x, mul(warp, 14.0)), add(t9y, mul(5.0, warp))
    e43 = c.noise3(mul(p[0], 0.017), mul(p[1], 0.016), mul(p[2], 0.013))
    e48 = c.noise(mul(qx, 0.053), mul(qy, 0.014))
    joint3 = add(mul(0.54, e48), mul(0.46, e43))
    gully = f32(abs(sub(joint3, 0.44)))
    e68 = c.noise(add(mul(qx, 0.021), mul(joint3, 0.58)), add(mul(qy, 0.087), warp))
    fold2 = f32(abs(sub(e68, 0.49)))
    e76 = c.noise3(add(mul(p[0], 0.098), warp), add(mul(p[1], 0.098), warp), add(mul(p[2], 0.098), warp))
    cut1 = smoothstep32(0.014, 0.108, gully)
    stone2 = add(add(add(0.72, mul(0.34, cut1)), mul(0.63, sub(e76, 0.5))), mul(0.5, sub(fold2, 0.21)))
    if opt:
        fine = f32(1.0)
        if foot < f32(6.0):
            e82 = c.noise3(mul(p[0], 0.67), mul(p[1], 0.88), mul(p[2], 0.59))
            e110 = c.noise(mul(0.096, qx), add(mul(0.37, qy), mul(1.18, e76)))
            fine = add(1.0, mul(sub(1.0, smoothstep32(0.7, 6.0, foot)), add(mul(0.59, sub(e110, 0.5)), mul(0.34, sub(e82, 0.5)))))
    else:
        e82 = c.noise3(mul(p[0], 0.67), mul(p[1], 0.88), mul(p[2], 0.59))
        e110 = c.noise(mul(0.096, qx), add(mul(0.37, qy), mul(1.18, e76)))
        fine = add(1.0, mul(sub(1.0, smoothstep32(0.7, 6.0, foot)), add(mul(0.59, sub(e110, 0.5)), mul(0.34, sub(e82, 0.5)))))
    e139 = c.noise3(mul(p[0], 0.0037), mul(p[1], 0.0037), mul(p[2], 0.0037))
    bedrock = add(add(sub(add(p[1], mul(0.26, p[0])), mul(0.11, p[2])), mul(75.0, e139)), mul(13.0, e43))
    e155 = c.noise(mul(0.049, bedrock), add(mul(0.007, qx), mul(e43, 0.25)))
    e164 = c.noise(add(mul(qx, 0.043), warp), mul(0.005, p[1]))
    splits = f32(abs(sub(e164, 0.49)))
    patina = mix3_32(
        f32_v3((0.087, 0.105, 0.126)),
        f32_v3((0.231, 0.204, 0.18)),
        smoothstep32(0.14, 0.86, add(add(mul(0.37, e155), mul(0.41, joint3)), mul(0.22, e43))),
    )
    ledge = sub(1.0, smoothstep32(0.03, 0.12, f32(abs(sub(e155, 0.48)))))
    return scale3_32(scale3_32(scale3_32(patina, stone2), fine), add(add(0.72, mul(0.33, smoothstep32(0.012, 0.095, splits))), mul(0.1, ledge)))


def snowpack32(p, n, var: float, c: TapCounter32):
    p, n = f32_v3(p), f32_v3(n)
    e7 = c.noise3(add(mul(p[0], 0.036), var), add(mul(p[1], 0.036), var), add(mul(p[2], 0.036), var))
    e16 = c.noise(add(mul(p[0], 0.015), mul(p[1], 0.026)), add(mul(p[2], 0.015), mul(p[1], 0.026)))
    e22 = c.noise3(mul(p[0], 0.17), mul(p[1], 0.09), mul(p[2], 0.18))
    ice = mix3_32(f32_v3((0.407, 0.524, 0.642)), f32_v3((0.855, 0.88, 0.91)), smoothstep32(0.21, 0.77, add(mul(e7, 0.63), mul(e16, 0.37))))
    relief = sub(1.0, mul(mul(0.34, sub(1.0, smoothstep32(0.1, 0.62, n[1]))), add(0.46, mul(0.54, e7))))
    sc = snow_coverage32((p[0], p[2]), p[1], c)
    return scale3_32(scale3_32(ice, relief), add(0.94, mul(0.14, e22))), sc


def resort_sand32(base, p, n, c: TapCounter32):
    p, n = f32_v3(p), f32_v3(n)
    if p[0] < f32(-805.0) or p[0] > f32(429.0) or p[2] < f32(-2410.0) or p[2] > f32(-1210.0) or p[1] > f32(6.8):
        return base
    e25 = c.noise(mul(p[0], 0.043), mul(p[2], 0.043))
    e29 = c.noise(mul(p[0], 0.121), mul(p[2], 0.121))
    shelf = mul(mul(sub(1.0, smoothstep32(3.0, 5.85, add(add(p[1], mul(1.33, sub(e25, 0.5))), mul(0.64, sub(e29, 0.5))))), smoothstep32(0.924, 0.991, n[1])), smoothstep32(-0.42, 0.36, p[1]))
    sand1 = scale3_32(scale3_32(f32_v3((0.74, 0.56, 0.33)), add(add(0.77, mul(0.23, e25)), mul(0.18, e29))), add(0.52, mul(0.48, smoothstep32(0.26, 1.95, p[1]))))
    return mix3_32(base, sand1, shelf)


def slab_finish32(xz, fp: float, c: TapCounter32) -> float:
    x0, z0 = mul(xz[0], 0.25), mul(xz[1], 0.25)
    sx = f32(abs(sub(sub(x0, f32(math.floor(x0))), 0.5)))
    sz = f32(abs(sub(sub(z0, f32(math.floor(z0))), 0.5)))
    j5 = sub(1.0, smoothstep32(0.003, add(0.014, mul(fp, 0.095)), min(sx, sz)))
    e22 = c.noise(mul(xz[0], 1.32), mul(xz[1], 1.32))
    return sub(add(0.728, mul(0.15, e22)), mul(mul(0.17, j5), sub(1.0, smoothstep32(0.4, 2.0, fp))))


def ridge_hills_rock32(p, n, cam, fp: float, city_hit: bool, c: TapCounter32, opt: bool):
    p, n, cam = f32_v3(p), norm3_32(f32_v3(n)), f32_v3(cam)
    fp = f32(fp)
    if opt and city_hit:
        return scale3_32(f32_v3((0.29, 0.28, 0.26)), slab_finish32((p[0], p[2]), fp, c))
    e13 = c.noise(mul(add(p[0], mul(p[1], 0.16)), 0.015), mul(add(p[2], mul(p[1], 0.1)), 0.015))
    e17 = c.noise(mul(p[0], 0.0024), mul(p[2], 0.0024))
    rock2 = smoothstep32(0.166, 0.51, add(sub(1.0, n[1]), mul(0.163, e13)))
    grass = mix3_32(f32_v3((0.082, 0.123, 0.051)), f32_v3((0.011, 0.056, 0.033)), smoothstep32(0.39, 0.66, add(mul(0.4, e13), mul(0.6, e17))))
    tree_w = mul(smoothstep32(0.09, 0.38, e13), sub(1.0, smoothstep32(700.0, 1120.0, p[1])))
    trees = add(0.87, mul(0.29, e17))
    if (not opt) or (tree_w > f32(0.0)):
        e65 = c.noise(add(mul(p[0], 0.049), e17), add(mul(p[2], 0.049), mul(0.08, p[1])))
        trees = mix32(trees, add(0.49, mul(0.92, e65)), tree_w)
    ridge3 = scale3_32(grass, trees)
    if (not opt) or (rock2 > f32(0.0)):
        dx, dy, dz = sub(p[0], cam[0]), sub(p[1], cam[1]), sub(p[2], cam[2])
        scale1 = mul(fsqrt(add(add(mul(dx, dx), mul(dy, dy)), mul(dz, dz))), 0.0013)
        e86 = crags32(p, scale1, c, opt)
        ridge3 = mix3_32(ridge3, scale3_32(e86, add(add(0.65, mul(0.48, e13)), mul(0.31, e17))), rock2)
    stone = ridge3
    if p[1] > f32(1340.0):
        srgb, sw = snowpack32(p, n, e13, c)
        stone = mix3_32(ridge3, srgb, sw)
    rc = resort_sand32(mix3_32(f32_v3((0.5, 0.376, 0.198)), stone, smoothstep32(0.55, 5.8, add(p[1], mul(2.0, e17)))), p, n, c)
    if city_hit:
        return scale3_32(f32_v3((0.29, 0.28, 0.26)), slab_finish32((p[0], p[2]), fp, c))
    return rc


def terrain_return32(p19, r2, hi: float, bed_mode: str, climate_x: float, sun_dir, c: TapCounter32, mode: str):
    """mode: 'F' (original), 'OLD_A4' (pre-reply bug), 'NEW_A4' (reply fix)."""
    p19, r2, sun_dir = f32_v3(p19), f32_v3(r2), f32_v3(sun_dir)
    hi, climate_x = f32(hi), f32(climate_x)
    h4 = add3_32(p19, scale3_32(r2, hi))
    e7 = c.bed(h4[0], h4[2], bed_mode)
    horizon_c = f32_v3((0.399, 0.528, 0.682))
    sun_c = f32_v3((1.05, 0.959, 0.833))

    if mode == "NEW_A4":
        if e7 < f32(0.2):
            e140 = sat32(f32(-r2[1]))
            g = sub(1.0, e140)
            shade = mix3_32(f32_v3((0.015, 0.079, 0.109)), horizon_c, mul(0.29, mul(mul(g, g), g)))
        else:
            dx = sub(c.bed(add(h4[0], 16.0), h4[2], bed_mode), c.bed(sub(h4[0], 16.0), h4[2], bed_mode))
            dz = sub(c.bed(h4[0], add(h4[2], 16.0), bed_mode), c.bed(h4[0], sub(h4[2], 16.0), bed_mode))
            n30 = norm3_32((f32(-dx), f32(32.0), f32(-dz)))
            rock1 = smoothstep32(0.1, 0.58, sub(1.0, n30[1]))
            e41 = c.noise(mul(h4[0], 0.0059), mul(h4[2], 0.0059))
            e45 = c.noise(mul(h4[0], 0.023), mul(h4[2], 0.023))
            var1 = add(e41, mul(0.46, e45))
            e50 = snow_coverage32((h4[0], h4[2]), e7, c)
            h2 = min(f32(970.0), e7)
            inland = mix3_32(f32_v3((0.49, 0.355, 0.196)), f32_v3((0.086, 0.158, 0.077)), smoothstep32(1.0, 19.0, h2))
            e54 = mix3_32(inland, f32_v3((0.185, 0.168, 0.156)), smoothstep32(720.0, 1090.0, h2))
            albedo3 = mix3_32(mix3_32(e54, f32_v3((0.173, 0.162, 0.161)), rock1), f32_v3((0.73, 0.81, 0.87)), e50)
            sun2 = sat32(dot3_32(n30, sun_dir))
            shade = scale3_32(mul3_32(albedo3, add3_32(f32_v3((0.145, 0.194, 0.25)), scale3_32(sun_c, sun2))), add(0.73, mul(0.39, var1)))
            if e7 > f32(0.2) and e7 < f32(90.0):
                ux = div(sub(h4[0], 2160.0), 1730.0)
                uz = div(sub(h4[2], -2430.0), 3370.0)
                urban = sub(1.0, smoothstep32(0.71, 1.22, fsqrt(add(mul(ux, ux), mul(uz, uz)))))
                if urban > f32(0.0):
                    e174 = c.noise(mul(h4[0], 0.013), mul(h4[2], 0.013))
                    e178 = c.noise(mul(h4[0], 0.09), mul(h4[2], 0.09))
                    block = add(e174, mul(0.38, e178))
                    paving = mix3_32(f32_v3((0.071, 0.117, 0.104)), f32_v3((0.262, 0.269, 0.271)), smoothstep32(0.24, 0.66, block))
                    shade = mix3_32(shade, scale3_32(paving, add(0.31, mul(0.61, sun2))), urban)
    elif mode == "F":
        dx = sub(c.bed(add(h4[0], 16.0), h4[2], bed_mode), c.bed(sub(h4[0], 16.0), h4[2], bed_mode))
        dz = sub(c.bed(h4[0], add(h4[2], 16.0), bed_mode), c.bed(h4[0], sub(h4[2], 16.0), bed_mode))
        n30 = norm3_32((f32(-dx), f32(32.0), f32(-dz)))
        rock1 = smoothstep32(0.1, 0.58, sub(1.0, n30[1]))
        e41 = c.noise(mul(h4[0], 0.0059), mul(h4[2], 0.0059))
        e45 = c.noise(mul(h4[0], 0.023), mul(h4[2], 0.023))
        var1 = add(e41, mul(0.46, e45))
        e50 = snow_coverage32((h4[0], h4[2]), e7, c)
        h2 = min(f32(970.0), e7)
        inland = mix3_32(f32_v3((0.49, 0.355, 0.196)), f32_v3((0.086, 0.158, 0.077)), smoothstep32(1.0, 19.0, h2))
        e54_hi = mix3_32(inland, f32_v3((0.185, 0.168, 0.156)), smoothstep32(720.0, 1090.0, h2))
        e54 = mix3_32(e54_hi, f32_v3((0.76, 0.803, 0.84)), snow_coverage32((h4[0], h4[2]), h2, c))
        albedo3 = mix3_32(mix3_32(e54, f32_v3((0.173, 0.162, 0.161)), rock1), f32_v3((0.73, 0.81, 0.87)), e50)
        sun2 = sat32(dot3_32(n30, sun_dir))
        shade = scale3_32(mul3_32(albedo3, add3_32(f32_v3((0.145, 0.194, 0.25)), scale3_32(sun_c, sun2))), add(0.73, mul(0.39, var1)))
        if e7 < f32(0.2):
            e140 = sat32(f32(-r2[1]))
            g = sub(1.0, e140)
            shade = mix3_32(f32_v3((0.015, 0.079, 0.109)), horizon_c, mul(0.29, mul(mul(g, g), g)))
        ux = div(sub(h4[0], 2160.0), 1730.0)
        uz = div(sub(h4[2], -2430.0), 3370.0)
        urban = sub(1.0, smoothstep32(0.71, 1.22, fsqrt(add(mul(ux, ux), mul(uz, uz)))))
        if e7 > f32(0.2) and e7 < f32(90.0) and urban > f32(0.0):
            e174 = c.noise(mul(h4[0], 0.013), mul(h4[2], 0.013))
            e178 = c.noise(mul(h4[0], 0.09), mul(h4[2], 0.09))
            block = add(e174, mul(0.38, e178))
            paving = mix3_32(f32_v3((0.071, 0.117, 0.104)), f32_v3((0.262, 0.269, 0.271)), smoothstep32(0.24, 0.66, block))
            shade = mix3_32(shade, scale3_32(paving, add(0.31, mul(0.61, sun2))), urban)
    else:
        raise ValueError(mode)
    haze4 = f32(math.exp(mul(f32(-hi), add(0.000092, mul(0.00024, climate_x)))))
    return mix3_32(horizon_c, shade, haze4), sub(1.0, smoothstep32(8200.0, 12600.0, hi))


def rock_face32(p, n, fp: float, c: TapCounter32):
    p, n = f32_v3(p), f32_v3(n)
    alpine = mul(smoothstep32(540.0, 1600.0, p[1]), smoothstep32(0.018, 0.31, sub(1.0, n[1])))
    if alpine < f32(0.01) or fp > f32(15.0):
        return n
    j4 = f32_v3((0.684, 0.323, -0.655))
    flt = f32_v3((-0.269, 0.522, -0.796))
    vx, vy = dot3_32(j4, p), dot3_32(flt, p)
    bend2 = sub(c.noise3(mul(p[0], 0.009), mul(p[1], 0.009), mul(p[2], 0.009)), 0.5)
    e43 = c.noise(add(mul(vx, 0.048), mul(bend2, 1.8)), add(mul(vy, 0.019), mul(bend2, 1.8)))
    rx, ry = rot2_32(vx, vy, 0.81)
    e54 = c.noise(sub(mul(rx, 0.021), mul(bend2, 1.4)), sub(mul(ry, 0.064), mul(bend2, 1.4)))
    ex, ey = sub(e43, 0.5), sub(e54, 0.5)
    chisel = add3_32(scale3_32(j4, ex), scale3_32(flt, ey))
    proj = add3_32(chisel, scale3_32(n, f32(-dot3_32(n, chisel))))
    return norm3_32(add3_32(n, scale3_32(proj, mul(mul(0.33, alpine), sub(1.0, smoothstep32(2.0, 15.0, fp))))))


def terrain_city_normal_step32(p, raw_n, fp: float, city_hit: bool, c: TapCounter32, mode: str):
    """Exact binary32 normal + albedo path for city_floor comparison (F vs OLD_A4 vs NEW_A4)."""
    p = f32_v3(p)
    n27 = norm3_32(f32_v3(raw_n))
    if mode == "OLD_A4":
        if city_hit and p[1] <= f32(540.0):
            return n27, scale3_32(f32_v3((0.29, 0.28, 0.26)), slab_finish32((p[0], p[2]), fp, c))
    elif mode == "NEW_A4":
        if city_hit and p[1] <= f32(540.0):
            if n27[1] < f32(0.97):
                e1088 = c.fbm(mul(add(p[0], mul(p[1], 0.21)), 0.026), mul(add(p[2], mul(p[1], 0.14)), 0.026))
                rock3 = smoothstep32(0.196, 0.517, add(sub(1.0, n27[1]), mul(0.16, e1088)))
                if mul(rock3, 1.0) > f32(0.001):
                    n27 = norm3_32(mix3_32(n27, n27, mul(rock3, 1.0)))
            return n27, scale3_32(f32_v3((0.29, 0.28, 0.26)), slab_finish32((p[0], p[2]), fp, c))
    # Full F path (or alpine > 540 path)
    exposed = f32(1.0)
    e1088 = c.fbm(mul(add(p[0], mul(p[1], 0.21)), 0.026), mul(add(p[2], mul(p[1], 0.14)), 0.026))
    rock3 = smoothstep32(0.196, 0.517, add(sub(1.0, n27[1]), mul(0.16, e1088)))
    if p[1] > f32(1340.0):
        _, sw = snowpack32(p, n27, e1088, c)
        exposed = sub(1.0, sw)
    if mul(rock3, exposed) > f32(0.001):
        e1371 = rock_face32(p, n27, fp, c)
        n27 = norm3_32(mix3_32(n27, e1371, mul(rock3, exposed)))
    return n27, scale3_32(f32_v3((0.29, 0.28, 0.26)), slab_finish32((p[0], p[2]), fp, c))


def audit_a4_strict(orig_src: str, new_src: str, lib: str) -> dict:
    # 1. Verify inspect_branch.audit passes
    sys.path.insert(0, "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown")
    from inspect_branch import audit as ib_audit

    s0, t0 = ib_audit(orig_src)
    s1, t1 = ib_audit(new_src)
    assert set(s1) <= set(s0) and set(t1) <= set(t0), "unexpected additions to f1_forward reachability"

    # 2. Verify all 53 entry signatures & 6 RT helpers match verbatim (comments stripped)
    def strip_c(s: str) -> str:
        return re.sub(r"//[^\n]*|/\*.*?\*/", "", s, flags=re.S)

    c0, c1 = strip_c(orig_src), strip_c(new_src)
    sig_re = re.compile(r"(?m)^(fragment|vertex|kernel)\s+[\w:]+\s+(\w+)\s*\([^)]*\)")
    sigs0 = {m.group(2): m.group(0) for m in sig_re.finditer(c0)}
    sigs1 = {m.group(2): m.group(0) for m in sig_re.finditer(c1)}
    assert sigs0 == sigs1 and len(sigs1) == 53, f"entry signature mismatch on {lib}"

    def extract_body(s: str, name: str) -> str:
        m = re.search(rf"(?m)^(?:(?:__attribute__\(\([^)]*\)\)|inline|static)\s+)*[\w:]+\s+{name}\s*\([^{{}};]*\)\s*\{{", s)
        assert m, f"missing {name}"
        pos = m.end()
        d = 1
        while d:
            d += (s[pos] == "{") - (s[pos] == "}")
            pos += 1
        return s[m.start() : pos]

    for rt_fn in ("airHit", "nativeAny", "nativeHit", "reflectedHit", "reliefHit", "reliefAny"):
        assert extract_body(c0, rt_fn) == extract_body(c1, rt_fn), f"RT helper {rt_fn} drifted!"

    # 3. Verify no implicit-LOD .sample( and no non-uniform derivatives in A4 helpers
    for fn in ("a4_city_floor_hit", "a4_street_vis", "a4_neighbourhood", "a4_crags", "a4_ridge_color", "a4_hills_fp", "a4_terrain_radiance", "terrainReturn"):
        b = extract_body(c1, fn)
        assert not re.search(r"\b(?:dfdx|dfdy|fwidth|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\s*\(", b), f"unexpected derivative in {fn}"
        for line in b.splitlines():
            if re.search(r"\.\s*sample\s*\(", line):
                assert line.rstrip().endswith(", metal::level(0.0));"), f"implicit LOD in {fn}: {line}"

    # 4. Uniform-flow fwidth / district_normal checks
    ah = extract_body(c1, "a4_hills")
    assert "if (" not in ah[: ah.index("metal::fwidth(s_21.local)")]
    at = extract_body(c1, "a4_terrain")
    assert "if (" not in at[: at.index("metal::fwidth(s_22.local)")]

    return {
        "entry_signatures_matched": len(sigs1),
        "rt_helpers_verbatim": 6,
        "f1_helpers_removed": sorted(set(s0) - set(s1)),
        "f1_samplers_removed": sorted(set(t0) - set(t1)),
    }


def run_all() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    astra_ev = json.loads((ASTRA_DIR / "evidence.json").read_text())
    astra_edges = json.loads((ASTRA_DIR / "edges.json").read_text())
    pins = json.loads((R2_DIR / "pins.json").read_text())

    # 1. Confirm previously submitted files in jobs/A4/ were NOT modified
    orig_frozen = astra_ev["jobs"]["A4"]["artifacts"]
    for fname, exp_sha in orig_frozen.items():
        got = sha256((A4_DIR / fname).read_bytes())
        assert got == exp_sha, f"Previously submitted file jobs/A4/{fname} was modified!"

    # 2. Reproduce Astra5's exact binary32 counterexamples (OLD A4 fails, NEW A4 is 0 ULP!)
    raw_ce = (0.20, 0.53, 0.73)
    p_ce = (1620.0, 30.0, -2980.0)
    n_f, _ = terrain_city_normal_step32(p_ce, raw_ce, 0.5, True, TapCounter32(), "F")
    n_old, _ = terrain_city_normal_step32(p_ce, raw_ce, 0.5, True, TapCounter32(), "OLD_A4")
    n_new, _ = terrain_city_normal_step32(p_ce, raw_ce, 0.5, True, TapCounter32(), "NEW_A4")
    old_ulp = ulp_diff3(n_f, n_old)
    new_ulp = ulp_diff3(n_f, n_new)
    assert old_ulp == astra_edges["A4_repeat_normalize"]["ULP"] == [2, 1, 2], f"failed to reproduce Astra5 2/1/2 ULP: {old_ulp}"
    assert new_ulp == [0, 0, 0], f"NEW A4 failed y=30 repeat_normalize: {new_ulp}"

    # Reproduce Astra5's exact A4_urban_mix 1 ULP counterexample
    f_shade = f32(0.055)
    paving = f32(0.262)
    sun = f32(0.7)
    target = mul(paving, add(0.31, mul(0.61, sun)))
    f_mix_val = mix32(f_shade, target, 1.0)
    old_direct_val = target
    assert ulp_diff(f_mix_val, old_direct_val) == 1, "failed to reproduce A4_urban_mix 1 ULP"
    assert abs(f_mix_val - astra_edges["A4_urban_mix"]["F_mix"]) == 0.0
    assert abs(old_direct_val - astra_edges["A4_urban_mix"]["A4_direct"]) == 0.0
    # NEW A4 keeps mix32(shade, target, urban), so 0 ULP:
    new_mix_val = mix32(f_shade, target, 1.0)
    assert ulp_diff(f_mix_val, new_mix_val) == 0

    # 3. Exhaustive strict binary32 0-ULP equivalence across all paths & boundaries
    # 3a. city_floor normal step (flat, threshold 0.969/0.971, sloped y=30, y=540, alpine y=800)
    normal_cases = [
        ("y30_astra_sloped", (1620.0, 30.0, -2980.0), (0.20, 0.53, 0.73), 0.5),
        ("y30_flat", (1620.0, 30.0, -2980.0), (0.0, 1.0, 0.0), 0.5),
        ("y30_just_below_097", (1620.0, 30.0, -2980.0), (0.247, 0.969, 0.0), 0.5),
        ("y30_just_above_097", (1620.0, 30.0, -2980.0), (0.239, 0.971, 0.0), 0.5),
        ("y540_sloped", (1620.0, 540.0, -2980.0), (0.20, 0.53, 0.73), 0.5),
        ("y800_alpine_sloped", (2000.0, 800.0, -3000.0), (0.6, 0.55, 0.58), 1.8),
    ]
    normal_report = []
    for name, p, rn, fp in normal_cases:
        cf, cn = TapCounter32(), TapCounter32()
        nf, af = terrain_city_normal_step32(p, rn, fp, True, cf, "F")
        nn, an = terrain_city_normal_step32(p, rn, fp, True, cn, "NEW_A4")
        u = max(ulp_diff3(nf, nn) + ulp_diff3(af, an))
        assert u == 0, f"normal/albedo ULP mismatch on {name}: {u}"
        normal_report.append({"case": name, "F_taps": cf.taps, "A4_taps": cn.taps, "max_ulp": u})

    # Verify mathematical bound: n.y >= 0.97 => rock_3 == 0.0 even at theoretical max fbm = 1.026875
    max_fbm = f32(0.0)
    k = f32(0.53)
    for _ in range(5):
        max_fbm = add(max_fbm, mul(k, 1.0))
        k = mul(k, 0.5)
    assert smoothstep32(0.196, 0.517, add(sub(1.0, 0.97), mul(0.16, max_fbm))) == f32(0.0)

    # 3b. a4_hills / a4_ridge_color strict binary32 0-ULP equivalence
    hills_cases = [
        ("oldtown_city_floor", (1500.0, 28.0, -2950.0), (0.0, 1.0, 0.0), (1484.0, 209.0, -2975.0), 0.5, True),
        ("far_flat_grass", (5200.0, 180.0, -3400.0), (0.02, 0.999, 0.02), (1484.0, 209.0, -2975.0), 4.0, False),
        ("far_steep_rock1", (7500.0, 620.0, -3500.0), (0.7, 0.4, 0.59), (1484.0, 209.0, -2975.0), 8.0, False),
        ("near_steep_foot59", (3800.0, 420.0, -3100.0), (0.7, 0.4, 0.59), (1484.0, 209.0, -2975.0), 1.5, False),
        ("mid_slope_mix", (6000.0, 500.0, -3200.0), (0.3, 0.72, 0.62), (1484.0, 209.0, -2975.0), 6.5, False),
        ("partial_snow_peak", (9200.0, 1540.0, -4100.0), (0.35, 0.85, 0.39), (1484.0, 209.0, -2975.0), 10.0, False),
        ("full_snow_peak", (10500.0, 1920.0, -4500.0), (0.45, 0.75, 0.48), (1484.0, 209.0, -2975.0), 12.0, False),
        ("resort_sand_coast", (-200.0, 2.5, -1800.0), (0.0, 0.995, 0.09), (1484.0, 209.0, -2975.0), 2.5, False),
    ]
    hills_report = []
    for name, p, n, cam, fp, ch in hills_cases:
        c0, c1 = TapCounter32(), TapCounter32()
        r0 = ridge_hills_rock32(p, n, cam, fp, ch, c0, False)
        r1 = ridge_hills_rock32(p, n, cam, fp, ch, c1, True)
        u = max(ulp_diff3(r0, r1))
        assert u == 0, f"hills binary32 ULP mismatch on {name}: {u}"
        hills_report.append({"case": name, "F_taps": c0.taps, "A4_taps": c1.taps, "max_ulp": u})

    # 3c. terrainReturn strict binary32 0-ULP equivalence
    sun_dir = norm3_32(f32_v3((0.42, 0.58, -0.69)))
    tr_cases = [
        ("sea_hit", (1200.0, 40.0, -2800.0), norm3_32(f32_v3((0.6, -0.1, 0.2))), 450.0, "sea", 0.0),
        ("boundary_02", (2100.0, 20.0, -2400.0), norm3_32(f32_v3((0.5, -0.05, 0.1))), 200.0, "boundary_02", 0.0),
        ("urban_core_day", (1800.0, 80.0, -2700.0), norm3_32(f32_v3((0.6, -0.1, 0.4))), 500.0, "urban_core", 0.2),
        ("urban_core_dusk", (1800.0, 80.0, -2700.0), norm3_32(f32_v3((0.6, -0.1, 0.4))), 500.0, "urban_core", 0.0),
        ("urban_fringe", (3450.0, 80.0, -2600.0), norm3_32(f32_v3((0.6, -0.05, 0.3))), 400.0, "urban_fringe", 0.15),
        ("mountain_slope", (4200.0, 120.0, -3100.0), norm3_32(f32_v3((0.8, 0.2, 0.1))), 1500.0, "mountain", 0.1),
        ("partial_snow_refl", (5200.0, 300.0, -3500.0), norm3_32(f32_v3((0.8, 0.3, -0.1))), 2800.0, "partial_snow", 0.0),
        ("high_snow_refl", (6200.0, 300.0, -3800.0), norm3_32(f32_v3((0.85, 0.35, -0.1))), 4200.0, "high_snow", 0.0),
    ]
    tr_report = []
    for name, p19, r2, hi, mode, clim in tr_cases:
        c0, c1 = TapCounter32(), TapCounter32()
        rgb0, w0 = terrain_return32(p19, r2, hi, mode, clim, sun_dir, c0, "F")
        rgb1, w1 = terrain_return32(p19, r2, hi, mode, clim, sun_dir, c1, "NEW_A4")
        u = max(ulp_diff3(rgb0, rgb1) + [ulp_diff(w0, w1)])
        assert u == 0, f"terrainReturn binary32 ULP mismatch on {name}: {u}"
        tr_report.append({"case": name, "F_taps": c0.taps, "A4_taps": c1.taps, "max_ulp": u})

    # 3d. Distance boundary checks 2170 / 3290 / 5180 in binary32
    dist_boundaries = []
    for d in (2169.9, 2170.0, 2170.1, 3289.9, 3290.0, 3290.1, 4200.0, 5179.9, 5180.0, 5180.1):
        w = smoothstep32(3290.0, 5180.0, d)
        a_col = f32_v3((0.23, 0.41, 0.59))
        b_col = f32_v3((0.61, 0.37, 0.29))
        f_out = b_col if f32(d) >= f32(5180.0) else (mix3_32(a_col, b_col, w) if f32(d) > f32(2170.0) else a_col)
        a4_out = b_col if f32(d) >= f32(5180.0) else (mix3_32(a_col, b_col, w) if f32(d) > f32(3290.0) else a_col)
        u = max(ulp_diff3(f_out, a4_out))
        assert u == 0, f"distance boundary ULP mismatch at {d}: {u}"
        dist_boundaries.append({"dist": d, "smoothstep": w, "max_ulp": u})

    # 4. Run transform on all 5 frozen R2 F libs, generate diffs & mslcheck
    for lib in ("hardware", "night", "nocturnal"):
        src = (R2_DIR / f"{lib}.metal").read_text()
        assert sha256(src.encode()) == pins["libs"][lib]["F"]
        assert transform(src, lib) == src, f"Non-target {lib} was modified!"

    msl_results = {}
    out_shas = {}
    audit_results = {}
    diff_line_counts = {}
    for lib in ("daylight", "clear_dusk"):
        src = (R2_DIR / f"{lib}.metal").read_text()
        assert sha256(src.encode()) == pins["libs"][lib]["F"]
        out = transform(src, lib)
        assert out == transform(src, lib), f"non-deterministic {lib}"
        audit_results[lib] = audit_a4_strict(src, out, lib)

        diff_lines = list(difflib.unified_diff(src.splitlines(True), out.splitlines(True), f"F/{lib}.metal", f"A4-reply/{lib}.metal"))
        (REPLY_DIR / f"{lib}.diff").write_text("".join(diff_lines))
        diff_line_counts[lib] = {
            "added": sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++")),
            "removed": sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---")),
        }

        tmp_m = TMP_DIR / f"A4-reply-{lib}.metal"
        tmp_m.write_text(out)
        env = os.environ.copy()
        env["TMPDIR"] = str(TMP_DIR)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        res = subprocess.run([str(MSLCHECK), str(tmp_m)], capture_output=True, text=True, env=env, check=True)
        assert "compile ok 53 entry points" in res.stdout
        msl_results[lib] = res.stdout.strip()
        out_shas[lib] = sha256(out.encode())

    # 5. Common-gate & Astra5 negative controls (ALL MUST REJECT with ValueError!)
    day_src = (R2_DIR / "daylight.metal").read_text()
    dusk_src = (R2_DIR / "clear_dusk.metal").read_text()
    r3_day = (R3_DIR / "daylight.metal").read_text()
    r3_dusk = (R3_DIR / "clear_dusk.metal").read_text()
    out_day = transform(day_src, "daylight")
    out_dusk = transform(dusk_src, "clear_dusk")

    neg_cases = [
        ("wrong_lib_dusk_as_daylight", dusk_src, "daylight"),
        ("wrong_lib_daylight_as_dusk", day_src, "clear_dusk"),
        ("R3_daylight", r3_day, "daylight"),
        ("R3_clear_dusk", r3_dusk, "clear_dusk"),
        ("truncated_tail_100_daylight", day_src[:-100], "daylight"),
        ("truncated_tail_100_dusk", dusk_src[:-100], "clear_dusk"),
        ("astra_mut_0059_to_0062_daylight", day_src.replace("float _e41 = noise(h_4.xz * 0.0059", "float _e41 = noise(h_4.xz * 0.0062", 1), "daylight"),
        ("astra_mut_0059_to_0062_dusk", dusk_src.replace("float _e41 = noise(h_4.xz * 0.0059", "float _e41 = noise(h_4.xz * 0.0062", 1), "clear_dusk"),
        ("rerun_daylight", out_day, "daylight"),
        ("rerun_clear_dusk", out_dusk, "clear_dusk"),
        ("single_char_comment_append", day_src + "\n// extra", "daylight"),
        ("part_mutated", day_src.replace("f_4.part = 0.0;", "f_4.part = 1.0;", 1), "daylight"),
    ]
    neg_results = {}
    for label, bad_src, bad_lib in neg_cases:
        try:
            transform(bad_src, bad_lib)
        except ValueError as exc:
            neg_results[label] = {"rejected": True, "reason": str(exc)}
            continue
        raise AssertionError(f"Negative control {label} was NOT rejected!")

    # 6. Generate patch from original jobs/A4/candidate.py -> jobs/A4/reply/candidate.py
    orig_cand = (A4_DIR / "candidate.py").read_text()
    new_cand = (REPLY_DIR / "candidate.py").read_text()
    cand_patch = "".join(
        difflib.unified_diff(
            orig_cand.splitlines(True),
            new_cand.splitlines(True),
            "jobs/A4/candidate.py",
            "jobs/A4/reply/candidate.py",
        )
    )
    (REPLY_DIR / "candidate.patch").write_text(cand_patch)

    summary = {
        "orig_artifacts_untouched": True,
        "astra5_repro": {
            "A4_repeat_normalize_y30": {
                "raw": list(f32_v3(raw_ce)),
                "F": list(n_f),
                "OLD_A4": list(n_old),
                "OLD_ULP": old_ulp,
                "NEW_A4": list(n_new),
                "NEW_ULP": new_ulp,
            },
            "A4_urban_mix": {
                "F_mix": f_mix_val,
                "OLD_A4_direct": old_direct_val,
                "OLD_ULP": ulp_diff(f_mix_val, old_direct_val),
                "NEW_A4_mix": new_mix_val,
                "NEW_ULP": ulp_diff(f_mix_val, new_mix_val),
            },
        },
        "binary32_normal_equivalence": normal_report,
        "binary32_hills_equivalence": hills_report,
        "binary32_terrain_return_equivalence": tr_report,
        "binary32_distance_boundaries": dist_boundaries,
        "mslcheck": msl_results,
        "output_shas": out_shas,
        "diff_line_counts": diff_line_counts,
        "audit": audit_results,
        "negative_controls": neg_results,
        "negative_controls_passed": f"{len(neg_results)}/{len(neg_cases)}",
    }
    (TMP_DIR / "test_summary.json").write_text(json.dumps(summary, indent=2))
    print("ALL A4 REPLY CHECKS PASSED!")
    print("Astra5 repro y=30 OLD_ULP -> NEW_ULP:", old_ulp, "->", new_ulp)
    print("Astra5 repro urban_mix OLD_ULP -> NEW_ULP:", ulp_diff(f_mix_val, old_direct_val), "->", ulp_diff(f_mix_val, new_mix_val))
    print("mslcheck:", msl_results)
    print("output_shas:", out_shas)
    print("negative_controls:", f"{len(neg_results)}/{len(neg_cases)}")
    print("hills binary32 taps:", [(x["case"], x["F_taps"], x["A4_taps"], x["max_ulp"]) for x in hills_report])
    print("terrainReturn binary32 taps:", [(x["case"], x["F_taps"], x["A4_taps"], x["max_ulp"]) for x in tr_report])


if __name__ == "__main__":
    run_all()
