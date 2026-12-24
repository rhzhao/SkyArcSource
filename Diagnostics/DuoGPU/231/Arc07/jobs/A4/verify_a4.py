#!/usr/bin/env python3
"""
Arc07 231 · A4 Standalone Offline CPU Verification Script
Verifies:
  1. Frozen F (B=f230 vs 227/R2) SHA-256 and S12/S13 historical archive anchors.
  2. S13 (228 A4) binary32 blocker reproduction (2/1/2 ULP normalize & 1 ULP mix) and reply fixes.
  3. C1 E4(2) wall_finish zero-weight skip-read:
     - Strict IEEE-754 binary32 0-ULP equivalence (incl. 27 raw paint.w cases & signed-zero audit)
     - Reproducible fast-math constant-folding / FMA 1-ULP counterexample & 8-bit pixel flip
     - smoothstep(0.23, 0.98, x) early-zero band (1,086 vs 1,087 ULP before 0.98)
     - Non-finite +Inf footprint NaN-suppression boundary
     - Intra-wall raw paint.w (40.0 vs 39.999996) 5.15x threshold divergence & D1 census
  4. Untried non-wall on-demand lighting candidates (U1..U4) + invalid-skip negative controls.

Pure Python 3 stdlib, CPU-only, read-only outside D/jobs/A4.
"""

from __future__ import annotations

import collections
import csv
import hashlib
import json
import math
import pathlib
import random
import re
import struct
import sys
from fractions import Fraction

# Paths (read-only inputs, output only in D/jobs/A4)
D_A4 = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A4")
B_ROOT = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230")
B_F = B_ROOT / "graphics/src/apple/bench219/F"
R2_F = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
O_JOBS = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs")
O_D1 = O_JOBS / "D1"


# ---------------------------------------------------------------------------
# Exact IEEE-754 binary32 & single-rounding FMA primitives
# ---------------------------------------------------------------------------
def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(x)))[0]


def f32_bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", f32(x)))[0]


def bits_f32(u: int) -> float:
    return struct.unpack("<f", struct.pack("<I", u & 0xFFFFFFFF))[0]


def next_f32(x: float, step: int) -> float:
    u = f32_bits(x)
    if (u & 0x7FFFFFFF) == 0:
        return bits_f32(step if step >= 0 else (0x80000000 | (-step)))
    if (u >> 31) == 0:
        return bits_f32(u + step)
    return bits_f32(u - step)


def ulp_diff(a: float, b: float) -> int:
    if math.isnan(a) or math.isnan(b):
        return 0x7FFFFFFF
    ua, ub = f32_bits(a), f32_bits(b)
    if (ua & 0x7FFFFFFF) == 0 and (ub & 0x7FFFFFFF) == 0:
        return 0
    if (ua >> 31) != (ub >> 31):
        return (ua & 0x7FFFFFFF) + (ub & 0x7FFFFFFF)
    return abs(ua - ub)


def fma32(a: float, b: float, c: float) -> float:
    """Exact single-rounding IEEE-754 binary32 FMA (round-to-nearest-even)."""
    fa, fb, fc = f32(a), f32(b), f32(c)
    if not (math.isfinite(fa) and math.isfinite(fb) and math.isfinite(fc)):
        return f32(fa * fb + fc)
    exact = Fraction(fa) * Fraction(fb) + Fraction(fc)
    if exact == 0:
        pa = math.copysign(1.0, fa) * math.copysign(1.0, fb)
        pc = math.copysign(1.0, fc)
        if pa < 0 and pc < 0 and (fa == 0.0 or fb == 0.0) and fc == 0.0:
            return -0.0
        return 0.0
    sign = -1.0 if exact < 0 else 1.0
    val = abs(exact)
    num, den = val.numerator, val.denominator
    e = num.bit_length() - den.bit_length()
    if (num << max(0, -e)) < (den << max(0, e)):
        e -= 1
    if e < -126:
        q, r = divmod(num << 149, den)
        if 2 * r > den or (2 * r == den and (q & 1)):
            q += 1
        return math.copysign(bits_f32(q), sign)
    shift = e - 23
    if shift >= 0:
        q, r = divmod(num, den << shift)
        den_s = den << shift
    else:
        q, r = divmod(num << (-shift), den)
        den_s = den
    if 2 * r > den_s or (2 * r == den_s and (q & 1)):
        q += 1
        if q == (1 << 24):
            q >>= 1
            e += 1
    if e > 127:
        return math.copysign(float("inf"), sign)
    bits = ((e + 127) << 23) | (q & 0x7FFFFF)
    return math.copysign(bits_f32(bits), sign)


def sat32(x: float) -> float:
    x = f32(x)
    if math.isnan(x):
        return x
    return f32(min(f32(1.0), max(f32(0.0), x)))


def smoothstep32(e0: float, e1: float, x: float, use_fma: bool = False) -> float:
    e0, e1, x = f32(e0), f32(e1), f32(x)
    span = f32(e1 - e0)
    if use_fma:
        inv = f32(f32(1.0) / span)
        t = sat32(fma32(x, inv, f32(-e0 * inv)))
        return f32(f32(t * t) * fma32(f32(-2.0), t, f32(3.0)))
    t = sat32(f32(f32(x - e0) / span))
    return f32(f32(t * t) * f32(f32(3.0) - f32(f32(2.0) * t)))


def mix32(a: float, b: float, t: float) -> float:
    a, b, t = f32(a), f32(b), f32(t)
    return f32(a + f32(f32(b - a) * t))


def fract32(x: float) -> float:
    x = f32(x)
    return f32(x - f32(math.floor(x)))


