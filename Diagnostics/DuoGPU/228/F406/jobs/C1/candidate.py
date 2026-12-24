"""Duo 228 F406 · C1: Main-view fragment intra-thread read reuse & dead-read elimination.

Pure transform(src: str, lib: str) -> str starting from R2 F (daylight, clear_dusk).
Other libraries are returned verbatim.
Preserves full float precision, all derivatives, all RT hardware queries and traversal order,
all constants/climate folds, and dynamic-world per-frame evaluation (strictly intra-thread only).
"""

from __future__ import annotations

import re

C1_TAG = "// duo228 C1 on"
F_TAG = "// duo219 F1 on"
TARGET_LIBS = frozenset(("daylight", "clear_dusk"))


def _demand(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(f"C1 anchor/invariant check failed: {msg}")


def _extract_fn(src: str, header_prefix: str) -> str:
    idx = src.find(header_prefix)
    _demand(idx >= 0, f"missing function header: {header_prefix}")
    _demand(src.find(header_prefix, idx + 1) < 0, f"duplicate function header: {header_prefix}")
    brace = src.find("{", idx)
    _demand(brace >= 0, f"missing opening brace for: {header_prefix}")
    depth = 0
    for i in range(brace, len(src)):
        c = src[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[idx : i + 1]
    raise ValueError(f"unbalanced braces in function: {header_prefix}")


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    _demand(n == 1, f"{label}: expected 1 match, found {n}")
    return text.replace(old, new, 1)


def _patch_bed(fn: str) -> str:
    """E1: Branchless elimination of the unconditionally dead 4th height_tex.read."""
    old = (
        "    metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);\n"
        "    float a_11 = _e25.x;\n"
        "    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);\n"
        "    float b_3 = _e33.x;\n"
        "    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);\n"
        "    float c_25 = _e41.x;\n"
        "    metal::float4 _e48 = height_tex.read(metal::uint2(m + metal::int2(1)), 0);\n"
        "    float e = _e48.x;\n"
        "    return ((d_6.x + d_6.y) > 1.0) ? ((e + ((c_25 - e) * (1.0 - d_6.x))) + ((b_3 - e) * (1.0 - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));"
    )
    new = (
        "    bool _c1_upper = (d_6.x + d_6.y) > 1.0;\n"
        "    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);\n"
        "    float b_3 = _e33.x;\n"
        "    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);\n"
        "    float c_25 = _e41.x;\n"
        "    metal::float4 _c1_corner4 = height_tex.read(metal::uint2(_c1_upper ? (m + metal::int2(1)) : m), 0);\n"
        "    float _c1_corner = _c1_corner4.x;\n"
        "    return _c1_upper ? ((_c1_corner + ((c_25 - _c1_corner) * (1.0 - d_6.x))) + ((b_3 - _c1_corner) * (1.0 - d_6.y))) : ((_c1_corner + ((b_3 - _c1_corner) * d_6.x)) + ((c_25 - _c1_corner) * d_6.y));"
    )
    return _replace_once(fn, old, new, "bed_dead_read")


def _patch_ground_radiance(fn: str) -> str:
    """E2a: Allow intra-thread reuse of bed(p.xz, height_tex) in ground_radiance (default off)."""
    _demand("float _e13 = sat(n_3.y);" in fn, "ground_radiance _e13 invariant")
    _demand(
        "lit = albedo * ((metal::max(fill_1, metal::float3(0.036)) * contact) + (diffuse * jet));" in fn,
        "ground_radiance linear albedo invariant",
    )
    _demand(
        "if (((_e24 > 0.0) && (_e13 > 0.58)) && (dist < 850.0)) {" in fn,
        "ground_radiance rain-sheen guard invariant",
    )
    fn = _replace_once(
        fn,
        "    constant Globals& g,\n"
        "    metal::texture2d<float, metal::access::sample> height_tex\n"
        ") {",
        "    constant Globals& g,\n"
        "    metal::texture2d<float, metal::access::sample> height_tex,\n"
        "    bool _c1_has_bed = false,\n"
        "    float _c1_bed_h = 0.0\n"
        ") {",
        "ground_radiance_sig",
    )
    fn = _replace_once(
        fn,
        "            float _e70 = bed(p_14.xz, height_tex);",
        "            float _e70 = _c1_has_bed ? _c1_bed_h : bed(p_14.xz, height_tex);",
        "ground_radiance_bed_reuse",
    )
    return fn


def _patch_land_radiance(fn: str) -> str:
    """E2b: Forward optional intra-thread bed cache into ground_radiance."""
    fn = _replace_once(
        fn,
        "    constant Globals& g,\n"
        "    metal::texture2d<float, metal::access::sample> height_tex\n"
        ") {\n"
        "    metal::float3 _e9 = ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex);",
        "    constant Globals& g,\n"
        "    metal::texture2d<float, metal::access::sample> height_tex,\n"
        "    bool _c1_has_bed = false,\n"
        "    float _c1_bed_h = 0.0\n"
        ") {\n"
        "    metal::float3 _e9 = ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex, _c1_has_bed, _c1_bed_h);",
        "land_radiance_bed_forward",
    )
    return fn


def _patch_building_eclipse(fn: str) -> str:
    """E2c: Add inline helper building_eclipse_c1 that exports thread-local bed(p_33.xz) when read."""
    _demand("float _e14 = bed(p_33.xz, height_tex);" in fn, "building_eclipse bed call")
    helper = fn.replace(
        "float building_eclipse(\n",
        "inline float building_eclipse_c1(\n",
        1,
    )
    helper = _replace_once(
        helper,
        "    constant _mslBufferSizes& _buffer_sizes\n) {",
        "    constant _mslBufferSizes& _buffer_sizes,\n"
        "    thread bool& _c1_has_bed,\n"
        "    thread float& _c1_bed_h\n) {",
        "building_eclipse_c1_sig",
    )
    helper = _replace_once(
        helper,
        "    float _e14 = bed(p_33.xz, height_tex);",
        "    float _e14 = bed(p_33.xz, height_tex);\n"
        "    _c1_bed_h = _e14;\n"
        "    _c1_has_bed = true;",
        "building_eclipse_c1_export",
    )
    return fn + "\n\n" + helper


def _patch_reef_hit(fn: str) -> str:
    """E6a: Skip dead/OOB material() read on RT miss and reuse _e15 on hit."""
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
    return _replace_once(fn, old, new, "reefHit_material_reuse")


def _patch_neighbourhood(fn: str) -> str:
    """E5a: Skip 3 dead noise() reads in neighbourhood when city == 0.0."""
    old = (
        "    float city = ((1.0 - metal::smoothstep(0.76, 1.08, metal::length(edge_4))) * metal::smoothstep(7.0, 17.0, p_38.y)) * (1.0 - metal::smoothstep(42.0, 78.0, p_38.y));\n"
        "    float _e53 = noise(p_38.xz * 0.011, noise_tex, repeat_samp);\n"
        "    float _e56 = noise((p_38.xz * 0.053) + metal::float2(_e53), noise_tex, repeat_samp);\n"
        "    metal::float2 _e59 = rotate(p_38.xz, 0.73);\n"
        "    float _e64 = noise(_e59 * metal::float2(0.11, 0.29), noise_tex, repeat_samp);\n"
        "    metal::float3 verge = metal::mix(metal::float3(0.032, 0.071, 0.026), metal::float3(0.25, 0.227, 0.104), metal::smoothstep(0.26, 0.83, (0.67 * _e56) + (0.33 * _e64)));\n"
        "    metal::float2 park = (p_38.xz - metal::float2(2390.0, -3220.0)) / metal::float2(205.0, 145.0);\n"
        "    float turfBlend = 1.0 - metal::smoothstep(0.99, 1.19, metal::length(park));\n"
        "    metal::float3 ground = metal::mix(c_18, verge, city * 0.61);"
    )
    new = (
        "    float city = ((1.0 - metal::smoothstep(0.76, 1.08, metal::length(edge_4))) * metal::smoothstep(7.0, 17.0, p_38.y)) * (1.0 - metal::smoothstep(42.0, 78.0, p_38.y));\n"
        "    metal::float2 park = (p_38.xz - metal::float2(2390.0, -3220.0)) / metal::float2(205.0, 145.0);\n"
        "    float turfBlend = 1.0 - metal::smoothstep(0.99, 1.19, metal::length(park));\n"
        "    metal::float3 ground = c_18;\n"
        "    if (city > 0.0) {\n"
        "        float _e53 = noise(p_38.xz * 0.011, noise_tex, repeat_samp);\n"
        "        float _e56 = noise((p_38.xz * 0.053) + metal::float2(_e53), noise_tex, repeat_samp);\n"
        "        metal::float2 _e59 = rotate(p_38.xz, 0.73);\n"
        "        float _e64 = noise(_e59 * metal::float2(0.11, 0.29), noise_tex, repeat_samp);\n"
        "        metal::float3 verge = metal::mix(metal::float3(0.032, 0.071, 0.026), metal::float3(0.25, 0.227, 0.104), metal::smoothstep(0.26, 0.83, (0.67 * _e56) + (0.33 * _e64)));\n"
        "        ground = metal::mix(c_18, verge, city * 0.61);\n"
        "    }"
    )
    return _replace_once(fn, old, new, "neighbourhood_dead_noise")


def _patch_district_road(fn: str) -> str:
    """E3d: Skip dead grain_1 noise when fp_4 >= 2.0 and dead road detail noises when near_1 <= 0.0."""
    fn = _replace_once(
        fn,
        "    float _e7 = noise(p_39.xz * 0.43, noise_tex, repeat_samp);\n"
        "    float grain_1 = metal::mix(_e7, 0.5, metal::smoothstep(0.6, 2.0, fp_4));",
        "    float _c1_gf = metal::smoothstep(0.6, 2.0, fp_4);\n"
        "    float grain_1 = (_c1_gf < 1.0) ? metal::mix(noise(p_39.xz * 0.43, noise_tex, repeat_samp), 0.5, _c1_gf) : 0.5;",
        "district_road_grain_dead",
    )
    fn = _replace_once(
        fn,
        "    float _e361 = noise((st * metal::float2(0.041, 0.76)) + metal::float2(0.26 * _e16), noise_tex, repeat_samp);\n"
        "    float _e370 = noise(metal::floor(st * metal::float2(0.054, 0.34)) + metal::float2(0.047), noise_tex, repeat_samp);\n"
        "    metal::float3 _e393 = color_4;\n"
        "    color_4 = _e393 * (slope_2 * ((((0.73 + (0.31 * _e16)) + (0.18 * grain_1)) - (0.18 * _e221)) + (near_1 * ((0.16 * (_e361 - 0.5)) + (0.19 * (_e370 - 0.5))))));",
        "    float _c1_road_near = 0.0;\n"
        "    if (near_1 > 0.0) {\n"
        "        float _e361 = noise((st * metal::float2(0.041, 0.76)) + metal::float2(0.26 * _e16), noise_tex, repeat_samp);\n"
        "        float _e370 = noise(metal::floor(st * metal::float2(0.054, 0.34)) + metal::float2(0.047), noise_tex, repeat_samp);\n"
        "        _c1_road_near = near_1 * ((0.16 * (_e361 - 0.5)) + (0.19 * (_e370 - 0.5)));\n"
        "    }\n"
        "    metal::float3 _e393 = color_4;\n"
        "    color_4 = _e393 * (slope_2 * ((((0.73 + (0.31 * _e16)) + (0.18 * grain_1)) - (0.18 * _e221)) + _c1_road_near));",
        "district_road_near_dead",
    )
    return fn


def _patch_facade_glass(fn: str) -> str:
    """E3b: Allow intra-thread reuse of window_sky() computed identically in district_paving."""
    _demand(
        "    metal::float4 _e8 = g.origin;\n"
        "    metal::float4 _e13 = g.eye;\n"
        "    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);\n"
        "    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);\n"
        "    bool _e18 = no_direct_sun(g);\n"
        "    metal::float4 _e21 = g.sun;\n"
        "    float _e24 = sat(metal::dot(n_11, _e21.xyz));\n"
        "    float exposure_2 = _e18 ? 0.0 : (light * _e24);\n"
        "    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);"
        in fn,
        "facade_glass window_sky expression invariant",
    )
    fn = _replace_once(
        fn,
        "    constant _mslBufferSizes& _buffer_sizes\n) {",
        "    constant _mslBufferSizes& _buffer_sizes,\n"
        "    bool _c1_has_sky = false,\n"
        "    metal::float3 _c1_sky = metal::float3(0.0)\n) {",
        "facade_glass_sig",
    )
    fn = _replace_once(
        fn,
        "    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);",
        "    metal::float3 _e28 = _c1_has_sky ? _c1_sky : window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);",
        "facade_glass_sky_reuse",
    )
    return fn


def _patch_district_paving(fn: str) -> str:
    """E3a/E3b/E3c: Intra-thread reuse of land_radiance & window_sky + dead glass/noise skips."""
    fn = _replace_once(
        fn,
        "    constant _mslBufferSizes& _buffer_sizes\n) {",
        "    constant _mslBufferSizes& _buffer_sizes,\n"
        "    bool _c1_has_bed = false,\n"
        "    float _c1_bed_h = 0.0\n) {",
        "district_paving_sig",
    )
    # k_6 == 48.0 dead grain noise when fp_6 >= 0.15
    fn = _replace_once(
        fn,
        "        float _e116 = noise(p_42.xz * 13.0, noise_tex, repeat_samp);\n"
        "        float grain_2 = metal::mix(_e116, 0.5, metal::smoothstep(0.026, 0.15, fp_6));",
        "        float _c1_g48 = metal::smoothstep(0.026, 0.15, fp_6);\n"
        "        float grain_2 = (_c1_g48 < 1.0) ? metal::mix(noise(p_42.xz * 13.0, noise_tex, repeat_samp), 0.5, _c1_g48) : 0.5;",
        "district_paving_k48_dead",
    )

    # k_6 in 1..5 && abs(n_12.y) < 0.58:
    # 1) Guard entire glass block on mask_1 > 0.0 (preserves exact inner g.sun.w / 0.24f line)
    # 2) Pass _e483 into facade_glass(..., true, _e483) to skip duplicate window_sky
    # 3) Reuse single land_radiance(float3(1.0), ..., _c1_has_bed, _c1_bed_h) for _e686 and _e690
    # 4) Guard lobby noise _e727 on lobby weight > 0.0
    start_anchor = "        float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0, fade_1);\n"
    end_anchor = "        float _e649 = w.y;\n"
    s_idx = fn.find(start_anchor)
    e_idx = fn.find(end_anchor)
    _demand(s_idx >= 0 and e_idx > s_idx, "district_paving glass block anchors")
    glass_block = fn[s_idx + len(start_anchor) : e_idx]
    _demand(
        "metal::float3 _e483 = window_sky(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);"
        in glass_block,
        "district_paving window_sky anchor",
    )
    glass_block_reused = _replace_once(
        glass_block,
        "metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);",
        "metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes, true, _e483);",
        "district_paving_facade_glass_sky_reuse",
    )
    indented_glass = "".join("    " + line for line in glass_block_reused.splitlines(True))
    wrapped_glass = (
        start_anchor
        + "        if (mask_1 > 0.0) {\n"
        + indented_glass
        + "        }\n"
        + end_anchor
    )
    fn = fn[:s_idx] + wrapped_glass + fn[e_idx + len(end_anchor) :]

    # Dual land_radiance reuse + dead lobby noise skip
    old_rad_lobby = (
        "        metal::float3 _e682 = c_19;\n"
        "        metal::float3 _e686 = land_radiance(_e682, p_42, n_12, d_11, light_1, 3.5, metal::float3(0.0), g, height_tex);\n"
        "        metal::float3 _e690 = land_radiance(frame, p_42, n_12, d_11, light_1, 3.5, metal::float3(0.0), g, height_tex);\n"
        "        metal::float3 _e691 = glass;\n"
        "        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0 - (0.26 * _e659))) * (1.0 - (0.22 * _e654));\n"
        "        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0) ? 0.19 : 0.44)) * (1.0 - (0.27 * _e366));\n"
        "        float _e727 = noise(metal::floor(cells_1) + metal::float2(0.91), noise_tex, repeat_samp);\n"
        "        float lobby = (((1.0 - metal::smoothstep(25.0, 38.0, p_42.y)) * mask_1) * near_2) * _e727;"
    )
    new_rad_lobby = (
        "        metal::float3 _e682 = c_19;\n"
        "        metal::float3 _c1_rad = land_radiance(metal::float3(1.0), p_42, n_12, d_11, light_1, 3.5, metal::float3(0.0), g, height_tex, _c1_has_bed, _c1_bed_h);\n"
        "        metal::float3 _e686 = _e682 * _c1_rad;\n"
        "        metal::float3 _e690 = frame * _c1_rad;\n"
        "        metal::float3 _e691 = glass;\n"
        "        metal::float3 surface_1 = ((mask_1 > 0.0) ? metal::mix(_e686, _e691, mask_1 * (1.0 - (0.26 * _e659))) : _e686) * (1.0 - (0.22 * _e654));\n"
        "        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0) ? 0.19 : 0.44)) * (1.0 - (0.27 * _e366));\n"
        "        float _c1_lw = ((1.0 - metal::smoothstep(25.0, 38.0, p_42.y)) * mask_1) * near_2;\n"
        "        float lobby = (_c1_lw > 0.0) ? (_c1_lw * noise(metal::floor(cells_1) + metal::float2(0.91), noise_tex, repeat_samp)) : 0.0;"
    )
    fn = _replace_once(fn, old_rad_lobby, new_rad_lobby, "district_paving_dual_rad_lobby")

    # k_6 in {9, 16, 30}: skip _e1073 for k_6 != 30 and _e1069 when near_2 <= 0.0
    old_k30 = (
        "                            float _e1060 = noise((p_42.xz * 0.44) + metal::float2(p_42.y * 0.24), noise_tex, repeat_samp);\n"
        "                            float _e1069 = noise((p_42.xz * 0.96) - metal::float2(p_42.y * 0.31), noise_tex, repeat_samp);\n"
        "                            float _e1073 = noise(p_42.xz * 0.061, noise_tex, repeat_samp);\n"
        "                            metal::float3 _e1082 = c_19;\n"
        "                            c_19 = _e1082 * ((0.53 + (0.63 * _e1060)) + ((0.28 * _e1069) * near_2));\n"
        "                            if (k_6 == 30.0) {\n"
        "                                metal::float3 _e1095 = c_19;\n"
        "                                c_19 = _e1095 * metal::mix(metal::float3(0.61, 0.72, 0.79), metal::float3(1.25, 1.0, 0.72), _e1073);"
    )
    new_k30 = (
        "                            float _e1060 = noise((p_42.xz * 0.44) + metal::float2(p_42.y * 0.24), noise_tex, repeat_samp);\n"
        "                            float _c1_n1069 = (near_2 > 0.0) ? ((0.28 * noise((p_42.xz * 0.96) - metal::float2(p_42.y * 0.31), noise_tex, repeat_samp)) * near_2) : 0.0;\n"
        "                            metal::float3 _e1082 = c_19;\n"
        "                            c_19 = _e1082 * ((0.53 + (0.63 * _e1060)) + _c1_n1069);\n"
        "                            if (k_6 == 30.0) {\n"
        "                                float _e1073 = noise(p_42.xz * 0.061, noise_tex, repeat_samp);\n"
        "                                metal::float3 _e1095 = c_19;\n"
        "                                c_19 = _e1095 * metal::mix(metal::float3(0.61, 0.72, 0.79), metal::float3(1.25, 1.0, 0.72), _e1073);"
    )
    fn = _replace_once(fn, old_k30, new_k30, "district_paving_k30_dead")
    return fn


def _patch_wall_finish(fn: str) -> str:
    """E4a: Skip dead high-frequency wall_finish noise() reads when fade_2 == 0 or clarity == 0."""
    old_wood = (
        "        float fade_2 = 1.0 - metal::smoothstep(0.17, 0.87, fp_7 / spacing_1);\n"
        "        float gap_4 = metal::smoothstep(0.405, 0.495, offset_3);\n"
        "        float bevel = 1.0 - metal::smoothstep(0.013, 0.061, metal::abs(offset_3 - 0.376));\n"
        "        float _e62 = noise(wood * metal::float2(45.0, 1.73), noise_tex, repeat_samp);\n"
        "        float fibre = _e62 - 0.5;\n"
        "        float _e72 = noise(metal::float2(metal::floor(row) * 7.1, wood.y * 0.2), noise_tex, repeat_samp);\n"
        "        float board = _e72 - 0.5;\n"
        "        float _e79 = noise(wood * metal::float2(0.94, 0.27), noise_tex, repeat_samp);\n"
        "        float wear = _e79 - 0.5;\n"
        "        return colour * ((1.0 + (0.094 * wear)) + (fade_2 * ((((0.15 * board) - (0.36 * gap_4)) + (0.124 * bevel)) + (0.13 * fibre))));"
    )
    new_wood = (
        "        float fade_2 = 1.0 - metal::smoothstep(0.17, 0.87, fp_7 / spacing_1);\n"
        "        float _e79 = noise(wood * metal::float2(0.94, 0.27), noise_tex, repeat_samp);\n"
        "        float wear = _e79 - 0.5;\n"
        "        if (fade_2 <= 0.0) {\n"
        "            return colour * (1.0 + (0.094 * wear));\n"
        "        }\n"
        "        float gap_4 = metal::smoothstep(0.405, 0.495, offset_3);\n"
        "        float bevel = 1.0 - metal::smoothstep(0.013, 0.061, metal::abs(offset_3 - 0.376));\n"
        "        float _e62 = noise(wood * metal::float2(45.0, 1.73), noise_tex, repeat_samp);\n"
        "        float fibre = _e62 - 0.5;\n"
        "        float _e72 = noise(metal::float2(metal::floor(row) * 7.1, wood.y * 0.2), noise_tex, repeat_samp);\n"
        "        float board = _e72 - 0.5;\n"
        "        return colour * ((1.0 + (0.094 * wear)) + (fade_2 * ((((0.15 * board) - (0.36 * gap_4)) + (0.124 * bevel)) + (0.13 * fibre))));"
    )
    fn = _replace_once(fn, old_wood, new_wood, "wall_finish_wood_dead")

    old_masonry = (
        "    float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp_7 / _e259);\n"
        "    float _e269 = curb_line(seam_1, (k_2 == 40.0) ? 0.008 : 0.019, fp_7);\n"
        "    float joint_2 = _e269 * clarity;\n"
        "    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);\n"
        "    float lime = (k_2 == 40.0) ? 0.44 : -0.39;\n"
        "    float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078), noise_tex, repeat_samp);\n"
        "    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n"
        "    float variation_2 = (1.0 + (((0.31 * (_e275 - 0.5)) + (0.084 * (_e290 - 0.5))) * clarity)) + (0.12 * (_e287 - 0.5));\n"
        "    return colour * (variation_2 + (lime * joint_2));"
    )
    new_masonry = (
        "    float clarity = 1.0 - metal::smoothstep(0.23, 0.98, fp_7 / _e259);\n"
        "    float _e287 = noise(metal::float2(horizontal * 1.31, q_18.y * 0.078), noise_tex, repeat_samp);\n"
        "    if (clarity <= 0.0) {\n"
        "        return colour * (1.0 + (0.12 * (_e287 - 0.5)));\n"
        "    }\n"
        "    float _e269 = curb_line(seam_1, (k_2 == 40.0) ? 0.008 : 0.019, fp_7);\n"
        "    float joint_2 = _e269 * clarity;\n"
        "    float _e275 = noise(metal::floor(cell_3) + metal::float2(0.23), noise_tex, repeat_samp);\n"
        "    float lime = (k_2 == 40.0) ? 0.44 : -0.39;\n"
        "    float _e290 = noise(q_18 * 11.0, noise_tex, repeat_samp);\n"
        "    float variation_2 = (1.0 + (((0.31 * (_e275 - 0.5)) + (0.084 * (_e290 - 0.5))) * clarity)) + (0.12 * (_e287 - 0.5));\n"
        "    return colour * (variation_2 + (lime * joint_2));"
    )
    fn = _replace_once(fn, old_masonry, new_masonry, "wall_finish_masonry_dead")
    return fn


def _patch_kovik_surface(fn: str) -> str:
    """E4b + E2d: Forward optional bed cache and skip dead kovik_surface noise reads."""
    _demand(
        "    float blur_1 = metal::smoothstep(0.49, 2.44, fp_9);\n"
        "    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);"
        in fn,
        "kovik_surface blur_1/mask_3 invariant",
    )
    fn = _replace_once(
        fn,
        "    constant _mslBufferSizes& _buffer_sizes\n) {",
        "    constant _mslBufferSizes& _buffer_sizes,\n"
        "    bool _c1_has_bed = false,\n"
        "    float _c1_bed_h = 0.0\n) {",
        "kovik_surface_sig",
    )
    old_k60 = (
        "        float detail_1 = 1.0 - metal::smoothstep(0.07, 0.38, fp_9);\n"
        "        float _e45 = noise(metal::floor(metal::float2(u_9 * 2.9, p_45.y * 4.6)), noise_tex, repeat_samp);\n"
        "        float tile_3 = metal::mix(1.0, ((0.88 + (0.23 * _e45)) - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam_2)))) + (0.1 * metal::smoothstep(0.3, 0.5, rib_1)), detail_1);\n"
        "        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);"
    )
    new_k60 = (
        "        float detail_1 = 1.0 - metal::smoothstep(0.07, 0.38, fp_9);\n"
        "        float tile_3 = 1.0;\n"
        "        if (detail_1 > 0.0) {\n"
        "            float _e45 = noise(metal::floor(metal::float2(u_9 * 2.9, p_45.y * 4.6)), noise_tex, repeat_samp);\n"
        "            tile_3 = metal::mix(1.0, ((0.88 + (0.23 * _e45)) - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam_2)))) + (0.1 * metal::smoothstep(0.3, 0.5, rib_1)), detail_1);\n"
        "        }\n"
        "        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex, _c1_has_bed, _c1_bed_h);"
    )
    fn = _replace_once(fn, old_k60, new_k60, "kovik_k60_dead")

    old_tail = (
        "    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);\n"
        "    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021), noise_tex, repeat_samp);\n"
        "    float cell_5 = metal::mix(_e257, 0.5, blur_1);\n"
        "    metal::float4 _e262 = g.sun;\n"
        "    float _e265 = sat(metal::dot(n_15, _e262.xyz));\n"
        "    bool _e268 = no_direct_sun(g);\n"
        "    float facing = _e268 ? 0.0 : (_e265 * sun_3);\n"
        "    metal::float3 aperture = (metal::float3(0.02, 0.044, 0.066) * (0.56 + cell_5)) * (1.0 + (facing * 0.35));\n"
        "    metal::float3 sash = frames * (0.135 + (0.68 * facing));\n"
        "    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);"
    )
    new_tail = (
        "    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex, _c1_has_bed, _c1_bed_h);\n"
        "    if (mask_3 <= 0.0) {\n"
        "        return _e250;\n"
        "    }\n"
        "    float cell_5 = (blur_1 < 1.0) ? metal::mix(noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021), noise_tex, repeat_samp), 0.5, blur_1) : 0.5;\n"
        "    metal::float4 _e262 = g.sun;\n"
        "    float _e265 = sat(metal::dot(n_15, _e262.xyz));\n"
        "    bool _e268 = no_direct_sun(g);\n"
        "    float facing = _e268 ? 0.0 : (_e265 * sun_3);\n"
        "    metal::float3 aperture = (metal::float3(0.02, 0.044, 0.066) * (0.56 + cell_5)) * (1.0 + (facing * 0.35));\n"
        "    metal::float3 sash = frames * (0.135 + (0.68 * facing));\n"
        "    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);"
    )
    fn = _replace_once(fn, old_tail, new_tail, "kovik_window_dead")
    return fn


def _patch_crags(fn: str) -> str:
    """E5b: Skip 2 dead fine-detail noise reads in crags() when foot >= 6.0."""
    old = (
        "    float _e82 = noise3_(p_51 * metal::float3(0.67, 0.88, 0.59), noise_tex, repeat_samp);\n"
        "    float cut_1 = metal::smoothstep(0.014, 0.108, gully);\n"
        "    float stone_2 = ((0.72 + (0.34 * cut_1)) + (0.63 * (_e76 - 0.5))) + (0.5 * (fold_2 - 0.21));\n"
        "    float _e110 = noise(metal::float2(0.096 * q_21.x, (0.37 * q_21.y) + (1.18 * _e76)), noise_tex, repeat_samp);\n"
        "    float fine = 1.0 + ((1.0 - metal::smoothstep(0.7, 6.0, foot)) * ((0.59 * (_e110 - 0.5)) + (0.34 * (_e82 - 0.5))));"
    )
    new = (
        "    float cut_1 = metal::smoothstep(0.014, 0.108, gully);\n"
        "    float stone_2 = ((0.72 + (0.34 * cut_1)) + (0.63 * (_e76 - 0.5))) + (0.5 * (fold_2 - 0.21));\n"
        "    float _c1_fw = 1.0 - metal::smoothstep(0.7, 6.0, foot);\n"
        "    float fine = 1.0;\n"
        "    if (_c1_fw > 0.0) {\n"
        "        float _e82 = noise3_(p_51 * metal::float3(0.67, 0.88, 0.59), noise_tex, repeat_samp);\n"
        "        float _e110 = noise(metal::float2(0.096 * q_21.x, (0.37 * q_21.y) + (1.18 * _e76)), noise_tex, repeat_samp);\n"
        "        fine = 1.0 + (_c1_fw * ((0.59 * (_e110 - 0.5)) + (0.34 * (_e82 - 0.5))));\n"
        "    }"
    )
    return _replace_once(fn, old, new, "crags_fine_dead")


def _patch_f1_forward(fn: str) -> str:
    """E2e: Forward intra-thread bed(p_72.xz) cache to land_radiance/kovik_surface/district_paving."""
    fn = _replace_once(
        fn,
        "    constant _mslBufferSizes& _buffer_sizes\n) {",
        "    constant _mslBufferSizes& _buffer_sizes,\n"
        "    bool _c1_has_bed = false,\n"
        "    float _c1_bed_h = 0.0\n) {",
        "f1_forward_sig",
    )
    fn = _replace_once(
        fn,
        "            metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);",
        "            metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex, _c1_has_bed, _c1_bed_h);",
        "f1_forward_33_35_bed",
    )
    fn = _replace_once(
        fn,
        "            metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);",
        "            metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex, _c1_has_bed, _c1_bed_h);",
        "f1_forward_wall_bed",
    )
    fn = _replace_once(
        fn,
        "            metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);",
        "            metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes, _c1_has_bed, _c1_bed_h);",
        "f1_forward_kovik_bed",
    )
    fn = _replace_once(
        fn,
        "    metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);",
        "    metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes, _c1_has_bed, _c1_bed_h);",
        "f1_forward_paving_bed",
    )
    return fn


def _patch_f1_landscape(fn: str) -> str:
    """E2f + E5c: Reuse bed(p_72.xz) from building_eclipse & skip dead fbm/sun_visibility on unlit 47/49/51/52/53."""
    _demand(
        not re.search(r"\bp_72(?:\.\w+)?\s*(?:=(?!=)|[-+*/%&^|]=|\+\+|--)", fn.split("metal::float3 p_72 =", 1)[1]),
        "f1_landscape p_72 immutability",
    )
    fn = _replace_once(
        fn,
        "    float contact_1 = 1.0;\n",
        "    float contact_1 = 1.0;\n"
        "    bool _c1_has_bed = false;\n"
        "    float _c1_bed_h = 0.0;\n",
        "f1_landscape_bed_decl",
    )
    fn = _replace_once(
        fn,
        "            float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);",
        "            float _e213 = building_eclipse_c1(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes, _c1_has_bed, _c1_bed_h);",
        "f1_landscape_eclipse_cache",
    )
    old_light = (
        "    c_23 = s_22.paint.xyz;\n"
        "    float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);\n"
        "    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);\n"
        "    float light_5 = _e90 ? 1.0 : ((0.9 + (0.1 * _e226)) * _e231);"
    )
    new_light = (
        "    c_23 = s_22.paint.xyz;\n"
        "    bool _c1_unlit_f1 = (s_22.part == 3.5) && (((((s_22.paint.w == 51.0) || (s_22.paint.w == 52.0)) || (s_22.paint.w == 47.0)) || (s_22.paint.w == 53.0)) || (s_22.paint.w == 49.0));\n"
        "    float light_5 = 1.0;\n"
        "    if (!(_e90) && !(_c1_unlit_f1)) {\n"
        "        float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);\n"
        "        float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);\n"
        "        light_5 = (0.9 + (0.1 * _e226)) * _e231;\n"
        "    }"
    )
    fn = _replace_once(fn, old_light, new_light, "f1_landscape_dead_light5")
    fn = _replace_once(
        fn,
        "const F1Surface valueF1 = f1_forward(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);",
        "const F1Surface valueF1 = f1_forward(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes, _c1_has_bed, _c1_bed_h);",
        "f1_landscape_forward_bed",
    )
    fn = _replace_once(
        fn,
        "    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);",
        "    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex, _c1_has_bed, _c1_bed_h);",
        "f1_landscape_tail_bed",
    )
    return fn


def _patch_landscape(fn: str) -> str:
    """E2g + E5d: Reuse bed(p_72.xz) from building_eclipse + skip dead terrain fbm/crags/noise reads."""
    _demand(
        not re.search(r"\bp_72(?:\.\w+)?\s*(?:=(?!=)|[-+*/%&^|]=|\+\+|--)", fn.split("metal::float3 p_72 =", 1)[1]),
        "landscape p_72 immutability",
    )
    fn = _replace_once(
        fn,
        "    float contact_1 = 1.0;\n",
        "    float contact_1 = 1.0;\n"
        "    bool _c1_has_bed = false;\n"
        "    float _c1_bed_h = 0.0;\n",
        "landscape_bed_decl",
    )
    fn = _replace_once(
        fn,
        "            float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);",
        "            float _e213 = building_eclipse_c1(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes, _c1_has_bed, _c1_bed_h);",
        "landscape_eclipse_cache",
    )
    # Forward bed cache on landscape architectural paths & tail
    fn = _replace_once(
        fn,
        "                                    metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);",
        "                                    metal::float3 _e2347 = kovik_surface(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes, _c1_has_bed, _c1_bed_h);",
        "landscape_kovik_bed",
    )
    fn = _replace_once(
        fn,
        "                                    metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);",
        "                                    metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex, _c1_has_bed, _c1_bed_h);",
        "landscape_wall_bed",
    )
    fn = _replace_once(
        fn,
        "                                    metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);",
        "                                    metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex, _c1_has_bed, _c1_bed_h);",
        "landscape_33_35_bed",
    )
    fn = _replace_once(
        fn,
        "                                metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);",
        "                                metal::float3 _e2529 = district_paving(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes, _c1_has_bed, _c1_bed_h);",
        "landscape_paving_bed",
    )
    fn = _replace_once(
        fn,
        "    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);",
        "    metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex, _c1_has_bed, _c1_bed_h);",
        "landscape_tail_bed",
    )

    # Terrain (part < 0.5) dead reads: _e1204 (fbm 5 reads), _e1254 (1), _e1289/_e1293 (2), crags (10 reads!)
    old_terrain_rock_grove = (
        "            float _e1173 = fbm(metal::float2((p_72.x * 0.031) + (p_72.z * 0.026), (p_72.y * 0.064) + (metal::sin(p_72.z * 0.004) * 0.66)), noise_tex, repeat_samp);\n"
        "            float _e1186 = fbm(metal::float2((p_72.z + (p_72.x * 0.67)) * 0.018, (p_72.y * 0.009) + _e1102), noise_tex, repeat_samp);\n"
        "            float _e1204 = fbm(metal::float2((p_72.x - p_72.z) * 0.02, ((p_72.y + (p_72.x * 0.037)) + (p_72.z * 0.17)) * 0.151), noise_tex, repeat_samp);\n"
        "            metal::float3 _e1212 = c_23;\n"
        "            c_23 = _e1212 * ((0.4 + (_e1088 * 0.45)) + (_e1173 * 0.27));\n"
        "            metal::float3 _e1223 = c_23;\n"
        "            c_23 = _e1223 * metal::mix(1.0, (0.49 + (_e1186 * 0.52)) + (_e1204 * 0.44), rock_3);\n"
        "            float _e1228 = n_27.y;\n"
        "            float grove = ((1.0 - metal::smoothstep(0.31, 0.58, 1.0 - _e1228)) * metal::smoothstep(15.0, 100.0, p_72.y)) * (1.0 - metal::smoothstep(760.0, 1190.0, p_72.y));\n"
        "            metal::float3 _e1246 = c_23;\n"
        "            float _e1254 = noise(p_72.xz * 0.25, noise_tex, repeat_samp);\n"
        "            c_23 = metal::mix(_e1246, metal::float3(0.013, 0.067, 0.034) * (0.48 + (_e1254 * 0.91)), grove * metal::smoothstep(0.32, 0.65, _e1102));\n"
        "            float _e1283 = fbm(metal::float2((((p_72.x * 0.75) - p_72.z) * 0.0065) + (_e1102 * 0.82), (p_72.y + (p_72.z * 0.26)) * 0.019), noise_tex, repeat_samp);\n"
        "            float _e1289 = noise((p_72.xz * 0.134) + metal::float2(_e1102), noise_tex, repeat_samp);\n"
        "            float _e1293 = noise(p_72.xz * 0.284, noise_tex, repeat_samp);\n"
        "            float canopy = _e1289 + (0.39 * _e1293);\n"
        "            float local_7 = metal::mix(1.0, 0.32 + (0.99 * canopy), grove);\n"
        "            metal::float3 _e1313 = c_23;\n"
        "            c_23 = _e1313 * ((local_7 * (0.75 + (0.43 * _e1283))) * (0.88 + (0.22 * _e1186)));\n"
        "            metal::float3 _e1315 = crags(p_72, footprint_1, noise_tex, repeat_samp);\n"
        "            metal::float3 outcrop = _e1315 * ((0.61 + (0.57 * _e1283)) + (0.35 * _e1088));\n"
        "            metal::float3 _e1324 = c_23;\n"
        "            c_23 = metal::mix(_e1324, outcrop, (0.84 * rock_3) * (1.0 - metal::smoothstep(890.0, 1270.0, (p_72.y - (400.0 * rock_3)) + ((_e1088 - 0.5) * 262.0))));"
    )
    new_terrain_rock_grove = (
        "            float _e1173 = fbm(metal::float2((p_72.x * 0.031) + (p_72.z * 0.026), (p_72.y * 0.064) + (metal::sin(p_72.z * 0.004) * 0.66)), noise_tex, repeat_samp);\n"
        "            float _e1186 = fbm(metal::float2((p_72.z + (p_72.x * 0.67)) * 0.018, (p_72.y * 0.009) + _e1102), noise_tex, repeat_samp);\n"
        "            metal::float3 _e1212 = c_23;\n"
        "            c_23 = _e1212 * ((0.4 + (_e1088 * 0.45)) + (_e1173 * 0.27));\n"
        "            if (rock_3 > 0.0) {\n"
        "                float _e1204 = fbm(metal::float2((p_72.x - p_72.z) * 0.02, ((p_72.y + (p_72.x * 0.037)) + (p_72.z * 0.17)) * 0.151), noise_tex, repeat_samp);\n"
        "                metal::float3 _e1223 = c_23;\n"
        "                c_23 = _e1223 * metal::mix(1.0, (0.49 + (_e1186 * 0.52)) + (_e1204 * 0.44), rock_3);\n"
        "            }\n"
        "            float _e1228 = n_27.y;\n"
        "            float grove = ((1.0 - metal::smoothstep(0.31, 0.58, 1.0 - _e1228)) * metal::smoothstep(15.0, 100.0, p_72.y)) * (1.0 - metal::smoothstep(760.0, 1190.0, p_72.y));\n"
        "            float _c1_gw = grove * metal::smoothstep(0.32, 0.65, _e1102);\n"
        "            if (_c1_gw > 0.0) {\n"
        "                metal::float3 _e1246 = c_23;\n"
        "                float _e1254 = noise(p_72.xz * 0.25, noise_tex, repeat_samp);\n"
        "                c_23 = metal::mix(_e1246, metal::float3(0.013, 0.067, 0.034) * (0.48 + (_e1254 * 0.91)), _c1_gw);\n"
        "            }\n"
        "            float _e1283 = fbm(metal::float2((((p_72.x * 0.75) - p_72.z) * 0.0065) + (_e1102 * 0.82), (p_72.y + (p_72.z * 0.26)) * 0.019), noise_tex, repeat_samp);\n"
        "            float local_7 = 1.0;\n"
        "            if (grove > 0.0) {\n"
        "                float _e1289 = noise((p_72.xz * 0.134) + metal::float2(_e1102), noise_tex, repeat_samp);\n"
        "                float _e1293 = noise(p_72.xz * 0.284, noise_tex, repeat_samp);\n"
        "                float canopy = _e1289 + (0.39 * _e1293);\n"
        "                local_7 = metal::mix(1.0, 0.32 + (0.99 * canopy), grove);\n"
        "            }\n"
        "            metal::float3 _e1313 = c_23;\n"
        "            c_23 = _e1313 * ((local_7 * (0.75 + (0.43 * _e1283))) * (0.88 + (0.22 * _e1186)));\n"
        "            float _c1_cw = (0.84 * rock_3) * (1.0 - metal::smoothstep(890.0, 1270.0, (p_72.y - (400.0 * rock_3)) + ((_e1088 - 0.5) * 262.0)));\n"
        "            if (_c1_cw > 0.0) {\n"
        "                metal::float3 _e1315 = crags(p_72, footprint_1, noise_tex, repeat_samp);\n"
        "                metal::float3 outcrop = _e1315 * ((0.61 + (0.57 * _e1283)) + (0.35 * _e1088));\n"
        "                metal::float3 _e1324 = c_23;\n"
        "                c_23 = metal::mix(_e1324, outcrop, _c1_cw);\n"
        "            }"
    )
    fn = _replace_once(fn, old_terrain_rock_grove, new_terrain_rock_grove, "landscape_terrain_rock_grove")

    # Terrain flats/lot/cement/runway dead reads: _e1612, _e1619, _e1624, _e1753, _e1787
    old_terrain_flats = (
        "            float _e1589 = n_27.y;\n"
        "            float flats = (metal::smoothstep(0.68, 0.95, _e1589) * metal::smoothstep(2.0, 8.0, p_72.y)) * (1.0 - metal::smoothstep(670.0, 1010.0, p_72.y));\n"
        "            metal::float2 _e1605 = rotate(p_72.xz, 0.417);\n"
        "            float _e1612 = noise((_e1605 * metal::float2(0.064, 0.48)) + metal::float2(_e1283), noise_tex, repeat_samp);\n"
        "            float _e1619 = noise((_e1605 * 0.109) + metal::float2(_e1399 * 0.24), noise_tex, repeat_samp);\n"
        "            float _e1624 = noise(_e1605 * metal::float2(0.61, 1.31), noise_tex, repeat_samp);\n"
        "            float fieldWear = metal::smoothstep(0.43, 0.8, ((0.41 * _e1102) + (0.35 * _e1619)) + (0.24 * _e1399));\n"
        "            metal::float3 turf = metal::mix(metal::float3(0.041, 0.088, 0.034), metal::float3(0.252, 0.2, 0.091), fieldWear);\n"
        "            metal::float3 _e1645 = c_23;\n"
        "            c_23 = metal::mix(_e1645, turf, (0.42 * flats) * (1.0 - (0.72 * grove)));\n"
        "            metal::float3 _e1683 = c_23;\n"
        "            c_23 = _e1683 * (1.0 + (flats * (((0.34 * (_e1619 - 0.5)) + ((0.23 * (_e1612 - 0.5)) * (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)))) + ((0.24 * (_e1624 - 0.5)) * (1.0 - metal::smoothstep(0.18, 0.8, footprint_1))))));\n"
        "            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);\n"
        "            metal::float3 _e1686 = c_23;\n"
        "            metal::float3 _e1687 = n_27;\n"
        "            metal::float3 _e1688 = neighbourhood(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);\n"
        "            c_23 = _e1688;\n"
        "            float _e1692 = n_27.y;\n"
        "            float lotMask = metal::smoothstep(0.87, 0.98, _e1692) * metal::smoothstep(1.3, 3.5, p_72.y);\n"
        "            metal::float3 _e1699 = c_23;\n"
        "            c_23 = metal::mix(_e1699, metal::float3(0.029, 0.086, 0.024) * (0.66 + (0.72 * _e1619)), (_e1685.z * lotMask) * 0.93);\n"
        "            if (_e1685.y > 0.0) {\n"
        "                metal::float2 slab_2 = p_72.xz / metal::float2(3.6);\n"
        "                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::float2(0.5)) * 3.6;\n"
        "                float cut_2 = (1.0 - metal::smoothstep(0.009, 0.024 + (footprint_1 * 0.45), metal::min(joint_6.x, joint_6.y))) * (1.0 - metal::smoothstep(0.05, 0.47, footprint_1));\n"
        "                float _e1753 = noise(metal::floor(slab_2 + metal::float2(0.5)), noise_tex, repeat_samp);\n"
        "                metal::float3 cement = metal::float3(0.272, 0.264, 0.244) * (((0.73 + (0.18 * _e1753)) + (0.32 * _e1624)) - (0.29 * cut_2));\n"
        "                metal::float3 _e1765 = c_23;\n"
        "                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);\n"
        "            }\n"
        "            metal::float3 _e1769 = c_23;\n"
        "            metal::float3 _e1770 = city_floor(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);\n"
        "            c_23 = _e1770 * _e1685.x;\n"
        "            metal::float3 _e1773 = c_23;\n"
        "            metal::float3 _e1774 = n_27;\n"
        "            metal::float3 _e1775 = resort_sand(_e1773, p_72, _e1774, noise_tex, repeat_samp);\n"
        "            c_23 = _e1775;\n"
        "            metal::float3 _e1776 = c_23;\n"
        "            metal::float4 _e1781 = g.pavement.inner[0];\n"
        "            float _e1787 = noise(p_72.xz * 0.84, noise_tex, repeat_samp);\n"
        "            metal::float3 _e1788 = runway(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);\n"
        "            c_23 = _e1788;"
    )
    new_terrain_flats = (
        "            float _e1589 = n_27.y;\n"
        "            float flats = (metal::smoothstep(0.68, 0.95, _e1589) * metal::smoothstep(2.0, 8.0, p_72.y)) * (1.0 - metal::smoothstep(670.0, 1010.0, p_72.y));\n"
        "            metal::float2 _e1605 = rotate(p_72.xz, 0.417);\n"
        "            bool _c1_has_1619 = false;\n"
        "            float _e1619 = 0.0;\n"
        "            bool _c1_has_1624 = false;\n"
        "            float _e1624 = 0.0;\n"
        "            if (flats > 0.0) {\n"
        "                _e1619 = noise((_e1605 * 0.109) + metal::float2(_e1399 * 0.24), noise_tex, repeat_samp);\n"
        "                _c1_has_1619 = true;\n"
        "                float fieldWear = metal::smoothstep(0.43, 0.8, ((0.41 * _e1102) + (0.35 * _e1619)) + (0.24 * _e1399));\n"
        "                metal::float3 turf = metal::mix(metal::float3(0.041, 0.088, 0.034), metal::float3(0.252, 0.2, 0.091), fieldWear);\n"
        "                metal::float3 _e1645 = c_23;\n"
        "                c_23 = metal::mix(_e1645, turf, (0.42 * flats) * (1.0 - (0.72 * grove)));\n"
        "                float _c1_f12 = 1.0 - metal::smoothstep(0.6, 2.2, footprint_1);\n"
        "                float _c1_t12 = (_c1_f12 > 0.0) ? ((0.23 * (noise((_e1605 * metal::float2(0.064, 0.48)) + metal::float2(_e1283), noise_tex, repeat_samp) - 0.5)) * _c1_f12) : 0.0;\n"
        "                float _c1_f24 = 1.0 - metal::smoothstep(0.18, 0.8, footprint_1);\n"
        "                float _c1_t24 = 0.0;\n"
        "                if (_c1_f24 > 0.0) {\n"
        "                    _e1624 = noise(_e1605 * metal::float2(0.61, 1.31), noise_tex, repeat_samp);\n"
        "                    _c1_has_1624 = true;\n"
        "                    _c1_t24 = (0.24 * (_e1624 - 0.5)) * _c1_f24;\n"
        "                }\n"
        "                metal::float3 _e1683 = c_23;\n"
        "                c_23 = _e1683 * (1.0 + (flats * (((0.34 * (_e1619 - 0.5)) + _c1_t12) + _c1_t24)));\n"
        "            }\n"
        "            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);\n"
        "            metal::float3 _e1686 = c_23;\n"
        "            metal::float3 _e1687 = n_27;\n"
        "            metal::float3 _e1688 = neighbourhood(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);\n"
        "            c_23 = _e1688;\n"
        "            float _e1692 = n_27.y;\n"
        "            float lotMask = metal::smoothstep(0.87, 0.98, _e1692) * metal::smoothstep(1.3, 3.5, p_72.y);\n"
        "            float _c1_lotz = (_e1685.z * lotMask) * 0.93;\n"
        "            if (_c1_lotz > 0.0) {\n"
        "                if (!_c1_has_1619) {\n"
        "                    _e1619 = noise((_e1605 * 0.109) + metal::float2(_e1399 * 0.24), noise_tex, repeat_samp);\n"
        "                }\n"
        "                metal::float3 _e1699 = c_23;\n"
        "                c_23 = metal::mix(_e1699, metal::float3(0.029, 0.086, 0.024) * (0.66 + (0.72 * _e1619)), _c1_lotz);\n"
        "            }\n"
        "            if ((_e1685.y > 0.0) && (lotMask > 0.0)) {\n"
        "                if (!_c1_has_1624) {\n"
        "                    _e1624 = noise(_e1605 * metal::float2(0.61, 1.31), noise_tex, repeat_samp);\n"
        "                }\n"
        "                metal::float2 slab_2 = p_72.xz / metal::float2(3.6);\n"
        "                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::float2(0.5)) * 3.6;\n"
        "                float cut_2 = (1.0 - metal::smoothstep(0.009, 0.024 + (footprint_1 * 0.45), metal::min(joint_6.x, joint_6.y))) * (1.0 - metal::smoothstep(0.05, 0.47, footprint_1));\n"
        "                float _e1753 = noise(metal::floor(slab_2 + metal::float2(0.5)), noise_tex, repeat_samp);\n"
        "                metal::float3 cement = metal::float3(0.272, 0.264, 0.244) * (((0.73 + (0.18 * _e1753)) + (0.32 * _e1624)) - (0.29 * cut_2));\n"
        "                metal::float3 _e1765 = c_23;\n"
        "                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);\n"
        "            }\n"
        "            metal::float3 _e1769 = c_23;\n"
        "            metal::float3 _e1770 = city_floor(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);\n"
        "            c_23 = _e1770 * _e1685.x;\n"
        "            metal::float3 _e1773 = c_23;\n"
        "            metal::float3 _e1774 = n_27;\n"
        "            metal::float3 _e1775 = resort_sand(_e1773, p_72, _e1774, noise_tex, repeat_samp);\n"
        "            c_23 = _e1775;\n"
        "            metal::float4 _e1781 = g.pavement.inner[0];\n"
        "            metal::float2 _c1_rq = p_72.xz - _e1781.xy;\n"
        "            metal::float2 _c1_rp = metal::float2(metal::min(metal::abs(_c1_rq.x), metal::abs(_c1_rq.x + g.parallel_field.x)), metal::abs(_c1_rq.y));\n"
        "            if ((_c1_rp.x <= 550.0) && (_c1_rp.y <= 2180.0)) {\n"
        "                metal::float3 _e1776 = c_23;\n"
        "                float _e1787 = noise(p_72.xz * 0.84, noise_tex, repeat_samp);\n"
        "                metal::float3 _e1788 = runway(_e1776, _c1_rq, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);\n"
        "                c_23 = _e1788;\n"
        "            }"
    )
    fn = _replace_once(fn, old_terrain_flats, new_terrain_flats, "landscape_terrain_flats_runway")
    return fn


def _patch_sea_fs(fn: str) -> str:
    """E6b: Skip dead gradient/noise/reflected/fbm/lace reads in sea_fs."""
    _demand(
        "float glint_3 = metal::smoothstep(160.0, 563.0, dist_17) * (1.0 - metal::smoothstep(2100.0, 8400.0, dist_17));"
        in fn,
        "sea_fs glint_3 invariant",
    )
    _demand(
        "float shallows = 1.0 - metal::smoothstep(2.0, 17.0, _e379);" in fn,
        "sea_fs shallows invariant",
    )
    # 1) _e160 dead when dist_17 <= 150.0
    fn = _replace_once(
        fn,
        "    metal::float2 _e160 = gradient((xz_9 / metal::float2(3300.0)) + (drift_2 * 0.00023), noise_tex, repeat_samp);\n"
        "    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0, 190.0, dist_17)) * (1.0 - metal::smoothstep(370.0, 2300.0, dist_17))) * (1.0 - (0.85 * aerial))) + ((_e160 * metal::smoothstep(150.0, 1200.0, dist_17)) * 0.055);",
        "    float _c1_d160 = metal::smoothstep(150.0, 1200.0, dist_17);\n"
        "    metal::float2 _e160 = (_c1_d160 > 0.0) ? gradient((xz_9 / metal::float2(3300.0)) + (drift_2 * 0.00023), noise_tex, repeat_samp) : metal::float2(0.0);\n"
        "    metal::float2 delta_5 = ((metal::mix(s_9.n.xz, -(_e136.yz), metal::smoothstep(90.0, 190.0, dist_17)) * (1.0 - metal::smoothstep(370.0, 2300.0, dist_17))) * (1.0 - (0.85 * aerial))) + ((_e160 * _c1_d160) * 0.055);",
        "sea_fs_dead_e160",
    )
    # 2) _e228 dead when glint_3 <= 0.0
    fn = _replace_once(
        fn,
        "    metal::float2 _e220 = rotate(xz_9, 0.42);\n"
        "    float _e228 = noise((_e220 * metal::float2(0.004, 0.022)) + (drift_2 * 0.003), noise_tex, repeat_samp);",
        "    float _e228 = 0.0;\n"
        "    if (glint_3 > 0.0) {\n"
        "        metal::float2 _e220 = rotate(xz_9, 0.42);\n"
        "        _e228 = noise((_e220 * metal::float2(0.004, 0.022)) + (drift_2 * 0.003), noise_tex, repeat_samp);\n"
        "    }",
        "sea_fs_dead_e228",
    )
    # 3) Defer _e274 (fbm 5 reads) past night early-out to foam section
    fn = _replace_once(
        fn,
        "    float _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);\n"
        "    bool _e275 = at_night(g);",
        "    bool _e275 = at_night(g);",
        "sea_fs_remove_early_e274",
    )
    # 4) Skip 2 dead reflected.sample calls when glint_3 <= 0.0
    old_refl = (
        "        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0));\n"
        "        metal::float2 smudge = metal::float2(0.0005, 0.0018 + (0.0017 * _e62));\n"
        "        metal::float4 _e824 = reflected.sample(repeat_samp, lookup + smudge, metal::level(0.0));\n"
        "        metal::float4 _e829 = reflected.sample(repeat_samp, lookup - smudge, metal::level(0.0));\n"
        "        metal::float4 blur_3 = 0.5 * (_e824 + _e829);\n"
        "        metal::float4 mixed = metal::mix(mirror_1, blur_3, 0.61 * glint_3);"
    )
    new_refl = (
        "        metal::float4 mirror_1 = reflected.sample(repeat_samp, lookup, metal::level(0.0));\n"
        "        metal::float4 mixed = mirror_1;\n"
        "        if (glint_3 > 0.0) {\n"
        "            metal::float2 smudge = metal::float2(0.0005, 0.0018 + (0.0017 * _e62));\n"
        "            metal::float4 _e824 = reflected.sample(repeat_samp, lookup + smudge, metal::level(0.0));\n"
        "            metal::float4 _e829 = reflected.sample(repeat_samp, lookup - smudge, metal::level(0.0));\n"
        "            metal::float4 blur_3 = 0.5 * (_e824 + _e829);\n"
        "            mixed = metal::mix(mirror_1, blur_3, 0.61 * glint_3);\n"
        "        }"
    )
    fn = _replace_once(fn, old_refl, new_refl, "sea_fs_dead_refl_blur")
    # 5) Skip overwritten foam/lace reads under PERIOD_COAST_SPRAY & skip dead _e274 on open deep water
    old_foam = (
        "    float _e892 = depth;\n"
        "    float _e898 = g.eye.w;\n"
        "    float _e902 = kelp;\n"
        "    float phase_6 = (((_e892 * 0.57) + (_e898 * 0.315)) + (_e902 * 0.44)) + (0.74 * _e62);\n"
        "    float front_1 = metal::fract(phase_6);\n"
        "    float _e912 = depth;\n"
        "    if (_e912 < 4.33) {\n"
        "        float _e920 = noise((xz_9 + (drift_2 * 0.46)) * 0.62, noise_tex, repeat_samp);\n"
        "        lace = _e920;\n"
        "    }\n"
        "    float _e925 = lace;\n"
        "    float foamline = 1.0 - metal::smoothstep(0.045, 0.165, metal::abs((front_1 - 0.58) + (0.134 * (_e925 - 0.5))));\n"
        "    float sheet = metal::smoothstep(0.12, 0.49, front_1) * (1.0 - metal::smoothstep(0.52, 0.76, front_1));\n"
        "    float _e946 = depth;\n"
        "    float _e956 = lace;\n"
        "    float surf = (1.0 - metal::smoothstep(0.88, 4.33, _e946)) * ((0.065 + (foamline * 0.89)) + ((sheet * 0.54) * _e956));\n"
        "    float _e962 = sand;\n"
        "    float swash = ((shallows * metal::smoothstep(0.54, 0.92, _e962)) * metal::smoothstep(0.21, 0.62, _e274)) * 0.22;\n"
        "    float breaking_1 = (metal::smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) * metal::smoothstep(0.54, 0.85, _e274)) * 0.62;\n"
        "    float _e999 = sat(swash + (((surf + (breaking_1 * (1.0 - metal::smoothstep(56.0, 206.0, dist_17)))) * metal::smoothstep(0.26, 0.66, _e274)) * 1.23));\n"
        "    foam = _e999;\n"
        "    bool _e1002 = period_has(PERIOD_COAST_SPRAY, g);\n"
        "    if (_e1002) {\n"
        "        foam = ((metal::smoothstep(1.28, 2.25, s_9.local[2] + (0.17 * _e62)) * metal::smoothstep(0.38, 0.79, _e274)) * 0.55) * (1.0 - metal::smoothstep(150.0, 620.0, dist_17));\n"
        "        float _e1023 = depth;\n"
        "        if ((_e1023 < 7.6) && (dist_17 < 1960.0)) {\n"
        "            float _e1029 = foam;\n"
        "            float _e1030 = depth;\n"
        "            float _e1032 = shore_wash(xz_9, _e1030, dist_17, 0.0, _e274, g, noise_tex, repeat_samp);\n"
        "            foam = metal::max(_e1029, _e1032);\n"
        "        }\n"
        "    }"
    )
    new_foam = (
        "    bool _e1002 = period_has(PERIOD_COAST_SPRAY, g);\n"
        "    if (_e1002) {\n"
        "        foam = 0.0;\n"
        "        if ((dist_17 < 620.0) || ((depth < 7.6) && (dist_17 < 1960.0))) {\n"
        "            float _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);\n"
        "            foam = ((metal::smoothstep(1.28, 2.25, s_9.local[2] + (0.17 * _e62)) * metal::smoothstep(0.38, 0.79, _e274)) * 0.55) * (1.0 - metal::smoothstep(150.0, 620.0, dist_17));\n"
        "            float _e1023 = depth;\n"
        "            if ((_e1023 < 7.6) && (dist_17 < 1960.0)) {\n"
        "                float _e1029 = foam;\n"
        "                float _e1030 = depth;\n"
        "                float _e1032 = shore_wash(xz_9, _e1030, dist_17, 0.0, _e274, g, noise_tex, repeat_samp);\n"
        "                foam = metal::max(_e1029, _e1032);\n"
        "            }\n"
        "        }\n"
        "    } else if ((shallows > 0.0) || (depth < 4.33) || (dist_17 < 206.0)) {\n"
        "        float _e274 = fbm(w_4 * 0.52, noise_tex, repeat_samp);\n"
        "        float _e892 = depth;\n"
        "        float _e898 = g.eye.w;\n"
        "        float _e902 = kelp;\n"
        "        float phase_6 = (((_e892 * 0.57) + (_e898 * 0.315)) + (_e902 * 0.44)) + (0.74 * _e62);\n"
        "        float front_1 = metal::fract(phase_6);\n"
        "        float _e912 = depth;\n"
        "        if (_e912 < 4.33) {\n"
        "            float _e920 = noise((xz_9 + (drift_2 * 0.46)) * 0.62, noise_tex, repeat_samp);\n"
        "            lace = _e920;\n"
        "        }\n"
        "        float _e925 = lace;\n"
        "        float foamline = 1.0 - metal::smoothstep(0.045, 0.165, metal::abs((front_1 - 0.58) + (0.134 * (_e925 - 0.5))));\n"
        "        float sheet = metal::smoothstep(0.12, 0.49, front_1) * (1.0 - metal::smoothstep(0.52, 0.76, front_1));\n"
        "        float _e946 = depth;\n"
        "        float _e956 = lace;\n"
        "        float surf = (1.0 - metal::smoothstep(0.88, 4.33, _e946)) * ((0.065 + (foamline * 0.89)) + ((sheet * 0.54) * _e956));\n"
        "        float _e962 = sand;\n"
        "        float swash = ((shallows * metal::smoothstep(0.54, 0.92, _e962)) * metal::smoothstep(0.21, 0.62, _e274)) * 0.22;\n"
        "        float breaking_1 = (metal::smoothstep(0.88, 1.55, s_9.local[2] + (0.136 * _e62)) * metal::smoothstep(0.54, 0.85, _e274)) * 0.62;\n"
        "        float _e999 = sat(swash + (((surf + (breaking_1 * (1.0 - metal::smoothstep(56.0, 206.0, dist_17)))) * metal::smoothstep(0.26, 0.66, _e274)) * 1.23));\n"
        "        foam = _e999;\n"
        "    } else {\n"
        "        foam = 0.0;\n"
        "    }"
    )
    fn = _replace_once(fn, old_foam, new_foam, "sea_fs_dead_foam_fbm")
    return fn


def _check_global_invariants(before: str, after: str) -> None:
    # Verify RT functions are byte-identical and intersect/derivative/half counts unchanged
    for rt_hdr in (
        "metal::float2 airHit(",
        "metal::float2 nativeAny(",
        "metal::float2 nativeHit(",
        "__attribute__((noinline)) metal::float2 reflectedHit(",
        "metal::float2 reliefHit(",
        "metal::float2 reliefAny(",
    ):
        _demand(_extract_fn(before, rt_hdr) == _extract_fn(after, rt_hdr), f"RT function altered: {rt_hdr}")

    for token in ("tracer.intersect(", "opaque.intersect(", "query.next(", "metal::fwidth(", "metal::dfdx(", "metal::dfdy("):
        _demand(before.count(token) == after.count(token), f"token count changed: {token}")

    half_re = re.compile(r"\bhalf[234]?\b")
    _demand(len(half_re.findall(before)) == len(half_re.findall(after)), "precision changed (half introduced)")


def transform(src: str, lib: str) -> str:
    """Apply C1 intra-thread read reuse & dead-read elimination to R2 F daylight/clear_dusk MSL."""
    _demand(isinstance(src, str) and len(src) > 0, "empty or non-string src")
    _demand(isinstance(lib, str) and len(lib) > 0, "empty or non-string lib")
    if lib not in TARGET_LIBS:
        return src

    _demand(F_TAG in src, f"missing expected F baseline marker ({F_TAG})")
    _demand(C1_TAG not in src, f"input already contains C1 marker ({C1_TAG})")

    # Verify runway bbox early-exit invariant used by landscape terrain guard
    runway_fn = _extract_fn(src, "metal::float3 runway(")
    _demand(
        "    metal::float4 cs = g.parallel_field;\n"
        "    metal::float4 field_2 = g.pavement.inner[0];\n"
        "    metal::float4 taxi = g.pavement.inner[1];\n"
        "    metal::float4 crossway = g.pavement.inner[2];\n"
        "    metal::float2 p_69 = metal::float2(metal::min(metal::abs(q_7.x), metal::abs(q_7.x + cs.x)), metal::abs(q_7.y));\n"
        "    if ((p_69.x > 550.0) || (p_69.y > 2180.0)) {\n"
        "        return c_20;\n"
        "    }"
        in runway_fn,
        "runway early-return bbox invariant",
    )

    out = _replace_once(src, F_TAG + "\n", F_TAG + "\n" + C1_TAG + "\n", "c1_header_tag")

    patches = [
        ("float bed(", _patch_bed),
        ("metal::float3 ground_radiance(", _patch_ground_radiance),
        ("metal::float3 land_radiance(", _patch_land_radiance),
        ("float building_eclipse(", _patch_building_eclipse),
        ("Bounce reefHit(", _patch_reef_hit),
        ("metal::float3 neighbourhood(", _patch_neighbourhood),
        ("metal::float3 district_road(", _patch_district_road),
        ("metal::float3 facade_glass(", _patch_facade_glass),
        ("metal::float3 district_paving(", _patch_district_paving),
        ("metal::float3 wall_finish(", _patch_wall_finish),
        ("metal::float3 kovik_surface(", _patch_kovik_surface),
        ("metal::float3 crags(", _patch_crags),
        ("inline F1Surface f1_forward(", _patch_f1_forward),
        ("inline metal::float4 f1_landscape(", _patch_f1_landscape),
        ("metal::float4 landscape(", _patch_landscape),
        ("fragment sea_fsOutput sea_fs(", _patch_sea_fs),
    ]

    for header, patcher in patches:
        fn_before = _extract_fn(out, header)
        fn_after = patcher(fn_before)
        out = _replace_once(out, fn_before, fn_after, f"replace_{header.strip()}")

    _check_global_invariants(src, out)
    return out
