#!/usr/bin/env python3
"""
A3 Wall-Interior 27 Counterexamples & Frozen-F Semantics Evaluator (Offline CPU).

Strictly pins frozen F (`B = O/work/f230/graphics/src/apple/bench219/F/{daylight,clear_dusk}.metal`),
reproduces exact IEEE-754 float32 semantics for wall entry (`f1_forward` and `landscape`),
`64 -> 39` mapping via `material_1 = rint(paint.w)`, `wall_finish`, and `district_paving` fallback,
and cross-checks against H/wall-guard.md and O/jobs/D1/reply/{ulp.csv,samples.csv,tests.rs}.

Run with: TMPDIR=<A3>/tmp python3 -B wall_counterexamples.py --out-dir <A3>
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import pathlib
import struct
from dataclasses import dataclass, asdict
from typing import Any

FROZEN_F_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F"
)
D1_REPLY_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply"
)
WALL_GUARD_MD = pathlib.Path(
    "/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/wall-guard.md"
)

# ---------------------------------------------------------------------------
# Exact IEEE-754 float32 primitives matching MSL float / metal::* semantics
# ---------------------------------------------------------------------------

def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(x)))[0]


def f32_hex(x: float) -> str:
    bits = struct.unpack("<I", struct.pack("<f", f32(x)))[0]
    return f"{bits:08x}"


def f32_from_hex(h: str) -> float:
    return struct.unpack("<f", struct.pack("<I", int(h, 16)))[0]


def f32_next_down(x: float) -> float:
    xv = f32(x)
    if math.isnan(xv) or xv == -math.inf:
        return xv
    if xv == 0.0:
        return struct.unpack("<f", struct.pack("<I", 0x80000001))[0]
    bits = struct.unpack("<I", struct.pack("<f", xv))[0]
    bits = (bits - 1) if xv > 0.0 else (bits + 1)
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def f32_next_up(x: float) -> float:
    xv = f32(x)
    if math.isnan(xv) or xv == math.inf:
        return xv
    if xv == 0.0:
        return struct.unpack("<f", struct.pack("<I", 0x00000001))[0]
    bits = struct.unpack("<I", struct.pack("<f", xv))[0]
    bits = (bits + 1) if xv > 0.0 else (bits - 1)
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def f32_rint(x: float) -> float:
    """IEEE-754 round-half-to-even (MSL metal::rint)."""
    xv = f32(x)
    if not math.isfinite(xv):
        return xv
    # Python round() implements round-half-to-even exactly on binary floats.
    r = float(round(xv))
    if r == 0.0:
        return math.copysign(0.0, xv)
    return f32(r)


def f32_floor(x: float) -> float:
    return f32(math.floor(f32(x)))


def f32_fract(x: float) -> float:
    # MSL metal::fract(x) = min(x - floor(x), 0x1.fffffep-1f)
    xv = f32(x)
    diff = f32(xv - f32_floor(xv))
    max_lt_one = f32_from_hex("3f7fffff")  # 0.99999994f
    return max_lt_one if diff >= 1.0 else diff


def f32_clamp(x: float, lo: float, hi: float) -> float:
    xv, lov, hiv = f32(x), f32(lo), f32(hi)
    if xv < lov:
        return lov
    if xv > hiv:
        return hiv
    return xv


def f32_sat(x: float) -> float:
    return f32_clamp(x, 0.0, 1.0)


def f32_smoothstep(edge0: float, edge1: float, x: float) -> float:
    e0, e1, xv = f32(edge0), f32(edge1), f32(x)
    t = f32_clamp(f32(f32(xv - e0) / f32(e1 - e0)), 0.0, 1.0)
    return f32(f32(t * t) * f32(f32(3.0) - f32(f32(2.0) * t)))


def f32_mix(a: float, b: float, t: float) -> float:
    av, bv, tv = f32(a), f32(b), f32(t)
    return f32(av + f32(f32(bv - av) * tv))


def f32_mix3(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
    t: float,
) -> tuple[float, float, float]:
    return (f32_mix(a[0], b[0], t), f32_mix(a[1], b[1], t), f32_mix(a[2], b[2], t))


def f32_mul3s(a: tuple[float, float, float], s: float) -> tuple[float, float, float]:
    sv = f32(s)
    return (f32(f32(a[0]) * sv), f32(f32(a[1]) * sv), f32(f32(a[2]) * sv))


def f32_curb_line(distance: float, half_width: float, pixel: float) -> float:
    """Exact MSL curb_line (daylight.metal:2561-2569)."""
    d = f32(distance)
    hw = f32(half_width)
    px = f32(pixel)
    radius_2 = max(f32(0.012), f32(px * f32(0.5)))
    e14 = f32_sat(f32(hw / radius_2))
    ss = f32_smoothstep(f32(hw - radius_2), f32(hw + radius_2), f32(abs(d)))
    return f32(f32(f32(1.0) - ss) * e14)


# ---------------------------------------------------------------------------
# Deterministic 256x256 synthetic noise_tex fixture (repeat + bilinear + LOD 0)
# ---------------------------------------------------------------------------

def build_fixed_noise_tex() -> tuple[list[float], str]:
    """Deterministic 256x256 float32 noise texture fixture with SHA-256 digest."""
    tex: list[float] = []
    h = hashlib.sha256()
    for y in range(256):
        for x in range(256):
            # Deterministic splitmix-style hash -> [0, 1) float32
            z = ((x * 0x9E3779B1) ^ (y * 0x85EBCA77) ^ 0xA3231F07) & 0xFFFFFFFF
            z = ((z ^ (z >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
            z = ((z ^ (z >> 15)) * 0x846CA68B) & 0xFFFFFFFF
            z = (z ^ (z >> 16)) & 0xFFFFFFFF
            val = f32((z & 0x00FFFFFF) / float(0x01000000))
            tex.append(val)
            h.update(struct.pack("<f", val))
    return tex, h.hexdigest()


class NoiseSampler:
    def __init__(self, tex: list[float]):
        self.tex = tex
        self.log: list[dict[str, Any]] = []

    def sample_noise(self, px: float, py: float, tag: str) -> float:
        """Exact MSL noise() (daylight.metal:219-227)."""
        p0, p1 = f32(px), f32(py)
        i0, i1 = f32_floor(p0), f32_floor(p1)
        v0, v1 = f32_fract(p0), f32_fract(p1)
        s0 = f32(f32(v0 * v0) * f32(f32(3.0) - f32(f32(2.0) * v0)))
        s1 = f32(f32(v1 * v1) * f32(f32(3.0) - f32(f32(2.0) * v1)))
        u0 = f32(f32(f32(i0 + s0) + f32(0.5)) / f32(256.0))
        u1 = f32(f32(f32(i1 + s1) + f32(0.5)) / f32(256.0))

        # Bilinear repeat texture sample at level(0.0)
        tx = f32(f32(u0 * f32(256.0)) - f32(0.5))
        ty = f32(f32(u1 * f32(256.0)) - f32(0.5))
        x0 = int(math.floor(tx)) & 255
        y0 = int(math.floor(ty)) & 255
        x1 = (x0 + 1) & 255
        y1 = (y0 + 1) & 255
        fx = f32(tx - f32(math.floor(tx)))
        fy = f32(ty - f32(math.floor(ty)))

        c00 = self.tex[y0 * 256 + x0]
        c10 = self.tex[y0 * 256 + x1]
        c01 = self.tex[y1 * 256 + x0]
        c11 = self.tex[y1 * 256 + x1]
        c0 = f32_mix(c00, c10, fx)
        c1 = f32_mix(c01, c11, fx)
        val = f32_mix(c0, c1, fy)

        self.log.append(
            {
                "tag": tag,
                "p_raw": [p0, p1],
                "p_hex": [f32_hex(p0), f32_hex(p1)],
                "uv": [u0, u1],
                "uv_hex": [f32_hex(u0), f32_hex(u1)],
                "value": val,
                "value_hex": f32_hex(val),
            }
        )
        return val


# ---------------------------------------------------------------------------
# Frozen-F evaluators: entry dispatch, wall_finish, district_paving fallback
# ---------------------------------------------------------------------------

FIXED_INPUTS = {
    "colour": (f32(0.62), f32(0.54), f32(0.46)),
    "p": (f32(137.80), f32(18.366), f32(-84.19)),
    "n": (f32(0.0), f32(0.0), f32(1.0)),
    "fp": f32(0.04),
}


def d1_old_comparator_path(w: float, ny: float = 0.0) -> str:
    """Exact reproduction of O/jobs/D1/reply/tests.rs:416-455."""
    wv = f32(w)
    nyv = f32(ny)
    if wv >= 47.0 and wv <= 53.0:
        if wv == 51.0:
            return "Water51"
        if wv == 52.0:
            return "Water52"
        if wv == 47.0 or wv == 53.0:
            return "Light"
        if wv == 49.0:
            return "Soft"
    m = f32_rint(wv)
    if m >= 32.0:
        if wv == 33.0 or wv == 34.0 or wv == 35.0:
            if wv == 33.0:
                return "Metal"
            return "Other35" if wv == 35.0 else "Other34"
        if (wv >= 38.0 and wv <= 45.0) or m == 64.0:
            return "Wall"
        if m >= 54.0 and m <= 60.0:
            return "Kovik"
        if m == 32.0 or m == 37.0 or m == 63.0:
            return "Glass37" if m == 37.0 else "Glass"
    street = (wv >= 24.0 and wv <= 28.0) or wv == 46.0 or wv == 48.0
    complete = (m >= 1.0 and m <= 5.0 and abs(nyv) < f32(0.58)) or wv == 31.0
    return f"Pavement {{ street: {str(street).lower()}+ complete: {str(complete).lower()} }}"


@dataclass
class WallEvalTrace:
    case_id: int
    nominal: int
    ulp_offset: int
    raw_w: float
    raw_w_hex: str
    rint_material_1: float
    enters_wall_f1_forward: bool
    enters_wall_landscape: bool
    mapped_64_to_39: bool
    wall_k2_arg: float | None
    wall_k2_hex: str
    subbranch: str
    early_return: str
    span_x: float | None
    span_y: float | None
    stagger_enabled: bool
    stagger_value: float | None
    mortar_half_width: float | None
    lime_coeff: float | None
    clarity: float | None
    seam_1: float | None
    joint_2: float | None
    sample_count: int
    sample_tags: str
    sample_coords_json: str
    sample_uvs_json: str
    result_r: float
    result_g: float
    result_b: float
    result_hex: str
    d1_old_path: str
    d1_old_unsafe_rounded_path: str
    d1_old_changed_by_unsafe: int
    differs_from_exact_nominal: bool
    missed_by_d1_old_comparator: bool


def eval_facade_wall_case(
    raw_w: float,
    tex: list[float],
    *,
    mode: str = "frozen_f",
    colour: tuple[float, float, float] = FIXED_INPUTS["colour"],
    p: tuple[float, float, float] = FIXED_INPUTS["p"],
    n: tuple[float, float, float] = FIXED_INPUTS["n"],
    fp: float = FIXED_INPUTS["fp"],
    case_id: int = 0,
    nominal: int = 0,
    ulp_offset: int = 0,
) -> WallEvalTrace:
    """
    Evaluate frozen F (`mode='frozen_f'`) or candidate/fault modes on one float32 input.

    Supported modes:
      - 'frozen_f': exact daylight.metal / clear_dusk.metal semantics
      - 'n02_valid_hoist_after_42': N02 hoists _e290 noise(q_18 * 11.0) after k_2==42 return, before k_2==39
      - 'n02_bad_hoist_before_42': invalid N02 hoisting _e290 before k_2==42 return (negative test)
      - 'snap_to_rint': invalid candidate / flat-id replacing paint.w with rint(paint.w) (negative test)
      - 'exact_64_only_bug': invalid candidate checking paint.w == 64.0 instead of material_1 == 64.0 (negative test)
      - 'e4_clarity_zero_skip': S12/E4② skipping _e275 & _e290 when clarity <= 0.0
    """
    wv = f32(raw_w)
    if mode == "snap_to_rint":
        wv = f32_rint(wv)

    material_1 = f32_rint(wv)

    # Check BOTH f1_forward (daylight.metal:5015) and landscape (daylight.metal:6293)
    cond_64 = (wv == f32(64.0)) if mode == "exact_64_only_bug" else (material_1 == f32(64.0))
    enters_f1 = (material_1 >= f32(32.0)) and (((wv >= f32(38.0)) and (wv <= f32(45.0))) or cond_64)
    enters_land = ((wv >= f32(38.0)) and (wv <= f32(45.0))) or cond_64

    sampler = NoiseSampler(tex)

    px, py, pz = p
    nx, ny, nz = n
    fpv = f32(fp)

    if not enters_f1:
        # Falls through to district_paving() (daylight.metal:2834 -> else at 3097)
        # Note: for 37.999996 (rint=38) and 45.000004 (rint=45), k_6 is 38 or 45,
        # which matches none of the explicit branches in district_paving and hits lines 3097-3100.
        e1137 = f32_curb_line(
            f32(f32_fract(f32(py * f32(0.193))) - f32(0.5)),
            f32(0.036),
            f32(fpv * f32(0.193)),
        )
        e1141 = sampler.sample_noise(f32(px * f32(0.23)), f32(pz * f32(0.23)), "paving_else_e1141")
        factor = f32(
            f32(f32(0.85) + f32(f32(0.16) * e1141))
            - f32(f32(f32(0.21) * e1137) * f32(f32(1.0) - f32(abs(ny))))
        )
        rgb = f32_mul3s(colour, factor)
        d1_orig = d1_old_comparator_path(raw_w, ny)
        d1_unsafe = d1_old_comparator_path(f32_rint(raw_w), ny)
        return WallEvalTrace(
            case_id=case_id,
            nominal=nominal,
            ulp_offset=ulp_offset,
            raw_w=f32(raw_w),
            raw_w_hex=f32_hex(raw_w),
            rint_material_1=f32_rint(raw_w),
            enters_wall_f1_forward=enters_f1,
            enters_wall_landscape=enters_land,
            mapped_64_to_39=False,
            wall_k2_arg=None,
            wall_k2_hex="",
            subbranch="district_paving_else",
            early_return="bypassed_to_district_paving",
            span_x=None,
            span_y=None,
            stagger_enabled=False,
            stagger_value=None,
            mortar_half_width=None,
            lime_coeff=None,
            clarity=None,
            seam_1=None,
            joint_2=None,
            sample_count=len(sampler.log),
            sample_tags="|".join(x["tag"] for x in sampler.log),
            sample_coords_json=json.dumps([x["p_raw"] for x in sampler.log]),
            sample_uvs_json=json.dumps([x["uv"] for x in sampler.log]),
            result_r=rgb[0],
            result_g=rgb[1],
            result_b=rgb[2],
            result_hex=",".join(f32_hex(c) for c in rgb),
            d1_old_path=d1_orig,
            d1_old_unsafe_rounded_path=d1_unsafe,
            d1_old_changed_by_unsafe=int(d1_orig != d1_unsafe),
            differs_from_exact_nominal=False,  # filled in post-pass
            missed_by_d1_old_comparator=False,  # filled in post-pass
        )

    # Inside wall_finish() (daylight.metal:3109-3182)
    mapped_64 = cond_64
    k_2 = f32(39.0) if mapped_64 else wv

    span_x = f32(1.44)
    span_y = f32(0.68)
    horizontal = pz if abs(nx) > abs(nz) else px
    q_x, q_y = (px, pz) if abs(ny) > f32(0.71) else (horizontal, py)

    # Early return 1: wood planks (k_2 == 43.0 || k_2 == 44.0)
    if k_2 == f32(43.0) or k_2 == f32(44.0):
        is_44 = k_2 == f32(44.0)
        wx, wy = (q_y, q_x) if is_44 else (q_x, q_y)
        spacing_1 = f32(0.208) if is_44 else f32(0.169)
        row = f32(wx / spacing_1)
        offset_3 = f32(abs(f32(f32_fract(row) - f32(0.5))))
        fade_2 = f32(f32(1.0) - f32_smoothstep(f32(0.17), f32(0.87), f32(fpv / spacing_1)))
        gap_4 = f32_smoothstep(f32(0.405), f32(0.495), offset_3)
        bevel = f32(f32(1.0) - f32_smoothstep(f32(0.013), f32(0.061), f32(abs(f32(offset_3 - f32(0.376))))))
        e62 = sampler.sample_noise(f32(wx * f32(45.0)), f32(wy * f32(1.73)), "wood_fibre_e62")
        fibre = f32(e62 - f32(0.5))
        e72 = sampler.sample_noise(f32(f32_floor(row) * f32(7.1)), f32(wy * f32(0.2)), "wood_board_e72")
        board = f32(e72 - f32(0.5))
        e79 = sampler.sample_noise(f32(wx * f32(0.94)), f32(wy * f32(0.27)), "wood_wear_e79")
        wear = f32(e79 - f32(0.5))
        inner = f32(
            f32(f32(f32(f32(0.15) * board) - f32(f32(0.36) * gap_4)) + f32(f32(0.124) * bevel))
            + f32(f32(0.13) * fibre)
        )
        factor = f32(f32(f32(1.0) + f32(f32(0.094) * wear)) + f32(fade_2 * inner))
        rgb = f32_mul3s(colour, factor)
        d1_orig = d1_old_comparator_path(raw_w, ny)
        d1_unsafe = d1_old_comparator_path(f32_rint(raw_w), ny)
        return WallEvalTrace(
            case_id=case_id,
            nominal=nominal,
            ulp_offset=ulp_offset,
            raw_w=f32(raw_w),
            raw_w_hex=f32_hex(raw_w),
            rint_material_1=f32_rint(raw_w),
            enters_wall_f1_forward=enters_f1,
            enters_wall_landscape=enters_land,
            mapped_64_to_39=mapped_64,
            wall_k2_arg=k_2,
            wall_k2_hex=f32_hex(k_2),
            subbranch="wood_44" if is_44 else "wood_43",
            early_return="wood_44_early_return" if is_44 else "wood_43_early_return",
            span_x=None,
            span_y=None,
            stagger_enabled=False,
            stagger_value=None,
            mortar_half_width=None,
            lime_coeff=None,
            clarity=None,
            seam_1=None,
            joint_2=None,
            sample_count=len(sampler.log),
            sample_tags="|".join(x["tag"] for x in sampler.log),
            sample_coords_json=json.dumps([x["p_raw"] for x in sampler.log]),
            sample_uvs_json=json.dumps([x["uv"] for x in sampler.log]),
            result_r=rgb[0],
            result_g=rgb[1],
            result_b=rgb[2],
            result_hex=",".join(f32_hex(c) for c in rgb),
            d1_old_path=d1_orig,
            d1_old_unsafe_rounded_path=d1_unsafe,
            d1_old_changed_by_unsafe=int(d1_orig != d1_unsafe),
            differs_from_exact_nominal=False,
            missed_by_d1_old_comparator=False,
        )

    # Early return 2: corrugated metal (k_2 == 45.0)
    if k_2 == f32(45.0):
        lateral_1 = (pz if abs(nx) > f32(0.001) else px) if abs(ny) > f32(0.999) else horizontal
        rib = f32(abs(f32(f32_fract(f32(lateral_1 / f32(0.515))) - f32(0.5))))
        fold = f32(f32(1.0) - f32_smoothstep(f32(0.01), f32(0.054), rib))
        gleam = f32(f32(1.0) - f32_smoothstep(f32(0.01), f32(0.044), f32(abs(f32(rib - f32(0.057))))))
        e136 = sampler.sample_noise(f32(px * f32(0.13)), f32(pz * f32(0.13)), "metal_e136")
        e143 = sampler.sample_noise(f32(f32_floor(f32(py * f32(0.27)))), f32(0.32), "metal_e143")
        patina = f32_mix3(colour, (f32(0.135), f32(0.147), f32(0.143)), f32(f32(0.24) + f32(f32(0.38) * e143)))
        e160 = sampler.sample_noise(f32(px * f32(0.4)), f32(pz * f32(0.4)), "metal_e160")
        rib_term = f32(
            f32(f32(f32(0.28) * gleam) - f32(f32(0.52) * fold))
            * f32(f32(1.0) - f32_smoothstep(f32(0.04), f32(0.275), fpv))
        )
        factor = f32(f32(f32(f32(0.79) + f32(f32(0.21) * e136)) + f32(f32(0.14) * e160)) + rib_term)
        rgb = f32_mul3s(patina, factor)
        d1_orig = d1_old_comparator_path(raw_w, ny)
        d1_unsafe = d1_old_comparator_path(f32_rint(raw_w), ny)
        return WallEvalTrace(
            case_id=case_id,
            nominal=nominal,
            ulp_offset=ulp_offset,
            raw_w=f32(raw_w),
            raw_w_hex=f32_hex(raw_w),
            rint_material_1=f32_rint(raw_w),
            enters_wall_f1_forward=enters_f1,
            enters_wall_landscape=enters_land,
            mapped_64_to_39=mapped_64,
            wall_k2_arg=k_2,
            wall_k2_hex=f32_hex(k_2),
            subbranch="metal_45",
            early_return="metal_45_early_return",
            span_x=None,
            span_y=None,
            stagger_enabled=False,
            stagger_value=None,
            mortar_half_width=None,
            lime_coeff=None,
            clarity=None,
            seam_1=None,
            joint_2=None,
            sample_count=len(sampler.log),
            sample_tags="|".join(x["tag"] for x in sampler.log),
            sample_coords_json=json.dumps([x["p_raw"] for x in sampler.log]),
            sample_uvs_json=json.dumps([x["uv"] for x in sampler.log]),
            result_r=rgb[0],
            result_g=rgb[1],
            result_b=rgb[2],
            result_hex=",".join(f32_hex(c) for c in rgb),
            d1_old_path=d1_orig,
            d1_old_unsafe_rounded_path=d1_unsafe,
            d1_old_changed_by_unsafe=int(d1_orig != d1_unsafe),
            differs_from_exact_nominal=False,
            missed_by_d1_old_comparator=False,
        )

    # Fault injection: invalid N02 hoisting _e290 BEFORE k_2 == 42 early return
    hoisted_e290: float | None = None
    if mode == "n02_bad_hoist_before_42":
        hoisted_e290 = sampler.sample_noise(f32(q_x * f32(11.0)), f32(q_y * f32(11.0)), "brick_e290_hoisted_bad")

    # Early return 3: louver fins (k_2 == 42.0) — ZERO texture samples in frozen F!
    if k_2 == f32(42.0):
        fins = f32(f32(math.cos(f32(q_y * f32(29.4)))) * f32(f32(1.0) - f32_smoothstep(f32(0.04), f32(0.21), fpv)))
        rgb = f32_mul3s(colour, f32(f32(0.78) + f32(f32(0.46) * fins)))
        d1_orig = d1_old_comparator_path(raw_w, ny)
        d1_unsafe = d1_old_comparator_path(f32_rint(raw_w), ny)
        return WallEvalTrace(
            case_id=case_id,
            nominal=nominal,
            ulp_offset=ulp_offset,
            raw_w=f32(raw_w),
            raw_w_hex=f32_hex(raw_w),
            rint_material_1=f32_rint(raw_w),
            enters_wall_f1_forward=enters_f1,
            enters_wall_landscape=enters_land,
            mapped_64_to_39=mapped_64,
            wall_k2_arg=k_2,
            wall_k2_hex=f32_hex(k_2),
            subbranch="louver_42",
            early_return="louver_42_early_return",
            span_x=None,
            span_y=None,
            stagger_enabled=False,
            stagger_value=None,
            mortar_half_width=None,
            lime_coeff=None,
            clarity=None,
            seam_1=None,
            joint_2=None,
            sample_count=len(sampler.log),
            sample_tags="|".join(x["tag"] for x in sampler.log),
            sample_coords_json=json.dumps([x["p_raw"] for x in sampler.log]),
            sample_uvs_json=json.dumps([x["uv"] for x in sampler.log]),
            result_r=rgb[0],
            result_g=rgb[1],
            result_b=rgb[2],
            result_hex=",".join(f32_hex(c) for c in rgb),
            d1_old_path=d1_orig,
            d1_old_unsafe_rounded_path=d1_unsafe,
            d1_old_changed_by_unsafe=int(d1_orig != d1_unsafe),
            differs_from_exact_nominal=False,
            missed_by_d1_old_comparator=False,
        )

    # Valid N02 hoist point: strictly AFTER k_2 == 42 early return, BEFORE k_2 == 39 check
    if mode == "n02_valid_hoist_after_42":
        hoisted_e290 = sampler.sample_noise(f32(q_x * f32(11.0)), f32(q_y * f32(11.0)), "brick_e290_hoisted_n02")

    # Masonry / brick grid (daylight.metal:3152-3181)
    if k_2 == f32(39.0):
        span_x, span_y = f32(2.7), f32(1.65)
        subbranch = "brick_39_from_64" if mapped_64 else "brick_39"
    elif k_2 == f32(40.0):
        span_x, span_y = f32(0.356), f32(0.132)
        subbranch = "brick_40"
    elif k_2 == f32(41.0):
        span_x, span_y = f32(0.84), f32(1.21)
        subbranch = "brick_41"
    elif k_2 == f32(38.0):
        subbranch = "brick_38"
    else:
        subbranch = "brick_default_fallback"

    y_5 = f32(q_y / span_y)
    stagger_enabled = (k_2 == f32(38.0)) or (k_2 == f32(40.0))
    stagger = (
        f32(f32(f32(0.5) * f32_fract(f32(f32_floor(y_5) * f32(0.5)))) * f32(2.0))
        if stagger_enabled
        else f32(0.0)
    )
    cell_x = f32(f32(q_x / span_x) + stagger)
    cell_y = y_5
    local_x = f32(abs(f32(f32_fract(cell_x) - f32(0.5))))
    local_y = f32(abs(f32(f32_fract(cell_y) - f32(0.5))))
    seam_1 = min(f32(f32(f32(0.5) - local_x) * span_x), f32(f32(f32(0.5) - local_y) * span_y))
    clarity = f32(f32(1.0) - f32_smoothstep(f32(0.23), f32(0.98), f32(fpv / span_y)))
    mortar_hw = f32(0.008) if k_2 == f32(40.0) else f32(0.019)
    e269 = f32_curb_line(seam_1, mortar_hw, fpv)
    joint_2 = f32(e269 * clarity)
    lime = f32(0.44) if k_2 == f32(40.0) else f32(-0.39)

    if mode == "e4_clarity_zero_skip" and clarity <= f32(0.0):
        e287 = sampler.sample_noise(f32(horizontal * f32(1.31)), f32(q_y * f32(0.078)), "brick_e287")
        variation_2 = f32(f32(1.0) + f32(f32(0.12) * f32(e287 - f32(0.5))))
    else:
        e275 = sampler.sample_noise(
            f32(f32_floor(cell_x) + f32(0.23)),
            f32(f32_floor(cell_y) + f32(0.23)),
            "brick_e275",
        )
        e287 = sampler.sample_noise(f32(horizontal * f32(1.31)), f32(q_y * f32(0.078)), "brick_e287")
        if hoisted_e290 is not None:
            e290 = hoisted_e290
        else:
            e290 = sampler.sample_noise(f32(q_x * f32(11.0)), f32(q_y * f32(11.0)), "brick_e290")
        detail_noise = f32(f32(f32(0.31) * f32(e275 - f32(0.5))) + f32(f32(0.084) * f32(e290 - f32(0.5))))
        variation_2 = f32(f32(f32(1.0) + f32(detail_noise * clarity)) + f32(f32(0.12) * f32(e287 - f32(0.5))))

    rgb = f32_mul3s(colour, f32(variation_2 + f32(lime * joint_2)))
    d1_orig = d1_old_comparator_path(raw_w, ny)
    d1_unsafe = d1_old_comparator_path(f32_rint(raw_w), ny)
    return WallEvalTrace(
        case_id=case_id,
        nominal=nominal,
        ulp_offset=ulp_offset,
        raw_w=f32(raw_w),
        raw_w_hex=f32_hex(raw_w),
        rint_material_1=f32_rint(raw_w),
        enters_wall_f1_forward=enters_f1,
        enters_wall_landscape=enters_land,
        mapped_64_to_39=mapped_64,
        wall_k2_arg=k_2,
        wall_k2_hex=f32_hex(k_2),
        subbranch=subbranch,
        early_return="none",
        span_x=span_x,
        span_y=span_y,
        stagger_enabled=stagger_enabled,
        stagger_value=stagger,
        mortar_half_width=mortar_hw,
        lime_coeff=lime,
        clarity=clarity,
        seam_1=seam_1,
        joint_2=joint_2,
        sample_count=len(sampler.log),
        sample_tags="|".join(x["tag"] for x in sampler.log),
        sample_coords_json=json.dumps([x["p_raw"] for x in sampler.log]),
        sample_uvs_json=json.dumps([x["uv"] for x in sampler.log]),
        result_r=rgb[0],
        result_g=rgb[1],
        result_b=rgb[2],
        result_hex=",".join(f32_hex(c) for c in rgb),
        d1_old_path=d1_orig,
        d1_old_unsafe_rounded_path=d1_unsafe,
        d1_old_changed_by_unsafe=int(d1_orig != d1_unsafe),
        differs_from_exact_nominal=False,
        missed_by_d1_old_comparator=False,
    )


def build_27_cases(tex: list[float], mode: str = "frozen_f") -> list[WallEvalTrace]:
    nominals = [38, 39, 40, 41, 42, 43, 44, 45, 64]
    cases: list[WallEvalTrace] = []
    cid = 1
    for nom in nominals:
        v0 = f32(float(nom))
        exact_trace = eval_facade_wall_case(v0, tex, mode=mode, case_id=0, nominal=nom, ulp_offset=0)
        for off, val in [(-1, f32_next_down(v0)), (0, v0), (1, f32_next_up(v0))]:
            tr = eval_facade_wall_case(val, tex, mode=mode, case_id=cid, nominal=nom, ulp_offset=off)
            # Check if this ULP input differs semantically from the exact integer input
            sem_diff = (
                tr.subbranch != exact_trace.subbranch
                or tr.early_return != exact_trace.early_return
                or tr.span_x != exact_trace.span_x
                or tr.span_y != exact_trace.span_y
                or tr.stagger_enabled != exact_trace.stagger_enabled
                or tr.mortar_half_width != exact_trace.mortar_half_width
                or tr.lime_coeff != exact_trace.lime_coeff
                or tr.sample_coords_json != exact_trace.sample_coords_json
                or tr.result_hex != exact_trace.result_hex
            )
            tr.differs_from_exact_nominal = sem_diff
            # D1 old comparator missed it iff the ULP switches semantics inside wall_finish
            # while D1 reported Wall == Wall (d1_old_changed_by_unsafe == 0).
            tr.missed_by_d1_old_comparator = bool(sem_diff and tr.d1_old_changed_by_unsafe == 0)
            cases.append(tr)
            cid += 1
    return cases


def compare_candidate_against_frozen_f(
    ref: list[WallEvalTrace],
    cand: list[WallEvalTrace],
    *,
    allow_sample_reorder: bool = False,
) -> dict[str, Any]:
    """Compare candidate 27 cases against frozen F reference on identical inputs."""
    mismatches = []
    for r, c in zip(ref, cand):
        assert r.case_id == c.case_id and r.raw_w_hex == c.raw_w_hex
        diffs = []
        for fld in [
            "enters_wall_f1_forward",
            "mapped_64_to_39",
            "wall_k2_hex",
            "subbranch",
            "early_return",
            "span_x",
            "span_y",
            "stagger_enabled",
            "stagger_value",
            "mortar_half_width",
            "lime_coeff",
            "sample_count",
            "result_hex",
        ]:
            if getattr(r, fld) != getattr(c, fld):
                diffs.append(f"{fld}: ref={getattr(r, fld)!r} vs cand={getattr(c, fld)!r}")
        r_coords = json.loads(r.sample_coords_json)
        c_coords = json.loads(c.sample_coords_json)
        if allow_sample_reorder:
            if sorted(r_coords) != sorted(c_coords):
                diffs.append(f"sample_coord_multiset: ref={r_coords} vs cand={c_coords}")
        else:
            if r_coords != c_coords:
                diffs.append(f"sample_coords_ordered: ref={r_coords} vs cand={c_coords}")
        if diffs:
            mismatches.append(
                {
                    "case_id": r.case_id,
                    "nominal": r.nominal,
                    "ulp_offset": r.ulp_offset,
                    "raw_w_hex": r.raw_w_hex,
                    "diffs": diffs,
                }
            )
    return {
        "passed": len(mismatches) == 0,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


def verify_frozen_shaders() -> dict[str, Any]:
    day_path = FROZEN_F_DIR / "daylight.metal"
    dusk_path = FROZEN_F_DIR / "clear_dusk.metal"
    day_text = day_path.read_text()
    dusk_text = dusk_path.read_text()

    day_sha = hashlib.sha256(day_text.encode("utf-8")).hexdigest()
    dusk_sha = hashlib.sha256(dusk_text.encode("utf-8")).hexdigest()
    exact_3_sub_identity = (
        dusk_text
        == day_text.replace("g.sun.w", "0.24f")
        .replace("g.climate.x", "0.0f")
        .replace("g.atmosphere.x", "0.0f")
    )

    # Extract wall_finish and wall call sites from both shaders and confirm exact byte match
    day_lines = day_text.splitlines()
    dusk_lines = dusk_text.splitlines()
    wall_day = "\n".join(day_lines[3108:3183])
    wall_dusk = "\n".join(dusk_lines[3108:3183])
    call_f1_day = day_lines[5014:5020]
    call_f1_dusk = dusk_lines[5014:5020]
    call_land_day = day_lines[6292:6298]
    call_land_dusk = dusk_lines[6292:6298]

    assert exact_3_sub_identity, "clear_dusk.metal diverges from daylight.metal 3-constant identity"
    assert wall_day == wall_dusk, "wall_finish differs between daylight and clear_dusk"
    assert call_f1_day == call_f1_dusk, "f1_forward wall call differs between daylight and clear_dusk"
    assert call_land_day == call_land_dusk, "landscape wall call differs between daylight and clear_dusk"
    assert "wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w" in call_f1_day[3]
    assert "wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w" in call_land_day[3]

    return {
        "daylight_path": str(day_path),
        "daylight_sha256": day_sha,
        "clear_dusk_path": str(dusk_path),
        "clear_dusk_sha256": dusk_sha,
        "clear_dusk_3const_identity": exact_3_sub_identity,
        "wall_finish_identical_day_dusk": wall_day == wall_dusk,
        "wall_call_sites_identical_day_dusk": (call_f1_day == call_f1_dusk) and (call_land_day == call_land_dusk),
    }


def reconcile_d1_archives(ref_cases: list[WallEvalTrace]) -> dict[str, Any]:
    # 1. Cross-check O/jobs/D1/reply/ulp.csv
    ulp_path = D1_REPLY_DIR / "ulp.csv"
    ulp_rows = {}
    with ulp_path.open() as f:
        for r in csv.DictReader(f):
            ulp_rows[(int(r["nominal"]), int(r["offset"]))] = r

    ulp_overlap_checks = []
    for c in ref_cases:
        key = (c.nominal, c.ulp_offset)
        if key in ulp_rows:
            row = ulp_rows[key]
            assert row["bits"] == c.raw_w_hex, f"bits mismatch on {key}: {row['bits']} vs {c.raw_w_hex}"
            assert row["original"] == c.d1_old_path, f"D1 path mismatch on {key}"
            assert int(row["changed_by_unsafe"]) == c.d1_old_changed_by_unsafe
            ulp_overlap_checks.append(
                {
                    "nominal": c.nominal,
                    "offset": c.ulp_offset,
                    "bits": c.raw_w_hex,
                    "d1_original": row["original"],
                    "d1_changed_by_unsafe": int(row["changed_by_unsafe"]),
                    "a3_subbranch": c.subbranch,
                    "a3_missed_by_d1": c.missed_by_d1_old_comparator,
                }
            )

    # 2. Recompute O/jobs/D1/reply/samples.csv totals per material
    samples_path = D1_REPLY_DIR / "samples.csv"
    mat_totals: dict[int, dict[str, int]] = {}
    with samples_path.open() as f:
        for r in csv.DictReader(f):
            mat = int(r["material"])
            d = mat_totals.setdefault(
                mat,
                {
                    "pages": 0,
                    "interior_samples": 0,
                    "identical_input": 0,
                    "non_exact_input": 0,
                    "unsafe_path_changes": 0,
                    "guard_hits": 0,
                },
            )
            d["pages"] += 1
            ins = int(r["interior_samples"])
            ide = int(r["identical_input"])
            d["interior_samples"] += ins
            d["identical_input"] += ide
            d["non_exact_input"] += ins - ide
            d["unsafe_path_changes"] += int(r["unsafe_path_changes"])
            d["guard_hits"] += int(r["guard_hits"])

    # Pin exact numbers cited in H/wall-guard.md and D/plan.md
    assert mat_totals[40]["interior_samples"] == 108354
    assert mat_totals[40]["identical_input"] == 71466
    assert mat_totals[40]["non_exact_input"] == 36888
    assert mat_totals[40]["unsafe_path_changes"] == 0
    assert mat_totals[43]["interior_samples"] == 2900
    assert mat_totals[43]["identical_input"] == 1739
    assert mat_totals[43]["non_exact_input"] == 1161
    assert mat_totals[43]["unsafe_path_changes"] == 0

    return {
        "ulp_csv_path": str(ulp_path),
        "ulp_csv_sha256": hashlib.sha256(ulp_path.read_bytes()).hexdigest(),
        "ulp_overlap_count": len(ulp_overlap_checks),
        "ulp_overlap_checks": ulp_overlap_checks,
        "samples_csv_path": str(samples_path),
        "samples_csv_sha256": hashlib.sha256(samples_path.read_bytes()).hexdigest(),
        "samples_material_totals": {str(k): v for k, v in sorted(mat_totals.items())},
        "wall_guard_reconciled": True,
        "wall_guard_caveat": (
            "CPU simulated perspective interpolation at <=1 interior sample per selected frame-325 triangle "
            "without occlusion, depth test, or pixel-area weighting; proves counterexample necessity only, "
            "NOT device error rate, visible coverage, or historical diff-pixel root cause."
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=pathlib.Path, required=True)
    args = ap.parse_args()
    out_dir: pathlib.Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    shader_check = verify_frozen_shaders()
    tex, tex_sha = build_fixed_noise_tex()

    ref_27 = build_27_cases(tex, mode="frozen_f")
    assert len(ref_27) == 27

    # Sanity assertions on exact wall-guard.md cases
    by_key = {(c.nominal, c.ulp_offset): c for c in ref_27}
    assert by_key[(38, -1)].enters_wall_f1_forward is False and by_key[(38, -1)].subbranch == "district_paving_else"
    assert by_key[(38, 0)].stagger_enabled is True and by_key[(38, 0)].stagger_value == f32(0.5)
    assert by_key[(38, 1)].stagger_enabled is False and by_key[(38, 1)].stagger_value == f32(0.0)
    assert by_key[(39, 0)].span_x == f32(2.7) and by_key[(39, 0)].span_y == f32(1.65)
    assert by_key[(39, -1)].span_x == f32(1.44) and by_key[(39, -1)].span_y == f32(0.68)
    assert by_key[(40, 0)].span_x == f32(0.356) and by_key[(40, 0)].span_y == f32(0.132)
    assert by_key[(40, 0)].mortar_half_width == f32(0.008) and by_key[(40, 0)].lime_coeff == f32(0.44)
    assert by_key[(40, 0)].joint_2 is not None and by_key[(40, 0)].joint_2 > 0.0
    assert by_key[(40, -1)].span_x == f32(1.44) and by_key[(40, -1)].span_y == f32(0.68)
    assert by_key[(40, -1)].mortar_half_width == f32(0.019) and by_key[(40, -1)].lime_coeff == f32(-0.39)
    assert by_key[(40, -1)].joint_2 is not None and by_key[(40, -1)].joint_2 > 0.0
    assert by_key[(41, 0)].span_x == f32(0.84) and by_key[(41, 0)].span_y == f32(1.21)
    assert by_key[(42, 0)].early_return == "louver_42_early_return" and by_key[(42, 0)].sample_count == 0
    assert by_key[(42, -1)].subbranch == "brick_default_fallback" and by_key[(42, -1)].sample_count == 3
    assert by_key[(43, 0)].early_return == "wood_43_early_return"
    assert by_key[(43, -1)].subbranch == "brick_default_fallback"
    assert by_key[(44, 0)].early_return == "wood_44_early_return"
    assert by_key[(44, -1)].subbranch == "brick_default_fallback"
    assert by_key[(45, 0)].early_return == "metal_45_early_return"
    assert by_key[(45, -1)].subbranch == "brick_default_fallback"
    assert by_key[(45, 1)].enters_wall_f1_forward is False and by_key[(45, 1)].subbranch == "district_paving_else"
    for off in (-1, 0, 1):
        assert by_key[(64, off)].mapped_64_to_39 is True
        assert by_key[(64, off)].wall_k2_arg == f32(39.0)
        assert by_key[(64, off)].subbranch == "brick_39_from_64"
        assert by_key[(64, off)].result_hex == by_key[(39, 0)].result_hex

    # Verify f1_forward and landscape entry parity on all 27 cases
    assert all(c.enters_wall_f1_forward == c.enters_wall_landscape for c in ref_27)

    # Verify every single non-exact case in 38..45 produces a strictly distinct output RGB from exact integer
    for nom in [38, 39, 40, 41, 42, 43, 44, 45]:
        for off in (-1, 1):
            assert by_key[(nom, off)].result_hex != by_key[(nom, 0)].result_hex, (
                f"RGB did not separate for {nom} offset {off}"
            )

    # Archive cross-check
    archive_reconcile = reconcile_d1_archives(ref_27)

    # Candidate / fault verification matrix (covering 甲, 乙, N02, flat-id, S12/E4②)
    cand_results = {}

    # 1. Exact preservation (baseline for 甲 / 乙 routing preserving raw paint.w)
    cand_exact = build_27_cases(tex, mode="frozen_f")
    cand_results["style_or_cap_routing_raw_preserved"] = compare_candidate_against_frozen_f(ref_27, cand_exact)
    assert cand_results["style_or_cap_routing_raw_preserved"]["passed"] is True

    # 2. Valid N02 hoist (after k_2 == 42 return, before k_2 == 39 check)
    cand_n02_ok = build_27_cases(tex, mode="n02_valid_hoist_after_42")
    cand_results["n02_valid_hoist_after_42_ordered"] = compare_candidate_against_frozen_f(
        ref_27, cand_n02_ok, allow_sample_reorder=False
    )
    cand_results["n02_valid_hoist_after_42_multiset_and_rgb"] = compare_candidate_against_frozen_f(
        ref_27, cand_n02_ok, allow_sample_reorder=True
    )
    # Ordered sample sequence changes on masonry cases (e290 moves before e275/e287),
    # while multiset of sample coords (all explicit level(0.0)) and output RGB match bit-for-bit!
    assert cand_results["n02_valid_hoist_after_42_multiset_and_rgb"]["passed"] is True

    # 3. Negative test: invalid N02 hoist BEFORE k_2 == 42 early return -> MUST FAIL on 42.0
    cand_n02_bad = build_27_cases(tex, mode="n02_bad_hoist_before_42")
    cand_results["neg_n02_bad_hoist_before_42"] = compare_candidate_against_frozen_f(
        ref_27, cand_n02_bad, allow_sample_reorder=True
    )
    assert cand_results["neg_n02_bad_hoist_before_42"]["passed"] is False
    assert cand_results["neg_n02_bad_hoist_before_42"]["mismatch_count"] == 1
    assert cand_results["neg_n02_bad_hoist_before_42"]["mismatches"][0]["nominal"] == 42
    assert cand_results["neg_n02_bad_hoist_before_42"]["mismatches"][0]["ulp_offset"] == 0

    # 4. Negative test: snap_to_rint / flat-id overwriting paint.w -> MUST FAIL on all 16 non-exact cases in 38..45
    cand_snap = build_27_cases(tex, mode="snap_to_rint")
    cand_results["neg_snap_to_rint_or_flat_id_overwrite"] = compare_candidate_against_frozen_f(ref_27, cand_snap)
    assert cand_results["neg_snap_to_rint_or_flat_id_overwrite"]["passed"] is False
    assert cand_results["neg_snap_to_rint_or_flat_id_overwrite"]["mismatch_count"] == 16

    # 5. Negative test: exact_64_only_bug -> MUST FAIL on 64-1 ULP and 64+1 ULP
    cand_64bug = build_27_cases(tex, mode="exact_64_only_bug")
    cand_results["neg_exact_64_only_bug"] = compare_candidate_against_frozen_f(ref_27, cand_64bug)
    assert cand_results["neg_exact_64_only_bug"]["passed"] is False
    assert cand_results["neg_exact_64_only_bug"]["mismatch_count"] == 2

    # 6. Auxiliary S12/E4② check at high footprint (fp = 2.0 -> clarity == 0.0 for all masonry spans)
    e4_ref_high_fp = [
        eval_facade_wall_case(c.raw_w, tex, mode="frozen_f", fp=f32(2.0), case_id=c.case_id, nominal=c.nominal, ulp_offset=c.ulp_offset)
        for c in ref_27
    ]
    e4_cand_high_fp = [
        eval_facade_wall_case(c.raw_w, tex, mode="e4_clarity_zero_skip", fp=f32(2.0), case_id=c.case_id, nominal=c.nominal, ulp_offset=c.ulp_offset)
        for c in ref_27
    ]
    e4_rgb_matches = all(r.result_hex == c.result_hex for r, c in zip(e4_ref_high_fp, e4_cand_high_fp))
    e4_skipped_reads = sum(r.sample_count - c.sample_count for r, c in zip(e4_ref_high_fp, e4_cand_high_fp))
    assert e4_rgb_matches is True and e4_skipped_reads > 0
    cand_results["aux_s12_e4_clarity_zero_fp2_finite_rgb_match"] = {
        "fp": 2.0,
        "all_27_rgb_bit_equal": e4_rgb_matches,
        "total_noise_reads_skipped_across_27_cases": e4_skipped_reads,
        "note": "Offline finite-value check only; device fast-math/signed-zero/NaN/divergence still require Tier-I gate.",
    }

    # Write wall27_counterexamples.csv
    csv_path = out_dir / "wall27_counterexamples.csv"
    fields = list(asdict(ref_27[0]).keys())
    with csv_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for row in ref_27:
            w.writerow(asdict(row))

    missed_cases = [
        f"{c.nominal}{'-1ULP' if c.ulp_offset < 0 else '+1ULP'}"
        for c in ref_27
        if c.missed_by_d1_old_comparator
    ]

    summary = {
        "shader_pins": shader_check,
        "fixed_inputs": {
            "colour": list(FIXED_INPUTS["colour"]),
            "p": list(FIXED_INPUTS["p"]),
            "n": list(FIXED_INPUTS["n"]),
            "fp": FIXED_INPUTS["fp"],
            "noise_tex_256x256_sha256": tex_sha,
            "noise_tex_note": "Deterministic synthetic offline fixture (repeat bilinear level(0.0)); not extracted from device.",
        },
        "case_counts": {
            "total": len(ref_27),
            "enters_wall_finish": sum(c.enters_wall_f1_forward for c in ref_27),
            "bypassed_to_district_paving": sum(not c.enters_wall_f1_forward for c in ref_27),
            "mapped_64_to_39": sum(c.mapped_64_to_39 for c in ref_27),
            "differs_from_exact_nominal": sum(c.differs_from_exact_nominal for c in ref_27),
            "missed_by_d1_old_comparator_count": len(missed_cases),
            "missed_by_d1_old_comparator_cases": missed_cases,
        },
        "d1_archive_reconciliation": archive_reconcile,
        "candidate_verification_matrix": cand_results,
    }
    json_path = out_dir / "wall27_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    print(f"[PASS] wall_counterexamples.py: 27 cases generated -> {csv_path}")
    print(f"  - enters_wall_finish={summary['case_counts']['enters_wall_finish']}, bypassed={summary['case_counts']['bypassed_to_district_paving']}, mapped_64_to_39={summary['case_counts']['mapped_64_to_39']}")
    print(f"  - differs_from_exact_nominal={summary['case_counts']['differs_from_exact_nominal']}, missed_by_d1_old_comparator={len(missed_cases)}: {', '.join(missed_cases)}")
    print(f"  - D1 samples.csv reconciled: mat40 non-exact={archive_reconcile['samples_material_totals']['40']['non_exact_input']}, mat43 non-exact={archive_reconcile['samples_material_totals']['43']['non_exact_input']}")
    print(f"  - Negative tests caught: snap_to_rint={cand_results['neg_snap_to_rint_or_flat_id_overwrite']['mismatch_count']}/27, exact_64_only={cand_results['neg_exact_64_only_bug']['mismatch_count']}/27, n02_bad_hoist={cand_results['neg_n02_bad_hoist_before_42']['mismatch_count']}/27")


if __name__ == "__main__":
    main()