def curb_line32(distance: float, half_width: float, pixel: float) -> float:
    distance, half_width, pixel = f32(distance), f32(half_width), f32(pixel)
    radius = f32(max(f32(0.012), f32(pixel * f32(0.5))))
    e14 = sat32(f32(half_width / radius))
    s = smoothstep32(f32(half_width - radius), f32(half_width + radius), f32(abs(distance)))
    return f32(f32(f32(1.0) - s) * e14)


def tonemap_ch32(c: float) -> float:
    x = f32(max(f32(0.0), f32(f32(c) * f32(1.02))))
    num = f32(x * f32(f32(f32(2.51) * x) + f32(0.03)))
    den = f32(f32(x * f32(f32(f32(2.43) * x) + f32(0.59))) + f32(0.14))
    return sat32(f32(num / den))


def srgb_u8(v: float) -> int:
    s = 12.92 * v if v <= 0.0031308 else 1.055 * (v ** (1.0 / 2.4)) - 0.055
    return int(math.floor(max(0.0, min(1.0, s)) * 255.0 + 0.5))


def lin_u8(v: float) -> int:
    return int(math.floor(max(0.0, min(1.0, v)) * 255.0 + 0.5))


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# 1. Verify Frozen F Hashes, Anchors & S12/S13 Archives
# ---------------------------------------------------------------------------
def verify_hashes_and_anchors() -> dict:
    libs = ["daylight.metal", "clear_dusk.metal", "hardware.metal", "nocturnal.metal", "night.metal"]
    lib_checks = {}
    for name in libs:
        hb = sha256_file(B_F / name)
        hr = sha256_file(R2_F / name)
        assert hb == hr, f"Mismatch between B and R2 for {name}"
        lib_checks[name] = {"sha256": hb, "matches_r2": True}

    day_lines = (B_F / "daylight.metal").read_text().splitlines()
    cd_lines = (B_F / "clear_dusk.metal").read_text().splitlines()
    assert len(day_lines) == len(cd_lines) == 10789

    # Check exact anchors in both daylight and clear_dusk
    anchors = {}
    for label, text_lines in [("daylight", day_lines), ("clear_dusk", cd_lines)]:
        src = "\n".join(text_lines)
        wf_calls = [i + 1 for i, l in enumerate(text_lines) if re.search(r"\bwall_finish\s*\(", l)]
        noise_def = [i + 1 for i, l in enumerate(text_lines) if l.startswith("float noise(")]
        assert wf_calls == [3109, 5018, 6296], f"{label} wall_finish lines drifted: {wf_calls}"
        assert "metal::level(0.0)" in "\n".join(text_lines[noise_def[0] - 1 : noise_def[0] + 10])
        assert "metal::float4 _e14 = landscape(_e13," in text_lines[10743]
        assert "float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp_7 / _e259);" in text_lines[3170]
        assert "float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078)," in text_lines[3175]
        assert "float _e290 = noise(q_18 * 11.0," in text_lines[3176]
        assert "town_sun(p_72, dist_16," in text_lines[5151]
        assert "building_eclipse(p_72," in text_lines[5165]
        assert "float light_5 = _e90 ? 1.0 : ((0.9 + (0.1 * _e226)) * _e231);" in text_lines[5173]
        anchors[label] = {
            "wall_finish_def_and_callers": wf_calls,
            "wall_finish_clarity_line": 3171,
            "wall_finish_e287_line": 3176,
            "wall_finish_e290_line": 3177,
            "f1_landscape_town_sun_line": 5152,
            "f1_landscape_eclipse_line": 5166,
            "f1_landscape_light5_lines": [5172, 5173, 5174],
            "facade_clip_fs_line": 10713,
            "noise_explicit_level0": True,
        }

    # Check CompileOptions::new() in frozen host pipeline.rs (default fastMathEnabled = true)
    pipe_rs = (B_ROOT / "graphics/src/apple/pipeline.rs").read_text().splitlines()
    assert "let opt = CompileOptions::new();" in pipe_rs[285], "pipeline.rs:286 anchor drifted"
    has_fast_math_false = any("set_fast_math_enabled(false)" in l for l in pipe_rs)
    assert not has_fast_math_false

    # Verify S12 & S13 archive scripts exist and record SHA-256
    archive_files = {
        "S12_C1_v1_candidate": O_JOBS / "C1/candidate.py",
        "S12_C1_reply_candidate": O_JOBS / "C1/reply/candidate.py",
        "S13_A4_v1_candidate": O_JOBS / "A4/candidate.py",
        "S13_A4_reply_candidate": O_JOBS / "A4/reply/candidate.py",
        "A2_228_candidate": O_JOBS / "A2/candidate.py",
    }
    archive_hashes = {k: sha256_file(p) for k, p in archive_files.items()}

    return {
        "libraries": lib_checks,
        "anchors": anchors,
        "pipeline_default_compile_options_line": 286,
        "pipeline_fast_math_disabled": has_fast_math_false,
        "archive_hashes": archive_hashes,
    }


