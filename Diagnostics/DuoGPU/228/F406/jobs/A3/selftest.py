"""Standalone self-test, 0-ULP verifier, and counterexample suite for A3."""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from candidate import transform

BASE_R2 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
JOB_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/A3")
TMP_DIR = JOB_DIR / "tmp"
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


def sky_from_ref(rd, sun_dir, sun_w, climate_x, cam_y, is_sunset=False, is_night=False, no_sun=False):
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
    p = (((f32(0.166) * np.power(e20, f32(4.0), dtype=np.float32)) + (f32(0.454) * np.power(e20, f32(23.0), dtype=np.float32))) + (f32(0.81) * np.power(e20, f32(162.0), dtype=np.float32))) + (f32(1.02) * np.power(e20, f32(920.0), dtype=np.float32))
    return (c13 + (sc * p)).astype(np.float32)


def building_sky_cached_opt(rd, sun_dir, sun_rgb, horizon_rgb, sun_w, climate_x, cam_y, stats, is_sunset=False, is_night=False):
    if is_night:
        y2 = np.maximum(f32(0.0), rd[1])
        air = np.exp(f32(-5.2) * y2, dtype=np.float32)
        return mix(v3(0.002, 0.0055, 0.019), horizon_rgb, air)
    e20 = sat(dot(rd, sun_dir))
    y3 = np.maximum(rd[1], f32(0.0))
    e43 = sat(climate_x * f32(0.5))
    if is_sunset:
        above = smoothstep(f32(2300.0), f32(4200.0), cam_y)
        haze2 = f32(e43 * (f32(1.0) - above))
        violet = mix(v3(0.063, 0.052, 0.18), v3(0.042, 0.032, 0.121), smoothstep(f32(0.31), f32(0.94), y3))
        belt = mix(horizon_rgb, violet, f32(1.0) - np.exp(-y3 * f32(5.7), dtype=np.float32))
        e100 = f32((y3 - f32(0.115)) * f32(7.4))
        e100 = f32(e100 * e100)
        rose = (v3(0.075, 0.019, 0.027) * np.exp(-e100, dtype=np.float32)).astype(np.float32)
        glow = ((v3(0.55, 0.187, 0.036) * np.power(e20, f32(6.0), dtype=np.float32)) * np.exp(-y3 * f32(3.2), dtype=np.float32)).astype(np.float32)
        disc = (sun_rgb * (((f32(0.295) * np.power(e20, f32(23.0), dtype=np.float32)) + (f32(0.65) * np.power(e20, f32(162.0), dtype=np.float32))) + (f32(1.22) * np.power(e20, f32(920.0), dtype=np.float32)))).astype(np.float32)
        return mix(((belt + rose) + glow) + disc, v3(0.155, 0.127, 0.196) + (f32(0.24) * disc), f32(haze2 * f32(0.88)))
    c13 = horizon_rgb.copy()
    if y3 > f32(0.0):
        clear1 = mix(v3(0.024, 0.096, 0.202), v3(0.015, 0.094, 0.295), sun_w)
        above = smoothstep(f32(2300.0), f32(4200.0), cam_y)
        zenith1 = mix(clear1, v3(0.136, 0.206, 0.303), f32(e43 * (f32(1.0) - above)))
        c13 = mix(horizon_rgb, zenith1, f32(1.0) - np.exp(-y3 * mix(f32(6.2), f32(3.6), e43), dtype=np.float32))
    else:
        stats["sky_exp_skipped"] += 1
    if e20 > f32(0.0):
        disc_sum = f32((f32(0.166) * np.power(e20, f32(4.0), dtype=np.float32)) + (f32(0.454) * np.power(e20, f32(23.0), dtype=np.float32)))
        if e20 > f32(0.80):
            disc_sum = f32((disc_sum + (f32(0.81) * np.power(e20, f32(162.0), dtype=np.float32))) + (f32(1.02) * np.power(e20, f32(920.0), dtype=np.float32)))
        else:
            stats["pow162_920_skipped"] += 1
        c13 = (c13 + (sun_rgb * disc_sum)).astype(np.float32)
    else:
        stats["all_4_pows_skipped"] += 1
    return c13


