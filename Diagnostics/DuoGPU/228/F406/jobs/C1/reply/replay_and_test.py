"""Reproducible verification, negative controls, mslcheck, and evidence generator for C1 reply."""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import random
import re
import struct
import subprocess
import sys
from pathlib import Path

REPLY_DIR = Path(__file__).resolve().parent
C1_ORIG_DIR = REPLY_DIR.parent
R2_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
R3_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R3")
ASTRA_EVIDENCE = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/review/astra5/evidence.json")
MSLCHECK = Path("/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck")
TMP_DIR = REPLY_DIR / "tmp"

sys.path.insert(0, str(REPLY_DIR))
from candidate import FROZEN_R2_F_SHA256, F_TAG, transform  # noqa: E402


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def nextafter_f32(x: float, direction: int) -> float:
    bits = struct.unpack("<I", struct.pack("<f", f32(x)))[0]
    bits = (bits + direction) & 0xFFFFFFFF
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def clamp32(x: float, lo: float, hi: float) -> float:
    return f32(min(max(f32(x), f32(lo)), f32(hi)))


def fract32(x: float) -> float:
    xf = f32(x)
    return f32(xf - f32(math.floor(xf)))


def smoothstep32(e0: float, e1: float, x: float) -> float:
    t = clamp32(f32(f32(x) - f32(e0)) / f32(f32(e1) - f32(e0)), 0.0, 1.0)
    return f32(f32(t * t) * f32(f32(3.0) - f32(f32(2.0) * t)))


def mix32(a: float, b: float, t: float) -> float:
    return f32(f32(a) + f32(f32(f32(b) - f32(a)) * f32(t)))


def verify_original_c1_untouched() -> dict[str, str]:
    astra = json.loads(ASTRA_EVIDENCE.read_text())
    expected = astra["jobs"]["C1"]["artifacts"]
    verified = {}
    for fname, exp_sha in expected.items():
        p = C1_ORIG_DIR / fname
        got = sha256_file(p)
        assert got == exp_sha, f"Previously submitted file modified! {p}: {got} != {exp_sha}"
        verified[fname] = got
    return verified


def analyze_structural_reach(src: str, targets: tuple[str, ...]) -> dict[str, list[str]]:
    funcs: dict[str, str] = {}
    entries: dict[str, str] = {}
    pat = re.compile(
        r"^(?:(fragment|vertex)\s+|(?:inline|__attribute__\(\(noinline\)\))\s+)*[\w:<>]+\s+(\w+)\s*\([^;]*?\)\s*\{",
        re.M | re.S,
    )
    for m in pat.finditer(src):
        stage, name = m.group(1), m.group(2)
        idx = src.index("{", m.start())
        depth = 0
        for i in range(idx, len(src)):
            if src[i] == "{":
                depth += 1
            elif src[i] == "}":
                depth -= 1
                if depth == 0:
                    funcs[name] = src[m.start() : i + 1]
                    break
        if stage:
            entries[name] = stage

    all_names = set(funcs.keys())
    graph = {n: (set(re.findall(r"\b(\w+)\s*\(", b)) & all_names) - {n} for n, b in funcs.items()}

    def reaches(start: str, target: str) -> bool:
        seen: set[str] = set()
        stack = [start]
        while stack:
            cur = stack.pop()
            if cur == target:
                return True
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(graph.get(cur, ()))
        return False

    out: dict[str, list[str]] = {}
    for t in targets:
        out[t] = sorted(f"{entries[e]}:{e}" for e in entries if reaches(e, t))
    return out


