"""Self-test, equivalence verification, negative controls, diff generation, and mslcheck for C1."""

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

JOB_DIR = Path(__file__).resolve().parent
R2_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
MSLCHECK = Path("/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck")
TMP_DIR = JOB_DIR / "tmp"

sys.path.insert(0, str(JOB_DIR))
from candidate import C1_TAG, F_TAG, transform  # noqa: E402


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def clamp32(x: float, lo: float, hi: float) -> float:
    return f32(min(max(f32(x), f32(lo)), f32(hi)))


def smoothstep32(e0: float, e1: float, x: float) -> float:
    t = clamp32(f32(f32(x) - f32(e0)) / f32(f32(e1) - f32(e0)), 0.0, 1.0)
    return f32(f32(t * t) * f32(f32(3.0) - f32(f32(2.0) * t)))


def mix32(a: float, b: float, t: float) -> float:
    return f32(f32(a) + f32(f32(f32(b) - f32(a)) * f32(t)))


def test_numeric_equivalences() -> dict:
    rng = random.Random(22801)
    # 1. E1 bed() 4-read vs 3-read branchless: bit-exact across diagonal boundaries & randoms
    bed_cases = [
        (0.0, 0.0), (0.5, 0.5), (0.9999999, 0.0), (0.5, 0.5000001),
        (0.4999999, 0.5), (1.0, 0.0), (0.0, 1.0), (0.9999999, 0.9999999),
    ] + [(rng.random(), rng.random()) for _ in range(2000)]
    for dx_r, dy_r in bed_cases:
        dx, dy = f32(dx_r), f32(dy_r)
        a, b, c, e = [f32(rng.uniform(-50.0, 2000.0)) for _ in range(4)]
        orig = (
            f32(f32(e + f32(f32(c - e) * f32(1.0 - dx))) + f32(f32(b - e) * f32(1.0 - dy)))
            if f32(dx + dy) > 1.0
            else f32(f32(a + f32(f32(b - a) * dx)) + f32(f32(c - a) * dy))
        )
        upper = f32(dx + dy) > 1.0
        corner = e if upper else a
        new = (
            f32(f32(corner + f32(f32(c - corner) * f32(1.0 - dx))) + f32(f32(b - corner) * f32(1.0 - dy)))
            if upper
            else f32(f32(corner + f32(f32(b - corner) * dx)) + f32(f32(c - corner) * dy))
        )
        assert struct.pack("<f", orig) == struct.pack("<f", new), "bed mismatch"

    # Negative semantic control on bed: flipping '>' to '<' MUST fail
    dx, dy = f32(0.7), f32(0.8)
    a, b, c, e = f32(10.0), f32(20.0), f32(30.0), f32(95.0)
    orig = f32(f32(e + f32(f32(c - e) * f32(1.0 - dx))) + f32(f32(b - e) * f32(1.0 - dy)))
    bad = f32(f32(a + f32(f32(b - a) * dx)) + f32(f32(c - a) * dy))
    assert orig != bad, "bed negative semantic control failed"

    # 2. Check mix32(x, 0.5, 1.0) vs 0.5 for x in [0, 1] (used in k48, district_road, kovik blur_1==1)
    max_mix_ulp = 0
    for _ in range(5000):
        x = f32(rng.random())
        m = mix32(x, 0.5, 1.0)
        ulp = abs(struct.unpack("<I", struct.pack("<f", m))[0] - struct.unpack("<I", struct.pack("<f", 0.5))[0])
        if ulp > max_mix_ulp:
            max_mix_ulp = ulp
    assert max_mix_ulp <= 1, f"unexpected mix ULP drift: {max_mix_ulp}"

    # 3. E3a dual land_radiance linearity for |n.y| < 0.58
    for _ in range(500):
        ny = f32(rng.uniform(-0.5799, 0.5799))
        e13 = clamp32(ny, 0.0, 1.0)
        assert not (e13 > f32(0.58)), "rain sheen triggered under |n.y| < 0.58"
        rad = f32(rng.uniform(0.036, 5.0))
        alb = f32(rng.uniform(0.0, 1.0))
        orig_lit = f32(alb * rad)
        reused_rad = f32(f32(1.0) * rad)
        new_lit = f32(alb * reused_rad)
        assert struct.pack("<f", orig_lit) == struct.pack("<f", new_lit)

    # 4. E4 wall_finish fade_2 <= 0 & clarity <= 0 exactness
    for fp in [0.15, 0.2, 0.5, 1.0, 5.0]:
        for spacing in [0.169, 0.208]:
            fade_2 = f32(1.0 - smoothstep32(0.17, 0.87, f32(fp / spacing)))
            wear = f32(rng.uniform(-0.5, 0.5))
            detail = f32(rng.uniform(-1.0, 1.0))
            col = f32(rng.uniform(0.0, 1.0))
            orig = f32(col * f32(f32(1.0 + f32(0.094 * wear)) + f32(fade_2 * detail)))
            new = f32(col * f32(1.0 + f32(0.094 * wear))) if fade_2 <= 0.0 else orig
            assert struct.pack("<f", orig) == struct.pack("<f", new)
        for span_y in [0.68, 1.65, 0.132, 1.21]:
            clarity = f32(1.0 - smoothstep32(0.23, 0.98, f32(fp / span_y)))
            e287 = f32(rng.random())
            e275 = f32(rng.random())
            e290 = f32(rng.random())
            curb = f32(rng.random())
            col = f32(rng.uniform(0.0, 1.0))
            joint_2 = f32(curb * clarity)
            var2 = f32(f32(1.0 + f32(f32(f32(0.31 * f32(e275 - 0.5)) + f32(0.084 * f32(e290 - 0.5))) * clarity)) + f32(0.12 * f32(e287 - 0.5)))
            orig = f32(col * f32(var2 + f32(0.44 * joint_2)))
            new = f32(col * f32(1.0 + f32(0.12 * f32(e287 - 0.5)))) if clarity <= 0.0 else orig
            assert struct.pack("<f", orig) == struct.pack("<f", new)

    # 5. E6 sea_fs foam equivalence across PERIOD_COAST_SPRAY={False,True} x depth x dist
    for coast_spray in (False, True):
        for depth in (0.5, 4.0, 4.33, 7.5, 7.6, 16.9, 17.0, 40.0):
            for dist in (50.0, 150.0, 160.0, 205.9, 206.0, 619.9, 620.0, 1959.9, 1960.0, 5000.0):
                shallows = f32(1.0 - smoothstep32(2.0, 17.0, depth))
                e274 = f32(rng.random())
                e62 = f32(rng.random())
                loc2 = f32(rng.uniform(-0.5, 2.5))
                sand = f32(rng.random())
                lace = f32(rng.random()) if depth < 4.33 else 0.0
                surf = f32(f32(1.0 - smoothstep32(0.88, 4.33, depth)) * f32(0.5 + lace))
                swash = f32(f32(f32(shallows * smoothstep32(0.54, 0.92, sand)) * smoothstep32(0.21, 0.62, e274)) * 0.22)
                brk = f32(f32(smoothstep32(0.88, 1.55, f32(loc2 + f32(0.136 * e62))) * smoothstep32(0.54, 0.85, e274)) * 0.62)
                orig = clamp32(f32(swash + f32(f32(f32(surf + f32(brk * f32(1.0 - smoothstep32(56.0, 206.0, dist)))) * smoothstep32(0.26, 0.66, e274)) * 1.23)), 0.0, 1.0)
                if coast_spray:
                    orig = f32(f32(f32(smoothstep32(1.28, 2.25, f32(loc2 + f32(0.17 * e62))) * smoothstep32(0.38, 0.79, e274)) * 0.55) * f32(1.0 - smoothstep32(150.0, 620.0, dist)))
                    if depth < 7.6 and dist < 1960.0:
                        orig = max(orig, f32(0.3 * e274))
                # New guarded logic
                if coast_spray:
                    new = 0.0
                    if dist < 620.0 or (depth < 7.6 and dist < 1960.0):
                        new = f32(f32(f32(smoothstep32(1.28, 2.25, f32(loc2 + f32(0.17 * e62))) * smoothstep32(0.38, 0.79, e274)) * 0.55) * f32(1.0 - smoothstep32(150.0, 620.0, dist)))
                        if depth < 7.6 and dist < 1960.0:
                            new = max(new, f32(0.3 * e274))
                elif shallows > 0.0 or depth < 4.33 or dist < 206.0:
                    new = clamp32(f32(swash + f32(f32(f32(surf + f32(brk * f32(1.0 - smoothstep32(56.0, 206.0, dist)))) * smoothstep32(0.26, 0.66, e274)) * 1.23)), 0.0, 1.0)
                else:
                    new = 0.0
                assert struct.pack("<f", orig) == struct.pack("<f", new), f"sea_fs mismatch: cs={coast_spray} d={depth} dist={dist}"

    return {"bed_cases": len(bed_cases), "max_mix_ulp_at_1": max_mix_ulp, "sea_grid_cases": 2 * 8 * 10}


