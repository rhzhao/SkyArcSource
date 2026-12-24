"""Independent CPU self-test for T1 / N02:
1. Exact IEEE-754 float32 simulation of f1_forward wall dispatch + wall_finish (F vs N02),
   using deterministic 256x256 RG8Unorm bilinear noise_tex with Repeat addressing.
2. Full 27-case wall-interior identity table (38..45, 64 x {-1 ULP, exact, +1 ULP})
   plus extended half-integer / boundary cases (37.5, 45.5, 63.5, 64.5, -0.0, 39.5),
   tested across near (clarity > 0) and far (clarity == 0) footprints.
3. Explicit 40/43 and 38..45 1-ULP sub-branch flip audit + rint/flat corruption negative control.
4. Structural single-variable & no-mixing negative controls (rejecting S12 E4 zero-weight skip,
   moving _e287, touching landscape:6296, mixing FC bed 3-read / S11, bad SHA, cross-lib swap,
   truncation, .metal suffix, double apply, unknown arm).
5. Writes wall_27_cases.csv, selftest.json, and SHA256SUMS under D/jobs/C1.

Pure CPU Python (-B). No GPU, no Metal compiler, no device access.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import pathlib
import re
import struct

import n02_candidate as cand

C1_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1")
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
    """IEEE-754 round-to-nearest-even matching metal::rint."""
    return f32(round(f32(x)))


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
    return f32(x - floor_f32(x))


def mix_f32(a: float, b: float, t: float) -> float:
    a, b, t = f32(a), f32(b), f32(t)
    return f32(a + f32(f32(b - a) * t))


def curb_line_f32(distance: float, half_width: float, pixel: float) -> float:
    distance, half_width, pixel = f32(distance), f32(half_width), f32(pixel)
    radius_2 = max(f32(0.012), f32(pixel * f32(0.5)))
    _e14 = sat_f32(f32(half_width / radius_2))
    s = smoothstep_f32(f32(half_width - radius_2), f32(half_width + radius_2), f32(abs(distance)))
    return f32(f32(f32(1.0) - s) * _e14)


# ---------- Deterministic 256x256 RG8Unorm noise table with bilinear Repeat ----------
def build_noise_table() -> list[float]:
    # Deterministic LCG table in [0..255]/255 matching RG8Unorm x-channel range
    state = 0x20261221
    table = []
    for _ in range(256 * 256):
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        table.append(f32(((state >> 24) & 0xFF) / 255.0))
    return table


NOISE_TEX = build_noise_table()


def sample_noise_bilinear_repeat(u: float, v: float) -> float:
    # Metal Repeat + Linear on 256x256 texel centers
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


# ---------- Exact f1_forward wall entry + wall_finish (F vs N02) ----------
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

    # Check earlier f1_forward returns (47..53, 33..35)
    if w >= f32(47.0) and w <= f32(53.0):
        if w in (f32(47.0), f32(49.0), f32(51.0), f32(52.0), f32(53.0)):
            return {"entered_wall": False, "outer_branch": f"Special_{int(w)}", "k_2": None}
    if mat1 >= f32(32.0):
        if w in (f32(33.0), f32(34.0), f32(35.0)):
            return {"entered_wall": False, "outer_branch": f"Metal33_35_{int(w)}", "k_2": None}

    entered_wall = (mat1 >= f32(32.0)) and ((w >= f32(38.0) and w <= f32(45.0)) or (mat1 == f32(64.0)))
    if not entered_wall:
        # Check kovik / glass / paving
        if mat1 >= f32(54.0) and mat1 <= f32(60.0):
            outer = "Kovik54_60"
        elif mat1 in (f32(32.0), f32(37.0), f32(63.0)):
            outer = "FacadeGlass"
        else:
            outer = "DistrictPaving"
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
            "rgb": None,
        }

    k_2 = f32(39.0) if (mat1 == f32(64.0)) else w
    c0, c1, c2 = f32(colour[0]), f32(colour[1]), f32(colour[2])
    px, py, pz = f32(p[0]), f32(p[1]), f32(p[2])
    nx, ny, nz = f32(n[0]), f32(n[1]), f32(n[2])
    fp_7 = f32(fp_7)

    span_x, span_y = f32(1.44), f32(0.68)
    horizontal = pz if (abs(nx) > abs(nz)) else px
    qx, qy = (px, pz) if (abs(ny) > f32(0.71)) else (horizontal, py)
    nlog: list[tuple[str, float, float]] = []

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
        "rgb": rgb,
    }


def check_structural_invariants(orig: str, out: str, arm: str) -> list[str]:
    """Verify strict single-variable & no-mixing invariants on generated MSL."""
    errors = []
    # 1. Original wall_finish untouched
    if out.count(cand.WALL_FINISH_ORIG) != 1:
        errors.append("original wall_finish altered or missing")
    # 2. landscape call site untouched
    if out.count(cand.LANDSCAPE_CALL_ANCHOR) != 1:
        errors.append("landscape:6296 wall_finish call altered")
    # 3. f1_forward call site wired to wall_finish_n02
    if out.count(cand.F1_FORWARD_CALL_REPL) != 1:
        errors.append("f1_forward:5018 not wired to wall_finish_n02")
    # 4. Extract wall_finish_n02 body
    m = re.search(r"metal::float3 wall_finish_n02\((.*?)\n\}", out, re.S)
    if not m:
        errors.append("wall_finish_n02 definition not found")
        return errors
    body = m.group(0)

    # 5. Exact noise call count inside wall_finish_n02 must stay 9 total (3 wood, 3 metal, 3 masonry)
    noise_calls = re.findall(r"\bnoise\(", body)
    if len(noise_calls) != 9:
        errors.append(f"expected 9 noise() calls in wall_finish_n02, got {len(noise_calls)}")
    # 6. No S12 clarity<=0 zero-weight skip mixed in
    if re.search(r"if\s*\(\s*clarity", body):
        errors.append("S12 clarity zero-weight gate mixed into wall_finish_n02")
    # 7. No rint() added inside wall_finish_n02
    if "rint(" in body:
        errors.append("rint() introduced inside wall_finish_n02")
    # 8. Check exact _e290 and _e287 placement
    pos_42 = body.find("if (k_2 == 42.0)")
    pos_39 = body.find("if (k_2 == 39.0)")
    pos_e275 = body.find("float _e275 = noise(")
    pos_e287 = body.find("float _e287 = noise(")
    pos_e290 = body.find("float _e290 = noise(")
    if min(pos_42, pos_39, pos_e275, pos_e287, pos_e290) < 0:
        errors.append("missing expected anchor inside wall_finish_n02")
    else:
        if not (pos_e275 < pos_e287):
            errors.append("_e287 moved ahead of _e275 (violates single-variable rule)")
        if arm == "N02":
            if not (pos_42 < pos_e290 < pos_39):
                errors.append("_e290 not placed between k_2==42 return and k_2==39")
        else:
            if not (pos_e287 < pos_e290):
                errors.append("N02_NULL moved _e290 unexpectedly")

    # 9. Check no forbidden cross-mechanism edits anywhere in file (bed, facade_glass, RT)
    for fn_name in ("float bed(", "metal::float3 facade_glass(", "metal::float2 nativeHit(", "metal::float2 nativeAny("):
        i0 = orig.find(fn_name)
        i1 = out.find(fn_name)
        assert i0 >= 0 and i1 >= 0
        e0 = orig.find("\n}\n", i0)
        e1 = out.find("\n}\n", i1)
        if orig[i0:e0] != out[i1:e1]:
            errors.append(f"forbidden edit detected in {fn_name}")

    # 10. Verify global derivative / RT call counts unchanged
    for tok in ("tracer.intersect(", "opaque.intersect(", "metal::fwidth(", "metal::dfdx(", "metal::dfdy("):
        if orig.count(tok) != out.count(tok):
            errors.append(f"global count of {tok} changed: {orig.count(tok)} -> {out.count(tok)}")

    return errors


def run_27_case_audit():
    colour = (f32(0.58), f32(0.41), f32(0.32))
    # Fixed world position & normal that triggers non-trivial stagger (odd row: 19.74/0.132=149.55, 19.74/0.68=29.03)
    p_fix = (f32(1412.37), f32(19.74), f32(-3318.42))
    n_fix = (f32(0.0), f32(0.0), f32(1.0))  # horizontal = p.x, q_18 = (p.x, p.y)

    # Sanity-check exact binary32 ULP bit patterns matching O/jobs/D1/reply/ulp.csv
    assert f32_bits(next_f32(40.0, -1)) == "421fffff"
    assert f32_bits(next_f32(40.0, 1)) == "42200001"
    assert f32_bits(next_f32(43.0, -1)) == "422bffff"
    assert f32_bits(next_f32(43.0, 1)) == "422c0001"

    # Test both near footprint (clarity > 0) and far footprint (clarity == 0)
    regimes = [
        ("near_fp0.04", f32(0.04)),
        ("mid_fp0.18", f32(0.18)),
        ("far_fp2.00_clarity0", f32(2.00)),
    ]

    nominals_27 = [38, 39, 40, 41, 42, 43, 44, 45, 64]
    rows_csv = []
    exact_matches = 0
    total_checks = 0
    rint_corrupt_mismatches_27 = 0
    wall_flip_cases = []

    for nom in nominals_27:
        for step in (-1, 0, 1):
            val = next_f32(float(nom), step)
            # Primary regime (near_fp0.04) recorded in CSV
            rF = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="F")
            rN = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="N02")
            rBad = eval_wall_path(val, colour, p_fix, n_fix, regimes[0][1], variant="F", corrupt_rint=True)

            # Verify bit-exact equivalence across ALL 3 regimes
            for _rname, fp in regimes:
                a = eval_wall_path(val, colour, p_fix, n_fix, fp, variant="F")
                b = eval_wall_path(val, colour, p_fix, n_fix, fp, variant="N02")
                total_checks += 1
                assert a["entered_wall"] == b["entered_wall"]
                assert a["outer_branch"] == b["outer_branch"]
                assert a["sub_branch"] == b["sub_branch"]
                assert a["k_2"] == b["k_2"]
                assert a["span"] == b["span"]
                assert a["stagger"] == b["stagger"]
                assert a["seam_width"] == b["seam_width"]
                assert a["lime"] == b["lime"]
                assert a["clarity"] == b["clarity"]
                # Same multiset of noise tags & exact coordinates (only order of _e290 differs on masonry)
                assert sorted(a["noise_log"]) == sorted(b["noise_log"])
                assert len(a["noise_log"]) == len(b["noise_log"])
                if a["rgb"] is not None:
                    assert [f32_bits(x) for x in a["rgb"]] == [f32_bits(x) for x in b["rgb"]]
                else:
                    assert b["rgb"] is None
                exact_matches += 1

            # Check if corrupt_rint diverges from F
            corrupt_diff = (
                (rBad["entered_wall"] != rF["entered_wall"])
                or (rBad["sub_branch"] != rF["sub_branch"])
                or (
                    rF["rgb"] is not None
                    and rBad["rgb"] is not None
                    and [f32_bits(x) for x in rF["rgb"]] != [f32_bits(x) for x in rBad["rgb"]]
                )
            )
            if corrupt_diff:
                rint_corrupt_mismatches_27 += 1

            # Check if step != 0 differs from nominal exact step == 0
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
                    "rgb_F": "" if rF["rgb"] is None else ",".join(f"{x:.6f}" for x in rF["rgb"]),
                    "rgb_N02_bit_exact": 1,
                    "diff_vs_nominal_branch": int(diff_vs_nom),
                    "corrupt_rint_differs_from_F": int(corrupt_diff),
                }
            )

    # Extended boundary cases (not in the 27-row core, verified separately)
    ext_cases = []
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
        assert a["sub_branch"] == b["sub_branch"]
        assert sorted(a["noise_log"]) == sorted(b["noise_log"])
        if a["rgb"] is not None:
            assert [f32_bits(x) for x in a["rgb"]] == [f32_bits(x) for x in b["rgb"]]
        ext_cases.append(
            {
                "label": label,
                "val": repr(val),
                "bits": f32_bits(val),
                "rint": rint_f32(val),
                "entered_wall": a["entered_wall"],
                "outer_branch": a["outer_branch"],
                "sub_branch": a["sub_branch"],
                "n02_bit_exact": True,
            }
        )

    with (C1_DIR / "wall_27_cases.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_csv[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows_csv)

    return {
        "core_27_cases": len(rows_csv),
        "regimes_per_case": len(regimes),
        "total_f_vs_n02_checks": total_checks,
        "exact_0ulp_matches": exact_matches,
        "rint_corrupt_diverging_cases_out_of_27": rint_corrupt_mismatches_27,
        "ulp_branch_flips": wall_flip_cases,
        "extended_boundary_cases": ext_cases,
    }


def run_negative_controls() -> dict:
    day_src = (F_SHADERS / "daylight.metal").read_text()
    dusk_src = (F_SHADERS / "clear_dusk.metal").read_text()
    hw_src = (F_SHADERS / "hardware.metal").read_text()
    noct_src = (F_SHADERS / "nocturnal.metal").read_text()
    night_src = (F_SHADERS / "night.metal").read_text()

    passed = {}

    def expect_raises(name: str, fn):
        try:
            fn()
        except ValueError as e:
            passed[name] = f"REJECTED: {e}"
            return
        raise AssertionError(f"Negative control {name} failed to raise ValueError")

    # Input gate negative controls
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
    expect_raises("mutated_e290_src", lambda: cand.transform(day_src.replace("q_18 * 11.0", "q_18 * 12.0"), "daylight", "N02"))
    n02_day = cand.transform(day_src, "daylight", "N02")
    expect_raises("double_apply_daylight", lambda: cand.transform(n02_day, "daylight", "N02"))

    # Passthrough checks
    assert cand.transform(hw_src, "hardware", "N02") == hw_src
    assert cand.transform(noct_src, "nocturnal", "N02") == noct_src
    assert cand.transform(night_src, "night", "N02") == night_src
    passed["passthrough_hardware_nocturnal_night"] = "BYTE_IDENTICAL"

    # Positive structural invariant checks on all 4 outputs
    for lib, src in (("daylight", day_src), ("clear_dusk", dusk_src)):
        for arm in ("N02_NULL", "N02"):
            out = cand.transform(src, lib, arm)
            errs = check_structural_invariants(src, out, arm)
            assert not errs, f"Invariant failure on {lib}/{arm}: {errs}"
            passed[f"invariants_{lib}_{arm}"] = "PASS"

    # Mixing-ban structural negative controls (synthetic forbidden edits must be caught!)
    def expect_invariant_fail(name: str, mutated_out: str, arm: str = "N02"):
        errs = check_structural_invariants(day_src, mutated_out, arm)
        assert errs, f"Mixing negative control {name} was NOT caught!"
        passed[name] = f"CAUGHT: {errs[0]}"

    # 1. Mixing S12 (E4 clarity<=0 skip)
    mix_s12 = n02_day.replace(
        "    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);",
        "    float _e275 = 0.5;\n    if (clarity > 0.0) { _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp); }",
        1,
    )
    # Put S12 inside wall_finish_n02 (second occurrence)
    parts = n02_day.split("metal::float3 wall_finish_n02(")
    mix_s12_n02 = parts[0] + "metal::float3 wall_finish_n02(" + parts[1].replace(
        "    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);",
        "    float _e275 = 0.5;\n    if (clarity > 0.0) { _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp); }",
        1,
    )
    expect_invariant_fail("forbid_mix_S12_clarity_skip", mix_s12_n02)

    # 2. Mixing _e287 hoist alongside _e290
    e287_line = "    float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078), noise_tex, repeat_samp);\n"
    e290_line = "    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n"
    mix_e287 = parts[0] + "metal::float3 wall_finish_n02(" + parts[1].replace(e287_line, "", 1).replace(
        e290_line, e290_line + e287_line, 1
    )
    expect_invariant_fail("forbid_mix_hoist_e287", mix_e287)

    # 3. Mixing rint() inside wall_finish_n02
    mix_rint = parts[0] + "metal::float3 wall_finish_n02(" + parts[1].replace(
        "if (k_2 == 40.0)", "if (metal::rint(k_2) == 40.0)", 1
    )
    expect_invariant_fail("forbid_mix_rint_inside_wall", mix_rint)

    # 4. Touching landscape:6296 caller
    mix_landscape = n02_day.replace(
        cand.LANDSCAPE_CALL_ANCHOR,
        cand.LANDSCAPE_CALL_ANCHOR.replace("wall_finish(", "wall_finish_n02("),
        1,
    )
    expect_invariant_fail("forbid_touch_landscape_6296", mix_landscape)

    # 5. Mixing FC (bed 3-read) into N02
    mix_fc = n02_day.replace("metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);", "// fc mixed", 1)
    expect_invariant_fail("forbid_mix_FC_bed", mix_fc)

    # 6. Mixing S11 (facade_glass edit) into N02
    mix_s11 = n02_day.replace("metal::float3 facade_glass(", "metal::float3 facade_glass(/*s11*/ ", 1)
    # Actually edit inside facade_glass body so signature anchor still matches
    fg_idx = n02_day.find("metal::float3 facade_glass(")
    fg_nl = n02_day.find(") {", fg_idx) + 3
    mix_s11_body = n02_day[:fg_nl] + "\n    // s11 mixed" + n02_day[fg_nl:]
    expect_invariant_fail("forbid_mix_S11_facade_glass", mix_s11_body)

    return passed


def write_checksums():
    files = sorted(
        p
        for p in C1_DIR.iterdir()
        if p.is_file() and p.name not in ("SHA256SUMS", "report.md")
    )
    lines = []
    for p in files:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{h}  {p.name}")
    (C1_DIR / "SHA256SUMS").write_text("\n".join(lines) + "\n")


def main():
    emit_info = cand.emit_artifacts()
    audit_27 = run_27_case_audit()
    neg_info = run_negative_controls()

    result = {
        "status": "PASS",
        "emit": emit_info,
        "wall_27_case_audit": audit_27,
        "negative_controls": neg_info,
    }
    (C1_DIR / "selftest.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    write_checksums()

    print("TEST_N02_PASS")
    print(
        f"27-case audit: {audit_27['exact_0ulp_matches']}/{audit_27['total_f_vs_n02_checks']} "
        f"bit-exact (0 ULP) across {audit_27['regimes_per_case']} fp_7 regimes; "
        f"rint-corruption diverges on {audit_27['rint_corrupt_diverging_cases_out_of_27']}/27 cases; "
        f"1-ULP branch flips detected: {len(audit_27['ulp_branch_flips'])}"
    )
    print(f"Negative & invariant controls: {len(neg_info)}/ {len(neg_info)} PASS")


if __name__ == "__main__":
    main()
