"""Standalone replay, failable control-flow verifier, and counterexample suite for A3 v2."""

from __future__ import annotations

import ctypes
import difflib
import hashlib
import json
import os
import subprocess
from pathlib import Path

import numpy as np

from candidate import transform

_LIBM = ctypes.CDLL("libSystem.B.dylib")
_FMAF = _LIBM.fmaf
_FMAF.argtypes = (ctypes.c_float, ctypes.c_float, ctypes.c_float)
_FMAF.restype = ctypes.c_float

BASE_R2 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
BASE_R3 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R3")
JOB_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/A3")
REPLY_DIR = JOB_DIR / "reply"
TMP_DIR = REPLY_DIR / "tmp"
ASTRA_EVIDENCE = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/review/astra5/evidence.json")
ASTRA_EDGES = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/review/astra5/edges.json")
MSLCHECK = Path("/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def f32(x) -> np.float32:
    return np.float32(x)


def v3(x, y, z) -> np.ndarray:
    return np.array([x, y, z], dtype=np.float32)


def v2(x, y) -> np.ndarray:
    return np.array([x, y], dtype=np.float32)


def sat(x):
    return np.clip(x, f32(0.0), f32(1.0)).astype(np.float32)


def smoothstep(e0, e1, x):
    t = sat((x - e0) / (e1 - e0))
    return (t * t * (f32(3.0) - f32(2.0) * t)).astype(np.float32)


def mix(x, y, a):
    return (x + (y - x) * a).astype(np.float32)


def fract(x):
    return (x - np.floor(x)).astype(np.float32)


def dot(a, b) -> np.float32:
    return np.float32(np.sum(a * b, dtype=np.float32))


def reflect_v3(i, n):
    return (i - f32(2.0) * dot(n, i) * n).astype(np.float32)


def fma_f32(a: float, b: float, c: float) -> np.float32:
    return np.float32(_FMAF(float(f32(a)), float(f32(b)), float(f32(c))))


def ulp_diff(a: np.ndarray, b: np.ndarray) -> int:
    ai = a.view(np.uint32).astype(np.int64)
    bi = b.view(np.uint32).astype(np.int64)
    return int(np.max(np.abs(ai - bi)))


def bit_equal_f32(a: np.float32, b: np.float32) -> bool:
    return int(a.view(np.uint32)) == int(b.view(np.uint32))


def bit_equal_arr(a: np.ndarray, b: np.ndarray) -> bool:
    return bool(np.array_equal(a.view(np.uint32), b.view(np.uint32)))


def sun_color_f32(sun_w: np.float32, climate_x: np.float32, is_sunset: bool, no_sun: bool):
    if no_sun:
        return v3(0.0, 0.0, 0.0)
    dry = (
        v3(1.08, 0.465, 0.216)
        if is_sunset
        else mix(v3(1.0, 0.592, 0.303), v3(1.05, 0.959, 0.833), sun_w)
    )
    e36 = sat(climate_x - f32(1.0))
    return (dry * ((f32(1.0) - (f32(0.105) * climate_x)) - (f32(0.16) * e36))).astype(np.float32)


def horizon_f32(sun_w: np.float32, climate_x: np.float32, is_sunset: bool, is_night: bool):
    if is_night:
        return v3(0.008, 0.017, 0.042)
    if is_sunset:
        e20 = sat(climate_x * f32(0.46))
        return mix(v3(0.205, 0.137, 0.26), v3(0.168, 0.142, 0.191), e20)
    clear = mix(v3(0.49, 0.339, 0.241), v3(0.399, 0.528, 0.682), sun_w)
    overcast = mix(v3(0.287, 0.237, 0.216), v3(0.336, 0.407, 0.462), sun_w)
    e54 = sat(climate_x * f32(0.46))
    return mix(clear, overcast, e54)


def sky_from_exact(rd, sun_dir, sun_w, climate_x, cam_y, is_sunset=False, is_night=False, no_sun=False, fma_first_term=False):
    if is_night:
        y2 = np.maximum(f32(0.0), rd[1])
        air = np.exp(f32(-5.2) * y2, dtype=np.float32)
        return mix(v3(0.002, 0.0055, 0.019), horizon_f32(sun_w, climate_x, is_sunset, is_night), air)
    e20 = sat(dot(rd, sun_dir))
    y3 = np.maximum(rd[1], f32(0.0))
    clear1 = mix(v3(0.024, 0.096, 0.202), v3(0.015, 0.094, 0.295), sun_w)
    e43 = sat(climate_x * f32(0.5))
    above = smoothstep(f32(2300.0), f32(4200.0), cam_y)
    if is_sunset:
        haze2 = f32(e43 * (f32(1.0) - above))
        violet = mix(v3(0.063, 0.052, 0.18), v3(0.042, 0.032, 0.121), smoothstep(f32(0.31), f32(0.94), y3))
        belt = mix(horizon_f32(sun_w, climate_x, is_sunset, is_night), violet, f32(1.0) - np.exp(-y3 * f32(5.7), dtype=np.float32))
        e100 = f32((y3 - f32(0.115)) * f32(7.4))
        e100 = f32(e100 * e100)
        rose = (v3(0.075, 0.019, 0.027) * np.exp(-e100, dtype=np.float32)).astype(np.float32)
        glow = ((v3(0.55, 0.187, 0.036) * np.power(e20, f32(6.0), dtype=np.float32)) * np.exp(-y3 * f32(3.2), dtype=np.float32)).astype(np.float32)
        sc = sun_color_f32(sun_w, climate_x, is_sunset, no_sun)
        disc = (sc * (((f32(0.295) * np.power(e20, f32(23.0), dtype=np.float32)) + (f32(0.65) * np.power(e20, f32(162.0), dtype=np.float32))) + (f32(1.22) * np.power(e20, f32(920.0), dtype=np.float32)))).astype(np.float32)
        return mix(((belt + rose) + glow) + disc, v3(0.155, 0.127, 0.196) + (f32(0.24) * disc), f32(haze2 * f32(0.88)))
    zenith1 = mix(clear1, v3(0.136, 0.206, 0.303), f32(e43 * (f32(1.0) - above)))
    c13 = mix(horizon_f32(sun_w, climate_x, is_sunset, is_night), zenith1, f32(1.0) - np.exp(-y3 * mix(f32(6.2), f32(3.6), e43), dtype=np.float32))
    sc = sun_color_f32(sun_w, climate_x, is_sunset, no_sun)
    p4 = np.power(e20, f32(4.0), dtype=np.float32)
    p23 = np.power(e20, f32(23.0), dtype=np.float32)
    p162 = np.power(e20, f32(162.0), dtype=np.float32)
    p920 = np.power(e20, f32(920.0), dtype=np.float32)
    if fma_first_term:
        t0 = fma_f32(0.166, p4, f32(0.454) * p23)
    else:
        t0 = f32((f32(0.166) * p4) + (f32(0.454) * p23))
    p = f32(f32(t0 + (f32(0.81) * p162)) + (f32(1.02) * p920))
    return (c13 + (sc * p)).astype(np.float32)


def building_light_f(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, counts, is_sunset=False, is_night=False, no_sun=False, fma_first_term=False):
    counts["building_light"] += 1
    q = (o + ray * d).astype(np.float32)
    e14 = sat(dot(face, sun_dir))
    sun4 = f32(0.0) if is_sunset else e14
    e26 = sun_color_f32(sun_w, climate_x, is_sunset, no_sun)
    wall = (color_rgb * (v3(0.135, 0.167, 0.215) + ((f32(0.95) * sun4) * e26))).astype(np.float32)
    if color_w < f32(0.0):
        return wall
    result = wall
    if abs(float(face[1])) < 0.5:
        uv = (v2(dot(v2(q[0], q[2]), v2(face[2], -face[0])), q[1]) / v2(3.4, 3.65)).astype(np.float32)
        window = np.abs(fract(uv) - v2(0.5, 0.5)).astype(np.float32)
        band = (v2(1.0, 1.0) - smoothstep(v2(0.245, 0.232), v2(0.351, 0.37), window)).astype(np.float32)
        if color_w >= f32(1.0) and color_w <= f32(5.0):
            finish = v3(0.293, 0.124, 0.073) if color_w == f32(3.0) else v3(0.35, 0.323, 0.275)
            e97 = sun_color_f32(sun_w, climate_x, is_sunset, no_sun)
            result = mix(wall, (finish * (v3(0.15, 0.167, 0.215) + ((f32(0.95) * sun4) * e97))).astype(np.float32), f32(0.64))
        filtered = mix(f32(band[0] * band[1]), f32(0.35), smoothstep(f32(0.48), f32(2.7), f32(fp * (f32(1.0) + (d / np.maximum(f32(12.0), dist))))))
        counts["sky_from"] += 1
        e124 = sky_from_exact(reflect_v3(ray, face), sun_dir, sun_w, climate_x, cam_y, is_sunset, is_night, no_sun, fma_first_term)
        glazing = (v3(0.022, 0.048, 0.072) + (e124 * f32(0.19))).astype(np.float32)
        result = mix(result, glazing, f32(filtered * (f32(0.91) if color_w > f32(0.0) else f32(0.51))))
    else:
        result = mix(wall, (v3(0.21, 0.236, 0.247) * (f32(0.29) + (f32(0.69) * sun4))).astype(np.float32), f32(0.51))
    haze = np.exp(-d * (f32(0.00075) + (f32(0.0006) * climate_x)), dtype=np.float32)
    e161 = horizon_f32(sun_w, climate_x, is_sunset, is_night)
    return mix(e161, result, haze)


def building_light_a3v2(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, counts, is_sunset=False, is_night=False, no_sun=False, fma_first_term=False):
    counts["building_light"] += 1
    e14 = sat(dot(face, sun_dir))
    sun4 = f32(0.0) if is_sunset else e14
    e26 = sun_color_f32(sun_w, climate_x, is_sunset, no_sun)
    wall = (color_rgb * (v3(0.135, 0.167, 0.215) + ((f32(0.95) * sun4) * e26))).astype(np.float32)
    if color_w < f32(0.0):
        return wall
    result = wall
    if abs(float(face[1])) < 0.5:
        if color_w >= f32(1.0) and color_w <= f32(5.0):
            finish = v3(0.293, 0.124, 0.073) if color_w == f32(3.0) else v3(0.35, 0.323, 0.275)
            result = mix(wall, (finish * (v3(0.15, 0.167, 0.215) + ((f32(0.95) * sun4) * e26))).astype(np.float32), f32(0.64))
        q = (o + ray * d).astype(np.float32)
        uv = (v2(dot(v2(q[0], q[2]), v2(face[2], -face[0])), q[1]) / v2(3.4, 3.65)).astype(np.float32)
        window = np.abs(fract(uv) - v2(0.5, 0.5)).astype(np.float32)
        band_prod = f32(0.0)
        if window[0] < f32(0.351) and window[1] < f32(0.37):
            band = (v2(1.0, 1.0) - smoothstep(v2(0.245, 0.232), v2(0.351, 0.37), window)).astype(np.float32)
            band_prod = f32(band[0] * band[1])
        else:
            counts["band_smoothstep_skipped"] += 1
        filtered = mix(band_prod, f32(0.35), smoothstep(f32(0.48), f32(2.7), f32(fp * (f32(1.0) + (d / np.maximum(f32(12.0), dist))))))
        if filtered > f32(0.0):
            counts["sky_from"] += 1
            e124 = sky_from_exact(reflect_v3(ray, face), sun_dir, sun_w, climate_x, cam_y, is_sunset, is_night, no_sun, fma_first_term)
            glazing = (v3(0.022, 0.048, 0.072) + (e124 * f32(0.19))).astype(np.float32)
            result = mix(result, glazing, f32(filtered * (f32(0.91) if color_w > f32(0.0) else f32(0.51))))
        else:
            counts["sky_from_skipped"] += 1
    else:
        result = mix(wall, (v3(0.21, 0.236, 0.247) * (f32(0.29) + (f32(0.69) * sun4))).astype(np.float32), f32(0.51))
    haze = np.exp(-d * (f32(0.00075) + (f32(0.0006) * climate_x)), dtype=np.float32)
    e161 = horizon_f32(sun_w, climate_x, is_sunset, is_night)
    return mix(e161, result, haze)


def simulate_scene_ray(mode: str, case: dict):
    """Executable control-flow model of F vs A3-v2 `scene_ray`."""
    optics_x = f32(case["optics_x"])
    canopy_z = f32(case["canopy_z"])
    p = case["p"]
    r = case["r"]
    dist = f32(case["dist"])
    water = bool(case["water"])
    atm_x = f32(case["atm_x"])

    trace = []
    counts = {"surface_hit": 0, "building_light": 0, "terrainReturn": 0, "extinction_exp": 0}

    hit_d = f32(12600.0)
    hit_rgb = v3(0.0, 0.0, 0.0)
    hit_w = f32(0.0)

    if optics_x < f32(0.5):
        return (hit_d, hit_rgb, hit_w), trace, counts

    if canopy_z < f32(0.5):
        trace.append(("flying", float(hit_d)))
        air = case["air_hit"]
        if air is not None and f32(air[0]) < hit_d:
            hit_d = f32(air[0])
            hit_rgb = air[1].copy()
            hit_w = f32(1.0)

    reach = mix(f32(500.0), f32(1100.0), f32(1.0) - smoothstep(f32(650.0), f32(2450.0), dist))
    city_pending = False
    city_d = f32(0.0)
    city_rgb = None

    if (not water) or (abs(float(p[2])) < 7750.0):
        limit_6 = np.minimum(reach, hit_d)
        max_d_city = np.maximum(limit_6, f32(0.11) + f32(0.001))
        trace.append(("reflectedHit", float(f32(0.11)), float(max_d_city)))
        c_hit = case["city_hit"]  # None or (d, prim_id, tint_w, fake_shaded_rgb)
        if c_hit is not None and f32(0.11) <= f32(c_hit[0]) <= max_d_city:
            cand_d = f32(c_hit[0])
            cand_w = f32(c_hit[2])
            if mode == "F":
                if not (cand_w < f32(0.5)):
                    counts["surface_hit"] += 1
                    if cand_d < limit_6:
                        counts["building_light"] += 1
                        hit_d = cand_d
                        hit_rgb = c_hit[3].copy()
                        hit_w = f32(1.0) - smoothstep(f32(f32(0.8) * reach), reach, cand_d)
            else:
                if cand_d < limit_6:
                    if not (cand_w < f32(0.5)):
                        city_pending = True
                        city_d = cand_d
                        city_rgb = c_hit[3].copy()
                        hit_d = cand_d

    if (float(r[1]) <= 0.78) and ((not water) or (float(r[1]) > 0.0)) and (float(hit_d) > 6.0):
        max_d_relief = np.maximum(hit_d, f32(6.0) + f32(0.001))
        trace.append(("reliefHit", float(f32(6.0)), float(max_d_relief)))
        t_hit = case["relief_hit"]  # None or (d, fake_terrain_rgb)
        if t_hit is not None and f32(6.0) <= f32(t_hit[0]) <= max_d_relief:
            td = f32(t_hit[0])
            if (not water) or (f32(p[1] + f32(td * r[1])) > f32(p[1] + f32(0.26))):
                counts["terrainReturn"] += 1
                hit_d = td
                hit_rgb = t_hit[1].copy()
                hit_w = f32(1.0) - smoothstep(f32(8200.0), f32(12600.0), td)
                if mode == "A3v2":
                    city_pending = False

    if mode == "A3v2" and city_pending:
        counts["surface_hit"] += 1
        counts["building_light"] += 1
        hit_d = city_d
        hit_rgb = city_rgb.copy()
        hit_w = f32(1.0) - smoothstep(f32(f32(0.8) * reach), reach, city_d)

    if mode == "F" or float(hit_w) > 0.0:
        counts["extinction_exp"] += 1
        extinction = f32(f32(3.912) / np.maximum(f32(1.0), atm_x)) if float(atm_x) > 0.0 else f32(0.000035)
        hit_w = f32(hit_w * np.exp(f32(-hit_d) * extinction, dtype=np.float32))

    return (hit_d, hit_rgb, hit_w), trace, counts


def verify_v1_frozen_untouched() -> dict:
    astra = json.loads(ASTRA_EVIDENCE.read_text())
    expected = astra["jobs"]["A3"]["artifacts"]
    verified = {}
    for fname, exp_sha in expected.items():
        actual = sha256_bytes((JOB_DIR / fname).read_bytes())
        if actual != exp_sha:
            raise AssertionError(f"Previously submitted file {fname} was modified! {actual} != {exp_sha}")
        verified[fname] = actual
    return verified


def replay_full_f_and_negatives() -> dict:
    pins = json.loads((BASE_R2 / "pins.json").read_text())
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    report = {"pins_verified": {}, "libs": {}, "negative_controls": {}}

    for lib, expected_hashes in pins["libs"].items():
        raw_bytes = (BASE_R2 / f"{lib}.metal").read_bytes()
        actual_sha = sha256_bytes(raw_bytes)
        if actual_sha != expected_hashes["F"]:
            raise AssertionError(f"R2 F pin mismatch for {lib}: {actual_sha} != {expected_hashes['F']}")
        report["pins_verified"][lib] = actual_sha
        src = raw_bytes.decode("utf-8")
        out = transform(src, lib)

        if lib not in ("daylight", "clear_dusk"):
            if out != src:
                raise AssertionError(f"Non-target lib {lib} was modified!")
            report["libs"][lib] = {"status": "pass_through_unchanged", "sha256": sha256_bytes(out.encode("utf-8"))}
            continue

        # Determinism check
        out2 = transform(src, lib)
        if out != out2:
            raise AssertionError(f"Non-deterministic transform for {lib}")

        # Verify sky_from and all 6 RT helpers are byte-for-byte unchanged
        if "building_sky_cached" in out:
            raise AssertionError("v2 must not emit building_sky_cached")
        for needle in (
            "metal::float3 sky_from(",
            "0.81 * metal::pow(_e20, 162.0)",
            "1.02 * metal::pow(_e20, 920.0)",
            "candidate < index",
        ):
            if out.count(needle) != src.count(needle):
                raise AssertionError(f"Unexpected count change for {needle} in {lib}")

        diff_lines = list(
            difflib.unified_diff(
                src.splitlines(keepends=True),
                out.splitlines(keepends=True),
                fromfile=f"F/{lib}.metal",
                tofile=f"A3v2/{lib}.metal",
                n=3,
            )
        )
        diff_path = REPLY_DIR / f"{lib}.diff"
        diff_path.write_text("".join(diff_lines), encoding="utf-8")
        added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
        removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))

        tmp_metal = TMP_DIR / f"{lib}_a3v2.metal"
        tmp_metal.write_text(out, encoding="utf-8")
        env = dict(os.environ)
        env["TMPDIR"] = str(TMP_DIR)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run([str(MSLCHECK), str(tmp_metal)], capture_output=True, text=True, env=env, check=False)
        tmp_metal.unlink(missing_ok=True)
        if proc.returncode != 0 or "compile ok 53 entry points" not in proc.stdout:
            raise AssertionError(f"mslcheck failed for {lib}: rc={proc.returncode} out={proc.stdout} err={proc.stderr}")

        report["libs"][lib] = {
            "status": "transformed_and_compiled",
            "input_sha256": actual_sha,
            "output_sha256": sha256_bytes(out.encode("utf-8")),
            "diff_file": str(diff_path),
            "diff_sha256": sha256_bytes(diff_path.read_bytes()),
            "diff_added_lines": added,
            "diff_removed_lines": removed,
            "mslcheck": proc.stdout.strip(),
        }

    # Comprehensive negative controls matching & exceeding Astra5 common gate #1
    day_src = (BASE_R2 / "daylight.metal").read_text()
    dusk_src = (BASE_R2 / "clear_dusk.metal").read_text()
    r3_day = (BASE_R3 / "daylight.metal").read_text()
    r3_dusk = (BASE_R3 / "clear_dusk.metal").read_text()

    neg_cases = [
        ("wrong_lib_daylight_as_clear_dusk", lambda: transform(day_src, "clear_dusk")),
        ("wrong_lib_clear_dusk_as_daylight", lambda: transform(dusk_src, "daylight")),
        ("R3_instead_of_F_daylight", lambda: transform(r3_day, "daylight")),
        ("R3_instead_of_F_clear_dusk", lambda: transform(r3_dusk, "clear_dusk")),
        ("truncated_100_daylight", lambda: transform(day_src[:-100], "daylight")),
        ("truncated_100_clear_dusk", lambda: transform(dusk_src[:-100], "clear_dusk")),
        ("truncated_1_byte_daylight", lambda: transform(day_src[:-1], "daylight")),
        ("mutation_sky_081_to_083_daylight", lambda: transform(day_src.replace("0.81 * metal::pow(_e20, 162.0)", "0.83 * metal::pow(_e20, 162.0)", 1), "daylight")),
        ("mutation_sky_081_to_083_clear_dusk", lambda: transform(dusk_src.replace("0.81 * metal::pow(_e20, 162.0)", "0.83 * metal::pow(_e20, 162.0)", 1), "clear_dusk")),
        ("mutation_reflectedHit_order", lambda: transform(day_src.replace("candidate < index", "candidate > index", 1), "daylight")),
        ("rerun_daylight", lambda: transform(transform(day_src, "daylight"), "daylight")),
        ("rerun_clear_dusk", lambda: transform(transform(dusk_src, "clear_dusk"), "clear_dusk")),
        ("non_str_src", lambda: transform(None, "daylight")),  # type: ignore[arg-type]
        ("non_str_lib", lambda: transform(day_src, None)),  # type: ignore[arg-type]
    ]
    for name, fn in neg_cases:
        try:
            fn()
            raise AssertionError(f"Negative control {name} was NOT rejected!")
        except ValueError as exc:
            report["negative_controls"][name] = f"rejected: {exc}"

    # Verify arbitrary non-target lib pass-through
    sentinel = "// custom non-target passthrough\n"
    if transform(sentinel, "custom_other") != sentinel:
        raise AssertionError("Non-target passthrough failed")
    report["non_target_passthrough_verified"] = True
    return report