def test_negative_controls(daylight_src: str, clear_dusk_src: str, out_daylight: str) -> list[str]:
    negatives: list[tuple[str, object, object]] = [
        ("empty_src", "", "daylight"),
        ("empty_lib", daylight_src, ""),
        ("non_str_src", None, "daylight"),
        ("missing_F_tag", daylight_src.replace(F_TAG, "// duo219 F1 split", 1), "daylight"),
        ("double_apply_C1", out_daylight, "daylight"),
        ("p72_mutated_f1", daylight_src.replace("    c_23 = s_22.paint.xyz;\n", "    p_72.x += 1.0;\n    c_23 = s_22.paint.xyz;\n", 1), "daylight"),
        ("p72_mutated_landscape", daylight_src.replace("    float _e226 = fbm(", "    p_72.y = 0.0;\n    float _e226 = fbm("), "daylight"),
        ("ground_rad_rain_thresh_drift", daylight_src.replace("_e13 > 0.58", "_e13 > 0.50", 1), "daylight"),
        ("ground_rad_nonlinear_albedo", daylight_src.replace("lit = albedo * ((metal::max(fill_1, metal::float3(0.036)) * contact) + (diffuse * jet));", "lit = (albedo * albedo) * ((metal::max(fill_1, metal::float3(0.036)) * contact) + (diffuse * jet));", 1), "daylight"),
        ("facade_glass_sky_drift", daylight_src.replace("float exposure_2 = _e18 ? 0.0 : (light * _e24);", "float exposure_2 = _e18 ? 0.0 : (light * _e24 * 0.5);", 1), "daylight"),
        ("runway_bbox_drift", daylight_src.replace("if ((p_69.x > 550.0) || (p_69.y > 2180.0)) {", "if ((p_69.x > 600.0) || (p_69.y > 2180.0)) {", 1), "daylight"),
        ("bed_formula_drift", daylight_src.replace("((d_6.x + d_6.y) > 1.0)", "((d_6.x + d_6.y) >= 1.0)", 1), "daylight"),
        ("wall_finish_drift", daylight_src.replace("float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp_7 / _e259);", "float clarity = 1.0 - metal::smoothstep(0.20, 0.98, fp_7 / _e259);", 1), "daylight"),
        ("kovik_drift", daylight_src.replace("float blur_1 = metal::smoothstep(0.49, 2.44, fp_9);", "float blur_1 = metal::smoothstep(0.50, 2.44, fp_9);", 1), "daylight"),
        ("sea_fs_foam_drift", daylight_src.replace("if (_e912 < 4.33) {", "if (_e912 < 5.0) {", 1), "daylight"),
        ("reefHit_drift", daylight_src.replace("if ((_e10.y >= 0.0) && (_e15.w < 0.0)) {", "if ((_e10.y >= 0.0) && (_e15.w <= 0.0)) {", 1), "daylight"),
        ("clear_dusk_double_apply", transform(clear_dusk_src, "clear_dusk"), "clear_dusk"),
    ]
    passed = []
    for name, src_in, lib_in in negatives:
        try:
            transform(src_in, lib_in)  # type: ignore[arg-type]
        except ValueError:
            passed.append(name)
            continue
        raise AssertionError(f"negative control NOT rejected: {name}")
    return passed


