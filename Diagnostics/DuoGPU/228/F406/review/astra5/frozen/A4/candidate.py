"""A4 candidate: aggressive exact load reduction for OldTown background terrain
(terrain_fs, ridge_fs) and reflected terrain surfaces (mirror_ridge_fs, terrainReturn).

Pure, side-effect-free transform(src: str, lib: str) -> str operating strictly on
F inputs for `daylight` and `clear_dusk`. All other libraries are returned verbatim.
"""

from __future__ import annotations

import re

_ALLOWED_LIBS = ("daylight", "clear_dusk")


def _demand(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(f"A4 anchor/invariant failed: {msg}")


def _extract_function(src: str, signature_prefix: str) -> tuple[int, int, str]:
    pattern = re.compile(r"(?m)^" + re.escape(signature_prefix) + r"\(")
    matches = list(pattern.finditer(src))
    _demand(len(matches) == 1, f"expected 1 match for {signature_prefix}, got {len(matches)}")
    start = matches[0].start()
    brace = src.find("{", matches[0].end())
    _demand(brace != -1, f"missing opening brace for {signature_prefix}")
    depth = 0
    for i in range(brace, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return start, i + 1, src[start : i + 1]
    raise ValueError(f"A4 anchor/invariant failed: unbalanced braces in {signature_prefix}")


def _check_const_false_helper(src: str, name: str, params_re: str) -> None:
    _, _, fn = _extract_function(src, f"bool {name}")
    pat = re.compile(
        r"^bool "
        + re.escape(name)
        + r"\(\s*"
        + params_re
        + r"\s*\)\s*\{\s*return false;\s*\}$",
        re.S,
    )
    _demand(pat.match(fn) is not None, f"{name} is not constant false")


def _extract_ground_radiance_constants(src: str) -> tuple[str, str]:
    _, _, fn = _extract_function(src, "metal::float3 ground_radiance")
    m_day = re.search(r"^\s*float day = (g\.sun\.w|0\.24f);\s*$", fn, re.M)
    m_clim = re.search(r"^\s*float _e21 = (g\.climate\.x|0\.0f);\s*$", fn, re.M)
    m_clim2 = re.search(r"^\s*float _e184 = (g\.climate\.x|0\.0f);\s*$", fn, re.M)
    _demand(m_day is not None and m_clim is not None and m_clim2 is not None, "ground_radiance constants mismatch")
    _demand(m_clim.group(1) == m_clim2.group(1), "ground_radiance climate mismatch")
    _demand("if (part_1 == 0.0) {" in fn and "ambient = _e47 + transfer;" in fn, "ground_radiance part_1==0 anchor")
    _demand("bool _e142 = architectural_surface(part_1);" in fn, "ground_radiance architectural anchor")
    return m_day.group(1), m_clim.group(1)


def _extract_terrain_return_climate(src: str) -> tuple[int, int, str, str]:
    start, end, fn = _extract_function(src, "Bounce terrainReturn")
    m_clim = re.search(r"^\s*float _e206 = (g\.climate\.x|0\.0f);\s*$", fn, re.M)
    _demand(m_clim is not None, "terrainReturn climate anchor")
    required = [
        "metal::float3 h_4 = p_19 + (hi * r_2);",
        "float _e7 = bed(h_4.xz, height_tex);",
        "metal::float2 step = metal::float2(16.0, 0.0);",
        "metal::float3 n_30 = metal::normalize(metal::float3(-(dx), 32.0, -(dz)));",
        "float _e50 = snow_coverage(h_4.xz, _e7, noise_tex, repeat_samp);",
        "metal::float3 _e54 = slope_albedo(h_4.xz, metal::min(970.0, _e7), noise_tex, repeat_samp);",
        "metal::float3 albedo_3 = metal::mix(metal::mix(_e54, metal::float3(0.173, 0.162, 0.161), rock_1), metal::float3(0.73, 0.81, 0.87), _e50);",
        "bool _e76 = period_has(PERIOD_SUNSET_RIDGES, g);",
        "if (_e7 < 0.2) {",
        "float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((h_4.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));",
        "if (((_e7 > 0.2) && (_e7 < 90.0)) && (urban > 0.0)) {",
        "return Bounce {hi, {}, metal::mix(_e213, _e214, haze_4), 1.0 - metal::smoothstep(8200.0, 12600.0, hi)};",
    ]
    for tok in required:
        _demand(tok in fn, f"terrainReturn missing anchor: {tok}")
    return start, end, fn, m_clim.group(1)


def _validate_source_anchors(src: str, lib: str) -> tuple[str, str, str]:
    _demand("a4_terrain" not in src and "a4_hills" not in src and "a4_city_floor_hit" not in src, "already transformed")
    _demand("// duo219 F1 on" in src, "input is not F baseline (missing // duo219 F1 on)")
    _check_const_false_helper(src, "no_direct_sun", r"constant Globals& g")
    _check_const_false_helper(src, "at_night", r"constant Globals& g")
    _check_const_false_helper(src, "period_has", r"uint bit,\s*constant Globals& g")

    day_expr, clim_expr = _extract_ground_radiance_constants(src)
    if lib == "daylight":
        _demand(day_expr == "g.sun.w" and clim_expr == "g.climate.x", "daylight constants drift")
    else:
        _demand(day_expr == "0.24f" and clim_expr == "0.0f", "clear_dusk constants drift")

    # Verify architectural_surface(0.0) == false
    _, _, arch_fn = _extract_function(src, "bool architectural_surface")
    _demand(
        "return (((((part == 1.0) || (part == 3.0)) || (part == 3.5)) || (part == 8.0)) || (part == 9.0)) || (part == 85.0);"
        in arch_fn,
        "architectural_surface anchor mismatch",
    )

    # Verify snow_coverage constants and threshold
    _demand("constant float SNOW_START = 1340.0;" in src, "SNOW_START constant mismatch")
    _, _, snow_fn = _extract_function(src, "float snow_coverage")
    _demand("if (height_1 <= SNOW_START) {\n        return 0.0;\n    }" in snow_fn, "snow_coverage low threshold")
    _demand("if (height_1 >= 1860.0) {\n        return 1.0;\n    }" in snow_fn, "snow_coverage high threshold")

    # Verify slope_albedo anchor
    _, _, slope_fn = _extract_function(src, "metal::float3 slope_albedo")
    _demand(
        "metal::float3 inland = metal::mix(metal::float3(0.49, 0.355, 0.196), metal::float3(0.086, 0.158, 0.077), metal::smoothstep(1.0, 19.0, height_2));"
        in slope_fn
        and "metal::float3 high_1 = metal::mix(inland, metal::float3(0.185, 0.168, 0.156), metal::smoothstep(720.0, 1090.0, height_2));"
        in slope_fn,
        "slope_albedo anchor mismatch",
    )

    # Verify city_floor exact addressing & bounding box
    _, _, cf_fn = _extract_function(src, "metal::float3 city_floor")
    cf_required = [
        "if (((((p_58.x < 512.0) || (p_58.x > 4550.0)) || (p_58.z < -5600.0)) || (p_58.z > -510.0)) || (p_58.y < 1.0)) {",
        "metal::float2 grid = (p_58.xz + metal::float2(2048.0, 7168.0)) / metal::float2(64.0);",
        "metal::uint2 cell_6 = static_cast<metal::uint2>(grid);",
        "metal::uint2 sub = static_cast<metal::uint2>(metal::fract(grid) * 6.0);",
        "uint bit_1 = sub.x + (6u * sub.y);",
        "metal::float4 _e55 = blocks[((static_cast<uint>(_e44) - 16384u) + cell_6.x) + (128u * cell_6.y)];",
        "if ((static_cast<uint>((bit_1 >= 18u) ? flags.y : flags.x) & (1u << (bit_1 % 18u))) == 0u) {",
        "float _e75 = slab_finish(p_58.xz, fp_13, noise_tex, repeat_samp);",
        "return metal::float3(0.29, 0.28, 0.26) * _e75;",
    ]
    for tok in cf_required:
        _demand(tok in cf_fn, f"city_floor anchor mismatch: {tok}")

    # Verify rock_face alpine threshold
    _, _, rf_fn = _extract_function(src, "metal::float3 rock_face")
    _demand(
        "float alpine = metal::smoothstep(540.0, 1600.0, p_55.y) * metal::smoothstep(0.018, 0.31, 1.0 - n_23.y);"
        in rf_fn
        and "if ((alpine < 0.01) || (fp_11 > 15.0)) {\n        return n_23;\n    }" in rf_fn,
        "rock_face anchor mismatch",
    )

    # Verify resort_sand bounding box is disjoint from city_floor (429.0 < 512.0)
    _, _, rs_fn = _extract_function(src, "metal::float3 resort_sand")
    _demand(
        "if (((((p_53.x < -805.0) || (p_53.x > 429.0)) || (p_53.z < -2410.0)) || (p_53.z > -1210.0)) || (p_53.y > 6.8)) {"
        in rs_fn,
        "resort_sand anchor mismatch",
    )

    # Verify runway early exit box
    _, _, rw_fn = _extract_function(src, "metal::float3 runway")
    _demand(
        "metal::float2 p_69 = metal::float2(metal::min(metal::abs(q_7.x), metal::abs(q_7.x + cs.x)), metal::abs(q_7.y));"
        in rw_fn
        and "if ((p_69.x > 550.0) || (p_69.y > 2180.0)) {\n        return c_20;\n    }" in rw_fn,
        "runway early exit anchor mismatch",
    )

    # Verify crags, ridge_color, hills, street_contact, neighbourhood anchors
    _, _, crags_fn = _extract_function(src, "metal::float3 crags")
    _demand(
        "float fine = 1.0 + ((1.0 - metal::smoothstep(0.7, 6.0, foot)) * ((0.59 * (_e110 - 0.5)) + (0.34 * (_e82 - 0.5))));"
        in crags_fn,
        "crags fine anchor mismatch",
    )
    _, _, rc_fn = _extract_function(src, "metal::float3 ridge_color")
    _demand(
        "metal::float3 ridge_3 = metal::mix(grass * trees, _e86 * ((0.65 + (0.48 * _e13)) + (0.31 * _e17)), rock_2);"
        in rc_fn,
        "ridge_color anchor mismatch",
    )
    _, _, hills_fn = _extract_function(src, "metal::float4 hills")
    _demand(
        "metal::float3 _e59 = ridge_color(p_70, n_32, g, noise_tex, repeat_samp);\n"
        "    metal::float3 _e60 = city_floor(_e59, p_70, footprint, g, noise_tex, repeat_samp, blocks, _buffer_sizes);"
        in hills_fn,
        "hills anchor mismatch",
    )
    _, _, sc_fn = _extract_function(src, "metal::float3 street_contact")
    _demand(
        "visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));" in sc_fn
        and "return metal::mix(metal::float3(_e185, _e186, _e187), metal::float3(1.0, 0.0, 0.0), metal::smoothstep(1480.0, 2400.0, dist_7));"
        in sc_fn,
        "street_contact anchor mismatch",
    )
    _, _, nb_fn = _extract_function(src, "metal::float3 neighbourhood")
    _demand(
        "if ((((p_38.x < 530.0) || (p_38.x > 4100.0)) || (p_38.z < -5440.0)) || (p_38.z > 6770.0)) {"
        in nb_fn
        and "metal::float3 ground = metal::mix(c_18, verge, city * 0.61);" in nb_fn,
        "neighbourhood anchor mismatch",
    )

    # Verify landscape terrain branch anchors
    _, _, ls_fn = _extract_function(src, "metal::float4 landscape")
    ls_required = [
        "if ((base_5 && (dist_16 >= 5180.0)) && !(airport_2)) {",
        "if (s_22.part < 0.5) {",
        "if (metal::all(metal::abs(runway_q) < _e1030.zw)) {",
        "if ((dist_16 > 2170.0) && !(airport_2)) {",
        "return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0, 5180.0, dist_16));",
        "metal::float3 lit_9 = _e3040 * (1.0 - (0.18 * (base_5 ? 0.0 : s_22.occlusion.y)));",
    ]
    for tok in ls_required:
        _demand(tok in ls_fn, f"landscape terrain anchor mismatch: {tok}")

    # Verify entry points
    _, _, ridge_fs = _extract_function(src, "fragment ridge_fsOutput ridge_fs")
    _demand(
        "metal::float4 _e1 = hills(s_5, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);"
        in ridge_fs,
        "ridge_fs call anchor mismatch",
    )
    _, _, mirror_ridge_fs = _extract_function(src, "fragment mirror_ridge_fsOutput mirror_ridge_fs")
    _demand(
        "if (s_6.local[1] < 0.0) {\n        metal::discard_fragment();\n    }\n"
        "    metal::float4 _e5 = hills(s_6, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);"
        in mirror_ridge_fs,
        "mirror_ridge_fs call anchor mismatch",
    )
    _, _, terrain_fs = _extract_function(src, "fragment terrain_fsOutput terrain_fs")
    _demand(
        "f_4 = s_18;\n    f_4.part = 0.0;\n    Surface _e4 = f_4;\n"
        "    metal::float4 _e5 = landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);"
        in terrain_fs,
        "terrain_fs call anchor mismatch",
    )

    _, _, _, tr_clim = _extract_terrain_return_climate(src)
    _demand(tr_clim == clim_expr, "terrainReturn vs ground_radiance climate mismatch")
    return day_expr, clim_expr, tr_clim


def _build_terrain_return(tr_clim: str) -> str:
    return f"""Bounce terrainReturn(
    metal::float3 p_19,
    metal::float3 r_2,
    float hi,
    bool water,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {{
    metal::float3 shade = {{}};
    metal::float3 h_4 = p_19 + (hi * r_2);
    float _e7 = bed(h_4.xz, height_tex);
    if (_e7 < 0.2) {{
        metal::float3 _e137 = horizon(g);
        float _e140 = sat(-(r_2.y));
        shade = metal::mix(metal::float3(0.015, 0.079, 0.109), _e137, 0.29 * metal::pow(1.0 - _e140, 3.0));
    }} else {{
        metal::float2 step = metal::float2(16.0, 0.0);
        float _e13 = bed(h_4.xz + step, height_tex);
        float _e16 = bed(h_4.xz - step, height_tex);
        float dx = _e13 - _e16;
        float _e21 = bed(h_4.xz + step.yx, height_tex);
        float _e25 = bed(h_4.xz - step.yx, height_tex);
        float dz = _e21 - _e25;
        metal::float3 n_30 = metal::normalize(metal::float3(-(dx), 32.0, -(dz)));
        metal::float4 _e67 = g.sun;
        float sun_2 = sat(metal::dot(n_30, _e67.xyz));
        float urban = ((_e7 > 0.2) && (_e7 < 90.0)) ? (1.0 - metal::smoothstep(0.71, 1.22, metal::length((h_4.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)))) : 0.0;
        if (urban >= 1.0) {{
            float _e174 = noise(h_4.xz * 0.013, noise_tex, repeat_samp);
            float _e178 = noise(h_4.xz * 0.09, noise_tex, repeat_samp);
            float block = _e174 + (0.38 * _e178);
            metal::float3 paving = metal::mix(metal::float3(0.071, 0.117, 0.104), metal::float3(0.262, 0.269, 0.271), metal::smoothstep(0.24, 0.66, block));
            shade = paving * (0.31 + (0.61 * sun_2));
        }} else {{
            float _e41 = noise(h_4.xz * 0.0059, noise_tex, repeat_samp);
            float _e45 = noise(h_4.xz * 0.023, noise_tex, repeat_samp);
            float variation_1 = _e41 + (0.46 * _e45);
            float _e50 = snow_coverage(h_4.xz, _e7, noise_tex, repeat_samp);
            metal::float3 albedo_3 = metal::float3(0.73, 0.81, 0.87);
            if (_e50 < 1.0) {{
                float rock_1 = metal::smoothstep(0.1, 0.58, 1.0 - n_30.y);
                metal::float3 base_albedo = metal::float3(0.173, 0.162, 0.161);
                if (rock_1 < 1.0) {{
                    float _h2 = metal::min(970.0, _e7);
                    metal::float3 inland = metal::mix(metal::float3(0.49, 0.355, 0.196), metal::float3(0.086, 0.158, 0.077), metal::smoothstep(1.0, 19.0, _h2));
                    metal::float3 _e54 = metal::mix(inland, metal::float3(0.185, 0.168, 0.156), metal::smoothstep(720.0, 1090.0, _h2));
                    base_albedo = metal::mix(_e54, metal::float3(0.173, 0.162, 0.161), rock_1);
                }}
                albedo_3 = metal::mix(base_albedo, metal::float3(0.73, 0.81, 0.87), _e50);
            }}
            metal::float3 _e120 = sunColor(g);
            shade = (albedo_3 * (metal::float3(0.145, 0.194, 0.25) + (_e120 * sun_2))) * (0.73 + (0.39 * variation_1));
            if (urban > 0.0) {{
                float _e174 = noise(h_4.xz * 0.013, noise_tex, repeat_samp);
                float _e178 = noise(h_4.xz * 0.09, noise_tex, repeat_samp);
                float block = _e174 + (0.38 * _e178);
                metal::float3 paving = metal::mix(metal::float3(0.071, 0.117, 0.104), metal::float3(0.262, 0.269, 0.271), metal::smoothstep(0.24, 0.66, block));
                shade = metal::mix(shade, paving * (0.31 + (0.61 * sun_2)), urban);
            }}
        }}
    }}
    float _e206 = {tr_clim};
    float haze_4 = metal::exp(-(hi) * (0.000092 + (0.00024 * _e206)));
    metal::float3 _e213 = horizon(g);
    metal::float3 _e214 = shade;
    return Bounce {{hi, {{}}, metal::mix(_e213, _e214, haze_4), 1.0 - metal::smoothstep(8200.0, 12600.0, hi)}};
}}"""


def _build_a4_helpers(day_expr: str, clim_expr: str) -> str:
    return f"""
inline bool a4_city_floor_hit(
    metal::float3 p_58,
    constant Globals& g,
    device type_15 const& blocks
) {{
    if (((((p_58.x < 512.0) || (p_58.x > 4550.0)) || (p_58.z < -5600.0)) || (p_58.z > -510.0)) || (p_58.y < 1.0)) {{
        return false;
    }}
    metal::float2 grid = (p_58.xz + metal::float2(2048.0, 7168.0)) / metal::float2(64.0);
    metal::uint2 cell_6 = static_cast<metal::uint2>(grid);
    metal::uint2 sub = static_cast<metal::uint2>(metal::fract(grid) * 6.0);
    uint bit_1 = sub.x + (6u * sub.y);
    float _e44 = g.canopy_origin.x;
    metal::float4 _e55 = blocks[((static_cast<uint>(_e44) - 16384u) + cell_6.x) + (128u * cell_6.y)];
    metal::float2 flags = _e55.zw;
    return (static_cast<uint>((bit_1 >= 18u) ? flags.y : flags.x) & (1u << (bit_1 % 18u))) != 0u;
}}

inline float a4_street_vis(
    metal::float3 p_29,
    float dist_7,
    device type_15 const& blocks
) {{
    float visibility = 1.0;
    uint j_1 = 0u;
    if (((dist_7 > 2400.0) || (p_29.y > 126.0)) || metal::any(metal::abs(p_29.xz) >= metal::float2(24576.0))) {{
        return 1.0;
    }}
    metal::uint2 tile_2 = static_cast<metal::uint2>((p_29.xz + metal::float2(24576.0)) / metal::float2(64.0));
    metal::float4 h_6 = blocks[tile_2.x + (768u * tile_2.y)];
    bool loop_init_6 = true;
    while(true) {{
        if (!loop_init_6) {{
            uint _e183 = j_1;
            j_1 = _e183 + 1u;
        }}
        loop_init_6 = false;
        uint _e43 = j_1;
        if (_e43 < static_cast<uint>(h_6.y)) {{
        }} else {{
            break;
        }}
        {{
            uint _e50 = j_1;
            uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);
            metal::float4 b_7 = blocks[index_3];
            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0) {{
                continue;
            }}
            metal::float4 halfSize = blocks[index_3 + 1u];
            metal::float2 u_6 = metal::float2(b_7.w, halfSize.w);
            metal::float2 q_16 = p_29.xz - b_7.xz;
            metal::float2 along = metal::float2(metal::dot(q_16, u_6), metal::dot(q_16, metal::float2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::float2(0.0));
            float above_1 = (p_29.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_29.y;
            float weight = (1.0 - metal::smoothstep(0.0, 1.2, above_1)) * (1.0 - metal::smoothstep(1.0, 4.0, below));
            float reach_8 = metal::clamp(halfSize.y * 0.49, 1.65, 4.99);
            float _e169 = visibility;
            float _e174 = sat(metal::length(gap) / reach_8);
            float _e177 = sq(1.0 - _e174);
            visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));
        }}
        LOOP_IS_BOUNDED
    }}
    float _e185 = visibility;
    return metal::mix(_e185, 1.0, metal::smoothstep(1480.0, 2400.0, dist_7));
}}

inline metal::float3 a4_neighbourhood(
    metal::float3 c_18,
    metal::float3 p_38,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {{
    if ((((p_38.x < 530.0) || (p_38.x > 4100.0)) || (p_38.z < -5440.0)) || (p_38.z > 6770.0)) {{
        return c_18;
    }}
    metal::float2 edge_4 = metal::abs((p_38.xz - metal::float2(2170.0, -2410.0)) / metal::float2(1560.0, 2660.0));
    float city = ((1.0 - metal::smoothstep(0.76, 1.08, metal::length(edge_4))) * metal::smoothstep(7.0, 17.0, p_38.y)) * (1.0 - metal::smoothstep(42.0, 78.0, p_38.y));
    metal::float2 park = (p_38.xz - metal::float2(2390.0, -3220.0)) / metal::float2(205.0, 145.0);
    float turfBlend = 1.0 - metal::smoothstep(0.99, 1.19, metal::length(park));
    metal::float3 ground = c_18;
    if (city > 0.0) {{
        float _e53 = noise(p_38.xz * 0.011, noise_tex, repeat_samp);
        float _e56 = noise((p_38.xz * 0.053) + metal::float2(_e53), noise_tex, repeat_samp);
        metal::float2 _e59 = rotate(p_38.xz, 0.73);
        float _e64 = noise(_e59 * metal::float2(0.11, 0.29), noise_tex, repeat_samp);
        metal::float3 verge = metal::mix(metal::float3(0.032, 0.071, 0.026), metal::float3(0.25, 0.227, 0.104), metal::smoothstep(0.26, 0.83, (0.67 * _e56) + (0.33 * _e64)));
        ground = metal::mix(c_18, verge, city * 0.61);
    }}
    if (turfBlend > 0.0) {{
        metal::float3 _e103 = park_turf(p_38.xz, noise_tex, repeat_samp);
        return metal::mix(ground, _e103, turfBlend);
    }}
    return ground;
}}

inline metal::float3 a4_crags(
    metal::float3 p_51,
    float foot,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {{
    metal::float2 t_9 = metal::float2((0.77 * p_51.x) - (0.64 * p_51.z), ((0.81 * p_51.y) + (0.17 * p_51.x)) + (0.072 * p_51.z));
    float _e29 = noise((p_51.xz * 0.011) + metal::float2(p_51.y * 0.004), noise_tex, repeat_samp);
    float warp = _e29 - 0.5;
    metal::float2 q_21 = t_9 + metal::float2(warp * 14.0, 5.0 * warp);
    float _e43 = noise3_(p_51 * metal::float3(0.017, 0.016, 0.013), noise_tex, repeat_samp);
    float _e48 = noise(q_21 * metal::float2(0.053, 0.014), noise_tex, repeat_samp);
    float joint_3 = (0.54 * _e48) + (0.46 * _e43);
    float gully = metal::abs(joint_3 - 0.44);
    float _e68 = noise(metal::float2((q_21.x * 0.021) + (joint_3 * 0.58), (q_21.y * 0.087) + warp), noise_tex, repeat_samp);
    float fold_2 = metal::abs(_e68 - 0.49);
    float _e76 = noise3_((p_51 * 0.098) + metal::float3(warp), noise_tex, repeat_samp);
    float cut_1 = metal::smoothstep(0.014, 0.108, gully);
    float stone_2 = ((0.72 + (0.34 * cut_1)) + (0.63 * (_e76 - 0.5))) + (0.5 * (fold_2 - 0.21));
    float fine = 1.0;
    if (foot < 6.0) {{
        float _e82 = noise3_(p_51 * metal::float3(0.67, 0.88, 0.59), noise_tex, repeat_samp);
        float _e110 = noise(metal::float2(0.096 * q_21.x, (0.37 * q_21.y) + (1.18 * _e76)), noise_tex, repeat_samp);
        fine = 1.0 + ((1.0 - metal::smoothstep(0.7, 6.0, foot)) * ((0.59 * (_e110 - 0.5)) + (0.34 * (_e82 - 0.5))));
    }}
    float _e139 = noise3_(p_51 * 0.0037, noise_tex, repeat_samp);
    float bedrock = (((p_51.y + (0.26 * p_51.x)) - (0.11 * p_51.z)) + (75.0 * _e139)) + (13.0 * _e43);
    float _e155 = noise(metal::float2(0.049 * bedrock, (0.007 * q_21.x) + (_e43 * 0.25)), noise_tex, repeat_samp);
    float _e164 = noise(metal::float2((q_21.x * 0.043) + warp, 0.005 * p_51.y), noise_tex, repeat_samp);
    float splits = metal::abs(_e164 - 0.49);
    metal::float3 patina_1 = metal::mix(metal::float3(0.087, 0.105, 0.126), metal::float3(0.231, 0.204, 0.18), metal::smoothstep(0.14, 0.86, ((0.37 * _e155) + (0.41 * joint_3)) + (0.22 * _e43)));
    float ledge = 1.0 - metal::smoothstep(0.03, 0.12, metal::abs(_e155 - 0.48));
    return ((patina_1 * stone_2) * fine) * ((0.72 + (0.33 * metal::smoothstep(0.012, 0.095, splits))) + (0.1 * ledge));
}}

inline metal::float3 a4_ridge_color(
    metal::float3 p_54,
    metal::float3 n_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {{
    metal::float3 stone = {{}};
    float _e13 = noise((p_54.xz + metal::float2(p_54.y * 0.16, p_54.y * 0.1)) * 0.015, noise_tex, repeat_samp);
    metal::float4 snow = metal::float4(0.0);
    bool has_snow = p_54.y > SNOW_START;
    if (has_snow) {{
        snow = snowpack(p_54, n_22, _e13, noise_tex, repeat_samp);
    }}
    if (has_snow && (snow.w >= 1.0)) {{
        return snow.xyz;
    }}
    float _e17 = noise(p_54.xz * 0.0024, noise_tex, repeat_samp);
    float rock_2 = metal::smoothstep(0.166, 0.51, (1.0 - n_22.y) + (0.163 * _e13));
    metal::float3 grass_lit = metal::float3(0.0);
    if (rock_2 < 1.0) {{
        metal::float3 grass = metal::mix(metal::float3(0.082, 0.123, 0.051), metal::float3(0.011, 0.056, 0.033), metal::smoothstep(0.39, 0.66, (0.4 * _e13) + (0.6 * _e17)));
        float tree_w = metal::smoothstep(0.09, 0.38, _e13) * (1.0 - metal::smoothstep(700.0, 1120.0, p_54.y));
        float trees = 0.87 + (0.29 * _e17);
        if (tree_w > 0.0) {{
            float _e65 = noise((p_54.xz * 0.049) + metal::float2(_e17, 0.08 * p_54.y), noise_tex, repeat_samp);
            trees = metal::mix(trees, 0.49 + (0.92 * _e65), tree_w);
        }}
        grass_lit = grass * trees;
    }}
    metal::float3 ridge_3 = grass_lit;
    if (rock_2 > 0.0) {{
        metal::float4 _e46 = g.origin;
        metal::float4 _e51 = g.eye;
        float scale_1 = metal::length((p_54 - _e46.xyz) - _e51.xyz) * 0.0013;
        metal::float3 _e86 = a4_crags(p_54, scale_1, noise_tex, repeat_samp);
        metal::float3 crag_lit = _e86 * ((0.65 + (0.48 * _e13)) + (0.31 * _e17));
        ridge_3 = (rock_2 >= 1.0) ? crag_lit : metal::mix(grass_lit, crag_lit, rock_2);
    }}
    stone = has_snow ? metal::mix(ridge_3, snow.xyz, snow.w) : ridge_3;
    metal::float3 _e117 = resort_sand(metal::mix(metal::float3(0.5, 0.376, 0.198), stone, metal::smoothstep(0.55, 5.8, p_54.y + (2.0 * _e17))), p_54, n_22, noise_tex, repeat_samp);
    return _e117;
}}

inline metal::float4 a4_hills_fp(
    Surface s_21,
    float footprint,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    device type_15 const& blocks
) {{
    metal::float3 rock = {{}};
    metal::float3 n_32 = metal::normalize(s_21.n);
    metal::float3 p_70 = s_21.local;
    metal::float4 _e8 = g.pavement.inner[0];
    metal::float2 q_25 = metal::float3(p_70).xz - _e8.xy;
    bool airport_1 = ((metal::abs(q_25.x + 150.0) < 710.0) && (metal::abs(q_25.y) < 2210.0)) && (s_21.local[1] > 20.0);
    if (a4_city_floor_hit(p_70, g, blocks)) {{
        float _e75 = slab_finish(p_70.xz, footprint, noise_tex, repeat_samp);
        rock = metal::float3(0.29, 0.28, 0.26) * _e75;
    }} else {{
        rock = a4_ridge_color(p_70, n_32, g, noise_tex, repeat_samp);
    }}
    if (airport_1) {{
        metal::float3 _e62 = rock;
        metal::float4 _e67 = g.eye;
        metal::float3 _e71 = runway(_e62, q_25, 0.5, metal::length(s_21.p - _e67.xyz), footprint, g, noise_tex, repeat_samp);
        rock = _e71;
    }}
    metal::float4 _e80 = g.sun;
    float _e83 = sat(metal::dot(n_32, _e80.xyz));
    float direct_1 = _e83 * (1.0 - (0.97 * s_21.paint.w));
    metal::float4 _e96 = g.sun;
    float _e106 = g.sun.y;
    float _e113 = noise((metal::float3(p_70).xz + ((_e96.xz * (2600.0 - s_21.local[1])) / metal::float2(metal::max(0.02, _e106)))) * 0.0005, noise_tex, repeat_samp);
    float cloud = 1.0 - (0.52 * metal::smoothstep(0.42, 0.72, _e113));
    float _e119 = twilight(g);
    metal::float3 _e128 = sunColor(g);
    metal::float3 _e138 = late_fill(g);
    metal::float3 lit_8 = (rock * (1.0 - (s_21.paint.w * 0.2))) * ((_e128 * ((direct_1 * (1.19 + (0.64 * _e119))) * cloud)) + (((_e138 * metal::float3(0.184, 0.225, 0.266)) * (0.67 + (0.33 * n_32.y))) * (1.0 - (_e119 * (0.51 - (0.31 * direct_1))))));
    metal::float3 _e164 = fog(lit_8, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e165 = tonemap(_e164);
    return _e165;
}}

inline metal::float4 a4_hills(
    Surface s_21,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    device type_15 const& blocks
) {{
    metal::float3 _e28 = metal::fwidth(s_21.local);
    float footprint = metal::max(0.01, metal::length(_e28));
    return a4_hills_fp(s_21, footprint, g, noise_tex, repeat_samp, twilight_map, sky_volume, blocks);
}}

inline metal::float3 a4_terrain_radiance(
    metal::float3 albedo,
    metal::float3 p_14,
    metal::float3 n_3,
    float dist,
    float sunlit,
    metal::float3 transfer,
    float jet,
    float contact,
    constant Globals& g
) {{
    metal::float3 ambient = {{}};
    metal::float3 lit = {{}};
    float visibility_2 = sunlit;
    float _e13 = sat(n_3.y);
    float day = {day_expr};
    float _e21 = {clim_expr};
    float _e24 = sat(_e21 - 1.0);
    metal::float3 sky_1 = metal::mix(metal::float3(0.149, 0.157, 0.196), metal::float3(0.157, 0.207, 0.271), day);
    ambient = ((sky_1 * (0.53 + (0.47 * _e13))) + metal::float3(0.038, 0.042, 0.043)) + transfer;
    metal::float4 _e136 = g.sun;
    float incidence = sat(metal::dot(n_3, _e136.xyz));
    float _e177 = g.sun.y;
    float _e184 = {clim_expr};
    float _e185 = sat(_e184);
    float lowSun = (1.0 - metal::smoothstep(0.13, 0.59, _e177)) * (1.0 - _e185);
    float _e189 = twilight(g);
    float beam = incidence * visibility_2;
    metal::float3 _e191 = sunColor(g);
    metal::float3 diffuse = _e191 * (((1.38 + (0.87 * lowSun)) + (0.59 * _e189)) * beam);
    metal::float3 _e201 = late_fill(g);
    ambient = ambient * _e201;
    float _e211 = g.controls.w;
    float _e219 = g.power.w;
    float penumbra = ((1.0 - jet) * metal::smoothstep(0.9, 0.995, _e211)) * (1.0 - metal::smoothstep(4.0, 12.0, _e219));
    float skyVis = visibility_2 * (jet + penumbra);
    float dusk_loss = 0.51 - (0.42 * metal::smoothstep(0.0, 0.37, incidence * skyVis));
    ambient = ambient * (1.0 - (_e189 * dusk_loss));
    float _e241 = sat(skyVis);
    ambient = ambient * (1.0 - ((0.26 * (1.0 - _e241)) * (0.46 + (0.54 * _e13))));
    metal::float3 fill_1 = ambient + (sky_1 * (((0.18 * _e189) * penumbra) * visibility_2));
    lit = albedo * ((metal::max(fill_1, metal::float3(0.036)) * contact) + (diffuse * jet));
    if (((_e24 > 0.0) && (_e13 > 0.58)) && (dist < 850.0)) {{
        metal::float4 _e280 = g.origin;
        metal::float4 _e284 = g.eye;
        metal::float3 v_26 = metal::normalize((_e280.xyz + _e284.xyz) - p_14);
        float _e290 = sat(metal::dot(v_26, n_3));
        float sheen = 0.045 + (0.215 * metal::pow(1.0 - _e290, 4.0));
        float water_2 = (_e24 * metal::smoothstep(0.58, 0.97, _e13)) * (1.0 - metal::smoothstep(180.0, 850.0, dist));
        metal::float3 _e309 = lit;
        metal::float3 _e313 = horizon(g);
        lit = metal::mix(_e309, (0.8 * _e309) + ((_e313 * sheen) * 0.56), water_2);
    }}
    return lit;
}}

inline metal::float4 a4_terrain(
    Surface s_22,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    device type_15 const& blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    constant _mslBufferSizes& _buffer_sizes
) {{
    metal::float3 n_27 = district_normal(s_22.n, s_22.local, false, g);
    metal::float3 p_72 = s_22.local;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01, metal::length(_e54));
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0) < 710.0) && (metal::abs(runway_q.y) < 2210.0);
    if ((dist_16 >= 5180.0) && !(airport_2)) {{
        return a4_hills_fp(s_22, footprint_1, g, noise_tex, repeat_samp, twilight_map, sky_volume, blocks);
    }}
    float jet_1 = 1.0;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = ((airport_2 && (_e108 < 0.5)) && (_e115 > 0.9)) && (_e122 < 12.0);
    float _e128 = flight_sun(s_22.p, g, shadow_tex, shadow_sampler);
    if (landing_1) {{
        jet_1 = _e128;
    }}
    float _e131 = crown_sun(p_72, dist_16, g, shadow_sampler, leafDepth);
    float vis_3 = (landing_1 ? 1.0 : _e128) * _e131;
    float _e157 = detail_sun(p_72, dist_16, g, nativeScene);
    vis_3 = vis_3 * _e157;
    float _e163 = g.optics.x;
    if (_e163 < 0.5) {{
        float _e167 = district_shadow(s_22.p, g, shadow_sampler, district_depth);
        vis_3 = vis_3 * _e167;
    }} else {{
        float _e173 = g.origin.w;
        if (_e173 < 0.5) {{
            float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
            vis_3 = vis_3 * _e176;
        }}
    }}
    float _e226 = fbm(p_72.xz * 0.00073, noise_tex, repeat_samp);
    float _e231 = sun_visibility(p_72, g, noise_tex, repeat_samp);
    float light_5 = (0.9 + (0.1 * _e226)) * _e231;
    metal::float3 c_23 = {{}};
    if (metal::all(metal::abs(runway_q) < _e70.zw)) {{
        float _e1039 = noise(p_72.xz * 0.84, noise_tex, repeat_samp);
        c_23 = runway(metal::float3(0.0), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
        if (dist_16 < 380.0) {{
            float _e1046 = noise(p_72.xz * 3.31, noise_tex, repeat_samp);
            c_23 = c_23 * (0.92 + (_e1046 * 0.16));
        }}
        vis_3 = vis_3 * (1.0 - (0.97 * s_22.paint.w));
        float _e1070 = gear_contact(s_22.p, g);
        metal::float3 _e1071 = a4_terrain_radiance(c_23, p_72, n_27, dist_16, light_5 * vis_3, s_22.paint.xyz, jet_1, _e1070, g);
        metal::float3 _e1073 = fog(_e1071, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        return tonemap(_e1073);
    }}
    bool city_hit = a4_city_floor_hit(p_72, g, blocks);
    if (city_hit && (p_72.y <= 540.0)) {{
        vis_3 = vis_3 * (1.0 - (0.97 * s_22.paint.w));
        float contact_vis = a4_street_vis(p_72, dist_16, blocks);
        float _e75 = slab_finish(p_72.xz, footprint_1, noise_tex, repeat_samp);
        c_23 = (metal::float3(0.29, 0.28, 0.26) * _e75) * contact_vis;
    }} else {{
        float exposed = 1.0;
        float _e1088 = fbm((p_72.xz + metal::float2(p_72.y * 0.21, p_72.y * 0.14)) * 0.026, noise_tex, repeat_samp);
        float _e1092 = n_27.y;
        float rock_3 = metal::smoothstep(0.196, 0.517, (1.0 - _e1092) + (0.16 * _e1088));
        float _e1102 = fbm(p_72.xz * 0.0031, noise_tex, repeat_samp);
        metal::float3 fields = metal::mix(metal::float3(0.067, 0.133, 0.047), metal::float3(0.36, 0.32, 0.137), _e1102 * _e1102);
        c_23 = metal::mix(fields, metal::float3(0.013, 0.066, 0.042), metal::smoothstep(0.46, 0.66, (_e1088 * 0.41) + (_e1102 * 0.59)));
        c_23 = metal::mix(c_23, metal::float3(0.148, 0.136, 0.115) * (0.53 + (_e1088 * 0.97)), rock_3);
        c_23 = metal::mix(metal::float3(0.61, 0.467, 0.261) * (0.79 + (0.26 * _e1088)), c_23, metal::smoothstep(0.55, 5.8, p_72.y + (2.0 * _e1102)));
        float _e1173 = fbm(metal::float2((p_72.x * 0.031) + (p_72.z * 0.026), (p_72.y * 0.064) + (metal::sin(p_72.z * 0.004) * 0.66)), noise_tex, repeat_samp);
        float _e1186 = fbm(metal::float2((p_72.z + (p_72.x * 0.67)) * 0.018, (p_72.y * 0.009) + _e1102), noise_tex, repeat_samp);
        c_23 = c_23 * ((0.4 + (_e1088 * 0.45)) + (_e1173 * 0.27));
        if (rock_3 > 0.0) {{
            float _e1204 = fbm(metal::float2((p_72.x - p_72.z) * 0.02, ((p_72.y + (p_72.x * 0.037)) + (p_72.z * 0.17)) * 0.151), noise_tex, repeat_samp);
            c_23 = c_23 * metal::mix(1.0, (0.49 + (_e1186 * 0.52)) + (_e1204 * 0.44), rock_3);
        }}
        float grove = ((1.0 - metal::smoothstep(0.31, 0.58, 1.0 - _e1092)) * metal::smoothstep(15.0, 100.0, p_72.y)) * (1.0 - metal::smoothstep(760.0, 1190.0, p_72.y));
        float grove_w = grove * metal::smoothstep(0.32, 0.65, _e1102);
        if (grove_w > 0.0) {{
            float _e1254 = noise(p_72.xz * 0.25, noise_tex, repeat_samp);
            c_23 = metal::mix(c_23, metal::float3(0.013, 0.067, 0.034) * (0.48 + (_e1254 * 0.91)), grove_w);
        }}
        float _e1283 = fbm(metal::float2((((p_72.x * 0.75) - p_72.z) * 0.0065) + (_e1102 * 0.82), (p_72.y + (p_72.z * 0.26)) * 0.019), noise_tex, repeat_samp);
        float local_7 = 1.0;
        if (grove > 0.0) {{
            float _e1289 = noise((p_72.xz * 0.134) + metal::float2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise(p_72.xz * 0.284, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39 * _e1293);
            local_7 = metal::mix(1.0, 0.32 + (0.99 * canopy), grove);
        }}
        c_23 = c_23 * ((local_7 * (0.75 + (0.43 * _e1283))) * (0.88 + (0.22 * _e1186)));
        float outcrop_w = (0.84 * rock_3) * (1.0 - metal::smoothstep(890.0, 1270.0, (p_72.y - (400.0 * rock_3)) + ((_e1088 - 0.5) * 262.0)));
        if (outcrop_w > 0.0) {{
            metal::float3 _e1315 = a4_crags(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61 + (0.57 * _e1283)) + (0.35 * _e1088));
            c_23 = metal::mix(c_23, outcrop, outcrop_w);
        }}
        c_23 = c_23 * (1.0 - ((0.19 * metal::smoothstep(0.42, 0.76, _e1173)) * rock_3));
        if (p_72.y > SNOW_START) {{
            metal::float4 _e1357 = snowpack(p_72, n_27, _e1088, noise_tex, repeat_samp);
            c_23 = metal::mix(c_23, _e1357.xyz, _e1357.w);
            exposed = 1.0 - _e1357.w;
        }}
        if ((rock_3 * exposed) > 0.001) {{
            metal::float3 _e1371 = rock_face(p_72, n_27, footprint_1, noise_tex, repeat_samp);
            n_27 = metal::normalize(metal::mix(n_27, _e1371, rock_3 * exposed));
        }}
        vis_3 = vis_3 * (1.0 - (0.97 * s_22.paint.w));
        if (city_hit) {{
            float contact_vis = a4_street_vis(p_72, dist_16, blocks);
            float _e75 = slab_finish(p_72.xz, footprint_1, noise_tex, repeat_samp);
            c_23 = (metal::float3(0.29, 0.28, 0.26) * _e75) * contact_vis;
        }} else {{
            c_23 = c_23 * (1.0 - (0.2 * s_22.paint.w));
            bool in_high_lake = false;
            bool west = false;
            if ((p_72.y > 690.0) && (p_72.y < 1292.0)) {{
                west = (((p_72.x + 6800.0) * (p_72.x + 6800.0)) + ((p_72.z - 4340.0) * (p_72.z - 4340.0))) < 8317440.0;
                bool east_2 = (((p_72.x - 8920.0) * (p_72.x - 8920.0)) + ((p_72.z + 7930.0) * (p_72.z + 7930.0))) < 7182400.0;
                in_high_lake = west || east_2;
            }}
            bool in_beach = (p_72.y < 5.9) && (dist_16 < 740.0);
            bool need_tide = (p_72.y > -2.5) && (p_72.y < 2.48);
            bool need_e1395 = need_tide || in_high_lake || in_beach;
            float _e1395 = 0.0;
            if (need_e1395) {{
                _e1395 = noise(p_72.xz * 0.72, noise_tex, repeat_samp);
            }}
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68, 0.95, _e1589) * metal::smoothstep(2.0, 8.0, p_72.y)) * (1.0 - metal::smoothstep(670.0, 1010.0, p_72.y));
            metal::float3 _e1685 = street_contact(p_72, dist_16, blocks, _buffer_sizes);
            float lotMask = metal::smoothstep(0.87, 0.98, _e1589) * metal::smoothstep(1.3, 3.5, p_72.y);
            bool need_e1619 = (flats > 0.0) || ((_e1685.z > 0.0) && (lotMask > 0.0));
            bool need_e1399 = need_e1395 || need_e1619;
            float _e1399 = 0.0;
            if (need_e1399) {{
                _e1399 = noise(p_72.xz * 0.121, noise_tex, repeat_samp);
            }}
            if (in_high_lake) {{
                float h_10 = p_72.y - (west ? 738.0 : 1264.0);
                float rim_4 = (metal::smoothstep(-1.0, 0.3, h_10) * (1.0 - metal::smoothstep(0.75, 6.8, h_10 + (_e1399 * 2.0)))) * 0.88;
                metal::float3 gravel = metal::mix(metal::float3(0.14, 0.127, 0.095), metal::float3(0.32, 0.285, 0.216), _e1395);
                c_23 = metal::mix(c_23, gravel * (0.55 + (0.45 * metal::smoothstep(0.2, 2.1, h_10))), rim_4);
            }}
            float tide = 0.0;
            if (need_tide) {{
                float wetline = (p_72.y + (0.54 * _e1395)) + (0.71 * _e1399);
                tide = (1.0 - metal::smoothstep(1.0, 2.48, wetline)) * metal::smoothstep(-2.5, 0.0, p_72.y);
                c_23 = c_23 * (1.0 - (tide * 0.47));
            }}
            if (in_beach) {{
                float beach = 1.0 - metal::smoothstep(1.9, 5.9, p_72.y);
                metal::float2 _e1517 = rotate(p_72.xz, 0.61);
                metal::float2 dunes = _e1517 * metal::float2(0.57, 2.29);
                float _e1528 = noise(dunes * 0.077, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07 * _e1399)) + (_e1528 * 6.42));
                float _e1536 = noise(p_72.xz * 7.25, noise_tex, repeat_samp);
                float close = 1.0 - metal::smoothstep(0.08, 0.41, footprint_1);
                float grain_4 = ((0.28 * (_e1536 - 0.5)) - (0.33 * metal::smoothstep(0.83, 0.97, _e1536))) * close;
                float line_1 = 0.16 * metal::smoothstep(0.66, 0.81, _e1395);
                c_23 = c_23 * (1.0 + ((beach * ((((0.064 * dune) + grain_4) + (0.14 * (_e1399 - 0.5))) - line_1)) * (1.0 - metal::smoothstep(430.0, 740.0, dist_16))));
                c_23 = c_23 + ((metal::float3(0.004, 0.012, 0.02) * beach) * tide);
            }}
            bool need_e1624 = ((flats > 0.0) && (footprint_1 < 0.8)) || ((_e1685.y > 0.0) && (lotMask > 0.0));
            float _e1619 = 0.0;
            float _e1624 = 0.0;
            if (need_e1619 || need_e1624) {{
                metal::float2 _e1605 = rotate(p_72.xz, 0.417);
                if (need_e1619) {{
                    _e1619 = noise((_e1605 * 0.109) + metal::float2(_e1399 * 0.24), noise_tex, repeat_samp);
                }}
                if (need_e1624) {{
                    _e1624 = noise(_e1605 * metal::float2(0.61, 1.31), noise_tex, repeat_samp);
                }}
                if (flats > 0.0) {{
                    float fieldWear = metal::smoothstep(0.43, 0.8, ((0.41 * _e1102) + (0.35 * _e1619)) + (0.24 * _e1399));
                    metal::float3 turf = metal::mix(metal::float3(0.041, 0.088, 0.034), metal::float3(0.252, 0.2, 0.091), fieldWear);
                    c_23 = metal::mix(c_23, turf, (0.42 * flats) * (1.0 - (0.72 * grove)));
                    float detail_m = 0.34 * (_e1619 - 0.5);
                    if (footprint_1 < 2.2) {{
                        float _e1612 = noise((_e1605 * metal::float2(0.064, 0.48)) + metal::float2(_e1283), noise_tex, repeat_samp);
                        detail_m = detail_m + ((0.23 * (_e1612 - 0.5)) * (1.0 - metal::smoothstep(0.6, 2.2, footprint_1)));
                    }}
                    if (footprint_1 < 0.8) {{
                        detail_m = detail_m + ((0.24 * (_e1624 - 0.5)) * (1.0 - metal::smoothstep(0.18, 0.8, footprint_1)));
                    }}
                    c_23 = c_23 * (1.0 + (flats * detail_m));
                }}
            }}
            c_23 = a4_neighbourhood(c_23, p_72, noise_tex, repeat_samp);
            if ((_e1685.z > 0.0) && (lotMask > 0.0)) {{
                c_23 = metal::mix(c_23, metal::float3(0.029, 0.086, 0.024) * (0.66 + (0.72 * _e1619)), (_e1685.z * lotMask) * 0.93);
            }}
            if ((_e1685.y > 0.0) && (lotMask > 0.0)) {{
                metal::float2 slab_2 = p_72.xz / metal::float2(3.6);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::float2(0.5)) * 3.6;
                float cut_2 = (1.0 - metal::smoothstep(0.009, 0.024 + (footprint_1 * 0.45), metal::min(joint_6.x, joint_6.y))) * (1.0 - metal::smoothstep(0.05, 0.47, footprint_1));
                float _e1753 = noise(metal::floor(slab_2 + metal::float2(0.5)), noise_tex, repeat_samp);
                metal::float3 cement = metal::float3(0.272, 0.264, 0.244) * (((0.73 + (0.18 * _e1753)) + (0.32 * _e1624)) - (0.29 * cut_2));
                c_23 = metal::mix(c_23, cement, _e1685.y * lotMask);
            }}
            c_23 = c_23 * _e1685.x;
            c_23 = resort_sand(c_23, p_72, n_27, noise_tex, repeat_samp);
        }}
    }}
    metal::float4 _e_cs = g.parallel_field;
    if ((metal::min(metal::abs(runway_q.x), metal::abs(runway_q.x + _e_cs.x)) <= 550.0) && (metal::abs(runway_q.y) <= 2180.0)) {{
        float _e1787 = noise(p_72.xz * 0.84, noise_tex, repeat_samp);
        c_23 = runway(c_23, runway_q, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
    }}
    if (dist_16 < 380.0) {{
        float _e1794 = noise(p_72.xz * 3.31, noise_tex, repeat_samp);
        c_23 = c_23 * (0.92 + (_e1794 * 0.16));
    }}
    if ((dist_16 > 3290.0) && !(airport_2)) {{
        metal::float3 _e1812 = a4_terrain_radiance(c_23, p_72, n_27, dist_16, light_5 * vis_3, s_22.paint.xyz, 1.0, 1.0, g);
        metal::float3 _e1814 = fog(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1815 = tonemap(_e1814);
        metal::float4 _e1816 = a4_hills_fp(s_22, footprint_1, g, noise_tex, repeat_samp, twilight_map, sky_volume, blocks);
        return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0, 5180.0, dist_16));
    }}
    float contact_1 = 1.0;
    if (landing_1) {{
        contact_1 = gear_contact(s_22.p, g);
    }}
    metal::float3 _e3040 = a4_terrain_radiance(c_23, p_72, n_27, dist_16, light_5 * vis_3, s_22.paint.xyz, jet_1, contact_1, g);
    metal::float3 _e3051 = fog(_e3040, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    return tonemap(_e3051);
}}
"""


def transform(src: str, lib: str) -> str:
    """Apply A4 terrain & reflected-terrain fast-path to F `daylight`/`clear_dusk` MSL."""
    if not isinstance(src, str) or not isinstance(lib, str):
        raise TypeError("src and lib must be str")
    if lib not in _ALLOWED_LIBS:
        return src

    day_expr, clim_expr, tr_clim = _validate_source_anchors(src, lib)

    # 1. Replace terrainReturn (reflected terrain hit in scene_ray)
    tr_start, tr_end, _, _ = _extract_terrain_return_climate(src)
    out = src[:tr_start] + _build_terrain_return(tr_clim) + src[tr_end:]

    # 2. Insert A4 terrain/hills helpers immediately after hills(...)
    _, hills_end, _ = _extract_function(out, "metal::float4 hills")
    out = out[:hills_end] + "\n" + _build_a4_helpers(day_expr, clim_expr) + out[hills_end:]

    # 3. Redirect ridge_fs -> a4_hills
    r_start, r_end, r_fn = _extract_function(out, "fragment ridge_fsOutput ridge_fs")
    r_old = "metal::float4 _e1 = hills(s_5, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);"
    r_new = "metal::float4 _e1 = a4_hills(s_5, g, noise_tex, repeat_samp, twilight_map, sky_volume, blocks);"
    _demand(r_fn.count(r_old) == 1, "ridge_fs replace anchor")
    out = out[:r_start] + r_fn.replace(r_old, r_new, 1) + out[r_end:]

    # 4. Redirect mirror_ridge_fs -> a4_hills
    mr_start, mr_end, mr_fn = _extract_function(out, "fragment mirror_ridge_fsOutput mirror_ridge_fs")
    mr_old = "metal::float4 _e5 = hills(s_6, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);"
    mr_new = "metal::float4 _e5 = a4_hills(s_6, g, noise_tex, repeat_samp, twilight_map, sky_volume, blocks);"
    _demand(mr_fn.count(mr_old) == 1, "mirror_ridge_fs replace anchor")
    out = out[:mr_start] + mr_fn.replace(mr_old, mr_new, 1) + out[mr_end:]

    # 5. Redirect terrain_fs -> a4_terrain
    t_start, t_end, t_fn = _extract_function(out, "fragment terrain_fsOutput terrain_fs")
    t_old = "metal::float4 _e5 = landscape(_e4, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes);"
    t_new = "metal::float4 _e5 = a4_terrain(_e4, g, noise_tex, repeat_samp, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, nativeScene, surfaceColors, blocks, leafDepth, _buffer_sizes);"
    _demand(t_fn.count(t_old) == 1, "terrain_fs replace anchor")
    out = out[:t_start] + t_fn.replace(t_old, t_new, 1) + out[t_end:]

    return out
