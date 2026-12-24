#!/usr/bin/env python3
"""
A3 Wall-Interior 27 Counterexamples & Frozen-F Semantics Evaluator (Offline CPU, v3).

Closes ALL semantics2-astra/gates.{py,json} walltests & a3_binding.{py,json} findings:
  1. Validates BOTH ref and cand against the canonical hardcoded 27-case table
     (case_id 1..27, exact nominal/ulp_offset/raw_w_hex) -> closes `noncanonical_both`.
  2. Strictly validates scalar numeric fields (`raw_w`, `wall_k2_arg`, `result_r/g/b`)
     and hex consistency (`f32_hex(val) == *_hex`), rejecting `bool` masquerading as
     numeric (`bool_lod` where `False == 0.0`) and `null`/non-list JSON (`empty_lod`
     no longer raises TypeError, returns `passed=False`).
  3. Fixes `misleading_authored_wood_negative`: mutates a valid N02 trace (`cand_n02_ok`)
     for a true single-fault (`mismatch_count == 1`, strictly case 17 `wood_43`) negative
     control, plus single-fault `wrong_brick_order` (`mismatch_count == 1`).
  4. Hardens downstream first-draft binding (`a3_binding.py`):
     - A1 `p1_table.csv`: asserts exact 44 unique `(library, page)` pairs (rejects duplicate pages!).
     - B2 `n01-{daylight,clear_dusk}.diff`: full-file whitelist diff verification (replays diff
       against frozen F and asserts ONLY the exact 3 approved hunks: `N01_KEEP31` decl + 2909 + 5056;
       rejects any injected extra hunk such as `q_18 * 11 -> 12`!).
     - C1 `n02`/`n02_null` 4 emitted `.metal` files + diffs: full-file whitelist byte audit.

Run with: TMPDIR=<OUT>/tmp python3 -B wall_counterexamples.py --out-dir <OUT>
"""

from __future__ import annotations

import argparse
import csv
from difflib import unified_diff
import hashlib
import json
import math
import os
import pathlib
import struct
import sys
from dataclasses import dataclass, asdict, replace
from typing import Any

FROZEN_F_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F"
)
D1_REPLY_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply"
)
JOBS_DIR = pathlib.Path(
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs"
)

EXPECTED_DAYLIGHT_SHA256 = "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
EXPECTED_CLEAR_DUSK_SHA256 = "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc"
EXPECTED_NOISE_TEX_SHA256 = "f6362777f74c5c6174957abdcff24d179987f25c27f12570ee75094030117e11"

# ---------------------------------------------------------------------------
# Exact IEEE-754 float32 primitives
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
    max_lt_one = f32_from_hex("3f7fffff")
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
    d = f32(distance)
    hw = f32(half_width)
    px = f32(pixel)
    radius_2 = max(f32(0.012), f32(px * f32(0.5)))
    e14 = f32_sat(f32(hw / radius_2))
    ss = f32_smoothstep(f32(hw - radius_2), f32(hw + radius_2), f32(abs(d)))
    return f32(f32(f32(1.0) - ss) * e14)


# Canonical 27-case identity table (hardcoded reference — ref itself MUST match!)
CANONICAL_27_SPEC: tuple[tuple[int, int, int, str], ...] = tuple(
    (
        idx,
        nom,
        off,
        f32_hex(
            f32_next_down(f32(float(nom)))
            if off == -1
            else (f32_next_up(f32(float(nom))) if off == 1 else f32(float(nom)))
        ),
    )
    for idx, (nom, off) in enumerate(
        [(n, o) for n in (38, 39, 40, 41, 42, 43, 44, 45, 64) for o in (-1, 0, 1)],
        start=1,
    )
)


# ---------------------------------------------------------------------------
# Deterministic 256x256 synthetic noise_tex fixture
# ---------------------------------------------------------------------------

def build_fixed_noise_tex() -> tuple[list[float], str]:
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
    assert digest == EXPECTED_NOISE_TEX_SHA256
    return tex, digest


class NoiseSampler:
    def __init__(self, tex: list[float]):
        self.tex = tex
        self.log: list[dict[str, Any]] = []

    def sample_noise(self, px: float, py: float, tag: str, lod: float = 0.0) -> float:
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
        val = f32_mix(f32_mix(c00, c10, fx), f32_mix(c01, c11, fx), fy)

        self.log.append(
            {
                "tag": tag,
                "p_raw": [p0, p1],
                "uv": [u0, u1],
                "lod": lod_v,
                "value": val,
            }
        )
        return val