def main() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    pins = json.loads((R2_DIR / "pins.json").read_text())

    # Verify all 5 R2 F inputs match pins.json
    sources: dict[str, str] = {}
    for lib in ("daylight", "clear_dusk", "hardware", "nocturnal", "night"):
        p = R2_DIR / f"{lib}.metal"
        raw = p.read_bytes()
        assert sha256_bytes(raw) == pins["libs"][lib]["F"], f"R2 F hash mismatch for {lib}"
        sources[lib] = raw.decode("utf-8")

    # Non-target libs must pass through verbatim
    for lib in ("hardware", "nocturnal", "night"):
        assert transform(sources[lib], lib) == sources[lib], f"{lib} was modified!"

    # Transform daylight & clear_dusk, verify purity/determinism, save diffs & run mslcheck
    outputs: dict[str, str] = {}
    stats: dict[str, dict] = {}
    tmp_files: list[Path] = []
    for lib in ("daylight", "clear_dusk"):
        out1 = transform(sources[lib], lib)
        out2 = transform(sources[lib], lib)
        assert out1 == out2, f"non-deterministic transform for {lib}"
        assert out1 != sources[lib], f"no-op transform for {lib}"
        outputs[lib] = out1

        diff_lines = list(
            difflib.unified_diff(
                sources[lib].splitlines(True),
                out1.splitlines(True),
                fromfile=f"F/{lib}.metal",
                tofile=f"C1/{lib}.metal",
            )
        )
        (JOB_DIR / f"{lib}.diff").write_text("".join(diff_lines))
        added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
        removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))

        tmp_p = TMP_DIR / f"{lib}.metal"
        tmp_p.write_text(out1)
        tmp_files.append(tmp_p)
        stats[lib] = {
            "in_sha256": sha256_bytes(sources[lib].encode("utf-8")),
            "out_sha256": sha256_bytes(out1.encode("utf-8")),
            "in_lines": len(sources[lib].splitlines()),
            "out_lines": len(out1.splitlines()),
            "diff_added": added,
            "diff_removed": removed,
        }

    # Verify climate constant folds in clear_dusk vs daylight are preserved
    # (every 0.24f and 0.0f constant difference between daylight and clear_dusk in F must still exist in C1)
    assert outputs["clear_dusk"].count("0.24f") == sources["clear_dusk"].count("0.24f"), "clear_dusk 0.24f count drifted"
    assert outputs["clear_dusk"].count("0.0f") == sources["clear_dusk"].count("0.0f"), "clear_dusk 0.0f count drifted"
    assert outputs["daylight"].count("0.24f") == sources["daylight"].count("0.24f"), "daylight 0.24f count drifted"

    # Run mslcheck on both transformed libraries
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
    msl_out = proc.stdout.strip().splitlines()
    assert len(msl_out) == 2 and all("compile ok 53 entry points" in line for line in msl_out), f"mslcheck unexpected: {msl_out}"

    num_stats = test_numeric_equivalences()
    neg_passed = test_negative_controls(sources["daylight"], sources["clear_dusk"], outputs["daylight"])

    summary = {
        "libs": stats,
        "mslcheck": msl_out,
        "numeric": num_stats,
        "negatives_passed": len(neg_passed),
        "negative_names": neg_passed,
        "passthrough_verified": ["hardware", "nocturnal", "night"],
    }
    (JOB_DIR / "selftest.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