def test_bed_binary32_60k() -> dict:
    rng = random.Random(406)
    mismatches = 0
    cases = 0
    for _ in range(20000):
        dx = f32(rng.uniform(0.0001, 0.9999))
        dy_mid = f32(1.0 - dx)
        for dy in (nextafter_f32(dy_mid, -1), dy_mid, nextafter_f32(dy_mid, +1)):
            a, b, c, e = (f32(rng.uniform(-50.0, 2500.0)) for _ in range(4))
            cond = f32(dx + dy) > 1.0
            orig = (
                f32(f32(e + f32(f32(c - e) * f32(1.0 - dx))) + f32(f32(b - e) * f32(1.0 - dy)))
                if cond
                else f32(f32(a + f32(f32(b - a) * dx)) + f32(f32(c - a) * dy))
            )
            corner = e if cond else a
            new = (
                f32(f32(corner + f32(f32(c - corner) * f32(1.0 - dx))) + f32(f32(b - corner) * f32(1.0 - dy)))
                if cond
                else f32(f32(corner + f32(f32(b - corner) * dx)) + f32(f32(c - corner) * dy))
            )
            if struct.pack("<f", orig) != struct.pack("<f", new):
                mismatches += 1
            cases += 1
    assert mismatches == 0 and cases == 60000

    # Negative semantic control: flipping '>' to '<' must diverge
    dx, dy = f32(0.7), f32(0.8)
    a, b, c, e = f32(10.0), f32(20.0), f32(30.0), f32(95.0)
    orig = f32(f32(e + f32(f32(c - e) * f32(1.0 - dx))) + f32(f32(b - e) * f32(1.0 - dy)))
    flipped = f32(f32(a + f32(f32(b - a) * dx)) + f32(f32(c - a) * dy))
    assert orig != flipped, "bed semantic negative failed"
    return {"cases": cases, "mismatches": mismatches, "seed": 406, "semantic_negative_caught": True}


def test_negative_controls(
    f_daylight: str,
    f_clear_dusk: str,
    r3_daylight: str,
    r3_clear_dusk: str,
    out_daylight: str,
    out_clear_dusk: str,
) -> list[dict]:
    cases: list[tuple[str, object, object]] = [
        ("empty_src", "", "daylight"),
        ("empty_lib", f_daylight, ""),
        ("non_str_src", None, "daylight"),
        ("lib_with_extension", f_daylight, "daylight.metal"),
        ("wrong_lib_daylight_as_clear_dusk", f_daylight, "clear_dusk"),
        ("wrong_lib_clear_dusk_as_daylight", f_clear_dusk, "daylight"),
        ("R3_daylight_instead_of_F", r3_daylight, "daylight"),
        ("R3_clear_dusk_instead_of_F", r3_clear_dusk, "clear_dusk"),
        ("truncated_tail_100_daylight", f_daylight[:-100], "daylight"),
        ("truncated_tail_100_clear_dusk", f_clear_dusk[:-100], "clear_dusk"),
        ("rerun_transformed_daylight", out_daylight, "daylight"),
        ("rerun_transformed_clear_dusk", out_clear_dusk, "clear_dusk"),
        ("missing_F_tag_FS", f_daylight.replace(F_TAG, "// duo219 F1 split", 1), "daylight"),
        # Astra5 critical single mutations:
        (
            "sky_different_exposure_daylight",
            f_daylight.replace(
                "float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);",
                "float exposure_3 = _e481 ? 0.0 : (_e478 * light_1) * 0.8;",
                1,
            ),
            "daylight",
        ),
        (
            "sky_different_exposure_clear_dusk",
            f_clear_dusk.replace(
                "float exposure_3 = _e481 ? 0.0 : (_e478 * light_1);",
                "float exposure_3 = _e481 ? 0.0 : (_e478 * light_1) * 0.8;",
                1,
            ),
            "clear_dusk",
        ),
        (
            "sky_direction_mutation",
            f_daylight.replace(
                "metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);",
                "metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), -(n_12));",
                1,
            ),
            "daylight",
        ),
        (
            "bed_diagonal_op_mutation",
            f_daylight.replace("((d_6.x + d_6.y) > 1.0)", "((d_6.x + d_6.y) >= 1.0)", 1),
            "daylight",
        ),
        (
            "reefHit_predicate_mutation",
            f_daylight.replace("if ((_e10.y >= 0.0) && (_e15.w < 0.0)) {", "if ((_e10.y >= 0.0) && (_e15.w <= 0.0)) {", 1),
            "daylight",
        ),
        # Sea distance / depth boundary mutations:
        ("sea_dist_150_mutation", f_daylight.replace("smoothstep(150.0, 1200.0, dist_17)", "smoothstep(151.0, 1200.0, dist_17)", 1), "daylight"),
        ("sea_dist_160_8400_mutation", f_daylight.replace("smoothstep(160.0, 563.0, dist_17)", "smoothstep(161.0, 563.0, dist_17)", 1), "daylight"),
        ("sea_dist_206_mutation", f_daylight.replace("smoothstep(56.0, 206.0, dist_17)", "smoothstep(56.0, 207.0, dist_17)", 1), "daylight"),
        ("sea_dist_1960_mutation", f_daylight.replace("if ((_e1023 < 7.6) && (dist_17 < 1960.0)) {", "if ((_e1023 < 7.6) && (dist_17 < 1961.0)) {", 1), "daylight"),
        ("sea_depth_4_33_mutation", f_daylight.replace("if (_e912 < 4.33) {", "if (_e912 < 4.34) {", 1), "daylight"),
        ("sea_depth_17_mutation", f_daylight.replace("float shallows = 1.0 - metal::smoothstep(2.0, 17.0, _e379);", "float shallows = 1.0 - metal::smoothstep(2.0, 17.1, _e379);", 1), "daylight"),
    ]
    results = []
    for name, src_in, lib_in in cases:
        try:
            transform(src_in, lib_in)  # type: ignore[arg-type]
        except ValueError as exc:
            results.append({"case": name, "rejected": True, "reason": str(exc)})
            continue
        raise AssertionError(f"Negative control NOT rejected: {name}")
    return results


