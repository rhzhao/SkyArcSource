"""Self-test, MSL precheck, numerical equivalence, and negative controls / counterexamples for A4."""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

A4_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/A4")
TMP_DIR = A4_DIR / "tmp"
R2_DIR = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
MSLCHECK = Path("/Volumes/SkyArcStorage/Temp/DuoGPU/223/Solar01/mslcheck")

sys.path.insert(0, str(A4_DIR))
from candidate import transform  # noqa: E402


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# 1. Derivative & Sampler Audit (covers terrain_fs, ridge_fs, mirror_ridge_fs, terrainReturn)
# ---------------------------------------------------------------------------
def audit_a4_callgraph(src: str) -> dict[str, dict[str, list[str]]]:
    cleaned = re.sub(r"//[^\n]*|/\*.*?\*/", "", src, flags=re.S)
    funcs: dict[str, str] = {}
    for m in re.finditer(r"(?m)^(?:(?:inline|fragment|vertex|kernel)\s+)*[\w:]+\s+(\w+)\s*\([^{};]*\)\s*\{", cleaned):
        name = m.group(1)
        if name in funcs:
            raise AssertionError(f"Duplicate/overloaded function: {name}")
        pos = m.end()
        depth = 1
        while depth and pos < len(cleaned):
            depth += (cleaned[pos] == "{") - (cleaned[pos] == "}")
            pos += 1
        assert depth == 0, f"Unbalanced braces in {name}"
        funcs[name] = cleaned[m.end() : pos - 1]

    # Check A4 helpers have zero implicit-LOD .sample( and zero unexpected derivatives
    a4_pure_no_deriv = [
        "a4_city_floor_hit",
        "a4_street_vis",
        "a4_neighbourhood",
        "a4_crags",
        "a4_ridge_color",
        "a4_hills_fp",
        "a4_terrain_radiance",
        "terrainReturn",
    ]
    for fn_name in a4_pure_no_deriv:
        body = funcs[fn_name]
        if re.search(r"\b(?:dfdx|dfdy|fwidth|sample_compare|gather\w*|calculate_\w*lod\w*|quad_\w+)\s*\(", body):
            raise AssertionError(f"Unexpected derivative/quad op in {fn_name}")
        for line in body.splitlines():
            if re.search(r"\.\s*sample\s*\(", line):
                if not line.rstrip().endswith(", metal::level(0.0));"):
                    raise AssertionError(f"Implicit LOD sample in {fn_name}: {line}")

    # Check uniform-flow placement of fwidth/district_normal in a4_hills and a4_terrain
    hills_body = funcs["a4_hills"]
    assert hills_body.count("metal::fwidth(s_21.local)") == 1
    assert hills_body.index("metal::fwidth(s_21.local)") < hills_body.index("a4_hills_fp(")
    assert "if (" not in hills_body[: hills_body.index("metal::fwidth(s_21.local)")]

    terr_body = funcs["a4_terrain"]
    assert terr_body.count("district_normal(s_22.n, s_22.local, false, g)") == 1
    assert terr_body.count("metal::fwidth(s_22.local)") == 1
    assert "if (" not in terr_body[: terr_body.index("metal::fwidth(s_22.local)")]

    # Verify unused RT/texture helpers are absent from a4_terrain & a4_hills call graphs
    def reachable(root: str) -> set[str]:
        seen: set[str] = set()
        work = [root]
        while work:
            k = work.pop()
            if k in seen:
                continue
            seen.add(k)
            for callee in re.findall(r"(?<![:.])\b(\w+)\s*\(", funcs[k]):
                if callee in funcs:
                    work.append(callee)
        return seen

    r_terrain = reachable("terrain_fs")
    r_ridge = reachable("ridge_fs")
    r_mirror_ridge = reachable("mirror_ridge_fs")

    # terrain_fs must NOT reach landscape, facade/kovik/water/reflection RT, or building_eclipse
    forbidden_terrain = {
        "landscape",
        "night_scene",
        "night_rock",
        "building_eclipse",
        "reliefAny",
        "reliefHit",
        "scene_ray",
        "flying",
        "water_radiance",
        "city_reflection",
        "facade_glass",
        "kovik_surface",
        "district_paving",
        "wall_finish",
        "bed",
    }
    assert r_terrain.isdisjoint(forbidden_terrain), f"terrain_fs leaked: {r_terrain & forbidden_terrain}"
    # terrain_fs MUST still keep RT shadow queries (detail_sun, town_sun) and shadow maps
    required_terrain = {"a4_terrain", "a4_hills_fp", "flight_sun", "crown_sun", "detail_sun", "town_sun", "district_shadow", "fog", "tonemap"}
    assert required_terrain <= r_terrain, f"terrain_fs missing: {required_terrain - r_terrain}"

    # ridge_fs / mirror_ridge_fs must NOT reach night_scene / city_ray / nativeScene
    forbidden_ridge = {"hills", "night_scene", "night_rock", "city_ray", "nativeHit"}
    assert r_ridge.isdisjoint(forbidden_ridge), f"ridge_fs leaked: {r_ridge & forbidden_ridge}"
    assert r_mirror_ridge.isdisjoint(forbidden_ridge), f"mirror_ridge_fs leaked: {r_mirror_ridge & forbidden_ridge}"

    return {
        "terrain_fs": {"reachable_count": [str(len(r_terrain))]},
        "ridge_fs": {"reachable_count": [str(len(r_ridge))]},
        "mirror_ridge_fs": {"reachable_count": [str(len(r_mirror_ridge))]},
    }


# ---------------------------------------------------------------------------
# 2. Exact Numeric Equivalence Simulator (Original F vs A4) + Texture Sample Counter
# ---------------------------------------------------------------------------
def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (hi if x > hi else x)


def sat(x: float) -> float:
    return clamp(x, 0.0, 1.0)


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix3(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    return (mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t))