FIXED_INPUTS = {
    "colour": (f32(0.62), f32(0.54), f32(0.46)),
    "p": (f32(137.80), f32(18.366), f32(-84.19)),
    "n": (f32(0.0), f32(0.0), f32(1.0)),
    "fp": f32(0.04),
}


def d1_old_comparator_path(w: float, ny: float = 0.0) -> str:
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
        e290 = (
            hoisted_e290
            if hoisted_e290 is not None
            else sampler.sample_noise(f32(q_x * f32(11.0)), f32(q_y * f32(11.0)), "brick_e290")
        )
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


def _is_real_num(x: Any) -> bool:
    return (type(x) in (int, float)) and math.isfinite(float(x))


def _unpack_samples(tr: WallEvalTrace) -> list[tuple[str, list[float], list[float], float]] | None:
    if not isinstance(tr.sample_tags, str) or type(tr.sample_count) is not int or tr.sample_count < 0:
        return None
    tags = tr.sample_tags.split("|") if tr.sample_tags else []
    try:
        coords = json.loads(tr.sample_coords_json)
        uvs = json.loads(tr.sample_uvs_json)
        lods = json.loads(tr.sample_lods_json)
    except Exception:
        return None
    if not (isinstance(coords, list) and isinstance(uvs, list) and isinstance(lods, list)):
        return None
    if not (len(tags) == len(coords) == len(uvs) == len(lods) == tr.sample_count):
        return None
    out = []
    for t, c, u, lod in zip(tags, coords, uvs, lods):
        if not isinstance(t, str) or not t:
            return None
        if not (isinstance(c, list) and len(c) == 2 and _is_real_num(c[0]) and _is_real_num(c[1])):
            return None
        if not (isinstance(u, list) and len(u) == 2 and _is_real_num(u[0]) and _is_real_num(u[1])):
            return None
        # Reject bool masquerading as numeric (e.g. False == 0.0)!
        if not _is_real_num(lod):
            return None
        out.append((t, [float(c[0]), float(c[1])], [float(u[0]), float(u[1])], float(lod)))
    return out


def _check_trace_internal_consistency(tr: WallEvalTrace, prefix: str) -> list[str]:
    errs = []
    if not _is_real_num(tr.raw_w) or f32_hex(tr.raw_w) != tr.raw_w_hex:
        errs.append(f"{prefix}_raw_w_hex_inconsistent: raw_w={tr.raw_w!r}, hex={tr.raw_w_hex!r}")
    if tr.wall_k2_arg is None:
        if tr.wall_k2_hex != "":
            errs.append(f"{prefix}_k2_none_with_nonempty_hex")
    else:
        if not _is_real_num(tr.wall_k2_arg) or f32_hex(tr.wall_k2_arg) != tr.wall_k2_hex:
            errs.append(f"{prefix}_k2_hex_inconsistent: arg={tr.wall_k2_arg!r}, hex={tr.wall_k2_hex!r}")
    if not (_is_real_num(tr.result_r) and _is_real_num(tr.result_g) and _is_real_num(tr.result_b)):
        errs.append(f"{prefix}_rgb_non_numeric")
    else:
        rgb_hex = ",".join(f32_hex(v) for v in (tr.result_r, tr.result_g, tr.result_b))
        if rgb_hex != tr.result_hex:
            errs.append(f"{prefix}_rgb_hex_inconsistent: computed={rgb_hex}, field={tr.result_hex!r}")
    return errs


