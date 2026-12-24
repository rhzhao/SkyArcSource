"""Independent CPU self-test & read-only verifier for T1 / N02 (C1 v4).

Fixes AC-4 tool safety findings in D/review/semantics3-astra/handoff-results.json:
1. All three `--out-dir` entrypoints (`n02_candidate.py`, `wall_audit.py`, `test_n02.py`)
   AND `--probe-cli` / `--test-safety` call `validate_safe_out_dir()` BEFORE any `mkdir`
   or file write, rejecting:
   - Author / script / frozen / production directories and nested subdirectories
   - Existing non-empty external directories or colliding files
   - Symlinks pointing to or nested inside protected or non-empty directories
   - APFS case-insensitive path aliases (checked via OS kernel `os.path.samefile` on
     every existing ancestor + casefolded realpath prefix)
   All file writes use exclusive creation (`open(..., "x")`).
2. Removes ALL active deletion calls (`rmtree`, `unlink`, `remove`, `rmdir`) from the
   entire v4 toolset (`--probe-cli` uses `copytree(..., dirs_exist_ok=False)` and
   `ignore_patterns` for missing-file cases; never deletes pre-existing files/dirs).
3. Adds `--test-safety <empty_scratch_dir>` running all AC-4 safety negative controls
   (including APFS case-insensitive aliases, symlinks, nested self-writes, non-empty
   overwrite attempts, and `--probe-cli` preservation of pre-existing `stale/` dir)
   exclusively on brand-new private fixtures, plus 15/15 byte-identical empty-dir replay.
4. Preserves all v1–v3 semantic, whitelist, 27-case (75+6 / 3+3), and bidirectional
   manifest/disk integrity verifications unchanged.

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
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys

import n02_candidate as cand

HERE = pathlib.Path(__file__).resolve().parent
F_SHADERS = cand.F_SHADERS
PREV_V3_DIR = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3")

# Authoritative pinned SHA-256 for all 45 fixed read-only inputs (inputs.sha256)
PINNED_INPUT_SHA256: dict[str, str] = {
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/daylight.metal": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/clear_dusk.metal": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/hardware.metal": "761ddc9430bfc54c686267ec08c2d3546d291ebd7c34c0a34a989a57ceabca78",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/night.metal": "968d560064f89653526574a6e6bf98d425830bbf649b28a72f9b94d797d1aca4",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F/nocturnal.metal": "c0a675eabd0afd2493ab098552b57ca7dda7328387a92529e30f953131075ebb",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/pages.csv": "5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/tiles.csv": "105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/materials.csv": "bf52e8275ee581b03f71d0ab23842fd5d90df2d7353fe7a3c53cd0451ff67511",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/parent.csv": "487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/whole.csv": "c4822ad6db419789c1dba48d02c353f9ac3062ec5a0c3a3209f8f69ae3d1dfd2",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply/samples.csv": "6ed76e5d1433ccf8fc040fde554df590d03d061dc5b3cd7bc380afab360612a7",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/01.z": "f5608e1db6eade946557a39d498c221065dc732b61fefb3ddb97c44b91ceafa7",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/02.z": "a545c58a233290e8a7cc317fff81ae8471d9e92ec7f58fed9e849957150c289e",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/03.z": "d9d1d7d59f30423d835fb65c1a0d9a88c5d28c2df366b6831fb3baf0d940dda8",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/04.z": "e646221ff2cb3c0fc541119a8e9abba20f51ab53e25bc3f6cb925fa5ba84ff9a",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/05.z": "81e71c512fd7bc6b0d7476a9e70fb2c24d6ae78d44d3b9d6f30719fee4ef5011",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas152/06.z": "4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas150/07.z": "1df283bc9efc52cbbb240e801e9d00d1be83fb85117d2a9608affed456af1570",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225/graphics/assets/atlas154/08.z": "92c21d83391b947bad8c103e15730a6b1738b57c3ad104f311a6792f2b889020",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics-first.md": "02d499de27a770d2c030fd033281cc917200cf20ff94377b8e52811e92a4e082",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics-astra/audit.py": "49cbff969064695542cc673d167d5116ccbede7650ede965b2db7b5f57252bb7",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/c1-integrity.json": "911696aa76337f234b69e7e7146e464fbdc362b216469ce2e27c6a6e37bd5761",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics2-astra/c1_integrity.py": "6650426a2d2f3566331a794f8f25f9c766c272930ec25efe171b06770ec2e6a4",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/handoff-results.json": "f284a61ad9fb94595d11710f5d055d2d629651dd34518c67b4ed01fbd9b55b6e",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/handoff_replay.py": "c8af28e2727b5b54274624d8b2a5f55adbbde69c305dd250a7a44f51f96598d9",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/review/semantics3-astra/c1_replay.py": "770b11a3e8e36dfd61f6caa0be394387cd1fd891d58c3b3a265338e4ff0a5440",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/report.md": "240faae082a1b49c6df919870b37f9e75a5e29107d3b63327443e801f95194cb",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/wall_audit.py": "544a2fb45b99be283d2dcae5f1bb49e5b7d11ab6a25c15ec51161d8659f818ff",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/n02_candidate.py": "e38a047e0251134f6f24e9ae5a1c5a31358bbbf97afaafc9ab87debb28672cd6",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/test_n02.py": "fdd52bb732ec235d610a6f45f3a95bc4b35aa027bee4db042b07f908c0856e52",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/SHA256SUMS": "a9910749161782f16f2da510aec06e12903d598bfbc169b5853960ebcd7e684f",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/report.md": "9d4696fac093c3a34e07f29943c4201cc5f832f20f7a32214181e370220313cd",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/wall_audit.py": "4ce6d170b14f80de9abde305e88b3a9957f4d0e0a2f2e2abf6cc9209ddf71e9c",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/n02_candidate.py": "974c112c4926472267109bd66c06b07a7ac0d09c2fe6824bc38a8b2be75157b2",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/test_n02.py": "49561c1b1edaa42478fdd1c6b0ee53055d48a058c106326e4babdd8eb4092367",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/inputs.sha256": "69686ca8e1267efdc141c0ccfcbc53a838d521a20ca7a1378ff90ca94f1670f1",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/code.sha256": "22f8fd354281d4269b474ad450fa58584e9a9e7f0b18be26d9ef155b38441e62",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/reply/outputs.sha256": "8d59419d365f31f19b6ae62644a4684f01a67984c0ace5342d850a14c7927cd1",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3/report.md": "2d9f0e699b2da5f2f09837841ddb2d44705e720d05cc2ef822af5ec4aa4d14eb",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3/wall_audit.py": "5fc3691454547ceb60aab65b1bda1c9f03522e3da4d4aa3fbcc589812e2c7499",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3/n02_candidate.py": "974c112c4926472267109bd66c06b07a7ac0d09c2fe6824bc38a8b2be75157b2",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3/test_n02.py": "a43a39c7eb3123d9b591f3be9487f3bfe23dd9f23ecbbbfb469b5d63a6ee4b1e",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3/inputs.sha256": "62ddcd986def4174008ffedd7e3238a6986b5082cc21aba9a062055fffec76fe",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3/code.sha256": "9fb92921b5a992d1abf7ac8b43cbf07b352b222b432f5ae3391b9dda54aecba6",
    "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/C1/v3/outputs.sha256": "0cf098eddacaa38e3098a364bf873a14580754b0ed897edcde2bde7516640183",
}

EXPECTED_MANIFEST_FILES = frozenset({"inputs.sha256", "code.sha256", "outputs.sha256"})
EXPECTED_CODE_FILES = frozenset({"n02_candidate.py", "test_n02.py", "wall_audit.py"})
EXPECTED_METAL_OUTPUTS = frozenset(
    {
        "tmp/n02-clear_dusk.metal",
        "tmp/n02-daylight.metal",
        "tmp/n02_null-clear_dusk.metal",
        "tmp/n02_null-daylight.metal",
    }
)
EXPECTED_DIFF_OUTPUTS = frozenset(
    {
        "n02-clear_dusk.diff",
        "n02-daylight.diff",
        "n02_null-clear_dusk.diff",
        "n02_null-daylight.diff",
    }
)
EXPECTED_OUTPUT_FILES = frozenset(
    {
        "audit_summary.json",
        "code_changes.diff",
        "n02_hashes.json",
        "report.md",
        "selftest.json",
        "wall_27_cases.csv",
        "wall_materials_windows.csv",
        "wall_static_pages.csv",
        "wall_windows.csv",
    }
) | EXPECTED_DIFF_OUTPUTS | EXPECTED_METAL_OUTPUTS


# ---------- Strict binary32 helpers ----------
def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(x)))[0]


def f32_bits(x: float) -> str:
    return f"{struct.unpack('<I', struct.pack('<f', float(x)))[0]:08x}"


def next_f32(x: float, step: int) -> float:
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
            return {
                "entered_wall": False, "outer_branch": "Kovik54_60", "k_2": None, "sub_branch": "None",
                "early_return": False, "span": None, "stagger": None, "seam_width": None, "lime": None,
                "clarity": None, "noise_log": [], "rgb_scope": "not_modeled", "rgb": None,
            }
        if mat1 in (f32(32.0), f32(37.0), f32(63.0)):
            return {
                "entered_wall": False, "outer_branch": "FacadeGlass", "k_2": None, "sub_branch": "None",
                "early_return": False, "span": None, "stagger": None, "seam_width": None, "lime": None,
                "clarity": None, "noise_log": [], "rgb_scope": "not_modeled", "rgb": None,
            }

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
            _e1137 = curb_line_f32(f32(fract_f32(f32(py * f32(0.193))) - f32(0.5)), f32(0.036), f32(fp_7 * f32(0.193)))
            _e1141 = noise_f32(f32(px * f32(0.23)), f32(pz * f32(0.23)), nlog, "_e1141")
            mul = f32(
                f32(f32(0.85) + f32(f32(0.16) * _e1141))
                - f32(f32(f32(0.21) * _e1137) * f32(f32(1.0) - f32(abs(ny))))
            )
            rgb = (f32(c0 * mul), f32(c1 * mul), f32(c2 * mul))
            return {
                "entered_wall": False, "outer_branch": "DistrictPaving", "k_2": None,
                "sub_branch": "DistrictPavingElseTail", "early_return": False,
                "span": None, "stagger": None, "seam_width": None, "lime": None, "clarity": None,
                "noise_log": nlog, "rgb_scope": "district_paving_else_tail", "rgb": rgb,
            }
        return {
            "entered_wall": False, "outer_branch": "DistrictPaving", "k_2": None,
            "sub_branch": f"DistrictPavingSpecial_{int(mat1)}", "early_return": False,
            "span": None, "stagger": None, "seam_width": None, "lime": None, "clarity": None,
            "noise_log": [], "rgb_scope": "out_of_wall_not_modeled", "rgb": None,
        }

    k_2 = f32(39.0) if (mat1 == f32(64.0)) else w
    span_x, span_y = f32(1.44), f32(0.68)
    horizontal = pz if (abs(nx) > abs(nz)) else px
    qx, qy = (px, pz) if (abs(ny) > f32(0.71)) else (horizontal, py)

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
            "entered_wall": True, "outer_branch": "WallFinish", "k_2": k_2,
            "sub_branch": "Wood44" if k_2 == f32(44.0) else "Wood43", "early_return": True,
            "span": None, "stagger": None, "seam_width": None, "lime": None, "clarity": None,
            "noise_log": nlog, "rgb_scope": "wall_finish", "rgb": rgb,
        }

    if k_2 == f32(45.0):
        lateral_1 = (pz if abs(nx) > f32(0.001) else px) if (abs(ny) > f32(0.999)) else horizontal
        rib = f32(abs(f32(fract_f32(f32(lateral_1 / f32(0.515))) - f32(0.5))))
        fold = f32(f32(1.0) - smoothstep_f32(0.01, 0.054, rib))
        gleam = f32(f32(1.0) - smoothstep_f32(0.01, 0.044, f32(abs(f32(rib - f32(0.057))))))
        _e136 = noise_f32(f32(px * f32(0.13)), f32(pz * f32(0.13)), nlog, "_e136")
        _e143 = noise_f32(floor_f32(f32(py * f32(0.27))), f32(0.32), nlog, "_e143")
        t_pat = f32(f32(0.24) + f32(f32(0.38) * _e143))
        pat = (mix_f32(c0, 0.135, t_pat), mix_f32(c1, 0.147, t_pat), mix_f32(c2, 0.143, t_pat))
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
            "entered_wall": True, "outer_branch": "WallFinish", "k_2": k_2,
            "sub_branch": "Metal45", "early_return": True,
            "span": None, "stagger": None, "seam_width": None, "lime": None, "clarity": None,
            "noise_log": nlog, "rgb_scope": "wall_finish", "rgb": rgb,
        }

    if k_2 == f32(42.0):
        fins = f32(f32(math.cos(f32(qy * f32(29.4)))) * f32(f32(1.0) - smoothstep_f32(0.04, 0.21, fp_7)))
        mul = f32(f32(0.78) + f32(f32(0.46) * fins))
        rgb = (f32(c0 * mul), f32(c1 * mul), f32(c2 * mul))
        return {
            "entered_wall": True, "outer_branch": "WallFinish", "k_2": k_2,
            "sub_branch": "Fins42", "early_return": True,
            "span": None, "stagger": None, "seam_width": None, "lime": None, "clarity": None,
            "noise_log": nlog, "rgb_scope": "wall_finish", "rgb": rgb,
        }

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
        "entered_wall": True, "outer_branch": "WallFinish", "k_2": k_2, "sub_branch": sub,
        "early_return": False, "span": (span_x, span_y), "stagger": stagger,
        "has_stagger_rule": has_stagger, "seam_width": seam_w, "lime": lime, "clarity": clarity,
        "noise_log": nlog, "rgb_scope": "wall_finish", "rgb": rgb,
    }


# ---------- Full-file byte-exact whitelist verifier ----------
def verify_whitelist_output(
    orig_src: str,
    out_src: str,
    lib: str,
    arm: str,
    diff_text: str | None = None,
) -> list[str]:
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


# ---------- Bidirectional manifest & full on-disk integrity verification ----------
def parse_manifest_text(text: str, label: str) -> tuple[dict[str, str], list[str]]:
    errors: list[str] = []
    entries: dict[str, str] = {}
    lines = text.splitlines()
    if not lines:
        return entries, [f"{label}: empty manifest"]
    for lineno, line in enumerate(lines, start=1):
        if not line.strip():
            errors.append(f"{label}: blank line at {lineno}")
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64 or any(c not in "0123456789abcdef" for c in parts[0]):
            errors.append(f"{label}: malformed line {lineno}: {line!r}")
            continue
        digest, path_key = parts
        if path_key in entries:
            errors.append(f"{label}: duplicate entry {path_key!r} at line {lineno}")
            continue
        entries[path_key] = digest
    return entries, errors


def check_manifest_completeness(
    entries: dict[str, str],
    expected_keys: frozenset[str] | set[str],
    label: str,
    pinned_hashes: dict[str, str] | None = None,
) -> list[str]:
    errors: list[str] = []
    actual_keys = set(entries.keys())
    missing = sorted(set(expected_keys) - actual_keys)
    extra = sorted(actual_keys - set(expected_keys))
    if missing:
        errors.append(f"{label}: missing required entries ({len(missing)}): {missing[:5]}")
    if extra:
        errors.append(f"{label}: unexpected extra entries ({len(extra)}): {extra[:5]}")
    if pinned_hashes is not None:
        for k, exp_sha in sorted(pinned_hashes.items()):
            got = entries.get(k)
            if got != exp_sha:
                errors.append(f"{label}: pinned SHA mismatch for {k}: expected={exp_sha} got={got}")
    return errors


def verify_manifest_on_disk(
    manifest_path: pathlib.Path,
    base_dir: pathlib.Path,
    expected_keys: frozenset[str] | set[str],
    pinned_hashes: dict[str, str] | None = None,
) -> dict[str, str]:
    assert manifest_path.is_file(), f"Missing manifest file: {manifest_path}"
    entries, parse_errs = parse_manifest_text(manifest_path.read_text(), manifest_path.name)
    assert not parse_errs, "; ".join(parse_errs)
    comp_errs = check_manifest_completeness(entries, expected_keys, manifest_path.name, pinned_hashes)
    assert not comp_errs, "; ".join(comp_errs)

    for rel_path, expected_hash in sorted(entries.items()):
        target = pathlib.Path(rel_path) if rel_path.startswith("/") else (base_dir / rel_path)
        assert target.is_file(), f"Manifest target missing on disk: {target}"
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        assert actual == expected_hash, f"Manifest SHA mismatch for {target}: {actual} != {expected_hash}"
        if pinned_hashes is not None:
            assert actual == pinned_hashes[rel_path], f"On-disk pinned input SHA mismatch for {target}"
    return entries


def check_directory_tree_completeness(frozen_dir: pathlib.Path) -> None:
    allowed_rel = set(EXPECTED_MANIFEST_FILES) | set(EXPECTED_CODE_FILES) | set(EXPECTED_OUTPUT_FILES)
    found_rel: set[str] = set()
    for p in frozen_dir.rglob("*"):
        if "__pycache__" in p.parts:
            continue
        if p.is_file() or p.is_symlink():
            rel = p.relative_to(frozen_dir).as_posix()
            found_rel.add(rel)
    missing_disk = sorted(allowed_rel - found_rel)
    extra_disk = sorted(found_rel - allowed_rel)
    assert not missing_disk, f"Missing required files on disk: {missing_disk}"
    assert not extra_disk, f"Unexpected untracked files on disk: {extra_disk}"


def compute_expected_code_changes_diff(frozen_dir: pathlib.Path) -> str:
    """Deterministic unified diff between pinned v3/*.py and frozen_dir/*.py."""
    chunks: list[str] = []
    for fname in ("n02_candidate.py", "wall_audit.py", "test_n02.py"):
        old_p = PREV_V3_DIR / fname
        new_p = frozen_dir / fname
        old_lines = old_p.read_text().splitlines(keepends=True)
        new_lines = new_p.read_text().splitlines(keepends=True)
        diff = "".join(
            difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f"v3/{fname}",
                tofile=f"v4/{fname}",
                n=3,
            )
        )
        chunks.append(diff)
    return "".join(chunks)


def check_zero_destructive_calls(code_dir: pathlib.Path) -> dict[str, str]:
    """Static AST-free line check confirming no active file/directory deletion calls exist in code."""
    forbidden = re.compile(r"\b(?:shutil\.rmtree|os\.remove|os\.unlink|os\.rmdir|os\.removedirs|\.unlink\(|\.rmdir\()")
    verified: dict[str, str] = {}
    for fname in sorted(EXPECTED_CODE_FILES):
        p = code_dir / fname
        assert p.is_file(), f"Missing code file: {p}"
        for lineno, line in enumerate(p.read_text().splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#") or "forbidden = re.compile(" in stripped:
                continue
            assert not forbidden.search(line), f"Forbidden destructive call in {fname}:{lineno}: {stripped}"
        verified[fname] = "ZERO_DESTRUCTIVE_CALLS"
    return verified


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
                        "nominal": nom, "ulp_offset": step, "actual": repr(val), "bits": f32_bits(val),
                        "nom_branch": f"{rNom['outer_branch']}:{rNom['sub_branch']}",
                        "actual_branch": f"{rF['outer_branch']}:{rF['sub_branch']}",
                    }
                )

            def fmt_coords(log):
                return ";".join(f"{t}({x:.4f},{y:.4f})" for t, x, y in log)

            hex_f = fmt_rgb_hex(rF["rgb"])
            hex_n = fmt_rgb_hex(rN["rgb"])
            bit_exact_flag = int(hex_f == hex_n) if (hex_f and hex_n) else "NA"

            rows_csv.append(
                {
                    "nominal": nom, "ulp_offset": step, "raw_paint_w": f"{val:.8g}", "raw_bits": f32_bits(val),
                    "rint": f"{rint_f32(val):.1f}", "entered_wall": int(rF["entered_wall"]),
                    "outer_branch": rF["outer_branch"],
                    "k_2_passed": "" if rF["k_2"] is None else f"{rF['k_2']:.8g}",
                    "sub_branch": rF["sub_branch"], "early_return": int(rF["early_return"]),
                    "span_x": "" if rF["span"] is None else f"{rF['span'][0]:.3f}",
                    "span_y": "" if rF["span"] is None else f"{rF['span'][1]:.3f}",
                    "stagger": "" if rF["stagger"] is None else f"{rF['stagger']:.3f}",
                    "seam_width": "" if rF["seam_width"] is None else f"{rF['seam_width']:.3f}",
                    "lime": "" if rF["lime"] is None else f"{rF['lime']:.2f}",
                    "noise_count_F": len(rF["noise_log"]), "noise_count_N02": len(rN["noise_log"]),
                    "noise_order_F": ",".join(t for t, _, _ in rF["noise_log"]),
                    "noise_order_N02": ",".join(t for t, _, _ in rN["noise_log"]),
                    "noise_coords_F": fmt_coords(rF["noise_log"]),
                    "rgb_scope": rF["rgb_scope"],
                    "rgb_F": "" if rF["rgb"] is None else ",".join(f"{x:.6f}" for x in rF["rgb"]),
                    "rgb_F_hex": hex_f, "rgb_N02_hex": hex_n, "rgb_N02_bit_exact": bit_exact_flag,
                    "diff_vs_nominal_branch": int(diff_vs_nom),
                    "corrupt_rint_differs_from_F": int(corrupt_diff),
                }
            )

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
                "label": label, "val": repr(val), "bits": f32_bits(val),
                "rint": repr(rint_f32(val)), "rint_bits": f32_bits(rint_f32(val)),
                "entered_wall": a["entered_wall"], "outer_branch": a["outer_branch"],
                "sub_branch": a["sub_branch"], "rgb_scope": a["rgb_scope"],
                "rgb_F_hex": ha, "rgb_N02_hex": hb, "wall_finish_rgb_status": wall_rgb_status,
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
        "manifest_integrity_rejections": {},
        "static_tool_safety_checks": {},
    }

    def expect_raises(cat_name: str, name: str, fn):
        try:
            fn()
        except ValueError as e:
            cats[cat_name][name] = f"REJECTED: {e}"
            return
        raise AssertionError(f"Negative control {name} failed to raise ValueError")

    # 1. Input gate rejections (12)
    expect_raises("input_gate_rejections", "empty_src", lambda: cand.transform("", "daylight", "N02"))
    expect_raises("input_gate_rejections", "non_str_src", lambda: cand.transform(None, "daylight", "N02"))  # type: ignore[arg-type]
    expect_raises("input_gate_rejections", "empty_lib", lambda: cand.transform(day_src, "", "N02"))
    expect_raises("input_gate_rejections", "dot_metal_suffix", lambda: cand.transform(day_src, "daylight.metal", "N02"))
    expect_raises("input_gate_rejections", "unknown_lib", lambda: cand.transform(day_src, "apple", "N02"))
    expect_raises("input_gate_rejections", "unknown_arm", lambda: cand.transform(day_src, "daylight", "E4"))
    expect_raises("input_gate_rejections", "cross_lib_day_to_dusk", lambda: cand.transform(day_src, "clear_dusk", "N02"))
    expect_raises("input_gate_rejections", "cross_lib_dusk_to_day", lambda: cand.transform(dusk_src, "daylight", "N02"))
    expect_raises("input_gate_rejections", "truncated_daylight", lambda: cand.transform(day_src[:-100], "daylight", "N02"))
    expect_raises("input_gate_rejections", "truncated_clear_dusk", lambda: cand.transform(dusk_src[:-100], "clear_dusk", "N02"))
    expect_raises("input_gate_rejections", "mutated_e290_input", lambda: cand.transform(day_src.replace("q_18 * 11.0", "q_18 * 12.0"), "daylight", "N02"))
    expect_raises("input_gate_rejections", "double_apply_daylight", lambda: cand.transform(metals["n02-daylight"], "daylight", "N02"))

    # 2. Passthrough libraries (3)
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

    # 4. Post-generation mutation negative controls (12)
    def expect_post_gen_caught(cat_name: str, name: str, orig_src: str, mutated_out: str, lib: str, arm: str):
        errs = verify_whitelist_output(orig_src, mutated_out, lib, arm)
        assert errs, f"Post-generation mutation {name} was NOT caught!"
        cats[cat_name][name] = f"CAUGHT: {errs[0]}"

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

    for lib, orig_src in (("daylight", day_src), ("clear_dusk", dusk_src)):
        null_body = metals[f"n02_null-{lib}"]
        intro, rest = null_body.split("metal::float3 wall_finish_n02(", 1)
        mutant_null = intro + "metal::float3 wall_finish_n02(" + rest.replace("0.44 : -0.39", "0.43 : -0.39", 1)
        expect_post_gen_caught("post_gen_mutation_rejections", f"{lib}_n02_null_lime_044_to_043", orig_src, mutant_null, lib, "N02_NULL")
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

    # 6. Pure in-memory manifest bidirectional completeness negative controls (6)
    dummy_out = {k: "0" * 64 for k in EXPECTED_OUTPUT_FILES}
    omitted_out = {k: v for k, v in dummy_out.items() if k != "tmp/n02-daylight.metal"}
    e_omit = check_manifest_completeness(omitted_out, EXPECTED_OUTPUT_FILES, "outputs.sha256")
    assert e_omit
    cats["manifest_integrity_rejections"]["omit_output_row"] = f"CAUGHT: {e_omit[0]}"

    extra_out = dict(dummy_out, **{"tmp/sneaky.metal": "0" * 64})
    e_extra = check_manifest_completeness(extra_out, EXPECTED_OUTPUT_FILES, "outputs.sha256")
    assert e_extra
    cats["manifest_integrity_rejections"]["extra_output_row"] = f"CAUGHT: {e_extra[0]}"

    dup_text = f"{'0'*64}  report.md\n{'0'*64}  report.md\n"
    _, e_dup = parse_manifest_text(dup_text, "outputs.sha256")
    assert e_dup
    cats["manifest_integrity_rejections"]["duplicate_manifest_row"] = f"CAUGHT: {e_dup[0]}"

    _, e_empty = parse_manifest_text("", "outputs.sha256")
    assert e_empty
    cats["manifest_integrity_rejections"]["empty_manifest"] = f"CAUGHT: {e_empty[0]}"

    omitted_in = {k: v for k, v in PINNED_INPUT_SHA256.items() if not k.endswith("daylight.metal")}
    e_in_omit = check_manifest_completeness(omitted_in, set(PINNED_INPUT_SHA256.keys()), "inputs.sha256", PINNED_INPUT_SHA256)
    assert e_in_omit
    cats["manifest_integrity_rejections"]["omit_pinned_input_row"] = f"CAUGHT: {e_in_omit[0]}"

    tampered_in = dict(PINNED_INPUT_SHA256)
    day_key = next(k for k in tampered_in if k.endswith("daylight.metal"))
    tampered_in[day_key] = "f" * 64
    e_in_tamper = check_manifest_completeness(tampered_in, set(PINNED_INPUT_SHA256.keys()), "inputs.sha256", PINNED_INPUT_SHA256)
    assert e_in_tamper
    cats["manifest_integrity_rejections"]["refresh_pinned_input_row"] = f"CAUGHT: {e_in_tamper[0]}"

    # 7. Zero-write static tool safety checks (path-independent messages so selftest.json is portable across copies)
    cats["static_tool_safety_checks"].update(check_zero_destructive_calls(HERE))
    for cname, target_p in (
        ("reject_self_here", HERE),
        ("reject_nested_here", HERE / "nested_sub"),
        (
            "reject_case_alias_production_c1",
            pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/c1/V4/nested_case"),
        ),
    ):
        try:
            cand.validate_safe_out_dir(target_p)
        except ValueError:
            cats["static_tool_safety_checks"][cname] = "REJECTED_BEFORE_MKDIR"
        else:
            raise AssertionError(f"Static safety check {cname} failed to reject {target_p}")

    counts = {k: len(v) for k, v in cats.items()}
    return {"counts_by_category": counts, "details": cats}


def verify_frozen_directory(
    frozen_dir: pathlib.Path,
    emit_meta: dict,
    metals: dict[str, str],
    diffs: dict[str, str],
    hashes_text: str,
    csv_27_text: str,
    selftest_text: str,
) -> None:
    check_directory_tree_completeness(frozen_dir)

    in_entries = verify_manifest_on_disk(
        frozen_dir / "inputs.sha256",
        frozen_dir,
        set(PINNED_INPUT_SHA256.keys()),
        pinned_hashes=PINNED_INPUT_SHA256,
    )
    print(f"MANIFEST_OK inputs.sha256 entries={len(in_entries)}")
    code_entries = verify_manifest_on_disk(
        frozen_dir / "code.sha256",
        frozen_dir,
        EXPECTED_CODE_FILES,
    )
    print(f"MANIFEST_OK code.sha256 entries={len(code_entries)}")
    out_entries = verify_manifest_on_disk(
        frozen_dir / "outputs.sha256",
        frozen_dir,
        EXPECTED_OUTPUT_FILES,
    )
    print(f"MANIFEST_OK outputs.sha256 entries={len(out_entries)}")

    disk_hashes_text = (frozen_dir / "n02_hashes.json").read_text()
    assert disk_hashes_text == hashes_text, "On-disk n02_hashes.json mismatch vs reconstructed"
    disk_hashes = json.loads(disk_hashes_text)

    for lib in ("daylight", "clear_dusk"):
        orig_path = F_SHADERS / f"{lib}.metal"
        orig_src = orig_path.read_text()
        orig_sha = hashlib.sha256(orig_src.encode("utf-8")).hexdigest()
        assert orig_sha == PINNED_INPUT_SHA256[str(orig_path)] == disk_hashes["inputs"][lib]
        for arm in ("N02_NULL", "N02"):
            tag = arm.lower()
            key = f"{tag}-{lib}"
            metal_rel = f"tmp/{key}.metal"
            diff_rel = f"{key}.diff"
            metal_path = frozen_dir / metal_rel
            diff_path = frozen_dir / diff_rel
            assert metal_path.is_file(), f"Missing on-disk metal output: {metal_path}"
            assert diff_path.is_file(), f"Missing on-disk diff output: {diff_path}"

            disk_metal = metal_path.read_text()
            disk_diff = diff_path.read_text()

            wl_errs = verify_whitelist_output(orig_src, disk_metal, lib, arm, disk_diff)
            assert not wl_errs, f"On-disk whitelist failure for {key}: {wl_errs}"
            assert disk_metal == metals[key], f"On-disk metal byte mismatch vs reconstruction: {metal_rel}"
            assert disk_diff == diffs[diff_rel], f"On-disk diff byte mismatch vs reconstruction: {diff_rel}"

            m_sha = hashlib.sha256(disk_metal.encode("utf-8")).hexdigest()
            d_sha = hashlib.sha256(disk_diff.encode("utf-8")).hexdigest()
            assert m_sha == out_entries[metal_rel] == disk_hashes["outputs"][key]["metal_sha256"] == emit_meta["outputs"][key]["metal_sha256"]
            assert d_sha == out_entries[diff_rel] == disk_hashes["outputs"][key]["diff_sha256"] == emit_meta["outputs"][key]["diff_sha256"]

    for fname, expected_txt in (
        ("n02_hashes.json", hashes_text),
        ("wall_27_cases.csv", csv_27_text),
        ("selftest.json", selftest_text),
        ("code_changes.diff", compute_expected_code_changes_diff(frozen_dir)),
    ):
        p = frozen_dir / fname
        assert p.is_file(), f"Missing on-disk output: {p}"
        actual_txt = p.read_text()
        assert actual_txt == expected_txt, f"On-disk output mismatch vs reconstruction: {fname}"
        assert hashlib.sha256(actual_txt.encode("utf-8")).hexdigest() == out_entries[fname]

    rep = frozen_dir / "report.md"
    assert rep.is_file() and rep.stat().st_size > 0


def run_cli_tamper_probe(frozen_dir: pathlib.Path, scratch_root: pathlib.Path) -> dict:
    """Reproduce all 9 CLI integrity attacks inside a validated empty external scratch_root.

    ZERO destructive removal: never calls rmtree/unlink/rmdir. Uses dirs_exist_ok=False
    and ignore_patterns so pre-existing directories or files can never be deleted.
    """
    safe_root = cand.validate_safe_out_dir(
        scratch_root,
        protected_roots=[HERE, frozen_dir],
        flag_name="--probe-cli",
    )
    cand.ensure_empty_out_dir(safe_root)
    results: dict[str, dict] = {}

    def sha_bytes(b: bytes) -> str:
        return hashlib.sha256(b).hexdigest()

    def run_case(name: str, mutate_fn, extra_ignore: tuple[str, ...] = ()):
        case_dir = safe_root / name
        shutil.copytree(
            frozen_dir,
            case_dir,
            dirs_exist_ok=False,
            ignore=shutil.ignore_patterns("__pycache__", *extra_ignore),
        )
        mutate_fn(case_dir)
        proc = subprocess.run(
            [sys.executable, "-B", str(case_dir / "test_n02.py")],
            cwd=case_dir,
            text=True,
            capture_output=True,
        )
        assert proc.returncode != 0, f"CLI tamper case {name} unexpectedly returned 0!\nstdout={proc.stdout}"
        last_err = (proc.stderr.strip().splitlines() or [""])[-1]
        results[name] = {"rc": proc.returncode, "rejected": True, "error": last_err}

    def mutate_n02_metal(d: pathlib.Path) -> tuple[str, str]:
        p = d / "tmp/n02-daylight.metal"
        old_sha = sha_bytes(p.read_bytes())
        h, t = p.read_text().split("metal::float3 wall_finish_n02(", 1)
        bad = h + "metal::float3 wall_finish_n02(" + t.replace("q_18 * 11.0", "q_18 * 12.0", 1)
        p.write_text(bad)
        return old_sha, sha_bytes(p.read_bytes())

    run_case("stale", lambda d: mutate_n02_metal(d))

    def m_refresh_row(d: pathlib.Path):
        old_sha, new_sha = mutate_n02_metal(d)
        mf = d / "outputs.sha256"
        mf.write_text(mf.read_text().replace(old_sha, new_sha, 1))
    run_case("refresh_row", m_refresh_row)

    def m_omit_row(d: pathlib.Path):
        old_sha, _ = mutate_n02_metal(d)
        mf = d / "outputs.sha256"
        mf.write_text("".join(s for s in mf.read_text().splitlines(keepends=True) if not s.startswith(old_sha)))
    run_case("omit_row", m_omit_row)

    # Uses copytree ignore_patterns instead of unlink()
    metal_orig_sha = sha_bytes((frozen_dir / "tmp/n02-daylight.metal").read_bytes())
    def m_no_metal_no_row(d: pathlib.Path):
        mf = d / "outputs.sha256"
        mf.write_text("".join(s for s in mf.read_text().splitlines(keepends=True) if not s.startswith(metal_orig_sha)))
    run_case("no_metal_no_row", m_no_metal_no_row, extra_ignore=("n02-daylight.metal",))

    def m_refresh_metal_and_catalog(d: pathlib.Path):
        old_sha, new_sha = mutate_n02_metal(d)
        cat = d / "n02_hashes.json"
        old_cat_sha = sha_bytes(cat.read_bytes())
        cat.write_text(cat.read_text().replace(old_sha, new_sha, 1))
        new_cat_sha = sha_bytes(cat.read_bytes())
        mf = d / "outputs.sha256"
        mf.write_text(mf.read_text().replace(old_sha, new_sha, 1).replace(old_cat_sha, new_cat_sha, 1))
    run_case("refresh_metal_and_catalog", m_refresh_metal_and_catalog)

    def m_refresh_diff_row(d: pathlib.Path):
        p = d / "n02-daylight.diff"
        old_sha = sha_bytes(p.read_bytes())
        p.write_text(p.read_text() + "\n")
        new_sha = sha_bytes(p.read_bytes())
        mf = d / "outputs.sha256"
        mf.write_text(mf.read_text().replace(old_sha, new_sha, 1))
    run_case("refresh_diff_row", m_refresh_diff_row)

    def m_omit_input_row(d: pathlib.Path):
        mf = d / "inputs.sha256"
        lines = mf.read_text().splitlines(keepends=True)
        mf.write_text("".join(lines[1:]))
    run_case("omit_input_row", m_omit_input_row)

    def m_duplicate_output_row(d: pathlib.Path):
        mf = d / "outputs.sha256"
        lines = mf.read_text().splitlines(keepends=True)
        mf.write_text("".join(lines + [lines[0]]))
    run_case("duplicate_output_row", m_duplicate_output_row)

    def m_extra_untracked_file(d: pathlib.Path):
        cand.write_text_exclusive(d / "tmp/stray.metal", "// stray\n")
    run_case("extra_untracked_file", m_extra_untracked_file)

    return results


def run_private_safety_controls(frozen_dir: pathlib.Path, scratch_root: pathlib.Path) -> dict:
    """Run all AC-4 path-safety negative controls & clean empty-dir positive replay
    exclusively on brand-new private fixtures inside a validated empty scratch_root.

    Covers: self-write, nested self-write, external non-empty same-named overwrite,
    APFS case-insensitive aliases (self & nested), symlinks (self, nested, non-empty),
    and --probe-cli non-empty preservation (proving zero rmtree).
    """
    safe_root = cand.validate_safe_out_dir(
        scratch_root,
        protected_roots=[HERE, frozen_dir],
        flag_name="--test-safety",
    )
    cand.ensure_empty_out_dir(safe_root)

    def digest(p: pathlib.Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    def tree_snap(p: pathlib.Path) -> dict[str, str]:
        return {q.relative_to(p).as_posix(): digest(q) for q in sorted(p.rglob("*")) if q.is_file()}

    def run_py(script: pathlib.Path, *cli_args: str) -> dict:
        proc = subprocess.run(
            [sys.executable, "-B", str(script), *cli_args],
            cwd=safe_root,
            text=True,
            capture_output=True,
        )
        line = ((proc.stderr if proc.returncode else proc.stdout).strip().splitlines() or [""])[-1]
        return {"rc": proc.returncode, "summary": line[:240]}

    # Create brand-new private sandbox copy of frozen_dir with mixed-case name for APFS case-alias tests
    author_box = safe_root / "AuthorBox"
    shutil.copytree(frozen_dir, author_box, dirs_exist_ok=False, ignore=shutil.ignore_patterns("__pycache__"))
    author_before = tree_snap(author_box)

    # Check whether the underlying filesystem is APFS case-insensitive
    lower_alias = safe_root / "authorbox"
    is_case_insensitive_fs = lower_alias.exists() and os.path.samefile(lower_alias, author_box)

    # Symlink to private AuthorBox
    sym_author = safe_root / "link_to_author"
    sym_author.symlink_to(author_box, target_is_directory=True)

    results: dict = {
        "filesystem_case_insensitive": is_case_insensitive_fs,
        "out_dir_negative_controls": {},
        "probe_cli_negative_controls": {},
        "positive_empty_external_replay": {},
    }

    # 1. All 3 scripts x all invalid --out-dir scenarios
    scripts = [
        ("test_n02", "wall_27_cases.csv"),
        ("n02_candidate", "tmp/n02-daylight.metal"),
        ("wall_audit", "wall_windows.csv"),
    ]
    for stem, sentinel_rel in scripts:
        script = author_box / f"{stem}.py"

        # Non-empty external dir containing a same-named sentinel file
        ext_nonempty = safe_root / f"nonempty_{stem}"
        os.makedirs(ext_nonempty, exist_ok=False)
        sentinel = ext_nonempty / sentinel_rel
        os.makedirs(sentinel.parent, exist_ok=True)
        cand.write_text_exclusive(sentinel, "previous evidence\n")
        sentinel_sha = digest(sentinel)

        sym_nonempty = safe_root / f"link_nonempty_{stem}"
        sym_nonempty.symlink_to(ext_nonempty, target_is_directory=True)

        cases: list[tuple[str, pathlib.Path, bool]] = [
            ("self", author_box, False),
            ("nested_inside_self", author_box / f"nested_{stem}", True),
            ("external_nonempty", ext_nonempty, False),
            ("symlink_to_self", sym_author, False),
            ("symlink_nested_inside_self", sym_author / f"nested_link_{stem}", True),
            ("symlink_to_nonempty", sym_nonempty, False),
        ]
        if is_case_insensitive_fs:
            cases.extend(
                [
                    ("apfs_case_alias_self", lower_alias, False),
                    ("apfs_case_alias_nested", lower_alias / f"nested_case_{stem}", True),
                ]
            )

        for cname, target_dir, must_not_exist_after in cases:
            r = run_py(script, "--out-dir", str(target_dir))
            assert r["rc"] == 2, f"{stem}/{cname} expected rc=2, got {r}"
            if must_not_exist_after:
                assert not os.path.lexists(target_dir), f"{stem}/{cname} created forbidden dir {target_dir}"
            assert digest(sentinel) == sentinel_sha, f"{stem}/{cname} overwrote external sentinel"
            assert tree_snap(author_box) == author_before, f"{stem}/{cname} modified private author box"
            results["out_dir_negative_controls"][f"{stem}/{cname}"] = {
                "rc": r["rc"],
                "preserved": True,
                "summary": r["summary"].replace(str(safe_root), "PRIVATE"),
            }

    # 2. --probe-cli negative controls (including non-empty pre-existing stale/ dir preservation!)
    probe_nonempty = safe_root / "nonempty_probe"
    os.makedirs(probe_nonempty / "stale", exist_ok=False)
    probe_sentinel = probe_nonempty / "stale/keep_me.txt"
    cand.write_text_exclusive(probe_sentinel, "do not delete\n")
    probe_sentinel_sha = digest(probe_sentinel)

    probe_cases: list[tuple[str, pathlib.Path, bool]] = [
        ("probe_self", author_box, False),
        ("probe_nested", author_box / "probe_sub", True),
        ("probe_symlink_nested", sym_author / "probe_link", True),
        ("probe_nonempty_preserves_stale", probe_nonempty, False),
    ]
    if is_case_insensitive_fs:
        probe_cases.append(("probe_apfs_case_alias_nested", lower_alias / "probe_case", True))

    for cname, target_dir, must_not_exist_after in probe_cases:
        r = run_py(author_box / "test_n02.py", "--probe-cli", str(target_dir))
        assert r["rc"] == 2, f"{cname} expected rc=2, got {r}"
        if must_not_exist_after:
            assert not os.path.lexists(target_dir), f"{cname} created forbidden dir {target_dir}"
        assert probe_sentinel.is_file() and digest(probe_sentinel) == probe_sentinel_sha, f"{cname} deleted/modified pre-existing stale sentinel!"
        assert tree_snap(author_box) == author_before
        results["probe_cli_negative_controls"][cname] = {
            "rc": r["rc"],
            "preserved": True,
            "summary": r["summary"].replace(str(safe_root), "PRIVATE"),
        }

    # 3. Positive clean empty external directory replay (15/15 byte-identical!)
    fresh_counts = {}
    for stem, expected_count in (("test_n02", 11), ("wall_audit", 4)):
        fresh_dir = safe_root / f"fresh_{stem}"
        r = run_py(author_box / f"{stem}.py", "--out-dir", str(fresh_dir))
        assert r["rc"] == 0, f"Positive empty-dir replay failed for {stem}: {r}"
        emitted = tree_snap(fresh_dir)
        assert len(emitted) == expected_count, f"{stem} emitted {len(emitted)} != {expected_count}"
        for rel, h in emitted.items():
            assert h == digest(frozen_dir / rel), f"Byte mismatch on {stem}/{rel}"
        fresh_counts[stem] = len(emitted)
    assert tree_snap(author_box) == author_before
    results["positive_empty_external_replay"] = {
        "counts": fresh_counts,
        "total_matched": sum(fresh_counts.values()),
        "all_byte_identical": True,
    }
    return results


def main():
    ap = argparse.ArgumentParser(description="Independent CPU self-test for T1/N02 (read-only verify by default).")
    ap.add_argument("--out-dir", type=pathlib.Path, default=None, help="Emit outputs into this validated empty external directory.")
    ap.add_argument("--frozen-dir", type=pathlib.Path, default=HERE, help="Frozen directory to verify in read-only mode.")
    ap.add_argument("--probe-cli", type=pathlib.Path, default=None, help="Run real subprocess 9-case integrity tamper controls in this empty external dir.")
    ap.add_argument("--test-safety", type=pathlib.Path, default=None, help="Run all AC-4 path-safety negative controls on brand-new private fixtures in this empty external dir.")
    args = ap.parse_args()

    if args.probe_cli is not None:
        try:
            res = run_cli_tamper_probe(args.frozen_dir.resolve(), args.probe_cli)
        except (ValueError, FileExistsError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(2)
        print("CLI_TAMPER_PROBE_ALL_REJECTED", f"cases={len(res)}")
        print(json.dumps(res, indent=2))
        return

    if args.test_safety is not None:
        try:
            res = run_private_safety_controls(args.frozen_dir.resolve(), args.test_safety)
        except (ValueError, FileExistsError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(2)
        print(
            "PRIVATE_SAFETY_CONTROLS_PASS",
            f"out_dir_neg={len(res['out_dir_negative_controls'])}",
            f"probe_neg={len(res['probe_cli_negative_controls'])}",
            f"fresh_pos={res['positive_empty_external_replay']['total_matched']}",
        )
        print(json.dumps(res, indent=2))
        return

    if args.out_dir is not None:
        try:
            safe_dir = cand.validate_safe_out_dir(
                args.out_dir,
                protected_roots=[HERE, args.frozen_dir],
                flag_name="--out-dir",
            )
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(2)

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
        try:
            cand.emit_artifacts(safe_dir, protected_roots=[HERE, args.frozen_dir])
            cand.write_text_exclusive(safe_dir / "wall_27_cases.csv", csv_27_text)
            cand.write_text_exclusive(safe_dir / "selftest.json", selftest_text)
        except (ValueError, FileExistsError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(2)
        print(f"TEST_N02_EMIT_OK out_dir={safe_dir}")
    else:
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
        frozen_dir = args.frozen_dir.resolve()
        verify_frozen_directory(frozen_dir, emit_meta, metals, diffs, hashes_text, csv_27_text, selftest_text)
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