# ---------------------------------------------------------------------------
# 2. S13 Spot-Check Reproduction (228 A4 v1 blockers vs reply fixes)
# ---------------------------------------------------------------------------
def verify_s13_spotcheck() -> dict:
    # Blocker 1: low-altitude sloped city_floor (y=30) missing 2nd normalize -> [2, 1, 2] ULP
    def norm3_rsqrt(v):
        x, y, z = f32(v[0]), f32(v[1]), f32(v[2])
        d = f32(f32(f32(x * x) + f32(y * y)) + f32(z * z))
        inv = f32(f32(1.0) / f32(math.sqrt(d)))
        return [f32(x * inv), f32(y * inv), f32(z * inv)]

    raw = [f32(0.20), f32(0.53), f32(0.73)]
    n1 = norm3_rsqrt(raw)
    n2 = norm3_rsqrt(n1)
    ulps_v1 = [ulp_diff(a, b) for a, b in zip(n1, n2)]
    assert ulps_v1 == [2, 1, 2], f"Expected [2,1,2] ULP, got {ulps_v1}"

    # Verify flat proof zone n.y >= 0.97: 5-octave fbm max with RG8Unorm <= 1.0
    fbm_max = f32(0.0)
    k = f32(0.53)
    for _ in range(5):
        fbm_max = f32(fbm_max + k)
        k = f32(k * f32(0.5))
    rock_arg_max_at_097 = f32(f32(f32(1.0) - f32(0.97)) + f32(f32(0.16) * fbm_max))
    assert rock_arg_max_at_097 < f32(0.196)

    # Blocker 2: mix(shade, target, 1.0) vs direct target -> 1 ULP
    shade = f32(0.055)
    paving = f32(0.262)
    sun = f32(0.7)
    target = f32(paving * f32(f32(0.31) + f32(f32(0.61) * sun)))
    f_mix = mix32(shade, target, f32(1.0))
    ulp_mix = ulp_diff(f_mix, target)
    assert ulp_mix == 1, f"Expected 1 ULP for mix(...,1.0), got {ulp_mix}"

    return {
        "blocker1_sloped_city_floor_ulp": ulps_v1,
        "reply_flat_fbm_max": fbm_max,
        "reply_rock_arg_max_at_ny_097": rock_arg_max_at_097,
        "reply_rock_thresh": f32(0.196),
        "blocker2_mix_endpoint_ulp": ulp_mix,
        "blocker2_f_mix": f_mix,
        "blocker2_direct": target,
    }


# ---------------------------------------------------------------------------
# 3. C1 E4(2) wall_finish Exact Model & Counterexample Suite
# ---------------------------------------------------------------------------
def hash_noise(x: float, y: float) -> float:
    """Deterministic RG8Unorm-quantized mock noise in [0, 1]."""
    ix = int(math.floor(f32(x) * 17.0)) & 0xFFFF
    iy = int(math.floor(f32(y) * 31.0)) & 0xFFFF
    h = ((ix * 73856093) ^ (iy * 19349663)) & 0xFF
    return f32(h / 255.0)