def compare_candidate_against_frozen_f(
    ref: list[WallEvalTrace],
    cand: list[WallEvalTrace],
    *,
    allow_n02_brick_e290_hoist: bool = False,
) -> dict[str, Any]:
    """
    Hardened 27-case comparator (v3):
      - Validates BOTH ref and cand against hardcoded CANONICAL_27_SPEC (closes noncanonical_both!).
      - Validates all scalar float fields (`raw_w`, `wall_k2_arg`, `result_r/g/b`) and hex parity.
      - Rejects bools masquerading as numbers (`bool_lod`) and malformed/null JSON (`empty_lod`).
      - Permits ONLY exact brick-branch N02 permutation `[e275,e287,e290] -> [e290,e275,e287]`.
    """
    structural_errors: list[str] = []
    if not isinstance(ref, list) or len(ref) != 27:
        structural_errors.append(f"REF_LENGTH_INVALID: expected 27, got {len(ref) if isinstance(ref, list) else type(ref)}")
    if not isinstance(cand, list) or len(cand) != 27:
        structural_errors.append(f"CAND_LENGTH_INVALID: expected 27, got {len(cand) if isinstance(cand, list) else type(cand)}")
    if structural_errors:
        return {
            "passed": False,
            "mismatch_count": max(1, abs((len(ref) if isinstance(ref, list) else 0) - (len(cand) if isinstance(cand, list) else 0))),
            "structural_errors": structural_errors,
            "mismatches": [],
        }

    # Canonical 27-case table check on BOTH ref and cand (closes noncanonical_both, dupID, dupRaw!)
    for side_name, seq in (("ref", ref), ("cand", cand)):
        actual_spec = tuple((x.case_id, x.nominal, x.ulp_offset, x.raw_w_hex) for x in seq)
        if actual_spec != CANONICAL_27_SPEC:
            structural_errors.append(f"{side_name.upper()}_NONCANONICAL_27_SPEC")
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
        diffs.extend(_check_trace_internal_consistency(r, "ref"))
        diffs.extend(_check_trace_internal_consistency(c, "cand"))
        for fld in [
            "raw_w",
            "rint_material_1",
            "enters_wall_f1_forward",
            "enters_wall_landscape",
            "mapped_64_to_39",
            "wall_k2_arg",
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
            "result_r",
            "result_g",
            "result_b",
            "result_hex",
        ]:
            rv, cv = getattr(r, fld), getattr(c, fld)
            if type(rv) is not type(cv) or rv != cv:
                diffs.append(f"{fld}: ref={rv!r} vs cand={cv!r}")

        r_samp = _unpack_samples(r)
        c_samp = _unpack_samples(c)
        if r_samp is None or c_samp is None:
            diffs.append(f"malformed_sample_vectors: ref_ok={r_samp is not None}, cand_ok={c_samp is not None}")
        else:
            if allow_n02_brick_e290_hoist and r.subbranch.startswith("brick_") and len(r_samp) == 3:
                expected_perm = [r_samp[2], r_samp[0], r_samp[1]]
                if c_samp != expected_perm:
                    diffs.append(f"n02_brick_sample_perm_mismatch: expected={expected_perm} vs cand={c_samp}")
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
    assert day_sha == EXPECTED_DAYLIGHT_SHA256
    assert dusk_sha == EXPECTED_CLEAR_DUSK_SHA256

    day_text = day_bytes.decode("utf-8")
    dusk_text = dusk_bytes.decode("utf-8")
    assert (
        dusk_text
        == day_text.replace("g.sun.w", "0.24f")
        .replace("g.climate.x", "0.0f")
        .replace("g.atmosphere.x", "0.0f")
    )
    day_lines = day_text.splitlines()
    dusk_lines = dusk_text.splitlines()
    assert day_lines[3108:3183] == dusk_lines[3108:3183]
    assert day_lines[5014:5020] == dusk_lines[5014:5020]
    assert day_lines[6292:6298] == dusk_lines[6292:6298]

    return {
        "daylight_sha256": day_sha,
        "clear_dusk_sha256": dusk_sha,
        "clear_dusk_3const_identity": True,
        "wall_finish_identical_day_dusk": True,
    }


def reconcile_d1_archives(ref_cases: list[WallEvalTrace]) -> dict[str, Any]:
    ulp_path = D1_REPLY_DIR / "ulp.csv"
    ulp_rows = {(int(r["nominal"]), int(r["offset"])): r for r in csv.DictReader(ulp_path.open())}
    overlap = []
    for c in ref_cases:
        if (c.nominal, c.ulp_offset) in ulp_rows:
            row = ulp_rows[(c.nominal, c.ulp_offset)]
            assert row["bits"] == c.raw_w_hex and row["original"] == c.d1_old_path
            assert int(row["changed_by_unsafe"]) == c.d1_old_changed_by_unsafe
            overlap.append((c.nominal, c.ulp_offset, c.missed_by_d1_old_comparator))

    samples_path = D1_REPLY_DIR / "samples.csv"
    mat_totals: dict[int, dict[str, int]] = {}
    for r in csv.DictReader(samples_path.open()):
        m = int(r["material"])
        d = mat_totals.setdefault(m, {"interior_samples": 0, "identical_input": 0, "non_exact_input": 0, "unsafe_path_changes": 0})
        ins, ide = int(r["interior_samples"]), int(r["identical_input"])
        d["interior_samples"] += ins
        d["identical_input"] += ide
        d["non_exact_input"] += ins - ide
        d["unsafe_path_changes"] += int(r["unsafe_path_changes"])
    assert mat_totals[40]["non_exact_input"] == 36888 and mat_totals[40]["unsafe_path_changes"] == 0
    assert mat_totals[43]["non_exact_input"] == 1161 and mat_totals[43]["unsafe_path_changes"] == 0

    return {
        "ulp_overlap_count": len(overlap),
        "ulp_overlap_missed_count": sum(1 for _, _, m in overlap if m),
        "samples_material_totals": {str(k): v for k, v in sorted(mat_totals.items())},
        "wall_guard_reconciled": True,
    }