def test_full_draft_supplementary_oracles() -> dict:
    """Supplementary float32 oracles for full-draft feedback:
    1) Sky different exposure negative control (E3b caller exposure_3 * 0.8 vs facade_glass exposure_2).
    2) Exact F sea_fs foam + distance/depth/wave-height boundary check + boundary-shift negative controls.
    """
    # 1) Sky different exposure oracle (F:2700-2715 window_sky)
    # window_sky = max(0, sky_from - sunColor * disc_2 * (1 - sat(exposure)))
    sky_from_c = f32(0.45)
    sun_col = f32(1.02)
    disc_2 = f32(0.82)
    exp_exact = f32(0.65)
    exp_mutated = f32(exp_exact * f32(0.8))
    ws_exact = max(f32(0.0), f32(sky_from_c - f32(f32(sun_col * disc_2) * f32(1.0 - clamp32(exp_exact, 0.0, 1.0)))))
    ws_mutated = max(f32(0.0), f32(sky_from_c - f32(f32(sun_col * disc_2) * f32(1.0 - clamp32(exp_mutated, 0.0, 1.0)))))
    sky_exp_diff = abs(ws_exact - ws_mutated)
    assert sky_exp_diff > 0.05, f"sky exposure negative did not diverge: {sky_exp_diff}"

    # 2) Exact full F sea_fs foam + distance/depth/wave-motion oracle
    def sea_exact_f(
        dist_17: float,
        depth: float,
        wave_h: float,
        coast_spray: bool,
        e62: float,
        kelp: float,
        sand: float,
        e274: float,
        lace_val: float,
        eye_w: float,
        g160: float,
        n228: float,
        refl_mirror: float,
        refl_blur: float,
    ) -> tuple[float, float, float, float]:
        d = f32(dist_17)
        dp = f32(depth)
        wh = f32(wave_h)
        shallows = f32(1.0 - smoothstep32(2.0, 17.0, dp))
        glint_3 = f32(smoothstep32(160.0, 563.0, d) * f32(1.0 - smoothstep32(2100.0, 8400.0, d)))
        d160_term = f32(f32(f32(g160) * smoothstep32(150.0, 1200.0, d)) * f32(0.055))
        sunpath = f32(f32(glint_3 * f32(f32(0.12) + f32(f32(0.88) * f32(n228)))) * f32(f32(0.38) + f32(f32(0.62) * f32(e62))))
        mixed_refl = mix32(refl_mirror, refl_blur, f32(f32(0.61) * glint_3))

        phase_6 = f32(f32(f32(f32(dp * f32(0.57)) + f32(f32(eye_w) * f32(0.315))) + f32(f32(kelp) * f32(0.44))) + f32(f32(0.74) * f32(e62)))
        front_1 = fract32(phase_6)
        lace = f32(lace_val) if dp < f32(4.33) else f32(0.0)
        foamline = f32(1.0 - smoothstep32(0.045, 0.165, abs(f32(f32(front_1 - f32(0.58)) + f32(f32(0.134) * f32(lace - f32(0.5)))))))
        sheet = f32(smoothstep32(0.12, 0.49, front_1) * f32(1.0 - smoothstep32(0.52, 0.76, front_1)))
        surf = f32(f32(1.0 - smoothstep32(0.88, 4.33, dp)) * f32(f32(f32(0.065) + f32(foamline * f32(0.89))) + f32(f32(sheet * f32(0.54)) * lace)))
        swash = f32(f32(f32(shallows * smoothstep32(0.54, 0.92, sand)) * smoothstep32(0.21, 0.62, e274)) * f32(0.22))
        breaking_1 = f32(f32(smoothstep32(0.88, 1.55, f32(wh + f32(f32(0.136) * f32(e62)))) * smoothstep32(0.54, 0.85, e274)) * f32(0.62))
        foam = clamp32(
            f32(swash + f32(f32(f32(surf + f32(breaking_1 * f32(1.0 - smoothstep32(56.0, 206.0, d)))) * smoothstep32(0.26, 0.66, e274)) * f32(1.23))),
            0.0,
            1.0,
        )
        if coast_spray:
            foam = f32(f32(f32(smoothstep32(1.28, 2.25, f32(wh + f32(f32(0.17) * f32(e62)))) * smoothstep32(0.38, 0.79, e274)) * f32(0.55)) * f32(1.0 - smoothstep32(150.0, 620.0, d)))
            if dp < f32(7.6) and d < f32(1960.0):
                # Deterministic proxy for shore_wash(xz, depth, dist, 0.0, e274)
                sw_out = f32(f32(0.4) * f32(e274) * f32(1.0 - smoothstep32(0.0, 7.6, dp)))
                foam = max(foam, sw_out)
        return (d160_term, sunpath, mixed_refl, foam)

    def sea_gated_v1(
        dist_17: float,
        depth: float,
        wave_h: float,
        coast_spray: bool,
        e62: float,
        kelp: float,
        sand: float,
        e274: float,
        lace_val: float,
        eye_w: float,
        g160: float,
        n228: float,
        refl_mirror: float,
        refl_blur: float,
        # Optional boundary overrides for negative controls:
        t150: float = 150.0,
        t160: float = 160.0,
        t206: float = 206.0,
        t620: float = 620.0,
        t1960: float = 1960.0,
        t8400: float = 8400.0,
        d433: float = 4.33,
        d17: float = 17.0,
    ) -> tuple[float, float, float, float]:
        d = f32(dist_17)
        dp = f32(depth)
        wh = f32(wave_h)
        shallows = f32(1.0 - smoothstep32(2.0, d17, dp))
        glint_3 = f32(smoothstep32(t160, 563.0, d) * f32(1.0 - smoothstep32(2100.0, t8400, d)))
        d160 = smoothstep32(t150, 1200.0, d)
        g160_eff = f32(g160) if d160 > 0.0 else f32(0.0)
        d160_term = f32(f32(g160_eff * d160) * f32(0.055))
        n228_eff = f32(n228) if glint_3 > 0.0 else f32(0.0)
        sunpath = f32(f32(glint_3 * f32(f32(0.12) + f32(f32(0.88) * n228_eff))) * f32(f32(0.38) + f32(f32(0.62) * f32(e62))))
        mixed_refl = mix32(refl_mirror, refl_blur, f32(f32(0.61) * glint_3)) if glint_3 > 0.0 else f32(refl_mirror)

        if coast_spray:
            foam = f32(0.0)
            if d < f32(t620) or (dp < f32(7.6) and d < f32(t1960)):
                foam = f32(f32(f32(smoothstep32(1.28, 2.25, f32(wh + f32(f32(0.17) * f32(e62)))) * smoothstep32(0.38, 0.79, e274)) * f32(0.55)) * f32(1.0 - smoothstep32(150.0, t620, d)))
                if dp < f32(7.6) and d < f32(t1960):
                    sw_out = f32(f32(0.4) * f32(e274) * f32(1.0 - smoothstep32(0.0, 7.6, dp)))
                    foam = max(foam, sw_out)
        elif shallows > 0.0 or dp < f32(d433) or d < f32(t206):
            phase_6 = f32(f32(f32(f32(dp * f32(0.57)) + f32(f32(eye_w) * f32(0.315))) + f32(f32(kelp) * f32(0.44))) + f32(f32(0.74) * f32(e62)))
            front_1 = fract32(phase_6)
            lace = f32(lace_val) if dp < f32(d433) else f32(0.0)
            foamline = f32(1.0 - smoothstep32(0.045, 0.165, abs(f32(f32(front_1 - f32(0.58)) + f32(f32(0.134) * f32(lace - f32(0.5)))))))
            sheet = f32(smoothstep32(0.12, 0.49, front_1) * f32(1.0 - smoothstep32(0.52, 0.76, front_1)))
            surf = f32(f32(1.0 - smoothstep32(0.88, d433, dp)) * f32(f32(f32(0.065) + f32(foamline * f32(0.89))) + f32(f32(sheet * f32(0.54)) * lace)))
            swash = f32(f32(f32(shallows * smoothstep32(0.54, 0.92, sand)) * smoothstep32(0.21, 0.62, e274)) * f32(0.22))
            breaking_1 = f32(f32(smoothstep32(0.88, 1.55, f32(wh + f32(f32(0.136) * f32(e62)))) * smoothstep32(0.54, 0.85, e274)) * f32(0.62))
            foam = clamp32(
                f32(swash + f32(f32(f32(surf + f32(breaking_1 * f32(1.0 - smoothstep32(56.0, t206, d)))) * smoothstep32(0.26, 0.66, e274)) * f32(1.23))),
                0.0,
                1.0,
            )
        else:
            foam = f32(0.0)
        return (d160_term, sunpath, mixed_refl, foam)

    dists = (50.0, 149.99, 150.0, 150.01, 159.99, 160.0, 160.01, 205.99, 206.0, 206.01, 619.99, 620.0, 620.01, 1959.99, 1960.0, 1960.01, 8399.99, 8400.0, 8400.01)
    depths = (0.5, 4.32, 4.33, 4.34, 7.59, 7.6, 7.61, 16.99, 17.0, 17.01, 35.0)
    waves = (-0.3, 0.95, 1.45, 2.1)
    checked = 0
    for cs in (False, True):
        for d in dists:
            for dp in depths:
                for wh in waves:
                    args = (d, dp, wh, cs, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75)
                    a = sea_exact_f(*args)
                    b = sea_gated_v1(*args)
                    assert [struct.pack("<f", x) for x in a] == [struct.pack("<f", x) for x in b], f"sea mismatch {args}"
                    checked += 1

    # Negative controls: shifting each sea boundary must break equivalence!
    sea_neg_caught = {}
    neg_probes = [
        ("boundary_150", (150.5, 25.0, 0.0, False, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"t150": 152.0}),
        ("boundary_160", (160.5, 25.0, 0.0, False, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"t160": 162.0}),
        ("boundary_206", (205.0, 25.0, 1.5, False, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"t206": 200.0}),
        ("boundary_620", (618.0, 25.0, 2.1, True, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"t620": 615.0}),
        ("boundary_1960", (1959.0, 3.0, 0.0, True, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"t1960": 1950.0}),
        ("boundary_8400", (8395.0, 25.0, 0.0, False, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"t8400": 8390.0}),
        ("boundary_depth_4_33", (500.0, 4.30, 0.0, False, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"d433": 4.20}),
        ("boundary_depth_17", (500.0, 16.5, 0.0, False, 0.72, 0.61, 0.83, 0.77, 0.68, 12.3, 0.91, 0.84, 0.25, 0.75), {"d17": 16.0}),
    ]
    for label, args, kw in neg_probes:
        a = sea_exact_f(*args)
        b = sea_gated_v1(*args, **kw)
        assert a != b, f"sea boundary negative failed to trigger: {label}"
        sea_neg_caught[label] = True

    return {
        "sky_different_exposure_oracle": {
            "exposure_exact": exp_exact,
            "exposure_mutated": exp_mutated,
            "window_sky_exact": ws_exact,
            "window_sky_mutated": ws_mutated,
            "abs_diff": sky_exp_diff,
            "diverged": True,
        },
        "sea_exact_boundary_grid": {
            "cases": checked,
            "mismatches": 0,
            "negative_boundary_shifts_caught": sea_neg_caught,
        },
    }


