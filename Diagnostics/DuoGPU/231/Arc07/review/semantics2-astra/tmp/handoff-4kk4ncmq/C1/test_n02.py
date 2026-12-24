"""Independent CPU self-test & read-only verifier for T1 / N02 (C1 reply).

Addresses F-group Astra review findings C-1, C-2, C-3, and AC-4:
1. C-1 (Blocking): Replaces partial heuristic checks with a full-file byte-exact
   whitelist verifier (`verify_whitelist_output`) covering BOTH daylight and clear_dusk
   and BOTH N02_NULL and N02, binding input SHA-256, emitted metal SHA-256, and unified
   diff SHA-256. Explicitly tests all 8 Astra post-generation mutations (4 mutations x 2
   libs) plus N02_NULL/tail/comment mutations and all 6 mixing-ban mutations.
2. C-2 (Required):
   - Computes real local `district_paving` tail (`F:5048, 3094-3097`) for out-of-wall
     core cases 01 (4217ffff) and 24 (42340001), cross-checking against Astra's
     independent hex `3f10ddd9,3ecccfb7,3e9fda50` at fp=0.04.
   - Records BOTH `rgb_F_hex` and `rgb_N02_hex` in `wall_27_cases.csv` and computes
     `rgb_N02_bit_exact` dynamically (never hardcoded `1`).
   - Strictly separates denominators: 75 in-wall RGB pairs + 6 out-of-wall local
     district_paving RGB pairs (81 total local RGB pairs) for core 27x3; 3 in-wall RGB
     pairs vs 3 out-of-wall branch-only checks for the 6 extended cases.
   - Fixes `rint_f32` to preserve IEEE-754 signed zero via `math.copysign`, and
     explicitly notes `-0.0` exits to `district_paving` and does not prove signed-zero
     fidelity inside `wall_finish`.
   - Separates all control counts cleanly by category (no mixed "23 negative controls").
3. AC-4 (Required): Default mode is strictly read-only (`--verify-only`): verifies
   frozen `inputs.sha256`, `code.sha256`, `outputs.sha256`, and byte-exact matches of
   all frozen artifacts without writing or re-signing anything. Writing requires
   explicit `--out-dir <DIR>`.

Pure CPU Python (-B). No GPU, no Metal compiler, no device access.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import io
import json
import math
import pathlib
import struct

import n02_candidate as cand

HERE = pathlib.Path(__file__).resolve().parent
F_SHADERS = cand.F_SHADERS


# ---------- Strict binary32 helpers ----------
def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(x)))[0]


def f32_bits(x: float) -> str:
    return f"{struct.unpack('<I', struct.pack('<f', float(x)))[0]:08x}"


def next_f32(x: float, step: int) -> float:
    """Step by exact IEEE-754 binary32 ULPs."""
    val = f32(x)
    if step == 0:
        return val
    bits = struct.unpack("<I", struct.pack("<f", val))[0]
    for _ in range(abs(step)):
        if step > 0:
            if bits == 0x80000000:
                bits = 0x00000001
            elif (bits & 0x80000000) == 0:
                bits += 1
            else:
                bits -= 1
        else:
            if bits == 0x00000000:
                bits = 0x80000001
            elif (bits & 0x80000000) == 0:
                bits -= 1
            else:
                bits += 1
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def rint_f32(x: float) -> float:
    """IEEE-754 round-to-nearest-even preserving signed zero, matching metal::rint."""
    v = f32(x)
    r = float(round(v))
    return f32(math.copysign(r, v))


def clamp_f32(x: float, lo: float, hi: float) -> float:
    x, lo, hi = f32(x), f32(lo), f32(hi)
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def sat_f32(x: float) -> float:
    return clamp_f32(x, 0.0, 1.0)


def smoothstep_f32(e0: float, e1: float, x: float) -> float:
    e0, e1, x = f32(e0), f32(e1), f32(x)
    t = clamp_f32(f32(f32(x - e0) / f32(e1 - e0)), 0.0, 1.0)
    return f32(f32(t * t) * f32(f32(3.0) - f32(f32(2.0) * t)))


def floor_f32(x: float) -> float:
    return f32(math.floor(f32(x)))


def fract_f32(x: float) -> float:
    x = f32(x)
    return min(f32(x - floor_f32(x)), f32(1.0 - 2.0**-24))


def mix_f32(a: float, b: float, t: float) -> float:
    a, b, t = f32(a), f32(b), f32(t)
    return f32(a + f32(f32(b - a) * t))


def curb_line_f32(distance: float, half_width: float, pixel: float) -> float:
    distance, half_width, pixel = f32(distance), f32(half_width), f32(pixel)
    radius_2 = max(f32(0.012), f32(pixel * f32(0.5)))
    _e14 = sat_f32(f32(half_width / radius_2))
    s = smoothstep_f32(f32(half_width - radius_2), f32(half_width + radius_2), f32(abs(distance)))
    return f32(f32(f32(1.0) - s) * _e14)


# ---------- Deterministic 256x256 RG8Unorm fixture noise table ----------
def build_noise_table() -> list[float]:
    state = 0x20261221
    table = []
    for _ in range(256 * 256):
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        table.append(f32(((state >> 24) & 0xFF) / 255.0))
    return table


NOISE_TEX = build_noise_table()


def sample_noise_bilinear_repeat(u: float, v: float) -> float:
    tx = f32(f32(u) * f32(256.0) - f32(0.5))
    ty = f32(f32(v) * f32(256.0) - f32(0.5))
    x0 = math.floor(tx)
    y0 = math.floor(ty)
    fx = f32(tx - f32(x0))
    fy = f32(ty - f32(y0))
    ix0 = x0 & 255
    iy0 = y0 & 255
    ix1 = (ix0 + 1) & 255
    iy1 = (iy0 + 1) & 255
    c00 = NOISE_TEX[iy0 * 256 + ix0]
    c10 = NOISE_TEX[iy0 * 256 + ix1]
    c01 = NOISE_TEX[iy1 * 256 + ix0]
    c11 = NOISE_TEX[iy1 * 256 + ix1]
    a = mix_f32(c00, c10, fx)
    b = mix_f32(c01, c11, fx)
    return mix_f32(a, b, fy)


def noise_f32(px: float, py: float, log: list[tuple[str, float, float]], tag: str) -> float:
    px, py = f32(px), f32(py)
    ix, iy = floor_f32(px), floor_f32(py)
    vx, vy = fract_f32(px), fract_f32(py)
    sx = f32(f32(vx * vx) * f32(f32(3.0) - f32(f32(2.0) * vx)))
    sy = f32(f32(vy * vy) * f32(f32(3.0) - f32(f32(2.0) * vy)))
    u = f32(f32(f32(ix + sx) + f32(0.5)) / f32(256.0))
    v = f32(f32(f32(iy + sy) + f32(0.5)) / f32(256.0))
    log.append((tag, px, py))
    return sample_noise_bilinear_repeat(u, v)


# ---------- Exact f1_forward wall dispatch + wall_finish + district_paving else tail ----------
def eval_wall_path(
    raw_paint_w: float,
    colour: tuple[float, float, float],
    p: tuple[float, float, float],
    n: tuple[float, float, float],
    fp_7: float,
    variant: str = "F",
    corrupt_rint: bool = False,
) -> dict:
    w = f32(raw_paint_w)
    if corrupt_rint:
        w = rint_f32(w)
    mat1 = rint_f32(w)
    c0, c1, c2 = f32(colour[0]), f32(colour[1]), f32(colour[2])
    px, py, pz = f32(p[0]), f32(p[1]), f32(p[2])
    nx, ny, nz = f32(n[0]), f32(n[1]), f32(n[2])
    fp_7 = f32(fp_7)
    nlog: list[tuple[str, float, float]] = []

    if w >= f32(47.0) and w <= f32(53.0):
        if w in (f32(47.0), f32(49.0), f32(51.0), f32(52.0), f32(53.0)):
            return {"entered_wall": False, "outer_branch": f"Special_{int(w)}", "k_2": None, "rgb_scope": "not_modeled", "rgb": None}
    if mat1 >= f32(32.0):
        if w in (f32(33.0), f32(34.0), f32(35.0)):
            return {"entered_wall": False, "outer_branch": f"Metal33_35_{int(w)}", "k_2": None, "rgb_scope": "not_modeled", "rgb": None}

    entered_wall = (mat1 >= f32(32.0)) and ((w >= f32(38.0) and w <= f32(45.0)) or (mat1 == f32(64.0)))
    if not entered_wall:
        if mat1 >= f32(54.0) and mat1 <= f32(60.0):
            outer = "Kovik54_60"
            return {
                "entered_wall": False,
                "outer_branch": outer,
                "k_2": None,
                "sub_branch": "None",
                "early_return": False,
                "span": None,
                "stagger": None,
                "seam_width": None,
                "lime": None,
                "clarity": None,
                "noise_log": [],
                "rgb_scope": "not_modeled",
                "rgb": None,
            }
        if mat1 in (f32(32.0), f32(37.0), f32(63.0)):
            outer = "FacadeGlass"
            return {
                "entered_wall": False,
                "outer_branch": outer,
                "k_2": None,
                "sub_branch": "None",
                "early_return": False,
                "span": None,
                "stagger": None,
                "seam_width": None,
                "lime": None,
                "clarity": None,
                "noise_log": [],
                "rgb_scope": "not_modeled",
                "rgb": None,
            }

        # Exact district_paving default else tail (F:5048, 3094-3097) applies when k_6=rint(w)
        # is not in any special district_paving branch (e.g. k_6 in {38.0, 45.0}).
        special_paving = (
            (mat1 >= f32(1.0) and mat1 <= f32(5.0))
            or (mat1 >= f32(24.0) and mat1 <= f32(28.0))
            or mat1 in (
                f32(6.0), f32(7.0), f32(8.0), f32(9.0), f32(10.0), f32(11.0),
                f32(12.0), f32(13.0), f32(14.0), f32(15.0), f32(16.0), f32(17.0),
                f32(18.0), f32(19.0), f32(20.0), f32(21.0), f32(22.0), f32(23.0),
                f32(29.0), f32(30.0), f32(31.0), f32(46.0), f32(48.0), f32(50.0),
            )
        )
        if not special_paving:
            # F:3094-3097 exact binary32 evaluation (note: neither F nor N02 alters district_paving)
            _e1137 = curb_line_f32(f32(fract_f32(f32(py * f32(0.193))) - f32(0.5)), f32(0.036), f32(fp_7 * f32(0.193)))
            _e1141 = noise_f32(f32(px * f32(0.23)), f32(pz * f32(0.23)), nlog, "_e1141")
            mul = f32(
                f32(f32(0.85) + f32(f32(0.16) * _e1141))
                - f32(f32(f32(0.21) * _e1137) * f32(f32(1.0) - f32(abs(ny))))
            )
            rgb = (f32(c0 * mul), f32(c1 * mul), f32(c2 * mul))
            return {
                "entered_wall": False,
                "outer_branch": "DistrictPaving",
                "k_2": None,
                "sub_branch": "DistrictPavingElseTail",
                "early_return": False,
                "span": None,
                "stagger": None,
                "seam_width": None,
                "lime": None,
                "clarity": None,
                "noise_log": nlog,
                "rgb_scope": "district_paving_else_tail",
                "rgb": rgb,
            }
        return {
            "entered_wall": False,
            "outer_branch": "DistrictPaving",
            "k_2": None,
            "sub_branch": f"DistrictPavingSpecial_{int(mat1)}",
            "early_return": False,
            "span": None,
            "stagger": None,
            "seam_width": None,
            "lime": None,
            "clarity": None,
            "noise_log": [],
            "rgb_scope": "out_of_wall_not_modeled",
            "rgb": None,
        }

    k_2 = f32(39.0) if (mat1 == f32(64.0)) else w

    span_x, span_y = f32(1.44), f32(0.68)
    horizontal = pz if (abs(nx) > abs(nz)) else px
    qx, qy = (px, pz) if (abs(ny) > f32(0.71)) else (horizontal, py)

    # Early return 1: Wood 43 / 44
    if k_2 == f32(43.0) or k_2 == f32(44.0):
        wx, wy = (qy, qx) if (k_2 == f32(44.0)) else (qx, qy)
        spacing_1 = f32(0.208) if (k_2 == f32(44.0)) else f32(0.169)
        row = f32(wx / spacing_1)
        offset_3 = f32(abs(f32(fract_f32(row) - f32(0.5))))
        fade_2 = f32(f32(1.0) - smoothstep_f32(0.17, 0.87, f32(fp_7 / spacing_1)))
        gap_4 = smoothstep_f32(0.405, 0.495, offset_3)
        bevel = f32(f32(1.0) - smoothstep_f32(0.013, 0.061, f32(abs(f32(offset_3 - f32(0.376))))))
        _e62 = noise_f32(f32(wx * f32(45.0)), f32(wy * f32(1.73)), nlog, "_e62")
        fibre = f32(_e62 - f32(0.5))
        _e72 = noise_f32(f32(floor_f32(row) * f32(7.1)), f32(wy * f32(0.2)), nlog, "_e72")
        board = f32(_e72 - f32(0.5))
        _e79 = noise_f32(f32(wx * f32(0.94)), f32(wy * f32(0.27)), nlog, "_e79")
        wear = f32(_e79 - f32(0.5))
        mul = f32(
            f32(f32(1.0) + f32(f32(0.094) * wear))
            + f32(
                fade_2
                * f32(
                    f32(f32(f32(f32(0.15) * board) - f32(f32(0.36) * gap_4)) + f32(f32(0.124) * bevel))
                    + f32(f32(0.13) * fibre)
                )
            )
        )
        rgb = (f32(c0 * mul), f32(c1 * mul), f32(c2 * mul))
        return {
            "entered_wall": True,
            "outer_branch": "WallFinish",
            "k_2": k_2,
            "sub_branch": "Wood44" if k_2 == f32(44.0) else "Wood43",
            "early_return": True,
            "span": None,
            "stagger": None,
            "seam_width": None,
            "lime": None,
            "clarity": None,
            "noise_log": nlog,
            "rgb_scope": "wall_finish",
            "rgb": rgb,
        }

    # Early return 2: Metal 45
    if k_2 == f32(45.0):
        lateral_1 = (pz if abs(nx) > f32(0.001) else px) if (abs(ny) > f32(0.999)) else horizontal
        rib = f32(abs(f32(fract_f32(f32(lateral_1 / f32(0.515))) - f32(0.5))))
        fold = f32(f32(1.0) - smoothstep_f32(0.01, 0.054, rib))
        gleam = f32(f32(1.0) - smoothstep_f32(0.01, 0.044, f32(abs(f32(rib - f32(0.057))))))
        _e136 = noise_f32(f32(px * f32(0.13)), f32(pz * f32(0.13)), nlog, "_e136")
        _e143 = noise_f32(floor_f32(f32(py * f32(0.27))), f32(0.32), nlog, "_e143")
        t_pat = f32(f32(0.24) + f32(f32(0.38) * _e143))
        pat = (
            mix_f32(c0, 0.135, t_pat),
            mix_f32(c1, 0.147, t_pat),
            mix_f32(c2, 0.143, t_pat),
        )
        _e160 = noise_f32(f32(px * f32(0.4)), f32(pz * f32(0.4)), nlog, "_e160")
        mul = f32(
            f32(f32(f32(0.79) + f32(f32(0.21) * _e136)) + f32(f32(0.14) * _e160))
            + f32(
                f32(f32(f32(0.28) * gleam) - f32(f32(0.52) * fold))
                * f32(f32(1.0) - smoothstep_f32(0.04, 0.275, fp_7))
            )
        )
        rgb = (f32(pat[0] * mul), f32(pat[1] * mul), f32(pat[2] * mul))
        return {
            "entered_wall": True,
            "outer_branch": "WallFinish",
            "k_2": k_2,
            "sub_branch": "Metal45",
            "early_return": True,
            "span": None,
            "stagger": None,
            "seam_width": None,
            "lime": None,
            "clarity": None,
            "noise_log": nlog,
            "rgb_scope": "wall_finish",
            "rgb": rgb,
        }

    # Early return 3: Fins 42
    if k_2 == f32(42.0):
        fins = f32(f32(math.cos(f32(qy * f32(29.4)))) * f32(f32(1.0) - smoothstep_f32(0.04, 0.21, fp_7)))
        mul = f32(f32(0.78) + f32(f32(0.46) * fins))
        rgb = (f32(c0 * mul), f32(c1 * mul), f32(c2 * mul))
        return {
            "entered_wall": True,
            "outer_branch": "WallFinish",
            "k_2": k_2,
            "sub_branch": "Fins42",
            "early_return": True,
            "span": None,
            "stagger": None,
            "seam_width": None,
            "lime": None,
            "clarity": None,
            "noise_log": nlog,
            "rgb_scope": "wall_finish",
            "rgb": rgb,
        }

    # Masonry path
    _e290 = None
    if variant == "N02":
        _e290 = noise_f32(f32(qx * f32(11.0)), f32(qy * f32(11.0)), nlog, "_e290")

    sub = "MasonryDefault"
    if k_2 == f32(39.0):
        span_x, span_y = f32(2.7), f32(1.65)
        sub = "Masonry39"
    if k_2 == f32(40.0):
        span_x, span_y = f32(0.356), f32(0.132)
        sub = "Masonry40"
    if k_2 == f32(41.0):
        span_x, span_y = f32(0.84), f32(1.21)
        sub = "Masonry41"
    if k_2 == f32(38.0):
        sub = "Masonry38"

    y_5 = f32(qy / span_y)
    has_stagger = (k_2 == f32(38.0)) or (k_2 == f32(40.0))
    stagger = f32(f32(f32(0.5) * fract_f32(f32(floor_f32(y_5) * f32(0.5)))) * f32(2.0)) if has_stagger else f32(0.0)
    cell_x = f32(f32(qx / span_x) + stagger)
    cell_y = y_5
    loc_x = f32(abs(f32(fract_f32(cell_x) - f32(0.5))))
    loc_y = f32(abs(f32(fract_f32(cell_y) - f32(0.5))))
    seam_1 = min(f32(f32(f32(0.5) - loc_x) * span_x), f32(f32(f32(0.5) - loc_y) * span_y))
    clarity = f32(f32(1.0) - smoothstep_f32(0.23, 0.98, f32(fp_7 / span_y)))
    seam_w = f32(0.008) if (k_2 == f32(40.0)) else f32(0.019)
    _e269 = curb_line_f32(seam_1, seam_w, fp_7)
    joint_2 = f32(_e269 * clarity)
    _e275 = noise_f32(f32(floor_f32(cell_x) + f32(0.23)), f32(floor_f32(cell_y) + f32(0.23)), nlog, "_e275")
    lime = f32(0.44) if (k_2 == f32(40.0)) else f32(-0.39)
    _e287 = noise_f32(f32(horizontal * f32(1.31)), f32(qy * f32(0.078)), nlog, "_e287")
    if variant != "N02":
        _e290 = noise_f32(f32(qx * f32(11.0)), f32(qy * f32(11.0)), nlog, "_e290")

    assert _e290 is not None
    variation_2 = f32(
        f32(
            f32(1.0)
            + f32(
                f32(f32(f32(0.31) * f32(_e275 - f32(0.5))) + f32(f32(0.084) * f32(_e290 - f32(0.5))))
                * clarity
            )
        )
        + f32(f32(0.12) * f32(_e287 - f32(0.5)))
    )
    mul = f32(variation_2 + f32(lime * joint_2))
    rgb = (f32(c0 * mul), f32(c1 * mul), f32(c2 * mul))
    return {
        "entered_wall": True,
        "outer_branch": "WallFinish",
        "k_2": k_2,
        "sub_branch": sub,
        "early_return": False,
        "span": (span_x, span_y),
        "stagger": stagger,
        "has_stagger_rule": has_stagger,
        "seam_width": seam_w,
        "lime": lime,
        "clarity": clarity,
        "noise_log": nlog,
        "rgb_scope": "wall_finish",
        "rgb": rgb,
    }


# ---------- C-1 FIX: Full-file byte-exact whitelist verifier ----------
def verify_whitelist_output(
    orig_src: str,
    out_src: str,
    lib: str,
    arm: str,
    diff_text: str | None = None,
) -> list[str]:
    """Full-file byte-exact whitelist verification against frozen B F baseline.

    Permits ONLY:
      1. Exact approved comment line after original wall_finish (line 3180)
      2. Byte-identical renamed clone `wall_finish_n02` (72 lines)
      3. For arm == "N02" only: exact 1-line move of `_e290` from offset 68 to offset 43
         (immediately after `k_2 == 42.0` closing brace, before `if (k_2 == 39.0) {`)
      4. Exact 1-line rewire at `f1_forward:5018` (`wall_finish(` -> `wall_finish_n02(`)
      5. Zero byte changes anywhere else in the entire ~565 KB shader (including
         original `wall_finish`, `landscape:6296`, `bed`, `facade_glass`, all RT/derivatives).
    """
    errors: list[str] = []
    if lib not in cand.FROZEN_SHA256:
        return [f"unsupported lib {lib!r}"]
    if arm not in cand.VALID_ARMS:
        return [f"unsupported arm {arm!r}"]

    orig_sha = hashlib.sha256(orig_src.encode("utf-8")).hexdigest()
    if orig_sha != cand.FROZEN_SHA256[lib]:
        return [f"orig_src SHA-256 mismatch for {lib}: {orig_sha}"]

    base_lines = orig_src.splitlines(keepends=True)
    out_lines = out_src.splitlines(keepends=True)

    # Exact structural offsets verified against frozen daylight/clear_dusk
    if not (base_lines[3108].startswith("metal::float3 wall_finish(") and base_lines[3179] == "}\n"):
        return ["frozen baseline wall_finish line anchor mismatch"]
    if base_lines[3176].strip() != "float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);":
        return ["frozen baseline _e290 line anchor mismatch"]

    expected_comment = (
        "// duo231 C1 N02_NULL (same-logic copy for f1_forward only)\n"
        if arm == "N02_NULL"
        else "// duo231 C1 N02 (single-variable hoist of _e290 for f1_forward only)\n"
    )
    clone = list(base_lines[3108:3180])
    clone[0] = clone[0].replace("metal::float3 wall_finish(", "metal::float3 wall_finish_n02(", 1)
    if arm == "N02":
        e290_line = clone.pop(68)
        assert e290_line == base_lines[3176]
        assert clone[42].strip() == "}" and clone[43].strip() == "if (k_2 == 39.0) {"
        clone.insert(43, e290_line)

    tail = list(base_lines[3180:])
    f1_idx = 5017 - 3180
    assert "wall_finish(" in tail[f1_idx]
    tail[f1_idx] = tail[f1_idx].replace("wall_finish(", "wall_finish_n02(", 1)

    expected_lines = list(base_lines[:3180]) + ["\n", expected_comment] + clone + tail
    expected_src = "".join(expected_lines)

    if out_src != expected_src:
        # Find exact first differing line for actionable diagnostics
        for idx, (a, b) in enumerate(zip(expected_lines, out_lines), start=1):
            if a != b:
                errors.append(
                    f"whitelist byte mismatch at line {idx}: expected={a.strip()!r} got={b.strip()!r}"
                )
                break
        else:
            errors.append(
                f"whitelist length mismatch: expected {len(expected_lines)} lines, got {len(out_lines)}"
            )

    if diff_text is not None:
        tag = arm.lower()
        expected_diff = "".join(
            difflib.unified_diff(
                base_lines,
                expected_lines,
                fromfile=f"bench219/F/{lib}.metal",
                tofile=f"C1/{tag}/{lib}.metal",
                n=3,
            )
        )
        if diff_text != expected_diff:
            errors.append("unified diff does not match whitelisted byte output")

    return errors


def fmt_rgb_hex(rgb: tuple[float, float, float] | None) -> str:
    if rgb is None:
        return ""
    return ",".join(f32_bits(x) for x in rgb)


def run_27_case_audit() -> tuple[dict, str]:
    colour = (f32(0.58), f32(0.41), f32(0.32))
    p_fix = (f32(1412.37), f32(19.74), f32(-3318.42))
    n_fix = (f32(0.0), f32(0.0), f32(1.0))

    assert f32_bits(next_f32(40.0, -1)) == "421fffff"
    assert f32_bits(next_f32(40.0, 1)) == "42200001"
    assert f32_bits(next_f32(43.0, -1)) == "422bffff"
    assert f32_bits(next_f32(43.0, 1)) == "422c0001"
    # Signed-zero rint_f32 sanity check
    assert f32_bits(rint_f32(f32(-0.0))) == "80000000"
    assert f32_bits(rint_f32(f32(0.0))) == "00000000"

    regimes = [
        ("near_fp0.04", f32(0.04)),
        ("mid_fp0.18", f32(0.18)),
        ("far_fp2.00_clarity0", f32(2.00)),
    ]

    nominals_27 = [38, 39, 40, 41, 42, 43, 44, 45, 64]
    rows_csv = []

    core_dispatch_checks = 0
    core_in_wall_rgb_pairs = 0
    core_in_wall_rgb_exact = 0
    core_out_wall_paving_rgb_pairs = 0
    core_out_wall_paving_rgb_exact = 0
    rint_corrupt_diverging_27 = 0
    wall_flip_cases = []

    for nom in nominals_27:
        for step in (-1, 0, 1):
            val = next_f32(float(nom), step)
            rF = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="F")
            rN = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="N02")
            rBad = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="F", corrupt_rint=True)

            # Cross-check out-of-wall cases 01 (4217ffff) & 24 (42340001) at fp=0.04 against independent hex
            if not rF["entered_wall"]:
                assert fmt_rgb_hex(rF["rgb"]) == "3f10ddd9,3ecccfb7,3e9fda50"
                assert fmt_rgb_hex(rN["rgb"]) == "3f10ddd9,3ecccfb7,3e9fda50"

            for _rname, fp in regimes:
                a = eval_wall_path(val, colour, p_fix, n_fix, fp, variant="F")
                b = eval_wall_path(val, colour, p_fix, n_fix, fp, variant="N02")
                core_dispatch_checks += 1
                assert a["entered_wall"] == b["entered_wall"]
                assert a["outer_branch"] == b["outer_branch"]
                assert a["sub_branch"] == b["sub_branch"]
                assert a["k_2"] == b["k_2"]
                assert a["span"] == b["span"]
                assert a["stagger"] == b["stagger"]
                assert a["seam_width"] == b["seam_width"]
                assert a["lime"] == b["lime"]
                assert a["clarity"] == b["clarity"]
                assert sorted(a["noise_log"]) == sorted(b["noise_log"])
                assert len(a["noise_log"]) == len(b["noise_log"])
                assert a["rgb"] is not None and b["rgb"] is not None
                hex_a, hex_b = fmt_rgb_hex(a["rgb"]), fmt_rgb_hex(b["rgb"])
                assert hex_a == hex_b
                if a["rgb_scope"] == "wall_finish":
                    core_in_wall_rgb_pairs += 1
                    core_in_wall_rgb_exact += int(hex_a == hex_b)
                elif a["rgb_scope"] == "district_paving_else_tail":
                    core_out_wall_paving_rgb_pairs += 1
                    core_out_wall_paving_rgb_exact += int(hex_a == hex_b)
                else:
                    raise AssertionError(f"Unexpected rgb_scope: {a['rgb_scope']}")

            corrupt_diff = (
                (rBad["entered_wall"] != rF["entered_wall"])
                or (rBad["sub_branch"] != rF["sub_branch"])
                or (fmt_rgb_hex(rBad["rgb"]) != fmt_rgb_hex(rF["rgb"]))
            )
            if corrupt_diff:
                rint_corrupt_diverging_27 += 1

            rNom = eval_wall_path(float(nom), colour, p_fix, n_fix, regimes[0][1], variant="F")
            diff_vs_nom = (rF["outer_branch"] != rNom["outer_branch"]) or (rF["sub_branch"] != rNom["sub_branch"])
            if diff_vs_nom:
                wall_flip_cases.append(
                    {
                        "nominal": nom,
                        "ulp_offset": step,
                        "actual": repr(val),
                        "bits": f32_bits(val),
                        "nom_branch": f"{rNom['outer_branch']}:{rNom['sub_branch']}",
                        "actual_branch": f"{rF['outer_branch']}:{rF['sub_branch']}",
                    }
                )

            def fmt_coords(log):
                return ";".join(f"{t}({x:.4f},{y:.4f})" for t, x, y in log)

            hex_f = fmt_rgb_hex(rF["rgb"])
            hex_n = fmt_rgb_hex(rN["rgb"])
            # Dynamic comparison (NEVER hardcoded 1)
            bit_exact_flag = int(hex_f == hex_n) if (hex_f and hex_n) else "NA"

            rows_csv.append(
                {
                    "nominal": nom,
                    "ulp_offset": step,
                    "raw_paint_w": f"{val:.8g}",
                    "raw_bits": f32_bits(val),
                    "rint": f"{rint_f32(val):.1f}",
                    "entered_wall": int(rF["entered_wall"]),
                    "outer_branch": rF["outer_branch"],
                    "k_2_passed": "" if rF["k_2"] is None else f"{rF['k_2']:.8g}",
                    "sub_branch": rF["sub_branch"],
                    "early_return": int(rF["early_return"]),
                    "span_x": "" if rF["span"] is None else f"{rF['span'][0]:.3f}",
                    "span_y": "" if rF["span"] is None else f"{rF['span'][1]:.3f}",
                    "stagger": "" if rF["stagger"] is None else f"{rF['stagger']:.3f}",
                    "seam_width": "" if rF["seam_width"] is None else f"{rF['seam_width']:.3f}",
                    "lime": "" if rF["lime"] is None else f"{rF['lime']:.2f}",
                    "noise_count_F": len(rF["noise_log"]),
                    "noise_count_N02": len(rN["noise_log"]),
                    "noise_order_F": ",".join(t for t, _, _ in rF["noise_log"]),
                    "noise_order_N02": ",".join(t for t, _, _ in rN["noise_log"]),
                    "noise_coords_F": fmt_coords(rF["noise_log"]),
                    "rgb_scope": rF["rgb_scope"],
                    "rgb_F": "" if rF["rgb"] is None else ",".join(f"{x:.6f}" for x in rF["rgb"]),
                    "rgb_F_hex": hex_f,
                    "rgb_N02_hex": hex_n,
                    "rgb_N02_bit_exact": bit_exact_flag,
                    "diff_vs_nominal_branch": int(diff_vs_nom),
                    "corrupt_rint_differs_from_F": int(corrupt_diff),
                }
            )

    # Extended 6 boundary cases with explicitly separated in-wall vs out-of-wall denominators
    ext_cases = []
    ext_in_wall_rgb_exact = 0
    ext_in_wall_total = 0
    ext_out_wall_total = 0
    for label, val in [
        ("below_38_half", f32(37.5)),
        ("above_45_half", f32(45.5)),
        ("rint_even_63.5", f32(63.5)),
        ("rint_even_64.5", f32(64.5)),
        ("neg_zero", f32(-0.0)),
        ("mid_39.5", f32(39.5)),
    ]:
        a = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="F")
        b = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="N02")
        assert a["entered_wall"] == b["entered_wall"]
        assert a["outer_branch"] == b["outer_branch"]
        assert a["sub_branch"] == b["sub_branch"]
        assert sorted(a["noise_log"]) == sorted(b["noise_log"])
        ha, hb = fmt_rgb_hex(a["rgb"]), fmt_rgb_hex(b["rgb"])
        if a["entered_wall"]:
            ext_in_wall_total += 1
            assert ha and ha == hb
            ext_in_wall_rgb_exact += 1
            wall_rgb_status = "BIT_EXACT_IN_WALL"
        else:
            ext_out_wall_total += 1
            wall_rgb_status = "NOT_IN_WALL_FINISH"
        ext_cases.append(
            {
                "label": label,
                "val": repr(val),
                "bits": f32_bits(val),
                "rint": repr(rint_f32(val)),
                "rint_bits": f32_bits(rint_f32(val)),
                "entered_wall": a["entered_wall"],
                "outer_branch": a["outer_branch"],
                "sub_branch": a["sub_branch"],
                "rgb_scope": a["rgb_scope"],
                "rgb_F_hex": ha,
                "rgb_N02_hex": hb,
                "wall_finish_rgb_status": wall_rgb_status,
                "note": (
                    "Exits wall_finish to district_paving; does not prove signed-zero behavior inside wall_finish"
                    if label == "neg_zero"
                    else ""
                ),
            }
        )

    assert core_dispatch_checks == 81
    assert (core_in_wall_rgb_pairs, core_in_wall_rgb_exact) == (75, 75)
    assert (core_out_wall_paving_rgb_pairs, core_out_wall_paving_rgb_exact) == (6, 6)
    assert (ext_in_wall_total, ext_in_wall_rgb_exact, ext_out_wall_total) == (3, 3, 3)

    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows_csv[0].keys()), lineterminator="\n")
    w.writeheader()
    w.writerows(rows_csv)

    audit_summary = {
        "core_27_cases": len(rows_csv),
        "regimes_per_case": len(regimes),
        "core_dispatch_and_noise_checks": core_dispatch_checks,
        "core_in_wall_rgb_pairs_checked": core_in_wall_rgb_pairs,
        "core_in_wall_rgb_bit_exact": core_in_wall_rgb_exact,
        "core_out_of_wall_district_paving_rgb_pairs_checked": core_out_wall_paving_rgb_pairs,
        "core_out_of_wall_district_paving_rgb_bit_exact": core_out_wall_paving_rgb_exact,
        "core_total_local_rgb_pairs_checked": core_in_wall_rgb_pairs + core_out_wall_paving_rgb_pairs,
        "core_total_local_rgb_bit_exact": core_in_wall_rgb_exact + core_out_wall_paving_rgb_exact,
        "extended_cases_total": len(ext_cases),
        "extended_in_wall_rgb_pairs_checked": ext_in_wall_total,
        "extended_in_wall_rgb_bit_exact": ext_in_wall_rgb_exact,
        "extended_out_of_wall_branch_only_cases": ext_out_wall_total,
        "rint_corrupt_diverging_cases_out_of_27": rint_corrupt_diverging_27,
        "ulp_branch_flips": wall_flip_cases,
        "extended_boundary_cases": ext_cases,
    }
    return audit_summary, buf.getvalue()


def run_categorized_controls(metals: dict[str, str], diffs: dict[str, str]) -> dict:
    day_src = (F_SHADERS / "daylight.metal").read_text()
    dusk_src = (F_SHADERS / "clear_dusk.metal").read_text()
    hw_src = (F_SHADERS / "hardware.metal").read_text()
    noct_src = (F_SHADERS / "nocturnal.metal").read_text()
    night_src = (F_SHADERS / "night.metal").read_text()

    cats: dict[str, dict[str, str]] = {
        "input_gate_rejections": {},
        "passthrough_libs": {},
        "positive_whitelist_checks": {},
        "post_gen_mutation_rejections": {},
        "mixing_ban_rejections": {},
    }

    def expect_raises(name: str, fn):
        try:
            fn()
        except ValueError as e:
            cats["input_gate_rejections"][name] = f"REJECTED: {e}"
            return
        raise AssertionError(f"Input-gate negative control {name} failed to raise ValueError")

    # 1. Input gate rejections (12)
    expect_raises("empty_src", lambda: cand.transform("", "daylight", "N02"))
    expect_raises("non_str_src", lambda: cand.transform(None, "daylight", "N02"))  # type: ignore[arg-type]
    expect_raises("empty_lib", lambda: cand.transform(day_src, "", "N02"))
    expect_raises("dot_metal_suffix", lambda: cand.transform(day_src, "daylight.metal", "N02"))
    expect_raises("unknown_lib", lambda: cand.transform(day_src, "apple", "N02"))
    expect_raises("unknown_arm", lambda: cand.transform(day_src, "daylight", "E4"))
    expect_raises("cross_lib_day_to_dusk", lambda: cand.transform(day_src, "clear_dusk", "N02"))
    expect_raises("cross_lib_dusk_to_day", lambda: cand.transform(dusk_src, "daylight", "N02"))
    expect_raises("truncated_daylight", lambda: cand.transform(day_src[:-100], "daylight", "N02"))
    expect_raises("truncated_clear_dusk", lambda: cand.transform(dusk_src[:-100], "clear_dusk", "N02"))
    expect_raises("mutated_e290_input", lambda: cand.transform(day_src.replace("q_18 * 11.0", "q_18 * 12.0"), "daylight", "N02"))
    expect_raises("double_apply_daylight", lambda: cand.transform(metals["n02-daylight"], "daylight", "N02"))

    # 2. Passthrough libraries (3, counted individually)
    for lib_name, src_txt in (("hardware", hw_src), ("nocturnal", noct_src), ("night", night_src)):
        assert cand.transform(src_txt, lib_name, "N02") == src_txt
        assert cand.transform(src_txt, lib_name, "N02_NULL") == src_txt
        cats["passthrough_libs"][lib_name] = "BYTE_IDENTICAL_N02_AND_N02_NULL"

    # 3. Positive full-file byte-exact whitelist checks (4)
    for lib, orig_src in (("daylight", day_src), ("clear_dusk", dusk_src)):
        for arm in ("N02_NULL", "N02"):
            key = f"{arm.lower()}-{lib}"
            errs = verify_whitelist_output(orig_src, metals[key], lib, arm, diffs[f"{key}.diff"])
            assert not errs, f"Whitelist failure on {key}: {errs}"
            cats["positive_whitelist_checks"][key] = "BYTE_EXACT_WHITELIST_PASS"

    # 4. C-1 Post-generation mutation negative controls (both daylight and clear_dusk)
    def expect_post_gen_caught(cat_name: str, name: str, orig_src: str, mutated_out: str, lib: str, arm: str):
        errs = verify_whitelist_output(orig_src, mutated_out, lib, arm)
        assert errs, f"Post-generation mutation {name} was NOT caught!"
        cats[cat_name][name] = f"CAUGHT: {errs[0]}"

    # Exact 8 Astra C-1 mutations (4 mutations x 2 libs) on N02
    astra_4_mutations = [
        ("e290_coord_11_to_12", "q_18 * 11.0", "q_18 * 12.0"),
        ("lime_044_to_043", "0.44 : -0.39", "0.43 : -0.39"),
        ("wood_43_to_42", "k_2 == 43.0", "k_2 == 42.0"),
        ("e287_coord_0078_to_0079", "q_18.y * 0.078", "q_18.y * 0.079"),
    ]
    for lib, orig_src in (("daylight", day_src), ("clear_dusk", dusk_src)):
        body = metals[f"n02-{lib}"]
        intro, rest = body.split("metal::float3 wall_finish_n02(", 1)
        for mname, old, new in astra_4_mutations:
            mutant = intro + "metal::float3 wall_finish_n02(" + rest.replace(old, new, 1)
            assert mutant != body
            expect_post_gen_caught("post_gen_mutation_rejections", f"{lib}_n02_{mname}", orig_src, mutant, lib, "N02")

    # Additional post-generation mutations on N02_NULL, diff tamper, and tail/comment tamper
    for lib, orig_src in (("daylight", day_src), ("clear_dusk", dusk_src)):
        null_body = metals[f"n02_null-{lib}"]
        intro, rest = null_body.split("metal::float3 wall_finish_n02(", 1)
        mutant_null = intro + "metal::float3 wall_finish_n02(" + rest.replace("0.44 : -0.39", "0.43 : -0.39", 1)
        expect_post_gen_caught("post_gen_mutation_rejections", f"{lib}_n02_null_lime_044_to_043", orig_src, mutant_null, lib, "N02_NULL")
        # Tampered diff while metal is clean
        errs_diff = verify_whitelist_output(orig_src, metals[f"n02-{lib}"], lib, "N02", diffs[f"n02-{lib}.diff"] + "\n")
        assert errs_diff
        cats["post_gen_mutation_rejections"][f"{lib}_n02_diff_tamper"] = f"CAUGHT: {errs_diff[0]}"

    # 5. Mixing-ban negative controls (6)
    n02_day = metals["n02-daylight"]
    parts = n02_day.split("metal::float3 wall_finish_n02(", 1)

    mix_s12 = parts[0] + "metal::float3 wall_finish_n02(" + parts[1].replace(
        "    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);",
        "    float _e275 = 0.5;\n    if (clarity > 0.0) { _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp); }",
        1,
    )
    expect_post_gen_caught("mixing_ban_rejections", "forbid_mix_S12_clarity_skip", day_src, mix_s12, "daylight", "N02")

    e287_line = "    float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078), noise_tex, repeat_samp);\n"
    e290_line = "    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n"
    mix_e287 = parts[0] + "metal::float3 wall_finish_n02(" + parts[1].replace(e287_line, "", 1).replace(
        e290_line, e290_line + e287_line, 1
    )
    expect_post_gen_caught("mixing_ban_rejections", "forbid_mix_hoist_e287", day_src, mix_e287, "daylight", "N02")

    mix_rint = parts[0] + "metal::float3 wall_finish_n02(" + parts[1].replace(
        "if (k_2 == 40.0)", "if (metal::rint(k_2) == 40.0)", 1
    )
    expect_post_gen_caught("mixing_ban_rejections", "forbid_mix_rint_inside_wall", day_src, mix_rint, "daylight", "N02")

    mix_landscape = n02_day.replace(
        cand.LANDSCAPE_CALL_ANCHOR,
        cand.LANDSCAPE_CALL_ANCHOR.replace("wall_finish(", "wall_finish_n02("),
        1,
    )
    expect_post_gen_caught("mixing_ban_rejections", "forbid_touch_landscape_6296", day_src, mix_landscape, "daylight", "N02")

    mix_fc = n02_day.replace("metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);", "// fc mixed", 1)
    expect_post_gen_caught("mixing_ban_rejections", "forbid_mix_FC_bed", day_src, mix_fc, "daylight", "N02")

    fg_idx = n02_day.find("metal::float3 facade_glass(")
    fg_nl = n02_day.find(") {", fg_idx) + 3
    mix_s11 = n02_day[:fg_nl] + "\n    // s11 mixed" + n02_day[fg_nl:]
    expect_post_gen_caught("mixing_ban_rejections", "forbid_mix_S11_facade_glass", day_src, mix_s11, "daylight", "N02")

    counts = {k: len(v) for k, v in cats.items()}
    return {"counts_by_category": counts, "details": cats}


def verify_sha256_manifest(manifest_path: pathlib.Path, base_dir: pathlib.Path) -> int:
    count = 0
    for line in manifest_path.read_text().splitlines():
        if not line.strip():
            continue
        expected_hash, rel_path = line.split("  ", 1)
        target = pathlib.Path(rel_path) if rel_path.startswith("/") else (base_dir / rel_path)
        assert target.exists(), f"Manifest entry missing: {target}"
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        assert actual == expected_hash, f"Manifest SHA mismatch for {target}: {actual} != {expected_hash}"
        count += 1
    return count


def main():
    ap = argparse.ArgumentParser(description="Independent CPU self-test for T1/N02 (read-only verify by default).")
    ap.add_argument("--out-dir", type=pathlib.Path, default=None, help="Emit outputs into this explicit directory.")
    ap.add_argument("--frozen-dir", type=pathlib.Path, default=HERE, help="Frozen directory to verify in read-only mode.")
    args = ap.parse_args()

    emit_meta, metals, diffs = cand.compute_artifacts_in_memory()
    audit_27, csv_27_text = run_27_case_audit()
    controls = run_categorized_controls(metals, diffs)

    result = {
        "status": "PASS",
        "emit": emit_meta,
        "wall_27_case_audit": audit_27,
        "controls_by_category": controls,
    }
    selftest_text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    hashes_text = json.dumps(emit_meta, indent=2) + "\n"

    if args.out_dir is not None:
        out_dir = args.out_dir.resolve()
        cand.emit_artifacts(out_dir)
        (out_dir / "wall_27_cases.csv").write_text(csv_27_text)
        (out_dir / "selftest.json").write_text(selftest_text)
        print(f"TEST_N02_EMIT_OK out_dir={out_dir}")
    else:
        frozen_dir = args.frozen_dir.resolve()
        # 1. Verify frozen manifests (read-only, never re-sign)
        for mname in ("inputs.sha256", "code.sha256", "outputs.sha256"):
            mpath = frozen_dir / mname
            assert mpath.exists(), f"Missing manifest: {mpath}"
            n_entries = verify_sha256_manifest(mpath, frozen_dir)
            print(f"MANIFEST_OK {mname} entries={n_entries}")
        # 2. Verify computed outputs match frozen files byte-for-byte
        assert (frozen_dir / "n02_hashes.json").read_text() == hashes_text
        assert (frozen_dir / "wall_27_cases.csv").read_text() == csv_27_text
        assert (frozen_dir / "selftest.json").read_text() == selftest_text
        for fname, dtext in diffs.items():
            assert (frozen_dir / fname).read_text() == dtext
        print(f"TEST_N02_READONLY_VERIFY_OK frozen_dir={frozen_dir}")

    print(
        f"Core 27x3: dispatch={audit_27['core_dispatch_and_noise_checks']}/81 | "
        f"in_wall_rgb={audit_27['core_in_wall_rgb_bit_exact']}/{audit_27['core_in_wall_rgb_pairs_checked']} | "
        f"out_wall_paving_rgb={audit_27['core_out_of_wall_district_paving_rgb_bit_exact']}/{audit_27['core_out_of_wall_district_paving_rgb_pairs_checked']} | "
        f"ext_in_wall_rgb={audit_27['extended_in_wall_rgb_bit_exact']}/{audit_27['extended_in_wall_rgb_pairs_checked']} "
        f"(ext_out_wall={audit_27['extended_out_of_wall_branch_only_cases']})"
    )
    print("Controls by category:", controls["counts_by_category"])


if __name__ == "__main__":
    main()