def _verify_b2_n01_diff_whitelist(base_lines: list[str], diff_text: str, lib: str) -> dict[str, Any]:
    """
    Strict full-diff whitelist verification for B2/ability/n01-{daylight,clear_dusk}.diff
    (closes a3_binding B2_extra_hunk_when_reissued!).
    Reconstructs the exact expected unified diff from frozen F with ONLY the 3 approved hunks
    (N01_KEEP31 decl at 2831, guard at 2909, guard at 5056) and requires byte-for-byte equality!
    """
    patched = list(base_lines)
    assert patched[2831] == "}\n" and patched[2832] == "\n"
    assert patched[2908] == "    if (k_6 == 31.0) {\n"
    assert patched[5055] == "    if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) || (s_22.paint.w == 31.0)) {\n"
    patched[5055] = "    if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) || (N01_KEEP31 && (s_22.paint.w == 31.0))) {\n"
    patched[2908] = "    if (N01_KEEP31 && (k_6 == 31.0)) {\n"
    patched.insert(2833, "constant bool N01_KEEP31 [[function_constant(231)]];\n")
    patched.insert(2834, "\n")

    expected_diff = "".join(
        unified_diff(base_lines, patched, fromfile=f"F/{lib}.metal", tofile=f"N01/{lib}.metal")
    )
    exact_match = diff_text == expected_diff
    return {
        "whitelist_exact_3hunk_match": exact_match,
        "touches_wall_finish_or_entry": not exact_match,
    }