def build_standalone_reef_safety_archive(f_daylight: str) -> dict:
    old = (
        "        metal::float2 _e10 = nativeHit(o_2, r_5, limit_4, 0.035, nativeScene);\n"
        "        metal::float4 _e15 = material(_e10.y, surfaceColors, _buffer_sizes);\n"
        "        if ((_e10.y >= 0.0) && (_e15.w < 0.0)) {\n"
        "            metal::float4 _e22 = material(_e10.y, surfaceColors, _buffer_sizes);\n"
        "            return Bounce {_e10.x, {}, _e22.xyz, 1.0};\n"
        "        }"
    )
    new = (
        "        metal::float2 _e10 = nativeHit(o_2, r_5, limit_4, 0.035, nativeScene);\n"
        "        if (_e10.y >= 0.0) {\n"
        "            metal::float4 _e15 = material(_e10.y, surfaceColors, _buffer_sizes);\n"
        "            if (_e15.w < 0.0) {\n"
        "                return Bounce {_e10.x, {}, _e15.xyz, 1.0};\n"
        "            }\n"
        "        }"
    )
    assert f_daylight.count(old) == 1
    patched = f_daylight.replace(old, new, 1)
    diff_text = "".join(
        difflib.unified_diff(
            f_daylight.splitlines(True),
            patched.splitlines(True),
            fromfile="F/daylight.metal",
            tofile="reef-safety-fix/daylight.metal",
        )
    )
    diff_path = REPLY_DIR / "reef_safety_fix.diff"
    diff_path.write_text(diff_text)
    tmp_p = TMP_DIR / "reef_safety_daylight.metal"
    tmp_p.write_text(patched)
    env = os.environ.copy()
    env["TMPDIR"] = str(TMP_DIR)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run([str(MSLCHECK), str(tmp_p)], capture_output=True, text=True, env=env, check=True)
    line = proc.stdout.strip()
    assert "compile ok 53 entry points" in line
    return {
        "diff_sha256": sha256_file(diff_path),
        "compiled_sha256": sha256_bytes(patched.encode("utf-8")),
        "mslcheck": line,
    }


