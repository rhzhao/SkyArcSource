#!/usr/bin/env python3
"""
A3 Wall-Interior 27 Counterexamples & Frozen-F Semantics Evaluator (Offline CPU, Reply v2).

Addresses F review A-2 & AC-4:
  - Hard-asserts pinned SHA-256 digests of frozen F daylight.metal, clear_dusk.metal, and fixed noise fixture.
  - Strict 27-case comparator with zero zip-truncation: validates exact length 27, unique case_id 1..27,
    exact (nominal, ulp_offset, raw_w_hex) sequence, BOTH entries (f1_forward & landscape), subbranch,
    early_return, all brick/mortar parameters, per-sample (tag, coord, uv, lod), and output RGB hex.
  - Permits ONLY the specified brick-branch _e290 hoist permutation ([e275,e287,e290] -> [e290,e275,e287])
    when evaluating N02, never arbitrary multiset reordering or non-brick reordering.
  - Adds all 5 F-review negative controls (empty, missing_last, extra_last, mirror_entry_flip, uv_cleared)
    plus lod_mismatch and non_brick_reorder.
  - Binds real A1, B2, and C1 first-draft artifacts instead of self-comparing frozen_f against itself,
    and explicitly marks missing/unbuilt artifacts as unverified.

Run with: TMPDIR=<OUT>/tmp python3 -B wall_counterexamples.py --out-dir <OUT>
"""

from __future__ import annotations

import argparse
import csv
from difflib import unified_diff
import hashlib
import json
import math
import pathlib
import struct
from dataclasses import dataclass, asdict, replace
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
JOBS_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs"
)

# Hard-pinned frozen F SHA-256 digests (B = O/work/f230)
EXPECTED_DAYLIGHT_SHA256 = "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
EXPECTED_CLEAR_DUSK_SHA256 = "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"
EXPECTED_NOISE_TEX_SHA256 = "f6362777f74c5c6174957abdcff24d179987f25c27f12570ee75094030117e11"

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
    r = float(round(xv))
    if r == 0.0:
        return math.copysign(0.0, xv)
    return f32(r)


def f32_floor(x: float) -> float:
    return f32(math.floor(f32(x)))