def wall_finish_ref(
    k_2: float,
    colour: tuple[float, float, float],
    p: tuple[float, float, float],
    n: tuple[float, float, float],
    fp_7: float,
    mode: str = "F_strict",
    e287_override: float | None = None,
) -> tuple[tuple[float, float, float], str, float, float]:
    """
    Exact binary32 model of daylight.metal:3109-3180.
    mode:
      - 'F_strict': original F, strict binary32 (no FMA)
      - 'E4_strict': C1 E4(2), strict binary32 (no FMA)
      - 'F_fma': original F with FMA contraction (no constant folding across runtime t1)
      - 'E4_fold_fma': C1 E4(2) with Metal fast-math constant-folded fma(0.12, e287, 0.94)
    """
    k_2 = f32(k_2)
    fp_7 = f32(fp_7)
    col = tuple(f32(c) for c in colour)
    p = tuple(f32(v) for v in p)
    n = tuple(f32(v) for v in n)

    span_x, span_y = f32(1.44), f32(0.68)
    horizontal = p[2] if abs(n[0]) > abs(n[2]) else p[0]
    q_x, q_y = (p[0], p[2]) if abs(n[1]) > f32(0.71) else (horizontal, p[1])

    if k_2 == f32(43.0) or k_2 == f32(44.0):
        wx, wy = (q_y, q_x) if k_2 == f32(44.0) else (q_x, q_y)
        sp = f32(0.208) if k_2 == f32(44.0) else f32(0.169)
        row = f32(wx / sp)
        off = f32(abs(f32(fract32(row) - f32(0.5))))
        fade = f32(f32(1.0) - smoothstep32(f32(0.17), f32(0.87), f32(fp_7 / sp)))
        gap = smoothstep32(f32(0.405), f32(0.495), off)
        bevel = f32(f32(1.0) - smoothstep32(f32(0.013), f32(0.061), f32(abs(f32(off - f32(0.376))))))
        fibre = f32(hash_noise(f32(wx * f32(45.0)), f32(wy * f32(1.73))) - f32(0.5))
        board = f32(hash_noise(f32(f32(math.floor(row)) * f32(7.1)), f32(wy * f32(0.2))) - f32(0.5))
        wear = f32(hash_noise(f32(wx * f32(0.94)), f32(wy * f32(0.27))) - f32(0.5))
        inner = f32(f32(f32(f32(f32(0.15) * board) - f32(f32(0.36) * gap)) + f32(f32(0.124) * bevel)) + f32(f32(0.13) * fibre))
        scale = f32(f32(f32(1.0) + f32(f32(0.094) * wear)) + f32(fade * inner))
        return tuple(f32(c * scale) for c in col), "wood", sp, fade

    if k_2 == f32(45.0):
        lat = (p[2] if abs(n[0]) > f32(0.001) else p[0]) if abs(n[1]) > f32(0.999) else horizontal
        rib = f32(abs(f32(fract32(f32(lat / f32(0.515))) - f32(0.5))))
        fold = f32(f32(1.0) - smoothstep32(f32(0.01), f32(0.054), rib))
        gleam = f32(f32(1.0) - smoothstep32(f32(0.01), f32(0.044), f32(abs(f32(rib - f32(0.057))))))
        e136 = hash_noise(f32(p[0] * f32(0.13)), f32(p[2] * f32(0.13)))
        e143 = hash_noise(f32(math.floor(f32(p[1] * f32(0.27)))), f32(0.32))
        e160 = hash_noise(f32(p[0] * f32(0.4)), f32(p[2] * f32(0.4)))
        t = f32(f32(0.24) + f32(f32(0.38) * e143))
        pat = (mix32(col[0], f32(0.135), t), mix32(col[1], f32(0.147), t), mix32(col[2], f32(0.143), t))
        w = f32(f32(1.0) - smoothstep32(f32(0.04), f32(0.275), fp_7))
        sc = f32(f32(f32(f32(0.79) + f32(f32(0.21) * e136)) + f32(f32(0.14) * e160)) + f32(f32(f32(f32(0.28) * gleam) - f32(f32(0.52) * fold)) * w))
        return tuple(f32(v * sc) for v in pat), "metal_45", f32(0.515), w

    if k_2 == f32(42.0):
        fins = f32(f32(math.cos(f32(q_y * f32(29.4)))) * f32(f32(1.0) - smoothstep32(f32(0.04), f32(0.21), fp_7)))
        sc = f32(f32(0.78) + f32(f32(0.46) * fins))
        return tuple(f32(c * sc) for c in col), "fins_42", f32(0.0), f32(0.0)

    branch = "masonry_default"
    if k_2 == f32(39.0):
        span_x, span_y = f32(2.7), f32(1.65)
        branch = "masonry_39"
    if k_2 == f32(40.0):
        span_x, span_y = f32(0.356), f32(0.132)
        branch = "masonry_40"
    if k_2 == f32(41.0):
        span_x, span_y = f32(0.84), f32(1.21)
        branch = "masonry_41"
    if k_2 == f32(38.0):
        branch = "masonry_38"

    y_5 = f32(q_y / span_y)
    if k_2 == f32(38.0) or k_2 == f32(40.0):
        stagger = f32(f32(f32(0.5) * fract32(f32(f32(math.floor(y_5)) * f32(0.5)))) * f32(2.0))
    else:
        stagger = f32(0.0)
    cell_x = f32(f32(q_x / span_x) + stagger)
    cell_y = y_5
    loc_x = f32(abs(f32(fract32(cell_x) - f32(0.5))))
    loc_y = f32(abs(f32(fract32(cell_y) - f32(0.5))))
    seam_1 = f32(min(f32(f32(f32(0.5) - loc_x) * span_x), f32(f32(f32(0.5) - loc_y) * span_y)))
    clarity = f32(f32(1.0) - smoothstep32(f32(0.23), f32(0.98), f32(fp_7 / span_y)))
    e287 = f32(e287_override) if e287_override is not None else hash_noise(f32(horizontal * f32(1.31)), f32(q_y * f32(0.078)))

    if mode in ("E4_strict", "E4_fold_fma") and clarity <= f32(0.0):
        if mode == "E4_strict":
            sc = f32(f32(1.0) + f32(f32(0.12) * f32(e287 - f32(0.5))))
        else:
            # Fast-math algebraic constant folding: 1.0 + 0.12*(e287 - 0.5) -> fma(0.12, e287, 0.94)
            c94 = f32(f32(1.0) - f32(f32(0.12) * f32(0.5)))
            sc = fma32(f32(0.12), e287, c94)
        return tuple(f32(c * sc) for c in col), branch, span_y, clarity

    e269 = curb_line32(seam_1, f32(0.008) if k_2 == f32(40.0) else f32(0.019), fp_7)
    joint_2 = f32(e269 * clarity)
    e275 = hash_noise(f32(f32(math.floor(cell_x)) + f32(0.23)), f32(f32(math.floor(cell_y)) + f32(0.23)))
    lime = f32(0.44) if k_2 == f32(40.0) else f32(-0.39)
    e290 = hash_noise(f32(q_x * f32(11.0)), f32(q_y * f32(11.0)))
    if mode in ("F_strict", "E4_strict"):
        t_c = f32(f32(f32(f32(0.31) * f32(e275 - f32(0.5))) + f32(f32(0.084) * f32(e290 - f32(0.5)))) * clarity)
        var2 = f32(f32(f32(1.0) + t_c) + f32(f32(0.12) * f32(e287 - f32(0.5))))
        sc = f32(var2 + f32(lime * joint_2))
    else:
        # F_fma: runtime t1 blocks folding 1.0 with -0.06
        inner = fma32(f32(0.084), f32(e290 - f32(0.5)), f32(f32(0.31) * f32(e275 - f32(0.5))))
        t1 = fma32(inner, clarity, f32(1.0))
        var2 = fma32(f32(0.12), f32(e287 - f32(0.5)), t1)
        sc = fma32(lime, joint_2, var2)
    return tuple(f32(c * sc) for c in col), branch, span_y, clarity