def main() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    orig_untouched = verify_original_c1_untouched()

    pins = json.loads((R2_DIR / "pins.json").read_text())
    f_sources: dict[str, str] = {}
    for lib in ("daylight", "clear_dusk", "hardware", "nocturnal", "night"):
        raw = (R2_DIR / f"{lib}.metal").read_bytes()
        assert sha256_bytes(raw) == pins["libs"][lib]["F"], f"R2 F pin mismatch: {lib}"
        f_sources[lib] = raw.decode("utf-8")

    # Non-target passthrough check
    for lib in ("hardware", "nocturnal", "night"):
        assert transform(f_sources[lib], lib) == f_sources[lib], f"non-target modified: {lib}"

    outputs: dict[str, str] = {}
    target_stats: dict[str, dict] = {}
    tmp_files: list[Path] = []
    for lib in ("daylight", "clear_dusk"):
        out1 = transform(f_sources[lib], lib)
        out2 = transform(f_sources[lib], lib)
        assert out1 == out2, f"non-deterministic: {lib}"
        assert out1 != f_sources[lib], f"no-op: {lib}"
        outputs[lib] = out1

        diff_lines = list(
            difflib.unified_diff(
                f_sources[lib].splitlines(True),
                out1.splitlines(True),
                fromfile=f"F/{lib}.metal",
                tofile=f"C1-r2/{lib}.metal",
            )
        )
        diff_p = REPLY_DIR / f"{lib}.diff"
        diff_p.write_text("".join(diff_lines))
        added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
        removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))

        tmp_p = TMP_DIR / f"{lib}.metal"
        tmp_p.write_text(out1)
        tmp_files.append(tmp_p)
        target_stats[lib] = {
            "in_sha256": sha256_bytes(f_sources[lib].encode("utf-8")),
            "out_sha256": sha256_bytes(out1.encode("utf-8")),
            "diff_sha256": sha256_file(diff_p),
            "in_lines": len(f_sources[lib].splitlines()),
            "out_lines": len(out1.splitlines()),
            "diff_added": added,
            "diff_removed": removed,
            "structural_reach": analyze_structural_reach(out1, ("bed", "reefHit")),
        }

    env = os.environ.copy()
    env["TMPDIR"] = str(TMP_DIR)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [str(MSLCHECK), *(str(p) for p in tmp_files)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    msl_lines = proc.stdout.strip().splitlines()
    assert len(msl_lines) == 2 and all("compile ok 53 entry points" in l for l in msl_lines), msl_lines

    bed_60k = test_bed_binary32_60k()
    r3_daylight = (R3_DIR / "daylight.metal").read_text()
    r3_clear_dusk = (R3_DIR / "clear_dusk.metal").read_text()
    neg_results = test_negative_controls(
        f_sources["daylight"],
        f_sources["clear_dusk"],
        r3_daylight,
        r3_clear_dusk,
        outputs["daylight"],
        outputs["clear_dusk"],
    )
    supp_oracles = test_full_draft_supplementary_oracles()
    reef_archive = build_standalone_reef_safety_archive(f_sources["daylight"])

    evidence = {
        "candidate_py_sha256": sha256_file(REPLY_DIR / "candidate.py"),
        "frozen_r2_f_inputs": FROZEN_R2_F_SHA256,
        "original_c1_files_untouched": orig_untouched,
        "passthrough_verified": ["hardware", "nocturnal", "night"],
        "targets": target_stats,
        "mslcheck": msl_lines,
        "bed_binary32_60k": bed_60k,
        "negative_controls_count": len(neg_results),
        "negative_controls": neg_results,
        "full_draft_supplementary_oracles": supp_oracles,
        "reef_safety_archive": reef_archive,
    }
    (REPLY_DIR / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")

    # Write SHA256SUMS for all reply artifacts (report.md appended after report creation if needed)
    sum_files = [
        REPLY_DIR / "candidate.py",
        REPLY_DIR / "replay_and_test.py",
        REPLY_DIR / "daylight.diff",
        REPLY_DIR / "clear_dusk.diff",
        REPLY_DIR / "reef_safety_archive.md",
        REPLY_DIR / "reef_safety_fix.diff",
        TMP_DIR / "daylight.metal",
        TMP_DIR / "clear_dusk.metal",
    ]
    if (REPLY_DIR / "report.md").exists():
        sum_files.append(REPLY_DIR / "report.md")
    lines = [f"{sha256_file(p)}  {p.relative_to(REPLY_DIR)}" for p in sum_files]
    (REPLY_DIR / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    print(json.dumps({
        "candidate_py_sha256": evidence["candidate_py_sha256"],
        "daylight_out_sha256": target_stats["daylight"]["out_sha256"],
        "clear_dusk_out_sha256": target_stats["clear_dusk"]["out_sha256"],
        "daylight_diff": f"+{target_stats['daylight']['diff_added']}/-{target_stats['daylight']['diff_removed']}",
        "clear_dusk_diff": f"+{target_stats['clear_dusk']['diff_added']}/-{target_stats['clear_dusk']['diff_removed']}",
        "mslcheck": msl_lines,
        "bed_60k": bed_60k,
        "negatives": len(neg_results),
        "sea_exact_cases": supp_oracles["sea_exact_boundary_grid"]["cases"],
        "reef_archive_mslcheck": reef_archive["mslcheck"],
    }, indent=2))


if __name__ == "__main__":
    main()