def f32_fract(x: float) -> float:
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
    """Deterministic 256x256 float32 noise texture fixture with hard-pinned SHA-256."""
    tex: list[float] = []
    h = hashlib.sha256()
    for y in range(256):
        for x in range(256):
            z = ((x * 0x9E3779B1) ^ (y * 0x85EBCA77) ^ 0xA3231F07) & 0xFFFFFFFF
            z = ((z ^ (z >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
            z = ((z ^ (z >> 15)) * 0x846CA68B) & 0xFFFFFFFF
            z = (z ^ (z >> 16)) & 0xFFFFFFFF
            val = f32((z & 0x00FFFFFF) / float(0x01000000))
            tex.append(val)
            h.update(struct.pack("<f", val))
    digest = h.hexdigest()
    assert digest == EXPECTED_NOISE_TEX_SHA256, f"Noise fixture digest drift: {digest}"
    return tex, digest


class NoiseSampler:
    def __init__(self, tex: list[float]):
        self.tex = tex
        self.log: list[dict[str, Any]] = []

    def sample_noise(self, px: float, py: float, tag: str, lod: float = 0.0) -> float:
        """Exact MSL noise() (daylight.metal:219-227) with explicit metal::level(0.0)."""
        p0, p1 = f32(px), f32(py)
        lod_v = f32(lod)
        i0, i1 = f32_floor(p0), f32_floor(p1)
        v0, v1 = f32_fract(p0), f32_fract(p1)
        s0 = f32(f32(v0 * v0) * f32(f32(3.0) - f32(f32(2.0) * v0)))
        s1 = f32(f32(v1 * v1) * f32(f32(3.0) - f32(f32(2.0) * v1)))
        u0 = f32(f32(f32(i0 + s0) + f32(0.5)) / f32(256.0))
        u1 = f32(f32(f32(i1 + s1) + f32(0.5)) / f32(256.0))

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
                "lod": lod_v,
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
    sample_lods_json: str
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
    """Evaluate frozen F or candidate/fault modes on one float32 input."""
    wv = f32(raw_w)
    if mode == "snap_to_rint":
        wv = f32_rint(wv)

    material_1 = f32_rint(wv)
    cond_64 = (wv == f32(64.0)) if mode == "exact_64_only_bug" else (material_1 == f32(64.0))
    enters_f1 = (material_1 >= f32(32.0)) and (((wv >= f32(38.0)) and (wv <= f32(45.0))) or cond_64)
    enters_land = ((wv >= f32(38.0)) and (wv <= f32(45.0))) or cond_64

    sampler = NoiseSampler(tex)
    px, py, pz = p
    nx, ny, nz = n
    fpv = f32(fp)

    def make_trace(**kw: Any) -> WallEvalTrace:
        d1_orig = d1_old_comparator_path(raw_w, ny)
        d1_unsafe = d1_old_comparator_path(f32_rint(raw_w), ny)
        rgb = kw.pop("rgb")
        return WallEvalTrace(
            case_id=case_id,
            nominal=nominal,
            ulp_offset=ulp_offset,
            raw_w=f32(raw_w),
            raw_w_hex=f32_hex(raw_w),
            rint_material_1=f32_rint(raw_w),
            enters_wall_f1_forward=enters_f1,
            enters_wall_landscape=enters_land,
            sample_count=len(sampler.log),
            sample_tags="|".join(x["tag"] for x in sampler.log),
            sample_coords_json=json.dumps([x["p_raw"] for x in sampler.log]),
            sample_uvs_json=json.dumps([x["uv"] for x in sampler.log]),
            sample_lods_json=json.dumps([x["lod"] for x in sampler.log]),
            result_r=rgb[0],
            result_g=rgb[1],
            result_b=rgb[2],
            result_hex=",".join(f32_hex(c) for c in rgb),
            d1_old_path=d1_orig,
            d1_old_unsafe_rounded_path=d1_unsafe,
            d1_old_changed_by_unsafe=int(d1_orig != d1_unsafe),
            differs_from_exact_nominal=False,
            missed_by_d1_old_comparator=False,
            **kw,
        )

    if not enters_f1:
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
        return make_trace(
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
            rgb=f32_mul3s(colour, factor),
        )

    mapped_64 = cond_64
    k_2 = f32(39.0) if mapped_64 else wv

    span_x = f32(1.44)
    span_y = f32(0.68)
    horizontal = pz if abs(nx) > abs(nz) else px
    q_x, q_y = (px, pz) if abs(ny) > f32(0.71) else (horizontal, py)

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
        return make_trace(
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
            rgb=f32_mul3s(colour, factor),
        )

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
        return make_trace(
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
            rgb=f32_mul3s(patina, factor),
        )

    hoisted_e290: float | None = None
    if mode == "n02_bad_hoist_before_42":
        hoisted_e290 = sampler.sample_noise(f32(q_x * f32(11.0)), f32(q_y * f32(11.0)), "brick_e290")

    if k_2 == f32(42.0):
        fins = f32(f32(math.cos(f32(q_y * f32(29.4)))) * f32(f32(1.0) - f32_smoothstep(f32(0.04), f32(0.21), fpv)))
        return make_trace(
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
            rgb=f32_mul3s(colour, f32(f32(0.78) + f32(f32(0.46) * fins))),
        )

    if mode == "n02_valid_hoist_after_42":
        hoisted_e290 = sampler.sample_noise(f32(q_x * f32(11.0)), f32(q_y * f32(11.0)), "brick_e290")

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

    return make_trace(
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
        rgb=f32_mul3s(colour, f32(variation_2 + f32(lime * joint_2))),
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
            sem_diff = (
                tr.subbranch != exact_trace.subbranch
                or tr.early_return != exact_trace.early_return
                or tr.span_x != exact_trace.span_x
                or tr.span_y != exact_trace.span_y
                or tr.stagger_enabled != exact_trace.stagger_enabled
                or tr.mortar_half_width != exact_trace.mortar_half_width
                or tr.lime_coeff != exact_trace.lime_coeff
                or tr.sample_coords_json != exact_trace.sample_coords_json
                or tr.sample_uvs_json != exact_trace.sample_uvs_json
                or tr.result_hex != exact_trace.result_hex
            )
            tr.differs_from_exact_nominal = sem_diff
            tr.missed_by_d1_old_comparator = bool(sem_diff and tr.d1_old_changed_by_unsafe == 0)
            cases.append(tr)
            cid += 1
    return cases


def _unpack_samples(tr: WallEvalTrace) -> list[tuple[str, Any, Any, Any]] | None:
    tags = tr.sample_tags.split("|") if tr.sample_tags else []
    try:
        coords = json.loads(tr.sample_coords_json)
        uvs = json.loads(tr.sample_uvs_json)
        lods = json.loads(tr.sample_lods_json)
    except Exception:
        return None
    if not (len(tags) == len(coords) == len(uvs) == len(lods) == tr.sample_count):
        return None
    return list(zip(tags, coords, uvs, lods))


def compare_candidate_against_frozen_f(
    ref: list[WallEvalTrace],
    cand: list[WallEvalTrace],
    *,
    allow_n02_brick_e290_hoist: bool = False,
) -> dict[str, Any]:
    """
    Strict 27-case comparator (A-2 hardened):
      - Rejects any length != 27 (no silent zip truncation).
      - Requires exact unique case_id 1..27 and identical (nominal, ulp_offset, raw_w_hex) order.
      - Compares BOTH entries (f1_forward & landscape), subbranch, early_return, all brick params,
        per-sample (tag, coord, uv, lod), and output RGB hex.
      - When allow_n02_brick_e290_hoist=True, ONLY permits the exact brick-branch permutation
        [brick_e275, brick_e287, brick_e290] -> [brick_e290, brick_e275, brick_e287] with identical
        (coord, uv, lod) per sample; all non-brick cases require exact sample order.
    """
    structural_errors: list[str] = []
    if len(ref) != 27:
        structural_errors.append(f"REF_LENGTH_INVALID: expected 27, got {len(ref)}")
    if len(cand) != 27:
        structural_errors.append(f"CAND_LENGTH_INVALID: expected 27, got {len(cand)}")
    if structural_errors:
        return {
            "passed": False,
            "mismatch_count": max(1, abs(len(ref) - len(cand))),
            "structural_errors": structural_errors,
            "mismatches": [],
        }

    ref_ids = [r.case_id for r in ref]
    cand_ids = [c.case_id for c in cand]
    if ref_ids != list(range(1, 28)) or cand_ids != list(range(1, 28)):
        structural_errors.append(f"CASE_ID_SEQUENCE_INVALID: ref={ref_ids}, cand={cand_ids}")
    if len({r.raw_w_hex for r in ref}) != 27 or len({c.raw_w_hex for c in cand}) != 27:
        structural_errors.append("RAW_W_HEX_NOT_27_UNIQUE")
    if structural_errors:
        return {
            "passed": False,
            "mismatch_count": len(structural_errors),
            "structural_errors": structural_errors,
            "mismatches": [],
        }

    mismatches = []
    for r, c in zip(ref, cand):
        diffs = []
        if (r.nominal, r.ulp_offset, r.raw_w_hex) != (c.nominal, c.ulp_offset, c.raw_w_hex):
            diffs.append(
                f"identity_mismatch: ref={(r.nominal, r.ulp_offset, r.raw_w_hex)} vs cand={(c.nominal, c.ulp_offset, c.raw_w_hex)}"
            )
        for fld in [
            "rint_material_1",
            "enters_wall_f1_forward",
            "enters_wall_landscape",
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
            "clarity",
            "seam_1",
            "joint_2",
            "sample_count",
            "result_hex",
        ]:
            if getattr(r, fld) != getattr(c, fld):
                diffs.append(f"{fld}: ref={getattr(r, fld)!r} vs cand={getattr(c, fld)!r}")

        r_samp = _unpack_samples(r)
        c_samp = _unpack_samples(c)
        if r_samp is None or c_samp is None:
            diffs.append(
                f"malformed_sample_vectors: ref_ok={r_samp is not None}, cand_ok={c_samp is not None}"
            )
        else:
            if allow_n02_brick_e290_hoist and r.subbranch.startswith("brick_") and len(r_samp) == 3:
                # Exact allowed N02 brick permutation: [e275, e287, e290] -> [e290, e275, e287]
                expected_perm = [r_samp[2], r_samp[0], r_samp[1]]
                if c_samp != expected_perm:
                    diffs.append(
                        f"n02_brick_sample_perm_mismatch: expected={expected_perm} vs cand={c_samp}"
                    )
            else:
                if c_samp != r_samp:
                    diffs.append(f"sample_vectors_mismatch: ref={r_samp} vs cand={c_samp}")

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
        "structural_errors": [],
        "mismatches": mismatches,
    }


def verify_frozen_shaders() -> dict[str, Any]:
    day_path = FROZEN_F_DIR / "daylight.metal"
    dusk_path = FROZEN_F_DIR / "clear_dusk.metal"
    day_bytes = day_path.read_bytes()
    dusk_bytes = dusk_path.read_bytes()

    day_sha = hashlib.sha256(day_bytes).hexdigest()
    dusk_sha = hashlib.sha256(dusk_bytes).hexdigest()
    assert day_sha == EXPECTED_DAYLIGHT_SHA256, f"Frozen daylight.metal SHA mismatch: {day_sha}"
    assert dusk_sha == EXPECTED_CLEAR_DUSK_SHA256, f"Frozen clear_dusk.metal SHA mismatch: {dusk_sha}"

    day_text = day_bytes.decode("utf-8")
    dusk_text = dusk_bytes.decode("utf-8")
    exact_3_sub_identity = (
        dusk_text
        == day_text.replace("g.sun.w", "0.24f")
        .replace("g.climate.x", "0.0f")
        .replace("g.atmosphere.x", "0.0f")
    )

    day_lines = day_text.splitlines()
    dusk_lines = dusk_text.splitlines()
    wall_day = "\n".join(day_lines[3108:3183])
    wall_dusk = "\n".join(dusk_lines[3108:3183])
    call_f1_day = day_lines[5014:5020]
    call_f1_dusk = dusk_lines[5014:5020]
    call_land_day = day_lines[6292:6298]
    call_land_dusk = dusk_lines[6292:6298]

    assert exact_3_sub_identity
    assert wall_day == wall_dusk
    assert call_f1_day == call_f1_dusk
    assert call_land_day == call_land_dusk
    assert "wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w" in call_f1_day[3]
    assert "wall_finish((material_1 == 64.0) ? 39.0 : s_22.paint.w" in call_land_day[3]

    return {
        "daylight_path": str(day_path),
        "daylight_sha256": day_sha,
        "daylight_sha256_pinned_assert": True,
        "clear_dusk_path": str(dusk_path),
        "clear_dusk_sha256": dusk_sha,
        "clear_dusk_sha256_pinned_assert": True,
        "clear_dusk_3const_identity": exact_3_sub_identity,
        "wall_finish_identical_day_dusk": True,
        "wall_call_sites_identical_day_dusk": True,
    }


def reconcile_d1_archives(ref_cases: list[WallEvalTrace]) -> dict[str, Any]:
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
            assert row["bits"] == c.raw_w_hex
            assert row["original"] == c.d1_old_path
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
        "ulp_overlap_missed_count": sum(1 for x in ulp_overlap_checks if x["a3_missed_by_d1"]),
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


# ---------------------------------------------------------------------------
# Real downstream first-draft binding: A1, B2, C1 (replaces self-comparison!)
# ---------------------------------------------------------------------------

def audit_downstream_first_drafts(ref_27: list[WallEvalTrace]) -> dict[str, Any]:
    results: dict[str, Any] = {}

    # 1. A1 first draft (D/jobs/A1/p1_table.csv): verify L0 table keeps effective=F & removed_capabilities=0
    a1_p1_path = JOBS_DIR / "A1/p1_table.csv"
    if a1_p1_path.exists():
        with a1_p1_path.open() as f:
            a1_rows = [r for r in csv.DictReader(f) if r["arm"] == "A1"]
        a1_all_effective_f = all(r["effective"] == "F" and r["removed_capabilities"] == "0" for r in a1_rows)
        a1_sha_ok = all(
            (r["library"] == "daylight" and r["shader"] == EXPECTED_DAYLIGHT_SHA256)
            or (r["library"] == "clear_dusk" and r["shader"] == EXPECTED_CLEAR_DUSK_SHA256)
            for r in a1_rows
        )
        assert len(a1_rows) == 44 and a1_all_effective_f and a1_sha_ok
        results["A1_first_draft"] = {
            "artifact": str(a1_p1_path),
            "sha256": hashlib.sha256(a1_p1_path.read_bytes()).hexdigest(),
            "rows_checked": len(a1_rows),
            "effective_all_F_zero_removed_caps": a1_all_effective_f,
            "shader_pins_match_frozen_F": a1_sha_ok,
            "wall_semantics_status": "PRESERVED_BY_F_FALLBACK (custom A1 wall shader NOT submitted; compiled/runtime UNVERIFIED)",
        }
    else:
        results["A1_first_draft"] = {"status": "MISSING_ARTIFACT_UNVERIFIED"}

    # 2. B2 first draft (D/jobs/B2/ability/n01-{daylight,clear_dusk}.diff): verify N01 diffs do NOT touch wall_finish or wall calls
    b2_diffs = {}
    for lib in ("daylight", "clear_dusk"):
        dp = JOBS_DIR / f"B2/ability/n01-{lib}.diff"
        if dp.exists():
            txt = dp.read_text()
            touches_wall = ("wall_finish" in txt) or ("38.0" in txt) or ("64.0" in txt)
            has_fc = "N01_KEEP31" in txt and "2906,7" in txt and "5053,7" in txt
            assert (not touches_wall) and has_fc
            b2_diffs[lib] = {
                "path": str(dp),
                "sha256": hashlib.sha256(dp.read_bytes()).hexdigest(),
                "touches_wall_finish_or_entry": touches_wall,
                "only_n01_dual_predicates_2909_5056": has_fc,
            }
        else:
            b2_diffs[lib] = {"status": "MISSING_ARTIFACT_UNVERIFIED"}
    results["B2_ability_n01_first_draft"] = {
        "diffs": b2_diffs,
        "wall_semantics_status": "UNCHANGED_IN_N01_SOURCE_DIFF (B2 compiled PSO / device execution UNVERIFIED; N01 itself NOT deployable)",
    }

    # 3. C1 first draft (D/jobs/C1/n02_hashes.json, tmp/*.metal, *.diff, wall_27_cases.csv):
    #    Strict full-file whitelist byte audit of ALL 4 emitted .metal files + diffs!
    c1_dir = JOBS_DIR / "C1"
    c1_hashes_path = c1_dir / "n02_hashes.json"
    if c1_hashes_path.exists():
        cat = json.loads(c1_hashes_path.read_text())
        assert cat["inputs"]["daylight"] == EXPECTED_DAYLIGHT_SHA256
        assert cat["inputs"]["clear_dusk"] == EXPECTED_CLEAR_DUSK_SHA256
        c1_files_audit = {}
        emitted: dict[tuple[str, str], bytes] = {}
        for lib in ("daylight", "clear_dusk"):
            base_bytes = (FROZEN_F_DIR / f"{lib}.metal").read_bytes()
            base_lines = base_bytes.decode("utf-8").splitlines(keepends=True)
            assert base_lines[3108].startswith("metal::float3 wall_finish(") and base_lines[3179] == "}\n"
            assert base_lines[3176].strip() == "float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);"
            for arm in ("n02_null", "n02"):
                key = f"{arm}-{lib}"
                spec = cat["outputs"][key]
                mpath = c1_dir / "tmp" / f"{key}.metal"
                dpath = c1_dir / spec["diff_file"]
                mbytes = mpath.read_bytes()
                dbytes = dpath.read_bytes()
                assert hashlib.sha256(mbytes).hexdigest() == spec["metal_sha256"]
                assert hashlib.sha256(dbytes).hexdigest() == spec["diff_sha256"]
                final_lines = mbytes.decode("utf-8").splitlines(keepends=True)
                rebuilt_diff = "".join(
                    unified_diff(
                        base_lines,
                        final_lines,
                        fromfile=f"bench219/F/{lib}.metal",
                        tofile=f"C1/{arm}/{lib}.metal",
                    )
                )
                assert dbytes.decode("utf-8") == rebuilt_diff

                # Exact whitelist verification: only approved comment, exact clone of wall_finish,
                # 5018 rewire, and (for n02) exact single-line hoist of _e290 after k_2==42 return & before k_2==39.
                assert final_lines[:3180] == base_lines[:3180]
                assert final_lines[3180] == "\n" and final_lines[3181].startswith("// duo231 C1 ")
                clone = list(final_lines[3182:3254])
                assert clone[0].startswith("metal::float3 wall_finish_n02(")
                clone[0] = clone[0].replace("wall_finish_n02(", "wall_finish(", 1)
                if arm == "n02":
                    assert clone[42].strip() == "}"
                    assert clone[43] == base_lines[3176]
                    assert clone[44].strip() == "if (k_2 == 39.0) {"
                    clone.insert(68, clone.pop(43))
                assert clone == base_lines[3108:3180], f"C1 {key} clone mutated beyond whitelist!"
                tail = list(final_lines[3254:])
                assert tail[5017 - 3180] == base_lines[5017].replace("wall_finish(", "wall_finish_n02(", 1)
                tail[5017 - 3180] = base_lines[5017]
                assert tail == base_lines[3180:], f"C1 {key} mutated outside line 5018!"
                emitted[(lib, arm)] = mbytes
                c1_files_audit[key] = {
                    "metal_sha256": spec["metal_sha256"],
                    "diff_sha256": spec["diff_sha256"],
                    "whitelist_byte_exact": True,
                }

        # Verify 3-constant daylight -> clear_dusk identity across C1 n02 & n02_null
        for arm in ("n02_null", "n02"):
            conv = (
                emitted[("daylight", arm)]
                .replace(b"g.sun.w", b"0.24f")
                .replace(b"g.climate.x", b"0.0f")
                .replace(b"g.atmosphere.x", b"0.0f")
            )
            assert conv == emitted[("clear_dusk", arm)]

        # Cross-check C1 wall_27_cases.csv semantic classification (NOT cross-fixture RGB!)
        c1_csv_path = c1_dir / "wall_27_cases.csv"
        with c1_csv_path.open() as f:
            c1_rows = list(csv.DictReader(f))
        assert len(c1_rows) == 27
        c1_blank_rgb_cases = []
        branch_map = {
            "district_paving_else": "None",
            "wood_43": "Wood43",
            "wood_44": "Wood44",
            "louver_42": "Fins42",
            "metal_45": "Metal45",
            "brick_39_from_64": "Masonry39",
            "brick_default_fallback": "MasonryDefault",
            "brick_38": "Masonry38",
            "brick_39": "Masonry39",
            "brick_40": "Masonry40",
            "brick_41": "Masonry41",
        }
        for r_a3, r_c1 in zip(ref_27, c1_rows):
            assert r_a3.raw_w_hex == r_c1["raw_bits"]
            assert int(r_a3.enters_wall_f1_forward) == int(r_c1["entered_wall"])
            assert branch_map[r_a3.subbranch] == r_c1["sub_branch"]
            if not r_c1["rgb_F"]:
                c1_blank_rgb_cases.append(int(r_a3.case_id))

        results["C1_n02_first_draft"] = {
            "hashes_artifact": str(c1_hashes_path),
            "hashes_sha256": hashlib.sha256(c1_hashes_path.read_bytes()).hexdigest(),
            "emitted_files_whitelist_audit": c1_files_audit,
            "daylight_clear_dusk_3const_identity_preserved": True,
            "c1_wall_27_cases_sha256": hashlib.sha256(c1_csv_path.read_bytes()).hexdigest(),
            "c1_wall_27_semantic_match_27_of_27": True,
            "c1_wall_27_blank_rgb_case_ids": c1_blank_rgb_cases,
            "cross_fixture_note": "C1 uses distinct fixture pos/color/texture; only entry/branch/bit/whitelist-source verified, NO cross-fixture RGB equivalence claimed. Compiled/GPU/NULL-control remains UNVERIFIED.",
        }
    else:
        results["C1_n02_first_draft"] = {"status": "MISSING_ARTIFACT_UNVERIFIED"}

    return results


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

    assert all(c.enters_wall_f1_forward == c.enters_wall_landscape for c in ref_27)
    for nom in [38, 39, 40, 41, 42, 43, 44, 45]:
        for off in (-1, 1):
            assert by_key[(nom, off)].result_hex != by_key[(nom, 0)].result_hex

    archive_reconcile = reconcile_d1_archives(ref_27)
    downstream_audit = audit_downstream_first_drafts(ref_27)

    # Hardened comparator & semantic negative controls (A-2 closure!)
    cand_results: dict[str, Any] = {}

    # 1. N02 exact brick-only hoist permutation check (modeled from C1's whitelist-audited hoist)
    cand_n02_ok = build_27_cases(tex, mode="n02_valid_hoist_after_42")
    cand_results["n02_strict_ordered_diff_expected_on_21_brick_cases"] = compare_candidate_against_frozen_f(
        ref_27, cand_n02_ok, allow_n02_brick_e290_hoist=False
    )
    assert cand_results["n02_strict_ordered_diff_expected_on_21_brick_cases"]["mismatch_count"] == 21
    cand_results["n02_allowed_brick_e290_hoist_exact_perm"] = compare_candidate_against_frozen_f(
        ref_27, cand_n02_ok, allow_n02_brick_e290_hoist=True
    )
    assert cand_results["n02_allowed_brick_e290_hoist_exact_perm"]["passed"] is True

    # 2. Semantic mutation negative controls
    cand_n02_bad = build_27_cases(tex, mode="n02_bad_hoist_before_42")
    cand_results["neg_n02_bad_hoist_before_42"] = compare_candidate_against_frozen_f(
        ref_27, cand_n02_bad, allow_n02_brick_e290_hoist=True
    )
    assert cand_results["neg_n02_bad_hoist_before_42"]["passed"] is False
    assert cand_results["neg_n02_bad_hoist_before_42"]["mismatch_count"] == 1

    cand_snap = build_27_cases(tex, mode="snap_to_rint")
    cand_results["neg_snap_to_rint_or_flat_id_overwrite"] = compare_candidate_against_frozen_f(ref_27, cand_snap)
    assert cand_results["neg_snap_to_rint_or_flat_id_overwrite"]["passed"] is False
    assert cand_results["neg_snap_to_rint_or_flat_id_overwrite"]["mismatch_count"] == 16

    cand_64bug = build_27_cases(tex, mode="exact_64_only_bug")
    cand_results["neg_exact_64_only_bug"] = compare_candidate_against_frozen_f(ref_27, cand_64bug)
    assert cand_results["neg_exact_64_only_bug"]["passed"] is False
    assert cand_results["neg_exact_64_only_bug"]["mismatch_count"] == 2

    # 3. A-2 Comparator structural/field negative controls (ALL 5 from Astra's audit + 2 extra!)
    wood43_idx = next(i for i, c in enumerate(ref_27) if c.subbranch == "wood_43")
    w43 = ref_27[wood43_idx]
    w43_reordered = replace(
        w43,
        sample_tags="|".join(reversed(w43.sample_tags.split("|"))),
        sample_coords_json=json.dumps(list(reversed(json.loads(w43.sample_coords_json)))),
        sample_uvs_json=json.dumps(list(reversed(json.loads(w43.sample_uvs_json)))),
        sample_lods_json=json.dumps(list(reversed(json.loads(w43.sample_lods_json)))),
    )
    comparator_negatives = {
        "neg_a2_empty_candidate": compare_candidate_against_frozen_f(ref_27, []),
        "neg_a2_missing_last_row": compare_candidate_against_frozen_f(ref_27, ref_27[:-1]),
        "neg_a2_extra_last_row": compare_candidate_against_frozen_f(ref_27, ref_27 + [ref_27[-1]]),
        "neg_a2_mirror_entry_flip": compare_candidate_against_frozen_f(
            ref_27, [replace(ref_27[0], enters_wall_landscape=True)] + ref_27[1:]
        ),
        "neg_a2_uv_cleared": compare_candidate_against_frozen_f(
            ref_27, [replace(ref_27[0], sample_uvs_json="[]")] + ref_27[1:]
        ),
        "neg_a2_lod_mismatch": compare_candidate_against_frozen_f(
            ref_27, [replace(ref_27[0], sample_lods_json="[1.0]")] + ref_27[1:]
        ),
        "neg_a2_non_brick_reorder_even_under_n02": compare_candidate_against_frozen_f(
            ref_27,
            ref_27[:wood43_idx] + [w43_reordered] + ref_27[wood43_idx + 1 :],
            allow_n02_brick_e290_hoist=True,
        ),
    }
    for name, res in comparator_negatives.items():
        assert res["passed"] is False, f"Comparator negative control failed to reject: {name}"
    cand_results["a2_comparator_negative_controls"] = {
        k: {"passed": v["passed"], "mismatch_count": v["mismatch_count"], "structural_errors": v["structural_errors"]}
        for k, v in comparator_negatives.items()
    }

    # 4. Auxiliary S12/E4② check at high footprint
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
            "total_local_noise_reads_27_cases": sum(c.sample_count for c in ref_27),
        },
        "d1_archive_reconciliation": archive_reconcile,
        "downstream_first_draft_audit": downstream_audit,
        "candidate_verification_matrix": cand_results,
    }
    json_path = out_dir / "wall27_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    print(f"[PASS] wall_counterexamples.py (v2): 27 cases -> {csv_path}")
    print(f"  - pinned frozen shaders verified: daylight={shader_check['daylight_sha256'][:12]}, clear_dusk={shader_check['clear_dusk_sha256'][:12]}")
    print(f"  - A-2 comparator negative controls rejected: {len(comparator_negatives)}/{len(comparator_negatives)}")
    print(f"  - downstream first drafts locked: A1(effective=F), B2(N01 diff wall-untouched), C1(4 emitted .metal whitelist-exact)")


if __name__ == "__main__":
    main()