def verify_e4_suite() -> dict:
    # T1: Strict IEEE-754 binary32 across 27 raw paint.w values x 12 footprints x 3 colour sign cases
    base_tags = [38, 39, 40, 41, 42, 43, 44, 45, 64]
    raw_27 = []
    for tag in base_tags:
        t = f32(float(tag))
        for delta in (-1, 0, 1):
            raw_w = next_f32(t, delta)
            # f1_forward maps material_1 == 64.0 (rint(raw_w)==64) -> 39.0
            mat1 = f32(round(raw_w))  # round-to-nearest-even matches rint
            k_in = f32(39.0) if mat1 == f32(64.0) else raw_w
            raw_27.append((tag, delta, raw_w, k_in))

    fps = [0.01, 0.05, 0.12935, 0.12936, 0.25, 0.50, 0.6663, 0.6665, 1.1857, 1.1860, 1.6169, 1.6175, 3.0]
    colours = [(0.641, 0.412, 0.289), (0.0, -0.0, 0.5), (1.0, 0.0, 0.25)]
    strict_checked = 0
    strict_mismatches = 0
    signed_zero_mismatches = 0
    branch_records_27 = []
    for tag, delta, raw_w, k_in in raw_27:
        out_f0, br_f, sy_f, cl_f = wall_finish_ref(k_in, colours[0], (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "F_strict")
        out_e0, br_e, sy_e, cl_e = wall_finish_ref(k_in, colours[0], (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "E4_strict")
        assert br_f == br_e and sy_f == sy_e
        branch_records_27.append({
            "tag": tag, "ulp_delta": delta, "raw_w": raw_w, "k_in": k_in,
            "branch": br_f, "span_y": sy_f, "clarity_at_fp030": cl_f,
        })
        for fp in fps:
            for col in colours:
                rf, _, _, _ = wall_finish_ref(k_in, col, (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), fp, "F_strict")
                re4, _, _, _ = wall_finish_ref(k_in, col, (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), fp, "E4_strict")
                strict_checked += 1
                if any(f32_bits(a) != f32_bits(b) for a, b in zip(rf, re4)):
                    strict_mismatches += 1
                if col[1] == -0.0 and f32_bits(rf[1]) != f32_bits(re4[1]):
                    signed_zero_mismatches += 1

    assert strict_mismatches == 0 and signed_zero_mismatches == 0

    # T2: Fast-math constant folding / FMA counterexample (CE-E4-1)
    rg8_fold_vs_fma = []
    rg8_strict_vs_fma = []
    for k in range(256):
        e = f32(k / 255.0)
        v_s = f32(f32(1.0) + f32(f32(0.12) * f32(e - f32(0.5))))
        v_fma = fma32(f32(0.12), f32(e - f32(0.5)), f32(1.0))
        v_fold = fma32(f32(0.12), e, f32(0.94))
        if ulp_diff(v_fma, v_fold) > 0:
            rg8_fold_vs_fma.append((k, e, v_fma, v_fold, ulp_diff(v_fma, v_fold)))
        if ulp_diff(v_s, v_fma) > 0:
            rg8_strict_vs_fma.append((k, e, v_s, v_fma, ulp_diff(v_s, v_fma)))

    rng = random.Random(23104)
    filt_diff_fold = 0
    filt_n = 10000
    for _ in range(filt_n):
        e = f32(rng.random())
        v_fma = fma32(f32(0.12), f32(e - f32(0.5)), f32(1.0))
        v_fold = fma32(f32(0.12), e, f32(0.94))
        if ulp_diff(v_fma, v_fold) > 0:
            filt_diff_fold += 1

    # Concrete end-to-end 8-bit sRGB and linear pixel flips via tonemap()
    e_ce = f32(3.0 / 255.0)
    rf_ce, _, _, cl_ce = wall_finish_ref(40.0, (0.641, 0.412, 0.289), (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "F_fma", e287_override=e_ce)
    re_ce, _, _, _ = wall_finish_ref(40.0, (0.641, 0.412, 0.289), (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "E4_fold_fma", e287_override=e_ce)
    assert cl_ce == 0.0 and ulp_diff(rf_ce[0], re_ce[0]) == 1
    rad_gain_srgb = f32(1.059)
    tm_f = tonemap_ch32(f32(rf_ce[0] * rad_gain_srgb))
    tm_e = tonemap_ch32(f32(re_ce[0] * rad_gain_srgb))
    u8_srgb_f, u8_srgb_e = srgb_u8(tm_f), srgb_u8(tm_e)
    assert u8_srgb_f == 218 and u8_srgb_e == 217

    # Also find a concrete linear-8-bit flip across realistic brick albedos & gains
    lin_flip = None
    for ci in range(200, 800):
        c_try = f32(ci / 1000.0)
        wf = f32(c_try * fma32(f32(0.12), f32(e_ce - f32(0.5)), f32(1.0)))
        we = f32(c_try * fma32(f32(0.12), e_ce, f32(0.94)))
        if wf == we:
            continue
        for ri in range(400, 2000):
            r_try = f32(ri / 1000.0)
            tf = tonemap_ch32(f32(wf * r_try))
            te = tonemap_ch32(f32(we * r_try))
            lf, le = lin_u8(tf), lin_u8(te)
            if lf != le:
                lin_flip = {
                    "albedo": c_try, "rad_gain": r_try,
                    "tm_F": tf, "tm_E4": te, "lin_u8_F": lf, "lin_u8_E4": le,
                }
                break
        if lin_flip:
            break

    # T3: smoothstep(0.23, 0.98, x) early-zero band (CE-E4-2)
    u98 = f32_bits(f32(0.98))
    first_z_strict = next(u for u in range(u98 - 2000, u98 + 1) if f32(f32(1.0) - smoothstep32(0.23, 0.98, bits_f32(u), False)) == 0.0)
    first_z_fma = next(u for u in range(u98 - 2000, u98 + 1) if f32(f32(1.0) - smoothstep32(0.23, 0.98, bits_f32(u), True)) == 0.0)
    x_dis = bits_f32(first_z_fma)
    c_dis_strict = f32(f32(1.0) - smoothstep32(0.23, 0.98, x_dis, False))
    c_dis_fma = f32(f32(1.0) - smoothstep32(0.23, 0.98, x_dis, True))
    assert c_dis_strict > 0.0 and c_dis_fma == 0.0

    # T4: Non-finite +Inf footprint NaN suppression (CE-E4-3)
    rf_inf, _, _, cl_inf = wall_finish_ref(40.0, (0.5, 0.5, 0.5), (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), float("inf"), "F_strict")
    re_inf, _, _, _ = wall_finish_ref(40.0, (0.5, 0.5, 0.5), (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), float("inf"), "E4_strict")
    assert cl_inf == 0.0 and math.isnan(rf_inf[0]) and math.isfinite(re_inf[0])

    # T5: Intra-wall raw paint.w divergence (CE-E4-5: 40.0 vs 39.999996 & 43.0 vs 42.999996)
    _, br40, sy40, cl40 = wall_finish_ref(f32(40.0), colours[0], (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "F_strict")
    _, br40m, sy40m, cl40m = wall_finish_ref(next_f32(40.0, -1), colours[0], (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "F_strict")
    _, br43, _, _ = wall_finish_ref(f32(43.0), colours[0], (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "F_strict")
    _, br43m, sy43m, cl43m = wall_finish_ref(next_f32(43.0, -1), colours[0], (1015.3, 18.7, -2867.4), (1.0, 0.0, 0.0), 0.30, "F_strict")
    assert cl40 == 0.0 and cl40m > 0.0 and br43 == "wood" and br43m == "masonry_default"

    return {
        "T1_strict_binary32_cases": strict_checked,
        "T1_strict_mismatches": strict_mismatches,
        "T1_signed_zero_mismatches": signed_zero_mismatches,
        "T1_raw_27_summary_count": len(branch_records_27),
        "T2_rg8_fold_vs_fma_diffs": len(rg8_fold_vs_fma),
        "T2_rg8_strict_vs_fma_diffs": len(rg8_strict_vs_fma),
        "T2_rg8_fold_examples": [
            {"k": k, "e287": e, "v_fma_hex": hex(f32_bits(a)), "v_fold_hex": hex(f32_bits(b)), "ulp": u}
            for k, e, a, b, u in rg8_fold_vs_fma[:5]
        ],
        "T2_filtered_10k_fold_diffs": filt_diff_fold,
        "T2_srgb_pixel_flip": {
            "e287": e_ce, "albedo": f32(0.641), "rad_gain": rad_gain_srgb,
            "wall_F": rf_ce[0], "wall_E4": re_ce[0],
            "tm_F": tm_f, "tm_E4": tm_e,
            "srgb_u8_F": u8_srgb_f, "srgb_u8_E4": u8_srgb_e,
        },
        "T2_linear_pixel_flip": lin_flip,
        "T3_smoothstep_early_zero": {
            "strict_ulps_before_098": u98 - first_z_strict,
            "strict_first_zero_x": bits_f32(first_z_strict),
            "fma_ulps_before_098": u98 - first_z_fma,
            "fma_first_zero_x": x_dis,
            "disagreement_x_hex": hex(first_z_fma),
            "strict_clarity_at_x": c_dis_strict,
            "fma_clarity_at_x": c_dis_fma,
        },
        "T4_inf_footprint": {
            "clarity": cl_inf,
            "F_is_nan": math.isnan(rf_inf[0]),
            "E4_is_finite": math.isfinite(re_inf[0]),
            "E4_val": re_inf[0],
        },
        "T5_intra_wall_divergence": {
            "k40_span_y": sy40, "k40_clarity_fp030": cl40, "k40_zero_fp_thresh": f32(f32(0.98) * sy40),
            "k39_999996_span_y": sy40m, "k39_999996_clarity_fp030": cl40m, "k39_999996_zero_fp_thresh": f32(f32(0.98) * sy40m),
            "span_ratio": round(sy40m / sy40, 3),
            "k43_branch": br43, "k42_999996_branch": br43m, "k42_999996_clarity_fp030": cl43m,
        },
    }


# ---------------------------------------------------------------------------
# 4. Static D1 Census & Non-Wall On-Demand Lighting Verification (U1..U4 + Negatives)
# ---------------------------------------------------------------------------
def verify_non_wall_lighting() -> dict:
    # Exact static triangle counts from D1/materials.csv (8,366,240 total across 22 pages)
    by_mat = collections.Counter()
    with (O_D1 / "materials.csv").open() as f:
        for r in csv.DictReader(f):
            by_mat[int(r["material"])] += int(r["triangles"])
    total_tris = sum(by_mat.values())
    assert total_tris == 8366240

    # Frame 325 interior sample counts from D1/reply/samples.csv (unoccluded CPU projection, not pixel area)
    f325 = collections.defaultdict(lambda: [0, 0])
    with (O_D1 / "reply/samples.csv").open() as f:
        for r in csv.DictReader(f):
            m = int(r["material"])
            f325[m][0] += int(r["interior_samples"])
            f325[m][1] += int(r["interior_samples"]) - int(r["identical_input"])

    census = {
        "static_total_tris": total_tris,
        "mat_0_tris": by_mat[0],
        "mat_33_tris": by_mat[33],
        "mat_33_34_35_tris": sum(by_mat[m] for m in (33, 34, 35)),
        "mat_40_tris": by_mat[40],
        "wall_masonry_38_41_64_tris": sum(by_mat[m] for m in (38, 39, 40, 41, 64)),
        "wall_wood_metal_fin_42_45_tris": sum(by_mat[m] for m in (42, 43, 44, 45)),
        "glass_32_37_59_63_tris": sum(by_mat[m] for m in (32, 37, 59, 63)),
        "unlit_47_49_51_52_53_tris": sum(by_mat[m] for m in (47, 49, 51, 52, 53)),
        "f325_mat40_total": f325[40][0],
        "f325_mat40_non_exact": f325[40][1],
        "f325_mat43_total": f325[43][0],
        "f325_mat43_non_exact": f325[43][1],
        "f325_glass_32_37_total": f325[32][0] + f325[37][0],
    }

    rng = random.Random(2310402)

    # U1: facade_clip_fs (mirror, origin.w == 1.0) back-facing glass (32/37/59/63) skipping fbm+sun_visibility (light_5)
    # In facade_glass(L2749-2820), light only enters via:
    #   exposure_2 = light * sat(dot(n, sun))
    #   gloss_term = sunColor * gloss_1 * light * smoothstep(0.0, 0.07, dot(n, sun)) * (0.69 + 1.6*fresnel) * blend_1
    def facade_glass_light_terms(ndotl: float, light_val: float, gloss_1: float, sun_c: float, fresnel: float, blend_1: float):
        ndotl = f32(ndotl)
        light_val = f32(light_val)
        exp2 = f32(light_val * sat32(ndotl))
        gl = f32(f32(f32(f32(f32(sun_c * gloss_1) * light_val) * smoothstep32(0.0, 0.07, ndotl)) * f32(f32(0.69) + f32(f32(1.6) * fresnel))) * blend_1)
        return exp2, gl

    u1_back_cases = 0
    u1_back_mismatch = 0
    u1_front_neg_max_err = 0.0
    for _ in range(4000):
        ndotl = f32(rng.uniform(-1.0, 1.0))
        light_real = f32(rng.uniform(0.05, 1.0))
        gloss_1 = f32(rng.uniform(0.0, 1.0))
        sun_c = f32(1.05)
        fres = f32(rng.uniform(0.055, 1.0))
        blend_1 = f32(rng.uniform(0.0, 1.0))
        ref = facade_glass_light_terms(ndotl, light_real, gloss_1, sun_c, fres, blend_1)
        cand = facade_glass_light_terms(ndotl, f32(1.0) if ndotl <= 0.0 else light_real, gloss_1, sun_c, fres, blend_1)
        if ndotl <= 0.0:
            u1_back_cases += 1
            if any(f32_bits(a) != f32_bits(b) for a, b in zip(ref, cand)):
                u1_back_mismatch += 1
        else:
            # Negative control: wrongly skipping on front-facing glass
            bad = facade_glass_light_terms(ndotl, f32(1.0), gloss_1, sun_c, fres, blend_1)
            u1_front_neg_max_err = max(u1_front_neg_max_err, abs(ref[0] - bad[0]), abs(ref[1] - bad[1]))
    assert u1_back_mismatch == 0 and u1_front_neg_max_err > 0.5

    # U3: f1_forward mat 33/34/35 deferred glint_1 / zero-weight pow(68) skip
    u3_cases = 2000
    u3_mismatch = 0
    for _ in range(u3_cases):
        ndotl = f32(rng.uniform(-1.0, 1.0))
        rdotl = f32(rng.uniform(-1.0, 1.0))
        light5 = f32(rng.uniform(0.1, 1.0))
        vis3 = f32(rng.uniform(0.05, 1.0))
        sun_c = f32(1.05)
        finish0 = f32(rng.uniform(0.05, 0.8))
        e2442 = sat32(rdotl)
        e2451 = sat32(ndotl)
        glint_ref = f32(f32(e2442 ** 68.0) * e2451)
        add_ref = f32(f32(f32(f32(sun_c * glint_ref) * light5) * vis3) * f32(0.44))
        out_ref = f32(finish0 + add_ref)
        if e2451 > 0.0 and e2442 > 0.0:
            glint_c = f32(f32(e2442 ** 68.0) * e2451)
            out_c = f32(finish0 + f32(f32(f32(f32(sun_c * glint_c) * light5) * vis3) * f32(0.44)))
        else:
            out_c = finish0
        if f32_bits(out_ref) != f32_bits(out_c):
            u3_mismatch += 1
    assert u3_mismatch == 0

    # U4: traffic_fs back-facing non-glossy direct (town_sun) skip
    u4_skip_cases = 0
    u4_mismatch = 0
    u4_neg_spec_err = 0.0
    for _ in range(2000):
        ndotl = f32(rng.uniform(-1.0, 1.0))
        rdotl = f32(rng.uniform(-1.0, 1.0))
        kind = f32(rng.choice([0.0, 1.0, 2.0, 3.0]))
        direct_real = f32(rng.uniform(0.06, 1.0))
        glossy = (kind < f32(0.5)) or (abs(kind - f32(2.0)) < f32(0.5))

        def traffic_lit(d_val: float) -> float:
            diff = f32(f32(0.86) * f32(sat32(ndotl) * d_val))
            spec = f32(f32(f32(d_val * f32(0.67)) * f32(sat32(rdotl) ** 48.0))) if glossy else f32(0.0)
            return f32(f32(0.34) + f32(diff + spec))

        ref = traffic_lit(direct_real)
        can_skip = (ndotl <= 0.0) and ((not glossy) or (rdotl <= 0.0))
        cand = traffic_lit(f32(0.0) if can_skip else direct_real)
        if can_skip:
            u4_skip_cases += 1
            if f32_bits(ref) != f32_bits(cand):
                u4_mismatch += 1
        if ndotl <= 0.0 and glossy and rdotl > 0.5:
            # Negative control: ignoring specular grazing reflection when ndotl<=0
            bad = traffic_lit(f32(0.0))
            u4_neg_spec_err = max(u4_neg_spec_err, abs(ref - bad))
    assert u4_mismatch == 0 and u4_neg_spec_err > 1e-4

    # Negative controls proving INVALID non-wall skips:
    # NC1: ground_radiance back-facing (dot(n,sun)<=0) skipping vis_3 -> breaks skyVis ambient darkening (L1351) & fill (L1315)
    # Minimal exact ground_radiance L1351 check (n.y = 0.0, jet = 1.0, penumbra = 0.0, albedo = 0.5, ambient_base = 0.14)
    def ground_rad_backface(vis_val: float) -> float:
        amb = f32(0.14)
        sky_vis = sat32(vis_val)
        amb = f32(amb * f32(f32(1.0) - f32(f32(f32(0.26) * f32(f32(1.0) - sky_vis)) * f32(0.46))))
        return f32(f32(0.5) * amb)

    gr_shadow = ground_rad_backface(f32(0.06))
    gr_lit = ground_rad_backface(f32(1.0))
    nc1_ground_rad_err = abs(gr_lit - gr_shadow)
    assert nc1_ground_rad_err > 0.007

    # NC2: tree_fs back-facing (incidence_1 = -0.8) skipping mask -> breaks translucent back-lighting (L7462)
    tree_back_lit = f32(f32(0.8) * f32(0.095))  # sat(-incidence)*0.095 in daylight (twilight=0)
    nc2_tree_err = abs(f32(tree_back_lit * f32(1.0)) - f32(tree_back_lit * f32(0.06)))
    assert nc2_tree_err > 0.07

    # NC3: building_eclipse after town_sun hit -> town_sun floor is 0.06 > 0.04, so eclipse reduces 0.06 -> 0.0018
    vis_town_hit = f32(f32(1.0) - f32(0.94))
    vis_with_eclipse = f32(vis_town_hit * f32(f32(1.0) - f32(0.97)))
    assert vis_town_hit > f32(0.04) and abs(vis_town_hit - vis_with_eclipse) > 0.05

    return {
        "census": census,
        "U1_mirror_backface_glass": {
            "back_cases_checked": u1_back_cases,
            "back_bit_mismatches": u1_back_mismatch,
            "front_neg_control_max_err": round(u1_front_neg_max_err, 6),
        },
        "U2_unlit_47_53_static_pct": round(100.0 * census["unlit_47_49_51_52_53_tris"] / total_tris, 4),
        "U3_mat33_35_deferred_glint": {
            "cases_checked": u3_cases,
            "bit_mismatches": u3_mismatch,
            "mat33_static_pct": round(100.0 * census["mat_33_tris"] / total_tris, 3),
        },
        "U4_traffic_backface_non_glossy": {
            "skip_cases_checked": u4_skip_cases,
            "bit_mismatches": u4_mismatch,
            "glossy_spec_neg_control_err": round(u4_neg_spec_err, 6),
        },
        "invalid_skip_neg_controls": {
            "NC1_ground_radiance_backface_skyVis_err": round(nc1_ground_rad_err, 6),
            "NC2_tree_fs_backface_translucency_err": round(nc2_tree_err, 6),
            "NC3_building_eclipse_after_town_sun_vis_drop": [vis_town_hit, vis_with_eclipse],
        },
    }


def main() -> int:
    res = {
        "hashes_and_anchors": verify_hashes_and_anchors(),
        "s13_spotcheck": verify_s13_spotcheck(),
        "e4_2_verification": verify_e4_suite(),
        "non_wall_lighting": verify_non_wall_lighting(),
    }
    out_json = D_A4 / "verify_a4.json"
    out_json.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("A4_CPU_VERIFY PASS ->", out_json)
    print(json.dumps({
        "B_matches_R2_all_5_libs": all(v["matches_r2"] for v in res["hashes_and_anchors"]["libraries"].values()),
        "pipeline_fast_math_disabled": res["hashes_and_anchors"]["pipeline_fast_math_disabled"],
        "S13_v1_ulps": res["s13_spotcheck"]["blocker1_sloped_city_floor_ulp"],
        "S13_v1_mix_ulp": res["s13_spotcheck"]["blocker2_mix_endpoint_ulp"],
        "E4_T1_strict_mismatches": res["e4_2_verification"]["T1_strict_mismatches"],
        "E4_T2_rg8_fold_diffs": f"{res['e4_2_verification']['T2_rg8_fold_vs_fma_diffs']}/256",
        "E4_T2_filtered_10k_diffs": f"{res['e4_2_verification']['T2_filtered_10k_fold_diffs']}/10000",
        "E4_T2_srgb_flip": (
            res["e4_2_verification"]["T2_srgb_pixel_flip"]["srgb_u8_F"],
            res["e4_2_verification"]["T2_srgb_pixel_flip"]["srgb_u8_E4"],
        ),
        "E4_T2_lin_flip": res["e4_2_verification"]["T2_linear_pixel_flip"],
        "E4_T3_early_zero_ulps": (
            res["e4_2_verification"]["T3_smoothstep_early_zero"]["strict_ulps_before_098"],
            res["e4_2_verification"]["T3_smoothstep_early_zero"]["fma_ulps_before_098"],
        ),
        "E4_T4_inf_F_nan_vs_E4_finite": (
            res["e4_2_verification"]["T4_inf_footprint"]["F_is_nan"],
            res["e4_2_verification"]["T4_inf_footprint"]["E4_is_finite"],
        ),
        "U1_back_mismatches": res["non_wall_lighting"]["U1_mirror_backface_glass"]["back_bit_mismatches"],
        "U2_unlit_static_pct": res["non_wall_lighting"]["U2_unlit_47_53_static_pct"],
        "U3_mat33_static_pct": res["non_wall_lighting"]["U3_mat33_35_deferred_glint"]["mat33_static_pct"],
        "U4_traffic_mismatches": res["non_wall_lighting"]["U4_traffic_backface_non_glossy"]["bit_mismatches"],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