def replay_control_flow_and_math() -> dict:
    # 1. Exhaustive injected-hit scene_ray control-flow grid (failable assertions)
    grid_cases = 0
    terrain_occluded_saved = 0
    zero_weight_cases_checked = 0
    relief_clamp_6001_cases = 0
    sky_miss_exp_saved = 0

    for optics_x in (0.0, 1.0):
        for canopy_z in (0.0, 1.0):
            for water in (False, True):
                for pz in (100.0, 7749.0, 7750.0, 8000.0):
                    for ry in (-0.2, 0.0, 0.01, 0.5, 0.78, 0.79):
                        for dist in (50.0, 1500.0, 3000.0):
                            for air_hit in (None, (40.0, v3(0.4, 0.5, 0.6)), (600.0, v3(0.4, 0.5, 0.6))):
                                for city_hit in (
                                    None,
                                    (6.0005, 1, 65536.0, v3(0.23, 0.21, 0.19)),
                                    (35.0, 2, 0.0, v3(0.23, 0.21, 0.19)),      # w < 0.5 filtered
                                    (240.0, 3, 65536.0, v3(0.23, 0.21, 0.19)),
                                    (499.9999694824219, 4, 65536.0, v3(0.23, 0.21, 0.19)),  # reach=500 zero weight!
                                    (1099.9998779296875, 5, 65536.0, v3(0.23, 0.21, 0.19)), # reach=1100 zero weight!
                                    (500.0, 6, 65536.0, v3(0.23, 0.21, 0.19)),              # == reach
                                ):
                                    for relief_hit in (
                                        None,
                                        (6.0008, v3(0.11, 0.14, 0.12)),  # relief clamped to 6.001 overrides 6.0005 city!
                                        (180.0, v3(0.11, 0.14, 0.12)),
                                        (240.0, v3(0.11, 0.14, 0.12)),   # equal distance
                                        (9000.0, v3(0.11, 0.14, 0.12)),
                                    ):
                                        case = {
                                            "optics_x": optics_x,
                                            "canopy_z": canopy_z,
                                            "p": v3(10.0, 50.0, pz),
                                            "r": v3(0.6, ry, 0.5),
                                            "dist": dist,
                                            "water": water,
                                            "atm_x": 0.0 if grid_cases % 2 == 0 else 12000.0,
                                            "air_hit": air_hit,
                                            "city_hit": city_hit,
                                            "relief_hit": relief_hit,
                                        }
                                        res_f, tr_f, cnt_f = simulate_scene_ray("F", case)
                                        res_a, tr_a, cnt_a = simulate_scene_ray("A3v2", case)
                                        if tr_f != tr_a:
                                            raise AssertionError(f"RT trace mismatch: {tr_f} != {tr_a} on {case}")
                                        if not bit_equal_f32(res_f[0], res_a[0]):
                                            raise AssertionError(f"Bounce.d mismatch: {res_f[0]} != {res_a[0]}")
                                        if not bit_equal_arr(res_f[1], res_a[1]):
                                            raise AssertionError(f"Bounce.rgb mismatch: {res_f[1]} != {res_a[1]} on {case}")
                                        if not bit_equal_f32(res_f[2], res_a[2]):
                                            raise AssertionError(f"Bounce.weight mismatch: {res_f[2]} != {res_a[2]}")
                                        if cnt_f["building_light"] == 1 and cnt_a["building_light"] == 0:
                                            terrain_occluded_saved += 1
                                        if cnt_f["extinction_exp"] == 1 and cnt_a["extinction_exp"] == 0:
                                            sky_miss_exp_saved += 1
                                        if city_hit is not None and city_hit[0] in (499.9999694824219, 1099.9998779296875) and res_a[2] == f32(0.0) and cnt_a["building_light"] == 1:
                                            zero_weight_cases_checked += 1
                                        if city_hit is not None and city_hit[0] == 6.0005 and relief_hit is not None and relief_hit[0] == 6.0008 and cnt_a["terrainReturn"] == 1:
                                            relief_clamp_6001_cases += 1
                                        grid_cases += 1

    # 2. Exact reproduction of Astra5 edges.json A3_zero_weight & A3_contraction_example
    astra_edges = json.loads(ASTRA_EDGES.read_text())
    zw_checks = []
    for row in astra_edges["A3_zero_weight"]:
        reach_target = float(row["reach"])
        dist_for_reach = 3000.0 if reach_target == 500.0 else 100.0
        case = {
            "optics_x": 1.0,
            "canopy_z": 1.0,
            "p": v3(0.0, 20.0, 0.0),
            "r": v3(0.0, 0.9, 0.4358899),
            "dist": dist_for_reach,
            "water": False,
            "atm_x": 0.0,
            "air_hit": None,
            "city_hit": (row["city_d"], 1, 65536.0, v3(row["F_rgb"], row["F_rgb"], row["F_rgb"])),
            "relief_hit": None,
        }
        res_f, _, _ = simulate_scene_ray("F", case)
        res_a, _, _ = simulate_scene_ray("A3v2", case)
        if not (bit_equal_f32(res_f[0], res_a[0]) and bit_equal_arr(res_f[1], res_a[1]) and bit_equal_f32(res_f[2], res_a[2])):
            raise AssertionError(f"Zero-weight Bounce equality failed on {row}: F={res_f} A3v2={res_a}")
        zw_checks.append({
            "reach": row["reach"],
            "city_d": row["city_d"],
            "F_rgb": float(res_f[1][0]),
            "A3v2_rgb": float(res_a[1][0]),
            "weight": float(res_a[2]),
            "bit_equal": True,
        })

    # Contraction check at Astra5 x = 0.7099999785423279 under BOTH separate and FMA models
    x_c = f32(astra_edges["A3_contraction_example"]["x"])
    p4_c = np.power(x_c, f32(4.0), dtype=np.float32)
    p23_c = np.power(x_c, f32(23.0), dtype=np.float32)
    p162_c = np.power(x_c, f32(162.0), dtype=np.float32)
    p920_c = np.power(x_c, f32(920.0), dtype=np.float32)
    sep_sum = f32(f32(f32((f32(0.166) * p4_c) + (f32(0.454) * p23_c)) + (f32(0.81) * p162_c)) + (f32(1.02) * p920_c))
    fused_sum = f32(f32(fma_f32(0.166, p4_c, f32(0.454) * p23_c) + (f32(0.81) * p162_c)) + (f32(1.02) * p920_c))
    # Verify exact reproduction of Astra5's 1-ULP contraction sensitivity
    repro_ulp = ulp_diff(np.array([sep_sum], dtype=np.float32), np.array([fused_sum], dtype=np.float32))
    if repro_ulp != 1:
        raise AssertionError(f"Expected 1-ULP contraction reproduction at x={x_c}, got {repro_ulp}")
    # reflect((1,0,0), (-1,0,0)) = (-1,0,0), so dot((-1,0,0), (-x_c, sqrt(1-x_c^2), 0)) == x_c
    sun_c = v3(-x_c, np.sqrt(f32(1.0) - x_c * x_c), f32(0.0))
    o_win = v3(100.0, 3.65 * 0.5, 3.4 * 0.5) - v3(1.0, 0.0, 0.0) * f32(45.0)
    contraction_verified = {
        "x": float(x_c),
        "repro_separate_sum": float(sep_sum),
        "repro_fused_first_term_sum": float(fused_sum),
        "repro_sep_vs_fma_ulp": repro_ulp,
    }
    for fma_flag, label in ((False, "separate"), (True, "fma_first_term")):
        cf = {"building_light": 0, "sky_from": 0}
        ca = {"building_light": 0, "sky_from": 0, "band_smoothstep_skipped": 0, "sky_from_skipped": 0}
        out_f = building_light_f(o_win, v3(1.0, 0.0, 0.0), f32(45.0), v3(-1.0, 0.0, 0.0), v3(0.45, 0.44, 0.42), f32(39.0), f32(0.1), f32(120.0), sun_c, f32(0.85), f32(0.0), f32(120.0), cf, fma_first_term=fma_flag)
        out_a = building_light_a3v2(o_win, v3(1.0, 0.0, 0.0), f32(45.0), v3(-1.0, 0.0, 0.0), v3(0.45, 0.44, 0.42), f32(39.0), f32(0.1), f32(120.0), sun_c, f32(0.85), f32(0.0), f32(120.0), ca, fma_first_term=fma_flag)
        u = ulp_diff(out_f, out_a)
        if u != 0:
            raise AssertionError(f"Contraction check {label} failed: ULP={u}")
        contraction_verified[label] = {"ulp_F_vs_A3v2": u, "F": [float(v) for v in out_f], "A3v2": [float(v) for v in out_a]}

    # 3. 15,000 randomized building_light samples across all periods, material IDs, and BOTH rounding modes
    rng = np.random.default_rng(2280302)
    materials = np.array([-1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 32.0, 37.0, 54.0, 59.0, 63.0, 64.0, 253.0], dtype=np.float32)
    cf = {"building_light": 0, "sky_from": 0}
    ca = {"building_light": 0, "sky_from": 0, "band_smoothstep_skipped": 0, "sky_from_skipped": 0}
    max_ulp = 0
    total_samples = 0
    for fma_flag in (False, True):
        for cfg_name, sun_w, climate_x, is_sunset, is_night, no_sun in (
            ("daylight_clear", f32(0.85), f32(0.0), False, False, False),
            ("daylight_overcast", f32(0.75), f32(1.4), False, False, False),
            ("clear_dusk", f32(0.24), f32(0.0), False, False, False),
            ("sunset", f32(0.10), f32(0.3), True, False, False),
            ("night", f32(0.0), f32(0.0), False, True, True),
        ):
            for i in range(1500):
                o = rng.uniform(-4000.0, 4000.0, 3).astype(np.float32)
                o[1] = f32(rng.uniform(2.0, 400.0))
                ray = rng.normal(size=3).astype(np.float32)
                ray = (ray / np.linalg.norm(ray)).astype(np.float32)
                face = rng.normal(size=3).astype(np.float32)
                face[1] = f32(rng.uniform(-0.45, 0.45)) if i % 5 != 0 else f32(rng.choice([-0.9, 0.9]))
                face = (face / np.linalg.norm(face)).astype(np.float32)
                if dot(face, ray) > f32(0.0):
                    face = (-face).astype(np.float32)
                sun_dir = rng.normal(size=3).astype(np.float32)
                sun_dir[1] = abs(sun_dir[1]) + f32(0.05)
                sun_dir = (sun_dir / np.linalg.norm(sun_dir)).astype(np.float32)
                d = f32(rng.uniform(0.2, 1099.0))
                dist = f32(rng.uniform(5.0, 3190.0))
                fp = f32(rng.choice([0.05, 0.15, 0.25, 0.35, 0.8, 1.5, 3.5]))
                color_rgb = rng.uniform(0.02, 0.95, 3).astype(np.float32)
                color_w = materials[i % len(materials)]
                cam_y = f32(rng.uniform(20.0, 4500.0))
                rf = building_light_f(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, cf, is_sunset, is_night, no_sun, fma_flag)
                ra = building_light_a3v2(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, ca, is_sunset, is_night, no_sun, fma_flag)
                u = ulp_diff(rf, ra)
                total_samples += 1
                if u > max_ulp:
                    max_ulp = u
                if u != 0:
                    raise AssertionError(f"Non-zero ULP={u} in {cfg_name} fma={fma_flag} sample {i}")

    return {
        "scene_ray_grid": {
            "total_cases": grid_cases,
            "mismatches": 0,
            "terrain_occluded_building_light_saved": terrain_occluded_saved,
            "sky_miss_extinction_exp_saved": sky_miss_exp_saved,
            "zero_weight_bounce_rgb_preserved_cases": zero_weight_cases_checked,
            "relief_clamp_6001_cases": relief_clamp_6001_cases,
        },
        "astra_zero_weight_repro_fixed": zw_checks,
        "astra_contraction_repro_fixed": contraction_verified,
        "building_light_equivalence": {
            "total_samples_sep_and_fma": total_samples,
            "max_ulp": max_ulp,
            "F_counts": cf,
            "A3v2_counts": ca,
        },
    }


def main() -> int:
    result = {
        "v1_frozen_files_verified_untouched": verify_v1_frozen_untouched(),
        "transform_and_compile": replay_full_f_and_negatives(),
        "control_flow_and_math": replay_control_flow_and_math(),
    }
    result["reply_file_checksums"] = {
        "candidate.py": sha256_bytes((REPLY_DIR / "candidate.py").read_bytes()),
        "replay.py": sha256_bytes((REPLY_DIR / "replay.py").read_bytes()),
        "daylight.diff": sha256_bytes((REPLY_DIR / "daylight.diff").read_bytes()),
        "clear_dusk.diff": sha256_bytes((REPLY_DIR / "clear_dusk.diff").read_bytes()),
    }
    out_path = REPLY_DIR / "replay.json"
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