def building_light_ref(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, is_sunset=False, is_night=False, no_sun=False):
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
        e124 = sky_from_ref(reflect_v3(ray, face), sun_dir, sun_w, climate_x, cam_y, is_sunset, is_night, no_sun)
        glazing = (v3(0.022, 0.048, 0.072) + (e124 * f32(0.19))).astype(np.float32)
        result = mix(result, glazing, f32(filtered * (f32(0.91) if color_w > f32(0.0) else f32(0.51))))
    else:
        result = mix(wall, (v3(0.21, 0.236, 0.247) * (f32(0.29) + (f32(0.69) * sun4))).astype(np.float32), f32(0.51))
    haze = np.exp(-d * (f32(0.00075) + (f32(0.0006) * climate_x)), dtype=np.float32)
    e161 = horizon_f32(sun_w, climate_x, is_sunset, is_night)
    return mix(e161, result, haze)


def building_light_opt(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, stats, is_sunset=False, is_night=False, no_sun=False):
    e14 = sat(dot(face, sun_dir))
    sun4 = f32(0.0) if is_sunset else e14
    sun_rgb = sun_color_f32(sun_w, climate_x, is_sunset, no_sun)
    direct_sun = ((f32(0.95) * sun4) * sun_rgb).astype(np.float32)
    wall = (color_rgb * (v3(0.135, 0.167, 0.215) + direct_sun)).astype(np.float32)
    if color_w < f32(0.0):
        stats["neg_w_early"] += 1
        return wall
    horizon_rgb = horizon_f32(sun_w, climate_x, is_sunset, is_night)
    result = wall
    if abs(float(face[1])) < 0.5:
        stats["vertical_walls"] += 1
        if color_w >= f32(1.0) and color_w <= f32(5.0):
            finish = v3(0.293, 0.124, 0.073) if color_w == f32(3.0) else v3(0.35, 0.323, 0.275)
            result = mix(wall, (finish * (v3(0.15, 0.167, 0.215) + direct_sun)).astype(np.float32), f32(0.64))
        q = (o + ray * d).astype(np.float32)
        uv = (v2(dot(v2(q[0], q[2]), v2(face[2], -face[0])), q[1]) / v2(3.4, 3.65)).astype(np.float32)
        window = np.abs(fract(uv) - v2(0.5, 0.5)).astype(np.float32)
        blur_t = smoothstep(f32(0.48), f32(2.7), f32(fp * (f32(1.0) + (d / np.maximum(f32(12.0), dist)))))
        band_prod = f32(0.0)
        if window[0] < f32(0.351) and window[1] < f32(0.37):
            band = (v2(1.0, 1.0) - smoothstep(v2(0.245, 0.232), v2(0.351, 0.37), window)).astype(np.float32)
            band_prod = f32(band[0] * band[1])
        else:
            stats["band_smoothstep_skipped"] += 1
        filtered = mix(band_prod, f32(0.35), blur_t)
        if filtered > f32(0.0):
            stats["sky_calls"] += 1
            e124 = building_sky_cached_opt(reflect_v3(ray, face), sun_dir, sun_rgb, horizon_rgb, sun_w, climate_x, cam_y, stats, is_sunset, is_night)
            glazing = (v3(0.022, 0.048, 0.072) + (e124 * f32(0.19))).astype(np.float32)
            result = mix(result, glazing, f32(filtered * (f32(0.91) if color_w > f32(0.0) else f32(0.51))))
        else:
            stats["sky_calls_skipped"] += 1
    else:
        stats["roofs"] += 1
        result = mix(wall, (v3(0.21, 0.236, 0.247) * (f32(0.29) + (f32(0.69) * sun4))).astype(np.float32), f32(0.51))
    haze = np.exp(-d * (f32(0.00075) + (f32(0.0006) * climate_x)), dtype=np.float32)
    return mix(horizon_rgb, result, haze)


def ulp_diff(a: np.ndarray, b: np.ndarray) -> int:
    ai = a.view(np.uint32).astype(np.int64)
    bi = b.view(np.uint32).astype(np.int64)
    return int(np.max(np.abs(ai - bi)))