def audit_downstream_first_drafts(ref_27: list[WallEvalTrace]) -> dict[str, Any]:
    results: dict[str, Any] = {}

    # 1. A1/p1_table.csv: assert exact 44 UNIQUE (library, page) pairs (closes A1_duplicate_page_when_reissued!)
    a1_p1_path = JOBS_DIR / "A1/p1_table.csv"
    with a1_p1_path.open() as f:
        a1_rows = [r for r in csv.DictReader(f) if r["arm"] == "A1"]
    expected_pairs = {(lib, p) for lib in ("daylight", "clear_dusk") for p in range(1, 23)}
    def _check_a1_p1_unique_44(rows_list: list[dict[str, str]]) -> bool:
        return len(rows_list) == 44 and {(r["library"], int(r["page"])) for r in rows_list} == expected_pairs
    assert _check_a1_p1_unique_44(a1_rows), "A1/p1_table.csv missing or duplicate (library, page)"
    # Negative control: replacing page 2 with duplicate page 1 MUST fail!
    dup_a1 = list(a1_rows)
    dup_a1[1] = dict(dup_a1[0])
    assert _check_a1_p1_unique_44(dup_a1) is False, "A1 duplicate-page negative control failed!"
    assert all(r["effective"] == "F" and r["removed_capabilities"] == "0" for r in a1_rows)
    assert all(
        (r["library"] == "daylight" and r["shader"] == EXPECTED_DAYLIGHT_SHA256)
        or (r["library"] == "clear_dusk" and r["shader"] == EXPECTED_CLEAR_DUSK_SHA256)
        for r in a1_rows
    )
    results["A1_first_draft"] = {
        "sha256": hashlib.sha256(a1_p1_path.read_bytes()).hexdigest(),
        "unique_lib_page_pairs_44": True,
        "duplicate_page_negative_rejected": True,
        "effective_all_F_zero_removed_caps": True,
        "wall_semantics_status": "PRESERVED_BY_F_FALLBACK (no custom A1 wall shader submitted; device UNVERIFIED)",
    }

    # 2. B2/ability/n01-{daylight,clear_dusk}.diff: exact 3-hunk whitelist reconstruction
    b2_diffs = {}
    for lib in ("daylight", "clear_dusk"):
        base_lines = (FROZEN_F_DIR / f"{lib}.metal").read_text().splitlines(keepends=True)
        dp = JOBS_DIR / f"B2/ability/n01-{lib}.diff"
        chk = _verify_b2_n01_diff_whitelist(base_lines, dp.read_text(), lib)
        assert chk["whitelist_exact_3hunk_match"] is True, f"B2 n01-{lib}.diff failed 3-hunk whitelist!"
        b2_diffs[lib] = {"sha256": hashlib.sha256(dp.read_bytes()).hexdigest(), **chk}
    results["B2_ability_n01_first_draft"] = {
        "diffs": b2_diffs,
        "wall_semantics_status": "EXACT_3HUNK_WHITELIST_WALL_UNTOUCHED (compiled PSO / device UNVERIFIED; N01 NOT deployable)",
    }

    # 3. C1/n02 & n02_null 4 emitted .metal files + diffs: full-file whitelist byte audit
    c1_dir = JOBS_DIR / "C1"
    cat = json.loads((c1_dir / "n02_hashes.json").read_text())
    assert cat["inputs"]["daylight"] == EXPECTED_DAYLIGHT_SHA256
    assert cat["inputs"]["clear_dusk"] == EXPECTED_CLEAR_DUSK_SHA256
    c1_files_audit = {}
    emitted: dict[tuple[str, str], bytes] = {}
    for lib in ("daylight", "clear_dusk"):
        base_lines = (FROZEN_F_DIR / f"{lib}.metal").read_text().splitlines(keepends=True)
        for arm in ("n02_null", "n02"):
            key = f"{arm}-{lib}"
            spec = cat["outputs"][key]
            mbytes = (c1_dir / "tmp" / f"{key}.metal").read_bytes()
            dbytes = (c1_dir / spec["diff_file"]).read_bytes()
            assert hashlib.sha256(mbytes).hexdigest() == spec["metal_sha256"]
            assert hashlib.sha256(dbytes).hexdigest() == spec["diff_sha256"]
            final_lines = mbytes.decode("utf-8").splitlines(keepends=True)
            assert dbytes.decode("utf-8") == "".join(
                unified_diff(base_lines, final_lines, fromfile=f"bench219/F/{lib}.metal", tofile=f"C1/{arm}/{lib}.metal")
            )
            assert final_lines[:3180] == base_lines[:3180]
            assert final_lines[3180] == "\n" and final_lines[3181].startswith("// duo231 C1 ")
            clone = list(final_lines[3182:3254])
            clone[0] = clone[0].replace("wall_finish_n02(", "wall_finish(", 1)
            if arm == "n02":
                assert clone[42].strip() == "}" and clone[43] == base_lines[3176] and clone[44].strip() == "if (k_2 == 39.0) {"
                clone.insert(68, clone.pop(43))
            assert clone == base_lines[3108:3180]
            tail = list(final_lines[3254:])
            assert tail[5017 - 3180] == base_lines[5017].replace("wall_finish(", "wall_finish_n02(", 1)
            tail[5017 - 3180] = base_lines[5017]
            assert tail == base_lines[3180:]
            emitted[(lib, arm)] = mbytes
            c1_files_audit[key] = {"metal_sha256": spec["metal_sha256"], "whitelist_byte_exact": True}
    for arm in ("n02_null", "n02"):
        assert (
            emitted[("daylight", arm)]
            .replace(b"g.sun.w", b"0.24f")
            .replace(b"g.climate.x", b"0.0f")
            .replace(b"g.atmosphere.x", b"0.0f")
            == emitted[("clear_dusk", arm)]
        )
    # Also cross-check frozen C1/reply/wall_27_cases.csv (out-of-wall DistrictPavingElseTail + RGB)
    c1_reply_csv = c1_dir / "reply/wall_27_cases.csv"
    with c1_reply_csv.open() as f:
        c1_reply_rows = list(csv.DictReader(f))
    assert len(c1_reply_rows) == 27
    for ref_c, c1r in zip(ref_27, c1_reply_rows):
        assert int(c1r["nominal"]) == ref_c.nominal and int(c1r["ulp_offset"]) == ref_c.ulp_offset
        assert c1r["raw_bits"] == ref_c.raw_w_hex
        assert (c1r["entered_wall"] == "1") == ref_c.enters_wall_f1_forward
        assert c1r["rgb_F_hex"] == c1r["rgb_N02_hex"]
        if not ref_c.enters_wall_f1_forward:
            assert c1r["outer_branch"] == "DistrictPaving" and c1r["sub_branch"] == "DistrictPavingElseTail"
            assert c1r["rgb_F_hex"] == "3f10ddd9,3ecccfb7,3e9fda50"
    results["C1_n02_first_draft"] = {
        "emitted_files_whitelist_audit": c1_files_audit,
        "daylight_clear_dusk_3const_identity_preserved": True,
        "c1_reply_wall_27_csv_sha256": hashlib.sha256(c1_reply_csv.read_bytes()).hexdigest(),
        "c1_reply_wall_27_out_of_wall_and_rgb_verified": True,
        "note": "Source whitelist byte-exact + C1/reply table aligned; compiled/GPU/NULL-control remains UNVERIFIED.",
    }

    return results