def add3(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul3(a, b):
    return (a[0] * b[0], a[1] * b[1], a[2] * b[2])


def scale3(a, s: float):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot3(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm3(a):
    l = math.sqrt(dot3(a, a))
    return (a[0] / l, a[1] / l, a[2] / l)


def rot2(x: float, y: float, a: float) -> tuple[float, float]:
    ca, sa = math.cos(a), math.sin(a)
    return (ca * x - sa * y, sa * x + ca * y)


class Counter:
    def __init__(self) -> None:
        self.taps = 0

    def noise(self, x: float, y: float) -> float:
        self.taps += 1
        # Deterministic smooth pseudo-RG8Unorm in [0.0, 1.0]
        v = 0.5 + 0.5 * math.sin(x * 1.137 + y * 2.719 + math.cos(x * 0.41 - y * 0.83))
        return clamp(v, 0.0, 1.0)

    def noise3(self, x: float, y: float, z: float) -> float:
        self.taps += 1
        v = 0.5 + 0.5 * math.sin(x * 0.91 + y * 1.73 + z * 2.17)
        return clamp(v, 0.0, 1.0)

    def fbm(self, x: float, y: float) -> float:
        ux, uy = x, y
        s = 0.0
        k = 0.53
        for _ in range(5):
            s += k * self.noise(ux, uy)
            nx = 1.58 * ux - 1.29 * uy + 1.43
            ny = 1.29 * ux + 1.58 * uy + 1.43
            ux, uy = nx, ny
            k *= 0.5
        return s

    def bed(self, x: float, z: float, mode: str) -> float:
        self.taps += 4  # 4 height_tex.read calls per bed()
        if mode == "sea":
            return -1.5 + 0.01 * math.sin(x * 0.01)
        if mode == "boundary_02":
            return 0.2
        if mode == "urban_core":
            return 24.0 + 0.14 * (x - 2160.0) - 0.12 * (z + 2430.0)
        if mode == "urban_fringe":
            return 35.0 + 0.04 * (x - 2160.0)
        if mode == "mountain":
            return 650.0 + 0.65 * (x - 4000.0) + 0.35 * (z + 3000.0)
        if mode == "partial_snow":
            return 1550.0 + 0.45 * (x - 5000.0)
        if mode == "high_snow":
            return 1950.0 + 0.2 * (x - 6000.0)
        raise ValueError(mode)


def snow_coverage_py(xz, h, c: Counter) -> float:
    if h <= 1340.0:
        return 0.0
    if h >= 1860.0:
        return 1.0
    e11 = c.noise(xz[0] / 815.0, xz[1] / 815.0)
    e19 = c.noise(xz[0] / 173.0 + 17.0, xz[1] / 173.0 - 9.0)
    e27 = c.noise(xz[0] / 39.0 - 4.0, xz[1] / 39.0 + 56.0)
    off = 100.0 * clamp(3.1 * ((0.58 * e11 + 0.28 * e19 + 0.14 * e27) - 0.5), -1.0, 1.0)
    return smoothstep(-160.0, 160.0, (h - 1600.0) - off)


def slope_albedo_py(xz, h, c: Counter):
    inland = mix3((0.49, 0.355, 0.196), (0.086, 0.158, 0.077), smoothstep(1.0, 19.0, h))
    high_1 = mix3(inland, (0.185, 0.168, 0.156), smoothstep(720.0, 1090.0, h))
    sc = snow_coverage_py(xz, h, c)
    return mix3(high_1, (0.76, 0.803, 0.84), sc)


def crags_py(p, foot, c: Counter, optimized: bool):
    t9x = 0.77 * p[0] - 0.64 * p[2]
    t9y = 0.81 * p[1] + 0.17 * p[0] + 0.072 * p[2]
    e29 = c.noise(p[0] * 0.011 + p[1] * 0.004, p[2] * 0.011 + p[1] * 0.004)
    warp = e29 - 0.5
    qx, qy = t9x + warp * 14.0, t9y + 5.0 * warp
    e43 = c.noise3(p[0] * 0.017, p[1] * 0.016, p[2] * 0.013)
    e48 = c.noise(qx * 0.053, qy * 0.014)
    joint3 = 0.54 * e48 + 0.46 * e43
    gully = abs(joint3 - 0.44)
    e68 = c.noise(qx * 0.021 + joint3 * 0.58, qy * 0.087 + warp)
    fold2 = abs(e68 - 0.49)
    e76 = c.noise3(p[0] * 0.098 + warp, p[1] * 0.098 + warp, p[2] * 0.098 + warp)
    cut1 = smoothstep(0.014, 0.108, gully)
    stone2 = (0.72 + 0.34 * cut1) + 0.63 * (e76 - 0.5) + 0.5 * (fold2 - 0.21)
    if optimized:
        fine = 1.0
        if foot < 6.0:
            e82 = c.noise3(p[0] * 0.67, p[1] * 0.88, p[2] * 0.59)
            e110 = c.noise(0.096 * qx, 0.37 * qy + 1.18 * e76)
            fine = 1.0 + (1.0 - smoothstep(0.7, 6.0, foot)) * (0.59 * (e110 - 0.5) + 0.34 * (e82 - 0.5))
    else:
        e82 = c.noise3(p[0] * 0.67, p[1] * 0.88, p[2] * 0.59)
        e110 = c.noise(0.096 * qx, 0.37 * qy + 1.18 * e76)
        fine = 1.0 + (1.0 - smoothstep(0.7, 6.0, foot)) * (0.59 * (e110 - 0.5) + 0.34 * (e82 - 0.5))
    e139 = c.noise3(p[0] * 0.0037, p[1] * 0.0037, p[2] * 0.0037)
    bedrock = (p[1] + 0.26 * p[0] - 0.11 * p[2]) + 75.0 * e139 + 13.0 * e43
    e155 = c.noise(0.049 * bedrock, 0.007 * qx + e43 * 0.25)
    e164 = c.noise(qx * 0.043 + warp, 0.005 * p[1])
    splits = abs(e164 - 0.49)
    patina = mix3((0.087, 0.105, 0.126), (0.231, 0.204, 0.18), smoothstep(0.14, 0.86, 0.37 * e155 + 0.41 * joint3 + 0.22 * e43))
    ledge = 1.0 - smoothstep(0.03, 0.12, abs(e155 - 0.48))
    return scale3(patina, stone2 * fine * ((0.72 + 0.33 * smoothstep(0.012, 0.095, splits)) + 0.1 * ledge))


def snowpack_py(p, n, var, c: Counter):
    e7 = c.noise3(p[0] * 0.036 + var, p[1] * 0.036 + var, p[2] * 0.036 + var)
    e16 = c.noise(p[0] * 0.015 + p[1] * 0.026, p[2] * 0.015 + p[1] * 0.026)
    e22 = c.noise3(p[0] * 0.17, p[1] * 0.09, p[2] * 0.18)
    ice = mix3((0.407, 0.524, 0.642), (0.855, 0.88, 0.91), smoothstep(0.21, 0.77, e7 * 0.63 + e16 * 0.37))
    relief = 1.0 - (0.34 * (1.0 - smoothstep(0.1, 0.62, n[1]))) * (0.46 + 0.54 * e7)
    sc = snow_coverage_py((p[0], p[2]), p[1], c)
    return (scale3(ice, relief * (0.94 + 0.14 * e22)), sc)


def resort_sand_py(base, p, n, c: Counter):
    if p[0] < -805.0 or p[0] > 429.0 or p[2] < -2410.0 or p[2] > -1210.0 or p[1] > 6.8:
        return base
    e25 = c.noise(p[0] * 0.043, p[2] * 0.043)
    e29 = c.noise(p[0] * 0.121, p[2] * 0.121)
    shelf = (1.0 - smoothstep(3.0, 5.85, p[1] + 1.33 * (e25 - 0.5) + 0.64 * (e29 - 0.5))) * smoothstep(0.924, 0.991, n[1]) * smoothstep(-0.42, 0.36, p[1])
    sand1 = scale3((0.74, 0.56, 0.33), (0.77 + 0.23 * e25 + 0.18 * e29) * (0.52 + 0.48 * smoothstep(0.26, 1.95, p[1])))
    return mix3(base, sand1, shelf)


def slab_finish_py(xz, fp, c: Counter) -> float:
    sx = abs((xz[0] * 0.25 - math.floor(xz[0] * 0.25)) - 0.5)
    sy = abs((xz[1] * 0.25 - math.floor(xz[1] * 0.25)) - 0.5)
    j5 = 1.0 - smoothstep(0.003, 0.014 + fp * 0.095, min(sx, sy))
    e22 = c.noise(xz[0] * 1.32, xz[1] * 1.32)
    return (0.728 + 0.15 * e22) - (0.17 * j5) * (1.0 - smoothstep(0.4, 2.0, fp))


def ridge_hills_rock_py(p, n, cam, fp, city_hit: bool, c: Counter, optimized: bool):
    if optimized:
        if city_hit:
            return scale3((0.29, 0.28, 0.26), slab_finish_py((p[0], p[2]), fp, c))
        e13 = c.noise((p[0] + p[1] * 0.16) * 0.015, (p[2] + p[1] * 0.1) * 0.015)
        has_snow = p[1] > 1340.0
        snow_rgb, snow_w = ((0.0, 0.0, 0.0), 0.0)
        if has_snow:
            snow_rgb, snow_w = snowpack_py(p, n, e13, c)
        if has_snow and snow_w >= 1.0:
            return snow_rgb
        e17 = c.noise(p[0] * 0.0024, p[2] * 0.0024)
        rock2 = smoothstep(0.166, 0.51, (1.0 - n[1]) + 0.163 * e13)
        grass_lit = (0.0, 0.0, 0.0)
        if rock2 < 1.0:
            grass = mix3((0.082, 0.123, 0.051), (0.011, 0.056, 0.033), smoothstep(0.39, 0.66, 0.4 * e13 + 0.6 * e17))
            tree_w = smoothstep(0.09, 0.38, e13) * (1.0 - smoothstep(700.0, 1120.0, p[1]))
            trees = 0.87 + 0.29 * e17
            if tree_w > 0.0:
                e65 = c.noise(p[0] * 0.049 + e17, p[2] * 0.049 + 0.08 * p[1])
                trees = mix(trees, 0.49 + 0.92 * e65, tree_w)
            grass_lit = scale3(grass, trees)
        ridge3 = grass_lit
        if rock2 > 0.0:
            scale1 = math.dist(p, cam) * 0.0013
            e86 = crags_py(p, scale1, c, True)
            crag_lit = scale3(e86, 0.65 + 0.48 * e13 + 0.31 * e17)
            ridge3 = crag_lit if rock2 >= 1.0 else mix3(grass_lit, crag_lit, rock2)
        stone = mix3(ridge3, snow_rgb, snow_w) if has_snow else ridge3
        return resort_sand_py(mix3((0.5, 0.376, 0.198), stone, smoothstep(0.55, 5.8, p[1] + 2.0 * e17)), p, n, c)
    else:
        e13 = c.noise((p[0] + p[1] * 0.16) * 0.015, (p[2] + p[1] * 0.1) * 0.015)
        e17 = c.noise(p[0] * 0.0024, p[2] * 0.0024)
        rock2 = smoothstep(0.166, 0.51, (1.0 - n[1]) + 0.163 * e13)
        grass = mix3((0.082, 0.123, 0.051), (0.011, 0.056, 0.033), smoothstep(0.39, 0.66, 0.4 * e13 + 0.6 * e17))
        scale1 = math.dist(p, cam) * 0.0013
        e65 = c.noise(p[0] * 0.049 + e17, p[2] * 0.049 + 0.08 * p[1])
        trees = mix(0.87 + 0.29 * e17, 0.49 + 0.92 * e65, smoothstep(0.09, 0.38, e13) * (1.0 - smoothstep(700.0, 1120.0, p[1])))
        e86 = crags_py(p, scale1, c, False)
        ridge3 = mix3(scale3(grass, trees), scale3(e86, 0.65 + 0.48 * e13 + 0.31 * e17), rock2)
        stone = ridge3
        if p[1] > 1340.0:
            srgb, sw = snowpack_py(p, n, e13, c)
            stone = mix3(ridge3, srgb, sw)
        rc = resort_sand_py(mix3((0.5, 0.376, 0.198), stone, smoothstep(0.55, 5.8, p[1] + 2.0 * e17)), p, n, c)
        if city_hit:
            return scale3((0.29, 0.28, 0.26), slab_finish_py((p[0], p[2]), fp, c))
        return rc


def terrain_return_py(p19, r2, hi, bed_mode: str, climate_x: float, sun_dir, c: Counter, optimized: bool):
    h4 = add3(p19, scale3(r2, hi))
    e7 = c.bed(h4[0], h4[2], bed_mode)
    horizon_c = (0.399, 0.528, 0.682)
    sun_c = (1.05, 0.959, 0.833)
    if optimized:
        if e7 < 0.2:
            e140 = sat(-r2[1])
            shade = mix3((0.015, 0.079, 0.109), horizon_c, 0.29 * ((1.0 - e140) ** 3))
        else:
            dx = c.bed(h4[0] + 16.0, h4[2], bed_mode) - c.bed(h4[0] - 16.0, h4[2], bed_mode)
            dz = c.bed(h4[0], h4[2] + 16.0, bed_mode) - c.bed(h4[0], h4[2] - 16.0, bed_mode)
            n30 = norm3((-dx, 32.0, -dz))
            sun2 = sat(dot3(n30, sun_dir))
            urban = (
                1.0 - smoothstep(0.71, 1.22, math.hypot((h4[0] - 2160.0) / 1730.0, (h4[2] + 2430.0) / 3370.0))
                if (e7 > 0.2 and e7 < 90.0)
                else 0.0
            )
            if urban >= 1.0:
                e174 = c.noise(h4[0] * 0.013, h4[2] * 0.013)
                e178 = c.noise(h4[0] * 0.09, h4[2] * 0.09)
                block = e174 + 0.38 * e178
                paving = mix3((0.071, 0.117, 0.104), (0.262, 0.269, 0.271), smoothstep(0.24, 0.66, block))
                shade = scale3(paving, 0.31 + 0.61 * sun2)
            else:
                e41 = c.noise(h4[0] * 0.0059, h4[2] * 0.0059)
                e45 = c.noise(h4[0] * 0.023, h4[2] * 0.023)
                var1 = e41 + 0.46 * e45
                e50 = snow_coverage_py((h4[0], h4[2]), e7, c)
                albedo3 = (0.73, 0.81, 0.87)
                if e50 < 1.0:
                    rock1 = smoothstep(0.1, 0.58, 1.0 - n30[1])
                    base_alb = (0.173, 0.162, 0.161)
                    if rock1 < 1.0:
                        h2 = min(970.0, e7)
                        inland = mix3((0.49, 0.355, 0.196), (0.086, 0.158, 0.077), smoothstep(1.0, 19.0, h2))
                        e54 = mix3(inland, (0.185, 0.168, 0.156), smoothstep(720.0, 1090.0, h2))
                        base_alb = mix3(e54, (0.173, 0.162, 0.161), rock1)
                    albedo3 = mix3(base_alb, (0.73, 0.81, 0.87), e50)
                shade = scale3(mul3(albedo3, add3((0.145, 0.194, 0.25), scale3(sun_c, sun2))), 0.73 + 0.39 * var1)
                if urban > 0.0:
                    e174 = c.noise(h4[0] * 0.013, h4[2] * 0.013)
                    e178 = c.noise(h4[0] * 0.09, h4[2] * 0.09)
                    block = e174 + 0.38 * e178
                    paving = mix3((0.071, 0.117, 0.104), (0.262, 0.269, 0.271), smoothstep(0.24, 0.66, block))
                    shade = mix3(shade, scale3(paving, 0.31 + 0.61 * sun2), urban)
    else:
        dx = c.bed(h4[0] + 16.0, h4[2], bed_mode) - c.bed(h4[0] - 16.0, h4[2], bed_mode)
        dz = c.bed(h4[0], h4[2] + 16.0, bed_mode) - c.bed(h4[0], h4[2] - 16.0, bed_mode)
        n30 = norm3((-dx, 32.0, -dz))
        rock1 = smoothstep(0.1, 0.58, 1.0 - n30[1])
        e41 = c.noise(h4[0] * 0.0059, h4[2] * 0.0059)
        e45 = c.noise(h4[0] * 0.023, h4[2] * 0.023)
        var1 = e41 + 0.46 * e45
        e50 = snow_coverage_py((h4[0], h4[2]), e7, c)
        e54 = slope_albedo_py((h4[0], h4[2]), min(970.0, e7), c)
        albedo3 = mix3(mix3(e54, (0.173, 0.162, 0.161), rock1), (0.73, 0.81, 0.87), e50)
        sun2 = sat(dot3(n30, sun_dir))
        shade = scale3(mul3(albedo3, add3((0.145, 0.194, 0.25), scale3(sun_c, sun2))), 0.73 + 0.39 * var1)
        if e7 < 0.2:
            e140 = sat(-r2[1])
            shade = mix3((0.015, 0.079, 0.109), horizon_c, 0.29 * ((1.0 - e140) ** 3))
        urban = 1.0 - smoothstep(0.71, 1.22, math.hypot((h4[0] - 2160.0) / 1730.0, (h4[2] + 2430.0) / 3370.0))
        if e7 > 0.2 and e7 < 90.0 and urban > 0.0:
            e174 = c.noise(h4[0] * 0.013, h4[2] * 0.013)
            e178 = c.noise(h4[0] * 0.09, h4[2] * 0.09)
            block = e174 + 0.38 * e178
            paving = mix3((0.071, 0.117, 0.104), (0.262, 0.269, 0.271), smoothstep(0.24, 0.66, block))
            shade = mix3(shade, scale3(paving, 0.31 + 0.61 * sun2), urban)
    haze4 = math.exp(-hi * (0.000092 + 0.00024 * climate_x))
    return mix3(horizon_c, shade, haze4), 1.0 - smoothstep(8200.0, 12600.0, hi)


def rock_face_py(p, n, fp, c: Counter):
    alpine = smoothstep(540.0, 1600.0, p[1]) * smoothstep(0.018, 0.31, 1.0 - n[1])
    if alpine < 0.01 or fp > 15.0:
        return n
    j4 = (0.684, 0.323, -0.655)
    flt = (-0.269, 0.522, -0.796)
    vx, vy = dot3(j4, p), dot3(flt, p)
    bend2 = c.noise3(p[0] * 0.009, p[1] * 0.009, p[2] * 0.009) - 0.5
    e43 = c.noise(vx * 0.048 + bend2 * 1.8, vy * 0.019 + bend2 * 1.8)
    rx, ry = rot2(vx, vy, 0.81)
    e54 = c.noise(rx * 0.021 - bend2 * 1.4, ry * 0.064 - bend2 * 1.4)
    ex, ey = e43 - 0.5, e54 - 0.5
    chisel = add3(scale3(j4, ex), scale3(flt, ey))
    proj = add3(chisel, scale3(n, -dot3(n, chisel)))
    return norm3(add3(n, scale3(proj, 0.33 * alpine * (1.0 - smoothstep(2.0, 15.0, fp)))))


def neighbourhood_py(c18, p, c: Counter, optimized: bool):
    if p[0] < 530.0 or p[0] > 4100.0 or p[2] < -5440.0 or p[2] > 6770.0:
        return c18
    ex = abs((p[0] - 2170.0) / 1560.0)
    ez = abs((p[2] + 2410.0) / 2660.0)
    city = (1.0 - smoothstep(0.76, 1.08, math.hypot(ex, ez))) * smoothstep(7.0, 17.0, p[1]) * (1.0 - smoothstep(42.0, 78.0, p[1]))
    px = (p[0] - 2390.0) / 205.0
    pz = (p[2] + 3220.0) / 145.0
    turf_blend = 1.0 - smoothstep(0.99, 1.19, math.hypot(px, pz))
    if optimized:
        ground = c18
        if city > 0.0:
            e53 = c.noise(p[0] * 0.011, p[2] * 0.011)
            e56 = c.noise(p[0] * 0.053 + e53, p[2] * 0.053 + e53)
            rx, rz = rot2(p[0], p[2], 0.73)
            e64 = c.noise(rx * 0.11, rz * 0.29)
            verge = mix3((0.032, 0.071, 0.026), (0.25, 0.227, 0.104), smoothstep(0.26, 0.83, 0.67 * e56 + 0.33 * e64))
            ground = mix3(c18, verge, city * 0.61)
    else:
        e53 = c.noise(p[0] * 0.011, p[2] * 0.011)
        e56 = c.noise(p[0] * 0.053 + e53, p[2] * 0.053 + e53)
        rx, rz = rot2(p[0], p[2], 0.73)
        e64 = c.noise(rx * 0.11, rz * 0.29)
        verge = mix3((0.032, 0.071, 0.026), (0.25, 0.227, 0.104), smoothstep(0.26, 0.83, 0.67 * e56 + 0.33 * e64))
        ground = mix3(c18, verge, city * 0.61)
    if turf_blend > 0.0:
        e5 = c.noise(p[0] * 0.012, p[2] * 0.012)
        e10 = c.noise(p[0] * 0.029 + e5 * 1.7, p[2] * 0.029 + e5 * 1.7)
        e13 = c.noise(p[0] * 0.13, p[2] * 0.13)
        e18 = c.noise(p[0] * 0.69, p[2] * 0.69)
        e24 = c.noise(p[0] * 2.7, p[2] * 2.7)
        lawn = e13 * 0.54 + e18 * 0.31 + 0.15 * e24
        leaf = mix3((0.031, 0.071, 0.021), (0.148, 0.183, 0.055), smoothstep(0.23, 0.81, e10))
        return mix3(ground, scale3(leaf, 0.66 + 0.68 * lawn), turf_blend)
    return ground


def terrain_core_py(p, n_in, dist, fp, paint_w, city_hit, sc_val, c: Counter, optimized: bool):
    n27 = norm3(n_in)
    vis3 = 0.85
    c23 = (0.0, 0.0, 0.0)
    if optimized and city_hit and p[1] <= 540.0:
        vis3 = vis3 * (1.0 - 0.97 * paint_w)
        c23 = scale3((0.29, 0.28, 0.26), slab_finish_py((p[0], p[2]), fp, c) * sc_val[0])
    else:
        exposed = 1.0
        e1088 = c.fbm((p[0] + p[1] * 0.21) * 0.026, (p[2] + p[1] * 0.14) * 0.026)
        rock3 = smoothstep(0.196, 0.517, (1.0 - n27[1]) + 0.16 * e1088)
        e1102 = c.fbm(p[0] * 0.0031, p[2] * 0.0031)
        fields = mix3((0.067, 0.133, 0.047), (0.36, 0.32, 0.137), e1102 * e1102)
        c23 = mix3(fields, (0.013, 0.066, 0.042), smoothstep(0.46, 0.66, e1088 * 0.41 + e1102 * 0.59))
        c23 = mix3(c23, scale3((0.148, 0.136, 0.115), 0.53 + e1088 * 0.97), rock3)
        c23 = mix3(scale3((0.61, 0.467, 0.261), 0.79 + 0.26 * e1088), c23, smoothstep(0.55, 5.8, p[1] + 2.0 * e1102))
        e1173 = c.fbm(p[0] * 0.031 + p[2] * 0.026, p[1] * 0.064 + math.sin(p[2] * 0.004) * 0.66)
        e1186 = c.fbm((p[2] + p[0] * 0.67) * 0.018, p[1] * 0.009 + e1102)
        if not optimized:
            e1204 = c.fbm((p[0] - p[2]) * 0.02, (p[1] + p[0] * 0.037 + p[2] * 0.17) * 0.151)
            c23 = scale3(c23, 0.4 + e1088 * 0.45 + e1173 * 0.27)
            c23 = scale3(c23, mix(1.0, 0.49 + e1186 * 0.52 + e1204 * 0.44, rock3))
        else:
            c23 = scale3(c23, 0.4 + e1088 * 0.45 + e1173 * 0.27)
            if rock3 > 0.0:
                e1204 = c.fbm((p[0] - p[2]) * 0.02, (p[1] + p[0] * 0.037 + p[2] * 0.17) * 0.151)
                c23 = scale3(c23, mix(1.0, 0.49 + e1186 * 0.52 + e1204 * 0.44, rock3))
        grove = (1.0 - smoothstep(0.31, 0.58, 1.0 - n27[1])) * smoothstep(15.0, 100.0, p[1]) * (1.0 - smoothstep(760.0, 1190.0, p[1]))
        grove_w = grove * smoothstep(0.32, 0.65, e1102)
        if not optimized or grove_w > 0.0:
            e1254 = c.noise(p[0] * 0.25, p[2] * 0.25)
            c23 = mix3(c23, scale3((0.013, 0.067, 0.034), 0.48 + e1254 * 0.91), grove_w)
        e1283 = c.fbm(((p[0] * 0.75 - p[2]) * 0.0065) + e1102 * 0.82, (p[1] + p[2] * 0.26) * 0.019)
        local7 = 1.0
        if not optimized or grove > 0.0:
            e1289 = c.noise(p[0] * 0.134 + e1102, p[2] * 0.134 + e1102)
            e1293 = c.noise(p[0] * 0.284, p[2] * 0.284)
            local7 = mix(1.0, 0.32 + 0.99 * (e1289 + 0.39 * e1293), grove)
        c23 = scale3(c23, local7 * (0.75 + 0.43 * e1283) * (0.88 + 0.22 * e1186))
        outcrop_w = (0.84 * rock3) * (1.0 - smoothstep(890.0, 1270.0, (p[1] - 400.0 * rock3) + (e1088 - 0.5) * 262.0))
        if not optimized or outcrop_w > 0.0:
            e1315 = crags_py(p, fp, c, optimized)
            outcrop = scale3(e1315, 0.61 + 0.57 * e1283 + 0.35 * e1088)
            c23 = mix3(c23, outcrop, outcrop_w)
        c23 = scale3(c23, 1.0 - 0.19 * smoothstep(0.42, 0.76, e1173) * rock3)
        if p[1] > 1340.0:
            srgb, sw = snowpack_py(p, n27, e1088, c)
            c23 = mix3(c23, srgb, sw)
            exposed = 1.0 - sw
        if rock3 * exposed > 0.001:
            e1371 = rock_face_py(p, n27, fp, c)
            n27 = norm3(mix3(n27, e1371, rock3 * exposed))
        vis3 = vis3 * (1.0 - 0.97 * paint_w)
        if optimized and city_hit:
            c23 = scale3((0.29, 0.28, 0.26), slab_finish_py((p[0], p[2]), fp, c) * sc_val[0])
        else:
            c23 = scale3(c23, 1.0 - 0.2 * paint_w)
            in_hl = False
            west = False
            if 690.0 < p[1] < 1292.0:
                west = (p[0] + 6800.0) ** 2 + (p[2] - 4340.0) ** 2 < 8317440.0
                east2 = (p[0] - 8920.0) ** 2 + (p[2] + 7930.0) ** 2 < 7182400.0
                in_hl = west or east2
            in_beach = p[1] < 5.9 and dist < 740.0
            need_tide = -2.5 < p[1] < 2.48
            flats = smoothstep(0.68, 0.95, n27[1]) * smoothstep(2.0, 8.0, p[1]) * (1.0 - smoothstep(670.0, 1010.0, p[1]))
            lot_mask = smoothstep(0.87, 0.98, n27[1]) * smoothstep(1.3, 3.5, p[1])
            need_e1395 = (not optimized) or need_tide or in_hl or in_beach
            need_e1619 = (not optimized) or (flats > 0.0) or (sc_val[2] > 0.0 and lot_mask > 0.0)
            need_e1399 = (not optimized) or need_e1395 or need_e1619
            e1395 = c.noise(p[0] * 0.72, p[2] * 0.72) if need_e1395 else 0.0
            e1399 = c.noise(p[0] * 0.121, p[2] * 0.121) if need_e1399 else 0.0
            if in_hl:
                h10 = p[1] - (738.0 if west else 1264.0)
                rim4 = smoothstep(-1.0, 0.3, h10) * (1.0 - smoothstep(0.75, 6.8, h10 + e1399 * 2.0)) * 0.88
                gravel = mix3((0.14, 0.127, 0.095), (0.32, 0.285, 0.216), e1395)
                c23 = mix3(c23, scale3(gravel, 0.55 + 0.45 * smoothstep(0.2, 2.1, h10)), rim4)
            tide = 0.0
            if (not optimized) or need_tide:
                wetline = p[1] + 0.54 * e1395 + 0.71 * e1399
                tide = (1.0 - smoothstep(1.0, 2.48, wetline)) * smoothstep(-2.5, 0.0, p[1])
                c23 = scale3(c23, 1.0 - tide * 0.47)
            if in_beach:
                beach = 1.0 - smoothstep(1.9, 5.9, p[1])
                rx, rz = rot2(p[0], p[2], 0.61)
                dx_, dz_ = rx * 0.57, rz * 2.29
                e1528 = c.noise(dx_ * 0.077, dz_ * 0.077)
                dune = math.sin(dz_ + 4.07 * e1399 + e1528 * 6.42)
                e1536 = c.noise(p[0] * 7.25, p[2] * 7.25)
                close = 1.0 - smoothstep(0.08, 0.41, fp)
                grain4 = (0.28 * (e1536 - 0.5) - 0.33 * smoothstep(0.83, 0.97, e1536)) * close
                line1 = 0.16 * smoothstep(0.66, 0.81, e1395)
                c23 = scale3(c23, 1.0 + beach * (((0.064 * dune + grain4) + 0.14 * (e1399 - 0.5)) - line1) * (1.0 - smoothstep(430.0, 740.0, dist)))
                c23 = add3(c23, scale3((0.004, 0.012, 0.02), beach * tide))
            need_e1624 = (not optimized) or (flats > 0.0 and fp < 0.8) or (sc_val[1] > 0.0 and lot_mask > 0.0)
            e1619 = 0.0
            e1624 = 0.0
            if (not optimized) or need_e1619 or need_e1624:
                rx, rz = rot2(p[0], p[2], 0.417)
                if not optimized:
                    e1612 = c.noise(rx * 0.064 + e1283, rz * 0.48 + e1283)
                    e1619 = c.noise(rx * 0.109 + e1399 * 0.24, rz * 0.109 + e1399 * 0.24)
                    e1624 = c.noise(rx * 0.61, rz * 1.31)
                    fw = smoothstep(0.43, 0.8, 0.41 * e1102 + 0.35 * e1619 + 0.24 * e1399)
                    turf = mix3((0.041, 0.088, 0.034), (0.252, 0.2, 0.091), fw)
                    c23 = mix3(c23, turf, 0.42 * flats * (1.0 - 0.72 * grove))
                    c23 = scale3(c23, 1.0 + flats * (0.34 * (e1619 - 0.5) + 0.23 * (e1612 - 0.5) * (1.0 - smoothstep(0.6, 2.2, fp)) + 0.24 * (e1624 - 0.5) * (1.0 - smoothstep(0.18, 0.8, fp))))
                else:
                    if need_e1619:
                        e1619 = c.noise(rx * 0.109 + e1399 * 0.24, rz * 0.109 + e1399 * 0.24)
                    if need_e1624:
                        e1624 = c.noise(rx * 0.61, rz * 1.31)
                    if flats > 0.0:
                        fw = smoothstep(0.43, 0.8, 0.41 * e1102 + 0.35 * e1619 + 0.24 * e1399)
                        turf = mix3((0.041, 0.088, 0.034), (0.252, 0.2, 0.091), fw)
                        c23 = mix3(c23, turf, 0.42 * flats * (1.0 - 0.72 * grove))
                        dm = 0.34 * (e1619 - 0.5)
                        if fp < 2.2:
                            e1612 = c.noise(rx * 0.064 + e1283, rz * 0.48 + e1283)
                            dm += 0.23 * (e1612 - 0.5) * (1.0 - smoothstep(0.6, 2.2, fp))
                        if fp < 0.8:
                            dm += 0.24 * (e1624 - 0.5) * (1.0 - smoothstep(0.18, 0.8, fp))
                        c23 = scale3(c23, 1.0 + flats * dm)
            c23 = neighbourhood_py(c23, p, c, optimized)
            if (not optimized) or (sc_val[2] > 0.0 and lot_mask > 0.0):
                c23 = mix3(c23, scale3((0.029, 0.086, 0.024), 0.66 + 0.72 * e1619), sc_val[2] * lot_mask * 0.93)
            if (not optimized and sc_val[1] > 0.0) or (optimized and sc_val[1] > 0.0 and lot_mask > 0.0):
                sx, sz = p[0] / 3.6, p[2] / 3.6
                jx = abs((sx - math.floor(sx)) - 0.5) * 3.6
                jz = abs((sz - math.floor(sz)) - 0.5) * 3.6
                cut2 = (1.0 - smoothstep(0.009, 0.024 + fp * 0.45, min(jx, jz))) * (1.0 - smoothstep(0.05, 0.47, fp))
                e1753 = c.noise(math.floor(sx + 0.5), math.floor(sz + 0.5))
                cement = scale3((0.272, 0.264, 0.244), (0.73 + 0.18 * e1753 + 0.32 * e1624) - 0.29 * cut2)
                c23 = mix3(c23, cement, sc_val[1] * lot_mask)
            if city_hit:
                c23 = scale3((0.29, 0.28, 0.26), slab_finish_py((p[0], p[2]), fp, c))
            c23 = scale3(c23, sc_val[0])
            c23 = resort_sand_py(c23, p, n27, c)
    # Runway pre-sample check outside airport
    if not optimized:
        _ = c.noise(p[0] * 0.84, p[2] * 0.84)
    # 2170..3290 hills blend check
    hills_blend = smoothstep(3290.0, 5180.0, dist)
    if (dist > 2170.0 if not optimized else dist > 3290.0):
        h_rgb = ridge_hills_rock_py(p, n_in, (1484.0, 209.0, -2975.0), fp, city_hit, c, optimized)
        c23 = mix3(c23, h_rgb, hills_blend)
    return c23, n27, vis3


def max_diff(a, b) -> float:
    return max(abs(x - y) for x, y in zip(a, b))


def run_all() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    pins = json.loads((R2_DIR / "pins.json").read_text())

    # Step 1: Verify F pins, passthrough libs, purity, diffs, mslcheck, and callgraph audit
    msl_results: dict[str, str] = {}
    diff_stats: dict[str, dict[str, int | str]] = {}
    for lib in ("hardware", "night", "nocturnal"):
        src = (R2_DIR / f"{lib}.metal").read_text()
        assert sha256(src.encode()) == pins["libs"][lib]["F"], f"Pin mismatch on {lib}"
        assert transform(src, lib) == src, f"Non-target lib {lib} was modified!"

    for lib in ("daylight", "clear_dusk"):
        src = (R2_DIR / f"{lib}.metal").read_text()
        assert sha256(src.encode()) == pins["libs"][lib]["F"], f"Pin mismatch on {lib}"
        out = transform(src, lib)
        assert out == transform(src, lib), f"Non-deterministic transform on {lib}"
        assert out != src

        # Audit callgraph & derivatives
        cg = audit_a4_callgraph(out)

        # Write diff
        diff_lines = list(
            difflib.unified_diff(
                src.splitlines(True),
                out.splitlines(True),
                fromfile=f"F/{lib}.metal",
                tofile=f"A4/{lib}.metal",
            )
        )
        (A4_DIR / f"{lib}.diff").write_text("".join(diff_lines))

        # Compile with mslcheck in job-local tmp
        tmp_metal = TMP_DIR / f"{lib}.metal"
        tmp_metal.write_text(out)
        env = os.environ.copy()
        env["TMPDIR"] = str(TMP_DIR)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        res = subprocess.run([str(MSLCHECK), str(tmp_metal)], capture_output=True, text=True, env=env, check=True)
        line = res.stdout.strip()
        assert "compile ok 53 entry points" in line, f"mslcheck failed on {lib}: {res.stdout} {res.stderr}"
        msl_results[lib] = line
        diff_stats[lib] = {
            "base_sha": sha256(src.encode()),
            "out_sha": sha256(out.encode()),
            "added_lines": sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++")),
            "removed_lines": sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---")),
            "callgraph": cg,
        }

    # Step 2: Structural & Anchor Negative Controls (must all raise ValueError)
    day_src = (R2_DIR / "daylight.metal").read_text()
    dusk_src = (R2_DIR / "clear_dusk.metal").read_text()
    structural_negatives = [
        ("missing_F_header", day_src.replace("// duo219 F1 on", "// plain A"), "daylight"),
        ("at_night_true", day_src.replace("bool at_night(\n    constant Globals& g\n) {\n    return false;\n}", "bool at_night(\n    constant Globals& g\n) {\n    return true;\n}"), "daylight"),
        ("no_direct_sun_true", day_src.replace("bool no_direct_sun(\n    constant Globals& g\n) {\n    return false;\n}", "bool no_direct_sun(\n    constant Globals& g\n) {\n    return true;\n}"), "daylight"),
        ("period_has_dynamic", day_src.replace("bool period_has(\n    uint bit,\n    constant Globals& g\n) {\n    return false;\n}", "bool period_has(\n    uint bit,\n    constant Globals& g\n) {\n    return bit != 0u;\n}"), "daylight"),
        ("terrain_fs_part_mutated", day_src.replace("f_4.part = 0.0;", "f_4.part = 1.0;"), "daylight"),
        ("wrong_lib_constants", dusk_src, "daylight"),
        ("wrong_lib_constants_rev", day_src, "clear_dusk"),
        ("city_floor_grid_changed", day_src.replace("/ metal::float2(64.0);", "/ metal::float2(32.0);"), "daylight"),
        ("city_floor_bbox_changed", day_src.replace("p_58.x < 512.0", "p_58.x < 400.0"), "daylight"),
        ("rock_face_threshold_changed", day_src.replace("smoothstep(540.0, 1600.0", "smoothstep(200.0, 1600.0"), "daylight"),
        ("already_transformed", transform(day_src, "daylight"), "daylight"),
        ("hills_blend_threshold_changed", day_src.replace("smoothstep(3290.0, 5180.0", "smoothstep(2170.0, 5180.0"), "daylight"),
    ]
    for label, bad_src, bad_lib in structural_negatives:
        try:
            transform(bad_src, bad_lib)
        except ValueError:
            continue
        raise AssertionError(f"Structural negative {label} was NOT rejected!")

    # Step 3: Exhaustive Numeric Equivalence + Texture Sample Accounting
    hills_cases = [
        ("oldtown_city_floor", (1500.0, 28.0, -2950.0), (0.0, 1.0, 0.0), (1484.0, 209.0, -2975.0), 0.5, True),
        ("far_flat_grass", (5200.0, 180.0, -3400.0), (0.02, 0.999, 0.02), (1484.0, 209.0, -2975.0), 4.0, False),
        ("far_steep_cliff", (7500.0, 620.0, -3500.0), (0.7, 0.4, 0.59), (1484.0, 209.0, -2975.0), 8.0, False),
        ("near_steep_cliff", (3800.0, 420.0, -3100.0), (0.7, 0.4, 0.59), (1484.0, 209.0, -2975.0), 1.5, False),
        ("mid_slope_mix", (6000.0, 500.0, -3200.0), (0.3, 0.72, 0.62), (1484.0, 209.0, -2975.0), 6.5, False),
        ("partial_snow_peak", (9200.0, 1540.0, -4100.0), (0.35, 0.85, 0.39), (1484.0, 209.0, -2975.0), 10.0, False),
        ("full_snow_peak", (10500.0, 1920.0, -4500.0), (0.45, 0.75, 0.48), (1484.0, 209.0, -2975.0), 12.0, False),
        ("resort_sand_coast", (-200.0, 2.5, -1800.0), (0.0, 0.995, 0.09), (1484.0, 209.0, -2975.0), 2.5, False),
    ]
    hills_report = []
    for name, p, n, cam, fp, ch in hills_cases:
        c0, c1 = Counter(), Counter()
        r0 = ridge_hills_rock_py(p, norm3(n), cam, fp, ch, c0, False)
        r1 = ridge_hills_rock_py(p, norm3(n), cam, fp, ch, c1, True)
        err = max_diff(r0, r1)
        assert err < 1e-12, f"hills mismatch on {name}: err={err}"
        hills_report.append((name, c0.taps, c1.taps, err))

    terrain_cases = [
        ("oldtown_city_floor_near", (1620.0, 22.0, -2980.0), (0.0, 1.0, 0.0), 320.0, 0.3, 0.35, True, (0.72, 0.6, 0.4)),
        ("oldtown_city_floor_mid", (2200.0, 35.0, -3100.0), (0.05, 0.99, 0.08), 1100.0, 1.2, 0.5, True, (0.85, 0.2, 0.0)),
        ("oldtown_city_floor_2600m", (3900.0, 48.0, -3200.0), (0.03, 0.998, 0.04), 2600.0, 2.8, 0.1, True, (1.0, 0.0, 0.0)),
        ("alpine_city_floor_800m", (2000.0, 800.0, -3000.0), (0.6, 0.55, 0.58), 1500.0, 1.8, 0.2, True, (0.9, 0.0, 0.0)),
        ("nora_park_flat_noncity", (2390.0, 18.0, -3220.0), (0.0, 1.0, 0.0), 900.0, 0.9, 0.15, False, (0.95, 0.0, 0.5)),
        ("oldtown_lawn_lot_noncity", (1850.0, 12.0, -2900.0), (0.01, 0.999, 0.02), 650.0, 0.6, 0.25, False, (0.8, 0.7, 0.8)),
        ("east_hill_steep_2600m", (4800.0, 340.0, -3300.0), (0.65, 0.48, 0.59), 2600.0, 2.9, 0.4, False, (1.0, 0.0, 0.0)),
        ("east_hill_blend_4200m", (5800.0, 520.0, -3400.0), (0.5, 0.7, 0.51), 4200.0, 4.5, 0.3, False, (1.0, 0.0, 0.0)),
        ("coast_beach_tide", (350.0, 1.6, -2200.0), (0.02, 0.999, 0.01), 420.0, 0.3, 0.0, False, (1.0, 0.0, 0.0)),
        ("resort_sand_beach", (-100.0, 3.2, -1900.0), (0.01, 0.998, 0.02), 500.0, 0.5, 0.0, False, (1.0, 0.0, 0.0)),
        ("high_lake_west", (-6700.0, 740.0, 4350.0), (0.1, 0.98, 0.12), 1800.0, 2.0, 0.1, False, (1.0, 0.0, 0.0)),
        ("alpine_snow_peak", (7200.0, 1520.0, -4000.0), (0.4, 0.8, 0.44), 3100.0, 3.2, 0.0, False, (1.0, 0.0, 0.0)),
    ]
    terrain_report = []
    for name, p, n, dist, fp, pw, ch, scv in terrain_cases:
        c0, c1 = Counter(), Counter()
        r0, n0, v0 = terrain_core_py(p, n, dist, fp, pw, ch, scv, c0, False)
        r1, n1, v1 = terrain_core_py(p, n, dist, fp, pw, ch, scv, c1, True)
        err = max(max_diff(r0, r1), max_diff(n0, n1), abs(v0 - v1))
        assert err < 1e-12, f"terrain mismatch on {name}: err={err}"
        terrain_report.append((name, c0.taps, c1.taps, err))

    sun_dir = norm3((0.42, 0.58, -0.69))
    tr_cases = [
        ("sea_hit", (1200.0, 40.0, -2800.0), norm3((0.6, -0.1, 0.2)), 450.0, "sea", 0.0),
        ("boundary_02", (2100.0, 20.0, -2400.0), norm3((0.5, -0.05, 0.1)), 200.0, "boundary_02", 0.0),
        ("urban_core_day", (1800.0, 80.0, -2700.0), norm3((0.6, -0.1, 0.4)), 500.0, "urban_core", 0.2),
        ("urban_core_dusk", (1800.0, 80.0, -2700.0), norm3((0.6, -0.1, 0.4)), 500.0, "urban_core", 0.0),
        ("urban_fringe", (3450.0, 80.0, -2600.0), norm3((0.6, -0.05, 0.3)), 400.0, "urban_fringe", 0.15),
        ("mountain_slope", (4200.0, 120.0, -3100.0), norm3((0.8, 0.2, 0.1)), 1500.0, "mountain", 0.1),
        ("partial_snow_refl", (5200.0, 300.0, -3500.0), norm3((0.8, 0.3, -0.1)), 2800.0, "partial_snow", 0.0),
        ("high_snow_refl", (6200.0, 300.0, -3800.0), norm3((0.85, 0.35, -0.1)), 4200.0, "high_snow", 0.0),
    ]
    tr_report = []
    for name, p19, r2, hi, mode, clim in tr_cases:
        c0, c1 = Counter(), Counter()
        rgb0, w0 = terrain_return_py(p19, r2, hi, mode, clim, sun_dir, c0, False)
        rgb1, w1 = terrain_return_py(p19, r2, hi, mode, clim, sun_dir, c1, True)
        err = max(max_diff(rgb0, rgb1), abs(w0 - w1))
        assert err < 1e-12, f"terrainReturn mismatch on {name}: err={err}"
        tr_report.append((name, c0.taps, c1.taps, err))

    # Step 4: Semantic Counterexamples (proving illegal shortcuts DO break output!)
    counterexamples = {}
    # CE1: Bypassing city_floor at y=800 without p.y<=540 guard loses rock_face normal perturbation
    _, n_exact, _ = terrain_core_py((2000.0, 800.0, -3000.0), (0.6, 0.55, 0.58), 1500.0, 1.8, 0.2, True, (0.9, 0.0, 0.0), Counter(), False)
    n_unguarded = norm3((0.6, 0.55, 0.58))
    ce1_err = max_diff(n_exact, n_unguarded)
    assert ce1_err > 1e-3, f"CE1 failed to detect unguarded rock_face normal drift: {ce1_err}"
    counterexamples["CE1_unguarded_city_floor_y800_normal_drift"] = ce1_err

    # CE2: Dropping paint.w shadow term in city_floor fast-path breaks vis_3
    _, _, v_exact = terrain_core_py((1620.0, 22.0, -2980.0), (0.0, 1.0, 0.0), 320.0, 0.3, 0.35, True, (0.72, 0.6, 0.4), Counter(), True)
    ce2_err = abs(v_exact - 0.85)
    assert ce2_err > 0.25, "CE2 failed to detect dropped paint.w shadow"
    counterexamples["CE2_dropped_paint_w_shadow_delta"] = ce2_err

    # CE3: Dropping street_contact.x in city_floor fast-path breaks contact AO luminance
    r_exact, _, _ = terrain_core_py((1620.0, 22.0, -2980.0), (0.0, 1.0, 0.0), 320.0, 0.3, 0.35, True, (0.72, 0.6, 0.4), Counter(), True)
    r_no_ao, _, _ = terrain_core_py((1620.0, 22.0, -2980.0), (0.0, 1.0, 0.0), 320.0, 0.3, 0.35, True, (1.0, 0.6, 0.4), Counter(), True)
    ce3_err = max_diff(r_exact, r_no_ao)
    assert ce3_err > 0.05, "CE3 failed to detect dropped street_contact AO"
    counterexamples["CE3_dropped_street_contact_ao_delta"] = ce3_err

    # CE4: Pushing hills crossfade guard to >5180 instead of >3290 drops 3290..5180 blend
    r_blend, _, _ = terrain_core_py((5800.0, 520.0, -3400.0), (0.5, 0.7, 0.51), 4200.0, 4.5, 0.3, False, (1.0, 0.0, 0.0), Counter(), True)
    # Without hills blend at 4200m:
    r_noblend, _, _ = terrain_core_py((5800.0, 520.0, -3400.0), (0.5, 0.7, 0.51), 3290.0, 4.5, 0.3, False, (1.0, 0.0, 0.0), Counter(), True)
    ce4_err = max_diff(r_blend, r_noblend)
    assert ce4_err > 1e-3, "CE4 failed to detect missing 3290..5180 crossfade"
    counterexamples["CE4_skipped_3290_5180_crossfade_delta"] = ce4_err

    # CE5: Skipping 4-tap bed() gradient in terrainReturn urban_core (assuming flat n=(0,1,0)) breaks sloped sun_2 shading
    rgb_sloped, _ = terrain_return_py((1800.0, 80.0, -2700.0), norm3((0.6, -0.1, 0.4)), 500.0, "urban_core", 0.0, sun_dir, Counter(), True)
    # Compute flat-normal approximation directly
    h4 = add3((1800.0, 80.0, -2700.0), scale3(norm3((0.6, -0.1, 0.4)), 500.0))
    cf = Counter()
    blk = cf.noise(h4[0] * 0.013, h4[2] * 0.013) + 0.38 * cf.noise(h4[0] * 0.09, h4[2] * 0.09)
    pav = mix3((0.071, 0.117, 0.104), (0.262, 0.269, 0.271), smoothstep(0.24, 0.66, blk))
    flat_sun = sat(dot3((0.0, 1.0, 0.0), sun_dir))
    flat_shade = scale3(pav, 0.31 + 0.61 * flat_sun)
    haze4 = math.exp(-500.0 * 0.000092)
    rgb_flat = mix3((0.399, 0.528, 0.682), flat_shade, haze4)
    ce5_err = max_diff(rgb_sloped, rgb_flat)
    assert ce5_err > 1e-3, "CE5 failed to detect flat-normal urban terrainReturn drift"
    counterexamples["CE5_flat_normal_urban_terrainReturn_delta"] = ce5_err

    # CE6: Audit rejects injected implicit-LOD sample or non-uniform derivative
    out_day = transform(day_src, "daylight")
    for bad_mut_name, bad_mut in [
        ("implicit_lod_in_a4_crags", out_day.replace("inline metal::float3 a4_crags(", "inline metal::float3 a4_crags_bad() { return noise_tex.sample(repeat_samp, metal::float2(0.0)).xyz; }\ninline metal::float3 a4_crags(").replace("float _e29 = noise(", "float _e29 = noise_tex.sample(repeat_samp, metal::float2(0.0)).x; float _e29b = noise(")),
        ("fwidth_in_a4_crags", out_day.replace("float fine = 1.0;", "float fine = metal::fwidth(foot);")),
    ]:
        try:
            audit_a4_callgraph(bad_mut)
        except AssertionError:
            continue
        raise AssertionError(f"Audit failed to reject {bad_mut_name}")

    summary = {
        "mslcheck": msl_results,
        "diff_stats": diff_stats,
        "structural_negatives_passed": len(structural_negatives),
        "hills_equivalence": hills_report,
        "terrain_equivalence": terrain_report,
        "terrain_return_equivalence": tr_report,
        "semantic_counterexamples": counterexamples,
        "audit_negatives_passed": 2,
    }
    (TMP_DIR / "test_summary.json").write_text(json.dumps(summary, indent=2))
    print("ALL A4 CHECKS PASSED!")
    print("mslcheck:", msl_results)
    print(f"structural negatives: {len(structural_negatives)}/{len(structural_negatives)}")
    print("hills taps (F -> A4):", [(n, t0, t1) for n, t0, t1, _ in hills_report])
    print("terrain taps (F -> A4):", [(n, t0, t1) for n, t0, t1, _ in terrain_report])
    print("terrainReturn taps (F -> A4):", [(n, t0, t1) for n, t0, t1, _ in tr_report])
    print("semantic counterexamples:", {k: round(v, 5) for k, v in counterexamples.items()})


if __name__ == "__main__":
    run_all()