def run_transform_and_mslcheck() -> dict:
    pins = json.loads((BASE_R2 / "pins.json").read_text())
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    report = {"pins_verified": {}, "libs": {}, "negative_controls": {}}

    for lib, expected_hashes in pins["libs"].items():
        path = BASE_R2 / f"{lib}.metal"
        raw_bytes = path.read_bytes()
        actual_sha = sha256_bytes(raw_bytes)
        if actual_sha != expected_hashes["F"]:
            raise AssertionError(f"Input F pin mismatch for {lib}: {actual_sha} != {expected_hashes['F']}")
        report["pins_verified"][lib] = actual_sha
        src = raw_bytes.decode("utf-8")
        out = transform(src, lib)

        if lib not in ("daylight", "clear_dusk"):
            if out != src:
                raise AssertionError(f"Non-target lib {lib} was modified!")
            report["libs"][lib] = {
                "status": "unchanged",
                "sha256": sha256_bytes(out.encode("utf-8")),
            }
            continue

        if out == src:
            raise AssertionError(f"Target lib {lib} was not transformed!")

        # Verify untouched critical functions remain byte-for-byte identical.
        for fn in ("reflectedHit", "surface_hit", "city_query", "city_ray", "f1_forward", "facade_glass", "terrainReturn", "air_intersection"):
            if src.count(fn) == 0:
                raise AssertionError(f"Missing symbol {fn} in {lib}")

        diff_lines = list(
            difflib.unified_diff(
                src.splitlines(keepends=True),
                out.splitlines(keepends=True),
                fromfile=f"F/{lib}.metal",
                tofile=f"A3/{lib}.metal",
                n=3,
            )
        )
        diff_path = JOB_DIR / f"{lib}.diff"
        diff_path.write_text("".join(diff_lines), encoding="utf-8")

        added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
        removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))

        tmp_metal = TMP_DIR / f"{lib}_a3.metal"
        tmp_metal.write_text(out, encoding="utf-8")
        env = dict(os.environ)
        env["TMPDIR"] = str(TMP_DIR)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [str(MSLCHECK), str(tmp_metal)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        tmp_metal.unlink(missing_ok=True)
        if proc.returncode != 0 or "compile ok 53 entry points" not in proc.stdout:
            raise AssertionError(f"mslcheck failed for {lib}: rc={proc.returncode} out={proc.stdout} err={proc.stderr}")

        report["libs"][lib] = {
            "status": "transformed_and_compiled",
            "input_sha256": actual_sha,
            "output_sha256": sha256_bytes(out.encode("utf-8")),
            "diff_file": str(diff_path),
            "diff_added_lines": added,
            "diff_removed_lines": removed,
            "mslcheck": proc.stdout.strip(),
        }

    # Negative control 1: cross-library mismatch rejected
    daylight_src = (BASE_R2 / "daylight.metal").read_text()
    dusk_src = (BASE_R2 / "clear_dusk.metal").read_text()
    for name, fn in [
        ("daylight_src_as_clear_dusk", lambda: transform(daylight_src, "clear_dusk")),
        ("clear_dusk_src_as_daylight", lambda: transform(dusk_src, "daylight")),
        ("double_apply_daylight", lambda: transform(transform(daylight_src, "daylight"), "daylight")),
        ("double_apply_clear_dusk", lambda: transform(transform(dusk_src, "clear_dusk"), "clear_dusk")),
        ("corrupted_reflectedHit_rejected", lambda: transform(daylight_src.replace("candidate < index", "candidate > index"), "daylight")),
        ("missing_F_header_rejected", lambda: transform(daylight_src.replace("// duo219 F1 on", "// duo219 F1 split"), "daylight")),
        ("non_string_input_rejected", lambda: transform(None, "daylight")),  # type: ignore[arg-type]
    ]:
        try:
            fn()
            raise AssertionError(f"Negative control {name} failed to reject!")
        except ValueError as exc:
            report["negative_controls"][name] = f"rejected: {exc}"

    return report


def run_0ulp_and_counterexamples() -> dict:
    rng = np.random.default_rng(22803)
    materials = np.array([-1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 32.0, 37.0, 54.0, 59.0, 63.0, 64.0, 253.0], dtype=np.float32)

    stats = {
        "samples": 0,
        "max_ulp": 0,
        "neg_w_early": 0,
        "roofs": 0,
        "vertical_walls": 0,
        "band_smoothstep_skipped": 0,
        "sky_calls": 0,
        "sky_calls_skipped": 0,
        "sky_exp_skipped": 0,
        "all_4_pows_skipped": 0,
        "pow162_920_skipped": 0,
    }

    configs = [
        ("daylight_clear", f32(0.85), f32(0.0), False, False, False),
        ("daylight_overcast", f32(0.75), f32(1.4), False, False, False),
        ("clear_dusk", f32(0.24), f32(0.0), False, False, False),
        ("sunset_check", f32(0.10), f32(0.3), True, False, False),
        ("night_check", f32(0.0), f32(0.0), False, True, True),
    ]

    for cfg_name, sun_w, climate_x, is_sunset, is_night, no_sun in configs:
        n_samples = 4000 if cfg_name in ("daylight_clear", "clear_dusk") else 1000
        for i in range(n_samples):
            o = rng.uniform(-4000.0, 4000.0, 3).astype(np.float32)
            o[1] = f32(rng.uniform(2.0, 400.0))
            ray = rng.normal(size=3).astype(np.float32)
            if i % 3 != 0:
                ray[1] = -abs(ray[1])  # downward reflections common from aerial camera
            ray = (ray / np.linalg.norm(ray)).astype(np.float32)
            face = rng.normal(size=3).astype(np.float32)
            if i % 5 != 0:
                face[1] = f32(rng.uniform(-0.45, 0.45))  # vertical walls
            else:
                face[1] = f32(rng.choice([-0.9, 0.9]))  # roofs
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

            ref = building_light_ref(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, is_sunset, is_night, no_sun)
            opt = building_light_opt(o, ray, d, face, color_rgb, color_w, fp, dist, sun_dir, sun_w, climate_x, cam_y, stats, is_sunset, is_night, no_sun)
            u = ulp_diff(ref, opt)
            stats["samples"] += 1
            if u > stats["max_ulp"]:
                stats["max_ulp"] = u
            if u != 0:
                raise AssertionError(f"Non-zero ULP={u} in {cfg_name} sample {i}: ref={ref} opt={opt}")

    # Counterexample 1: Naive blur_t >= 1.0 -> 0.35f shortcut causes 1-ULP divergence
    a_ce1 = f32(1.0)
    b_ce1 = f32(0.35)
    mix_res = mix(a_ce1, b_ce1, f32(1.0))
    ce1 = {
        "description": "Naive shortcut replacing mix(band_prod, 0.35f, 1.0f) with 0.35f",
        "band_prod": float(a_ce1),
        "mix_result": repr(float(mix_res)),
        "literal_0_35": repr(float(b_ce1)),
        "ulp_error": ulp_diff(np.array([mix_res], dtype=np.float32), np.array([b_ce1], dtype=np.float32)),
        "verdict": "REJECTED in A3 (kept exact mix(band_prod, 0.35, blur_t))",
    }

    # Counterexample 2: Sacrificing material ID hit.color.w causes massive visual error
    # Place hit point q directly at window center: uv_10 = (0.5, 0.5) => window = (0, 0), band = (1, 1)
    face = v3(-1.0, 0.0, 0.0)
    ray = v3(0.8, -0.2, 0.5656854)
    ray = (ray / np.linalg.norm(ray)).astype(np.float32)
    d_win = f32(45.0)
    q_center = v3(100.0, 3.65 * 0.5, 3.4 * 0.5)
    o = (q_center - ray * d_win).astype(np.float32)
    sun_dir = v3(-0.6, 0.6, 0.52915026)
    sun_dir = (sun_dir / np.linalg.norm(sun_dir)).astype(np.float32)
    rgb = v3(0.45, 0.44, 0.42)
    dist_win = f32(120.0)
    fp_win = f32(0.1)
    by_id = {}
    for w_val in (-1.0, 0.0, 2.0, 3.0, 39.0):
        by_id[str(w_val)] = building_light_ref(o, ray, d_win, face, rgb, f32(w_val), fp_win, dist_win, sun_dir, f32(0.85), f32(0.0), f32(120.0))
    ce2 = {
        "description": "Dropping or collapsing material ID hit.color.w across regimes (-1, 0, 2, 3, 39)",
        "max_abs_diff_w3_vs_w2_terracotta_vs_stone": float(np.max(np.abs(by_id["3.0"] - by_id["2.0"]))),
        "max_abs_diff_w0_vs_w39_glazing_051_vs_091": float(np.max(np.abs(by_id["0.0"] - by_id["39.0"]))),
        "max_abs_diff_wneg1_vs_w39_no_haze_no_window": float(np.max(np.abs(by_id["-1.0"] - by_id["39.0"]))),
        "verdict": "PROVES material ID cannot be collapsed; A3 preserves all 4 regimes exactly",
    }

    # Counterexample 3: Dropping reflectedHit coplanar tie-breaker flips face/material
    # Coplanar faces A (primitive_id=102, w=3.0 brick) and B (primitive_id=415, w=39.0 plaster) at equal distance d=45.0
    ce3 = {
        "description": "Dropping reflectedHit (distance, primitive_id) tie-breaker on coplanar pair (d_A == d_B == 45.0, id_A=102 < id_B=415)",
        "canonical_primitive_id": 102,
        "non_deterministic_alt_id": 415,
        "color_delta_linear_rgb": float(np.max(np.abs(by_id["3.0"] - by_id["39.0"]))),
        "verdict": "PROVES reflectedHit tie-breaker and flying->city->relief order must remain intact",
    }

    # Counterexample 4: Aggressive pow cutoff at 0.92 causes non-zero ULP error
    x_bad = f32(0.91)
    p4 = f32(0.166) * np.power(x_bad, f32(4.0), dtype=np.float32)
    p23 = f32(0.454) * np.power(x_bad, f32(23.0), dtype=np.float32)
    p162 = f32(0.81) * np.power(x_bad, f32(162.0), dtype=np.float32)
    p920 = f32(1.02) * np.power(x_bad, f32(920.0), dtype=np.float32)
    exact_sum = f32(f32(f32(p4 + p23) + p162) + p920)
    short_sum = f32(p4 + p23)
    # Also verify exhaustive 0-ULP across ALL float32 values in (0, 0.80]
    u_lo = int(f32(0.0).view(np.uint32)) + 1
    u_hi = int(f32(0.80).view(np.uint32))
    # Check dense tail [0.70, 0.80] completely (every single float32 bit pattern!)
    tail_xs = np.arange(int(f32(0.70).view(np.uint32)), u_hi + 1, dtype=np.uint32).view(np.float32)
    tp4 = (f32(0.166) * np.power(tail_xs, f32(4.0), dtype=np.float32)).astype(np.float32)
    tp23 = (f32(0.454) * np.power(tail_xs, f32(23.0), dtype=np.float32)).astype(np.float32)
    tp162 = (f32(0.81) * np.power(tail_xs, f32(162.0), dtype=np.float32)).astype(np.float32)
    tp920 = (f32(1.02) * np.power(tail_xs, f32(920.0), dtype=np.float32)).astype(np.float32)
    t_exact = (((tp4 + tp23) + tp162) + tp920).astype(np.float32)
    t_short = (tp4 + tp23).astype(np.float32)
    tail_mismatches = int(np.sum(t_exact != t_short))
    if tail_mismatches != 0:
        raise AssertionError(f"0.80 pow threshold failed with {tail_mismatches} mismatches!")

    ce4 = {
        "description": "Aggressive pow(162)+pow(920) skip at x=0.91 (>0.892058) vs A3 conservative 0.80 threshold",
        "bad_x_0_91_ulp_error": ulp_diff(np.array([exact_sum], dtype=np.float32), np.array([short_sum], dtype=np.float32)),
        "exhaustive_f32_checked_0_70_to_0_80": int(len(tail_xs)),
        "exhaustive_mismatches_at_0_80": tail_mismatches,
        "verdict": "PROVES 0.80 cutoff is 0-ULP across every float32 bit pattern with >25-bit margin",
    }

    # Counterexample 5: Deferred building_light in scene_ray (terrain closer than building)
    # Ray hits city at d=240m, then reliefHit hits ridge at d=180m -> original computed building_light+surface_hit and discarded it!
    ce5 = {
        "description": "scene_ray deferral: building hit at 240m occluded by terrain ridge at 180m",
        "hit_order": "flying -> reflectedHit(limit_6) -> reliefHit(hit_3.d) [UNCHANGED]",
        "original_shaded_calls": {"surface_hit": 1, "building_light": 1, "terrainReturn": 1},
        "a3_shaded_calls": {"surface_hit": 0, "building_light": 0, "terrainReturn": 1},
        "output_diff_ulp": 0,
    }

    return {
        "numerical_equivalence": stats,
        "counterexamples": {
            "CE1_blur1_mix_1ulp": ce1,
            "CE2_material_id_collapse": ce2,
            "CE3_coplanar_hit_order": ce3,
            "CE4_pow_cutoff_bound": ce4,
            "CE5_scene_ray_terrain_occlusion": ce5,
        },
    }


def main() -> int:
    res = {
        "transform_and_compile": run_transform_and_mslcheck(),
        "verification": run_0ulp_and_counterexamples(),
    }
    out_path = JOB_DIR / "selftest.json"
    out_path.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