def _guard_output_dir(out_dir: pathlib.Path, *, allow_author_in_v4: bool, target_files: tuple[str, ...]) -> None:
    """Reject writing inside A3_ROOT (including APFS case-insensitive & symlink aliases) or overwriting existing outputs."""
    a3_roots = {
        os.path.realpath(str(JOBS_DIR / "A3")),
        os.path.realpath(str(pathlib.Path(__file__).resolve().parent.parent)),
    }
    v4_dir = os.path.realpath(str(pathlib.Path(__file__).resolve().parent))
    out_raw = os.path.abspath(str(out_dir))
    out_real = os.path.realpath(out_raw)

    def _same_or_under(cand: str, base: str) -> bool:
        cur = cand
        seen = set()
        while cur and cur not in seen:
            seen.add(cur)
            if os.path.exists(cur):
                try:
                    if os.path.samefile(cur, base):
                        return True
                except OSError:
                    pass
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        c_cf, b_cf = cand.casefold(), base.casefold()
        return c_cf == b_cf or c_cf.startswith(b_cf + os.sep)

    in_a3 = any(_same_or_under(out_raw, r) or _same_or_under(out_real, r) for r in a3_roots)
    if allow_author_in_v4:
        if not (os.path.exists(out_real) and os.path.samefile(out_real, v4_dir)):
            sys.stderr.write(f"ERROR: --author-build-in-v4 only allowed for exact {v4_dir}\n")
            sys.exit(2)
        return

    if in_a3:
        sys.stderr.write(f"ERROR: --out-dir must be OUTSIDE {sorted(a3_roots)} (case/symlink/ancestor rejected before mkdir)\n")
        sys.exit(2)
    for fname in target_files:
        if os.path.lexists(os.path.join(out_real, fname)):
            sys.stderr.write(f"ERROR: refusing to overwrite existing output {os.path.join(out_real, fname)}\n")
            sys.exit(2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=pathlib.Path, required=True)
    ap.add_argument("--author-build-in-v4", action="store_true", help="Internal author-only build flag for D/jobs/A3/v4")
    args = ap.parse_args()
    out_dir: pathlib.Path = args.out_dir
    _guard_output_dir(
        out_dir,
        allow_author_in_v4=args.author_build_in_v4,
        target_files=("wall27_counterexamples.csv", "wall27_summary.json"),
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    shader_check = verify_frozen_shaders()
    tex, tex_sha = build_fixed_noise_tex()
    ref_27 = build_27_cases(tex, mode="frozen_f")
    cand_n02_ok = build_27_cases(tex, mode="n02_valid_hoist_after_42")

    assert len(ref_27) == 27
    archive_reconcile = reconcile_d1_archives(ref_27)
    downstream_audit = audit_downstream_first_drafts(ref_27)

    # Verify N02 valid hoist exact brick permutation
    res_n02_ok = compare_candidate_against_frozen_f(ref_27, cand_n02_ok, allow_n02_brick_e290_hoist=True)
    assert res_n02_ok["passed"] is True

    # Semantic mutation negative controls
    res_bad_hoist = compare_candidate_against_frozen_f(
        ref_27, build_27_cases(tex, mode="n02_bad_hoist_before_42"), allow_n02_brick_e290_hoist=True
    )
    assert res_bad_hoist["passed"] is False and res_bad_hoist["mismatch_count"] == 1
    res_snap = compare_candidate_against_frozen_f(ref_27, build_27_cases(tex, mode="snap_to_rint"))
    assert res_snap["passed"] is False and res_snap["mismatch_count"] == 16
    res_64 = compare_candidate_against_frozen_f(ref_27, build_27_cases(tex, mode="exact_64_only_bug"))
    assert res_64["passed"] is False and res_64["mismatch_count"] == 2

    # ALL gates.py walltests negative controls (incl. all 6 previously failing + true single-fault wood & brick!)
    def reversed_reads(t: WallEvalTrace) -> WallEvalTrace:
        return replace(
            t,
            sample_tags="|".join(t.sample_tags.split("|")[::-1]),
            sample_coords_json=json.dumps(json.loads(t.sample_coords_json)[::-1]),
            sample_uvs_json=json.dumps(json.loads(t.sample_uvs_json)[::-1]),
            sample_lods_json=json.dumps(json.loads(t.sample_lods_json)[::-1]),
        )

    wood_ix = next(i for i, c in enumerate(ref_27) if c.subbranch == "wood_43")
    badboth = [replace(ref_27[0], raw_w_hex="00000000")] + ref_27[1:]

    wall_negatives = {
        "empty": compare_candidate_against_frozen_f(ref_27, []),
        "missing_last": compare_candidate_against_frozen_f(ref_27, ref_27[:-1]),
        "extra_last": compare_candidate_against_frozen_f(ref_27, ref_27 + [ref_27[-1]]),
        "mirror_flip": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], enters_wall_landscape=True)] + ref_27[1:]),
        "uv_cleared": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], sample_uvs_json="[]")] + ref_27[1:]),
        "lod_mismatch": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], sample_lods_json="[1]")] + ref_27[1:]),
        "dup_id": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], case_id=2)] + ref_27[1:]),
        "dup_raw_hex": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], raw_w_hex=ref_27[1].raw_w_hex)] + ref_27[1:]),
        "bad_raw_field": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], raw_w=99.0)] + ref_27[1:]),
        "bad_rgb_field": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], result_r=0.0)] + ref_27[1:]),
        "empty_lod_null_json": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], sample_lods_json="null")] + ref_27[1:]),
        "bool_lod_false": compare_candidate_against_frozen_f(ref_27, [replace(ref_27[0], sample_lods_json="[false]")] + ref_27[1:]),
        "bad_k2_field": compare_candidate_against_frozen_f(ref_27, ref_27[:1] + [replace(ref_27[1], wall_k2_arg=45.0)] + ref_27[2:]),
        "noncanonical_both": compare_candidate_against_frozen_f(badboth, badboth),
        # True single-fault negative controls over valid N02 trace (mismatch_count == 1 strictly!)
        "true_single_wood_negative_over_n02": compare_candidate_against_frozen_f(
            ref_27,
            cand_n02_ok[:wood_ix] + [reversed_reads(cand_n02_ok[wood_ix])] + cand_n02_ok[wood_ix + 1 :],
            allow_n02_brick_e290_hoist=True,
        ),
        "true_single_wrong_brick_order_over_n02": compare_candidate_against_frozen_f(
            ref_27,
            cand_n02_ok[:1] + [reversed_reads(cand_n02_ok[1])] + cand_n02_ok[2:],
            allow_n02_brick_e290_hoist=True,
        ),
    }
    for name, res in wall_negatives.items():
        assert res["passed"] is False, f"wall negative {name} failed to reject!"
    assert wall_negatives["true_single_wood_negative_over_n02"]["mismatch_count"] == 1
    assert wall_negatives["true_single_wood_negative_over_n02"]["mismatches"][0]["case_id"] == 17
    assert wall_negatives["true_single_wrong_brick_order_over_n02"]["mismatch_count"] == 1
    assert wall_negatives["true_single_wrong_brick_order_over_n02"]["mismatches"][0]["case_id"] == 2

    # Extra negative test for B2 diff whitelist rejecting injected extra hunk (a3_binding!)
    day_lines = (FROZEN_F_DIR / "daylight.metal").read_text().splitlines(keepends=True)
    b2_day_diff = (JOBS_DIR / "B2/ability/n01-daylight.diff").read_text()
    tampered_b2 = b2_day_diff.replace(
        "@@ -5053,7 +5055,7 @@",
        "@@ -3177 +3179 @@\n-    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n+    float _e290 = noise(q_18 * 12.0, noise_tex, repeat_samp);\n@@ -5053,7 +5055,7 @@",
    )
    assert _verify_b2_n01_diff_whitelist(day_lines, tampered_b2, "daylight")["whitelist_exact_3hunk_match"] is False

    csv_path = out_dir / "wall27_counterexamples.csv"
    with csv_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(ref_27[0]).keys()), lineterminator="\n")
        w.writeheader()
        for row in ref_27:
            w.writerow(asdict(row))

    # Supplementary E2/Astra 6 witness probes (closing the 6 single-pose blind spots in wall-witness.json)
    ny_roof = f32(math.sqrt(max(0.0, 1.0 - 0.005 * 0.005 - 0.02 * 0.02)))
    e2_6_probes = {
        "m_stagger40_x_face": eval_facade_wall_case(f32(40.0), tex, n=(f32(1.0), f32(0.0), f32(0.0))),
        "m_floor_projection_flat": eval_facade_wall_case(f32(38.0), tex, n=(f32(0.0), f32(1.0), f32(0.0))),
        "m_x_facing_38": eval_facade_wall_case(f32(38.0), tex, n=(f32(1.0), f32(0.0), f32(0.0))),
        "m_metal_flat_roof_45": eval_facade_wall_case(
            f32(45.0), tex, p=(f32(0.1), f32(18.366), f32(0.2575)), n=(f32(0.005), ny_roof, f32(0.02)), fp=f32(0.04)
        ),
        "m_fade_metal_far_45": eval_facade_wall_case(f32(45.0), tex, fp=f32(0.12)),
        "m_fade_louver_far_42": eval_facade_wall_case(f32(42.0), tex, fp=f32(0.12)),
    }
    expected_e2_rgb_hex = {
        "m_stagger40_x_face": "3f3194f8,3f1aab0a,3f03c11b",
        "m_floor_projection_flat": "3f2abd92,3f14b5a0,3efd5b5d",
        "m_x_facing_38": "3ec253e5,3ea940d0,3e902dbb",
        "m_metal_flat_roof_45": "3e572d53,3e45c4ad,3e2eba2e",
        "m_fade_metal_far_45": "3eba21d5,3eab12c0,3e972471",
        "m_fade_louver_far_42": "3f207ce8,3f0bc7a1,3eee24b3",
    }
    for pname, exp_rgb in expected_e2_rgb_hex.items():
        got_rgb = e2_6_probes[pname].result_hex
        assert got_rgb == exp_rgb, f"E2 probe {pname}: got RGB={got_rgb}, expected {exp_rgb}"

    summary = {
        "shader_pins": shader_check,
        "fixed_inputs": {
            "colour": list(FIXED_INPUTS["colour"]),
            "p": list(FIXED_INPUTS["p"]),
            "n": list(FIXED_INPUTS["n"]),
            "fp": FIXED_INPUTS["fp"],
            "noise_tex_256x256_sha256": tex_sha,
        },
        "d1_archive_reconciliation": archive_reconcile,
        "downstream_first_draft_audit": downstream_audit,
        "b2_extra_hunk_negative_rejected": True,
        "e2_6_supplementary_probes_verified": {
            k: {"subbranch": v.subbranch, "result_hex": v.result_hex} for k, v in e2_6_probes.items()
        },
        "wall_comparator_negative_controls": {
            k: {"passed": v["passed"], "mismatch_count": v["mismatch_count"], "structural_errors": v["structural_errors"]}
            for k, v in wall_negatives.items()
        },
        "semantic_mutation_negative_controls": {
            "n02_valid_hoist_exact_perm": res_n02_ok["passed"],
            "neg_n02_bad_hoist_before_42_mismatches": res_bad_hoist["mismatch_count"],
            "neg_snap_to_rint_mismatches": res_snap["mismatch_count"],
            "neg_exact_64_only_mismatches": res_64["mismatch_count"],
        },
    }
    (out_dir / "wall27_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    print(f"[PASS] wall_counterexamples.py (v4): 27 cases -> {csv_path}")
    print(f"  - wall comparator negative controls rejected: {len(wall_negatives)}/{len(wall_negatives)} (incl. 6 gates.py fixes + true single-fault wood/brick)")
    print("  - downstream A1(44 unique pairs) / B2(3-hunk whitelist + extra-hunk neg) / C1(4 .metal whitelist) passed")


if __name__ == "__main__":
    main()
