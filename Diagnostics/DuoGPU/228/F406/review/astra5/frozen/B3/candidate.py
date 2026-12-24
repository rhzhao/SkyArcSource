"""DuoGPU 228 F4-6 B3: Main-view (facade_fs) SIMD homogeneous fast paths & thread collaboration.

Pure, side-effect-free transformation `transform(src: str, lib: str) -> str` on frozen F sources.
Only transforms `daylight` and `clear_dusk`; returns all other libraries unchanged.
"""

from __future__ import annotations

import re

_TARGET_LIBS = frozenset({"daylight", "clear_dusk"})


def _demand(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(f"B3 anchor check failed: {msg}")


def _extract_function(src: str, sig: str) -> str:
    count = src.count(sig)
    _demand(count == 1, f"expected 1 occurrence of '{sig}', found {count}")
    start = src.index(sig)
    brace = src.index("{", start)
    depth = 0
    for idx in range(brace, len(src)):
        ch = src[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[start : idx + 1]
    raise ValueError(f"B3 anchor check failed: unclosed function '{sig}'")


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    _demand(count == 1, f"{label}: expected 1 match, found {count}")
    return text.replace(old, new, 1)


def _build_f1_b3_bed(bed_fn: str) -> str:
    old = """    metal::int2 m = static_cast<metal::int2>(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::uint2(m + metal::int2(1)), 0);
    float e = _e48.x;"""
    new = """    metal::int2 m = static_cast<metal::int2>(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    bool _b3_ok = metal::isfinite(uv_5.x) && metal::isfinite(uv_5.y) && (m.x >= 0) && (m.y >= 0);
    uint _b3_mx = static_cast<uint>(m.x);
    uint _b3_my = static_cast<uint>(m.y);
    uint _b3_mx0 = metal::simd_broadcast_first(_b3_mx);
    uint _b3_my0 = metal::simd_broadcast_first(_b3_my);
    float a_11 = 0.0;
    float b_3 = 0.0;
    float c_25 = 0.0;
    float e = 0.0;
    if (metal::simd_all(_b3_ok && (_b3_mx == _b3_mx0) && (_b3_my == _b3_my0))) {
        metal::uint2 _b3_um = metal::uint2(_b3_mx0, _b3_my0);
        if (metal::simd_is_first()) {
            a_11 = height_tex.read(_b3_um, 0).x;
            b_3 = height_tex.read(_b3_um + metal::uint2(1u, 0u), 0).x;
            c_25 = height_tex.read(_b3_um + metal::uint2(0u, 1u), 0).x;
            e = height_tex.read(_b3_um + metal::uint2(1u, 1u), 0).x;
        }
        a_11 = metal::simd_broadcast_first(a_11);
        b_3 = metal::simd_broadcast_first(b_3);
        c_25 = metal::simd_broadcast_first(c_25);
        e = metal::simd_broadcast_first(e);
    } else {
        metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);
        a_11 = _e25.x;
        metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);
        b_3 = _e33.x;
        metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);
        c_25 = _e41.x;
        metal::float4 _e48 = height_tex.read(metal::uint2(m + metal::int2(1)), 0);
        e = _e48.x;
    }"""
    fn = _replace_once(bed_fn, "float bed(", "inline float f1_b3_bed(", "bed sig")
    fn = _replace_once(fn, old, new, "bed body")
    return fn


def _build_f1_b3_ground_radiance(gr_fn: str) -> str:
    fn = _replace_once(
        gr_fn,
        "metal::float3 ground_radiance(",
        "inline metal::float3 f1_b3_ground_radiance(",
        "ground_radiance sig",
    )
    fn = _replace_once(
        fn,
        "float _e70 = bed(p_14.xz, height_tex);",
        "float _e70 = f1_b3_bed(p_14.xz, height_tex);",
        "ground_radiance bed call",
    )
    return fn


def _build_f1_b3_land_radiance(lr_fn: str) -> str:
    fn = _replace_once(
        lr_fn,
        "metal::float3 land_radiance(",
        "inline metal::float3 f1_b3_land_radiance(",
        "land_radiance sig",
    )
    fn = _replace_once(
        fn,
        "metal::float3 _e9 = ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex);",
        "metal::float3 _e9 = f1_b3_ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex);",
        "land_radiance ground_radiance call",
    )
    return fn


def _build_f1_b3_town_sun(ts_fn: str) -> str:
    m = re.search(
        r"    metal::uint2 cell_1 = static_cast<metal::uint2>\(\(p_24\.xz \+ metal::float2\(24576\.0\)\) / metal::float2\(64\.0\)\);\n"
        r"    float _e30 = blocks\[cell_1\.x \+ \(768u \* cell_1\.y\)\]\.z;\n"
        r"    uint limits = static_cast<uint>\(_e30\);\n"
        r"    float _e39 = (g\.sun\.w|0\.24f);\n"
        r"    uint packed_1 = \(_e39 > 0\.5\) \? \(limits & 4095u\) : \(limits >> 12u\);\n"
        r"    if \(p_24\.y >= \(static_cast<float>\(packed_1\) - 8\.0\)\) \{\n"
        r"        return 1\.0;\n"
        r"    \}",
        ts_fn,
    )
    _demand(m is not None, "town_sun cell/limit block")
    sun_w_expr = m.group(1)
    new_block = (
        "    metal::uint2 cell_1 = static_cast<metal::uint2>((p_24.xz + metal::float2(24576.0)) / metal::float2(64.0));\n"
        "    uint _b3_cell = cell_1.x + (768u * cell_1.y);\n"
        "    bool _b3_in = (metal::abs(p_24.x) < 24576.0) && (metal::abs(p_24.z) < 24576.0) && (_b3_cell < 589824u);\n"
        "    uint _b3_cell0 = metal::simd_broadcast_first(_b3_cell);\n"
        "    float _e30 = 0.0;\n"
        "    if (metal::simd_all(_b3_in && (_b3_cell == _b3_cell0))) {\n"
        "        if (metal::simd_is_first()) {\n"
        "            _e30 = blocks[_b3_cell0].z;\n"
        "        }\n"
        "        _e30 = metal::simd_broadcast_first(_e30);\n"
        "    } else {\n"
        "        _e30 = blocks[_b3_cell].z;\n"
        "    }\n"
        "    uint limits = static_cast<uint>(_e30);\n"
        f"    float _e39 = {sun_w_expr};\n"
        "    uint packed_1 = (_e39 > 0.5) ? (limits & 4095u) : (limits >> 12u);\n"
        "    float _b3_roof = static_cast<float>(packed_1) - 8.0;\n"
        "    if (metal::simd_all(p_24.y >= _b3_roof)) {\n"
        "        return 1.0;\n"
        "    }\n"
        "    if (p_24.y >= _b3_roof) {\n"
        "        return 1.0;\n"
        "    }"
    )
    fn = _replace_once(ts_fn, "float town_sun(", "inline float f1_b3_town_sun(", "town_sun sig")
    fn = _replace_once(fn, m.group(0), new_block, "town_sun body")
    return fn


def _build_f1_b3_ridge_eclipse(re_fn: str) -> str:
    m = re.search(
        r"            float _e38 = g\.canopy_origin\.x;\n"
        r"            metal::float4 h_7 = blocks\[\(static_cast<uint>\(_e38\) - 16384u\) \+ static_cast<uint>\(cell_2\.x \+ \(128 \* cell_2\.y\)\)\];\n"
        r"            float _e57 = (g\.sun\.w|0\.24f);\n"
        r"            if \(p_32\.y >= \(\(_e57 > 0\.5\) \? h_7\.x : h_7\.y\)\) \{\n"
        r"                return 0\.0;\n"
        r"            \}",
        re_fn,
    )
    _demand(m is not None, "ridge_eclipse cell block")
    sun_w_expr = m.group(1)
    new_block = (
        "            float _e38 = g.canopy_origin.x;\n"
        "            uint _b3_rcell = static_cast<uint>(cell_2.x + (128 * cell_2.y));\n"
        "            bool _b3_rok = metal::isfinite(p_32.x) && metal::isfinite(p_32.z) && (_b3_rcell < 16384u);\n"
        "            uint _b3_rcell0 = metal::simd_broadcast_first(_b3_rcell);\n"
        "            metal::float4 h_7 = metal::float4(0.0);\n"
        "            if (metal::simd_all(_b3_rok && (_b3_rcell == _b3_rcell0))) {\n"
        "                if (metal::simd_is_first()) {\n"
        "                    h_7 = blocks[(static_cast<uint>(_e38) - 16384u) + _b3_rcell0];\n"
        "                }\n"
        "                h_7 = metal::simd_broadcast_first(h_7);\n"
        "            } else {\n"
        "                h_7 = blocks[(static_cast<uint>(_e38) - 16384u) + _b3_rcell];\n"
        "            }\n"
        f"            float _e57 = {sun_w_expr};\n"
        "            float _b3_rceil = (_e57 > 0.5) ? h_7.x : h_7.y;\n"
        "            if (metal::simd_all(p_32.y >= _b3_rceil)) {\n"
        "                return 0.0;\n"
        "            }\n"
        "            if (p_32.y >= _b3_rceil) {\n"
        "                return 0.0;\n"
        "            }"
    )
    fn = _replace_once(
        re_fn, "float ridge_eclipse(", "inline float f1_b3_ridge_eclipse(", "ridge_eclipse sig"
    )
    fn = _replace_once(fn, m.group(0), new_block, "ridge_eclipse body")
    return fn


def _build_f1_b3_building_eclipse(be_fn: str) -> str:
    old = """    float _e1 = ridge_eclipse(p_33, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    float _e7 = g.optics.x;
    if ((_e1 <= 0.0) || (_e7 < 0.5)) {
        return _e1;
    }
    float _e14 = bed(p_33.xz, height_tex);
    float rise_1 = p_33.y - metal::max(0.0, _e14);
    if (rise_1 <= 1.5) {
        return _e1;
    }"""
    new = """    float _e1 = f1_b3_ridge_eclipse(p_33, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    float _e7 = g.optics.x;
    if (metal::simd_all((_e1 <= 0.0) || (_e7 < 0.5))) {
        return _e1;
    }
    if ((_e1 <= 0.0) || (_e7 < 0.5)) {
        return _e1;
    }
    float _e14 = f1_b3_bed(p_33.xz, height_tex);
    float rise_1 = p_33.y - metal::max(0.0, _e14);
    if (metal::simd_all(rise_1 <= 1.5)) {
        return _e1;
    }
    if (rise_1 <= 1.5) {
        return _e1;
    }"""
    fn = _replace_once(
        be_fn,
        "float building_eclipse(",
        "inline float f1_b3_building_eclipse(",
        "building_eclipse sig",
    )
    fn = _replace_once(fn, old, new, "building_eclipse body")
    return fn


def _build_f1_b3_street_contact(sc_fn: str) -> str:
    old = """    metal::uint2 tile_2 = static_cast<metal::uint2>((p_29.xz + metal::float2(24576.0)) / metal::float2(64.0));
    metal::float4 h_6 = blocks[tile_2.x + (768u * tile_2.y)];
    bool loop_init_6 = true;
    while(true) {
        if (!loop_init_6) {
            uint _e183 = j_1;
            j_1 = _e183 + 1u;
        }
        loop_init_6 = false;
        uint _e43 = j_1;
        if (_e43 < static_cast<uint>(h_6.y)) {
        } else {
            break;
        }
        {
            uint _e50 = j_1;
            uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);
            metal::float4 b_7 = blocks[index_3];
            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0) {
                continue;
            }
            metal::float4 halfSize = blocks[index_3 + 1u];
            metal::float2 u_6 = metal::float2(b_7.w, halfSize.w);
            metal::float2 q_16 = p_29.xz - b_7.xz;
            metal::float2 along = metal::float2(metal::dot(q_16, u_6), metal::dot(q_16, metal::float2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::float2(0.0));
            float above_1 = (p_29.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_29.y;
            float weight = (1.0 - metal::smoothstep(0.0, 1.2, above_1)) * (1.0 - metal::smoothstep(1.0, 4.0, below));
            float edge_3 = metal::max(gap.x, gap.y);
            float key = metal::fract(metal::dot(b_7.xz, metal::float2(0.1721, 0.2941)));
            float apron = ((halfSize.y > 6.0) || (metal::min(halfSize.x, halfSize.z) > 10.0)) ? (3.85 + (key * 0.78)) : (1.22 + (key * 0.94));
            float path_1 = (1.0 - metal::smoothstep(apron - 0.25, apron + 0.31, edge_3)) * weight;
            float _e144 = paved;
            paved = metal::max(_e144, path_1);
            float width_1 = 2.46 + (key * 0.97);
            float garden = (1.0 - metal::smoothstep(width_1 - 0.38, width_1, edge_3)) * weight;
            float _e156 = planted;
            planted = metal::max(_e156, garden * (0.52 + (0.48 * key)));
            float reach_8 = metal::clamp(halfSize.y * 0.49, 1.65, 4.99);
            float _e169 = visibility;
            float _e174 = sat(metal::length(gap) / reach_8);
            float _e177 = sq(1.0 - _e174);
            visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));
        }
        LOOP_IS_BOUNDED
    }"""
    new = """    metal::uint2 tile_2 = static_cast<metal::uint2>((p_29.xz + metal::float2(24576.0)) / metal::float2(64.0));
    uint _b3_tile = tile_2.x + (768u * tile_2.y);
    bool _b3_tok = (metal::abs(p_29.x) < 24576.0) && (metal::abs(p_29.z) < 24576.0) && (_b3_tile < 589824u);
    uint _b3_tile0 = metal::simd_broadcast_first(_b3_tile);
    if (metal::simd_all(_b3_tok && (_b3_tile == _b3_tile0))) {
        metal::float4 h_6 = metal::float4(0.0);
        if (metal::simd_is_first()) {
            h_6 = blocks[_b3_tile0];
        }
        h_6 = metal::simd_broadcast_first(h_6);
        uint _b3_base = static_cast<uint>(h_6.x);
        uint _b3_cnt = static_cast<uint>(h_6.y);
        for (uint _b3_j = 0u; _b3_j < _b3_cnt; ++_b3_j) {
            uint index_3 = _b3_base + (3u * _b3_j);
            metal::float4 b_7 = metal::float4(0.0);
            float _e61 = 0.0;
            if (metal::simd_is_first()) {
                b_7 = blocks[index_3];
                _e61 = blocks[index_3 + 2u].w;
            }
            _e61 = metal::simd_broadcast_first(_e61);
            if (_e61 < 0.0) {
                continue;
            }
            b_7 = metal::simd_broadcast_first(b_7);
            metal::float4 halfSize = metal::float4(0.0);
            if (metal::simd_is_first()) {
                halfSize = blocks[index_3 + 1u];
            }
            halfSize = metal::simd_broadcast_first(halfSize);
            metal::float2 u_6 = metal::float2(b_7.w, halfSize.w);
            metal::float2 q_16 = p_29.xz - b_7.xz;
            metal::float2 along = metal::float2(metal::dot(q_16, u_6), metal::dot(q_16, metal::float2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::float2(0.0));
            float above_1 = (p_29.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_29.y;
            float weight = (1.0 - metal::smoothstep(0.0, 1.2, above_1)) * (1.0 - metal::smoothstep(1.0, 4.0, below));
            float edge_3 = metal::max(gap.x, gap.y);
            float key = metal::fract(metal::dot(b_7.xz, metal::float2(0.1721, 0.2941)));
            float apron = ((halfSize.y > 6.0) || (metal::min(halfSize.x, halfSize.z) > 10.0)) ? (3.85 + (key * 0.78)) : (1.22 + (key * 0.94));
            float path_1 = (1.0 - metal::smoothstep(apron - 0.25, apron + 0.31, edge_3)) * weight;
            float _e144 = paved;
            paved = metal::max(_e144, path_1);
            float width_1 = 2.46 + (key * 0.97);
            float garden = (1.0 - metal::smoothstep(width_1 - 0.38, width_1, edge_3)) * weight;
            float _e156 = planted;
            planted = metal::max(_e156, garden * (0.52 + (0.48 * key)));
            float reach_8 = metal::clamp(halfSize.y * 0.49, 1.65, 4.99);
            float _e169 = visibility;
            float _e174 = sat(metal::length(gap) / reach_8);
            float _e177 = sq(1.0 - _e174);
            visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));
        }
    } else {
        metal::float4 h_6 = blocks[_b3_tile];
        bool loop_init_6 = true;
        while(true) {
            if (!loop_init_6) {
                uint _e183 = j_1;
                j_1 = _e183 + 1u;
            }
            loop_init_6 = false;
            uint _e43 = j_1;
            if (_e43 < static_cast<uint>(h_6.y)) {
            } else {
                break;
            }
            {
                uint _e50 = j_1;
                uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);
                metal::float4 b_7 = blocks[index_3];
                float _e61 = blocks[index_3 + 2u].w;
                if (_e61 < 0.0) {
                    continue;
                }
                metal::float4 halfSize = blocks[index_3 + 1u];
                metal::float2 u_6 = metal::float2(b_7.w, halfSize.w);
                metal::float2 q_16 = p_29.xz - b_7.xz;
                metal::float2 along = metal::float2(metal::dot(q_16, u_6), metal::dot(q_16, metal::float2(-(u_6.y), u_6.x)));
                metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::float2(0.0));
                float above_1 = (p_29.y - b_7.y) - halfSize.y;
                float below = (b_7.y - halfSize.y) - p_29.y;
                float weight = (1.0 - metal::smoothstep(0.0, 1.2, above_1)) * (1.0 - metal::smoothstep(1.0, 4.0, below));
                float edge_3 = metal::max(gap.x, gap.y);
                float key = metal::fract(metal::dot(b_7.xz, metal::float2(0.1721, 0.2941)));
                float apron = ((halfSize.y > 6.0) || (metal::min(halfSize.x, halfSize.z) > 10.0)) ? (3.85 + (key * 0.78)) : (1.22 + (key * 0.94));
                float path_1 = (1.0 - metal::smoothstep(apron - 0.25, apron + 0.31, edge_3)) * weight;
                float _e144 = paved;
                paved = metal::max(_e144, path_1);
                float width_1 = 2.46 + (key * 0.97);
                float garden = (1.0 - metal::smoothstep(width_1 - 0.38, width_1, edge_3)) * weight;
                float _e156 = planted;
                planted = metal::max(_e156, garden * (0.52 + (0.48 * key)));
                float reach_8 = metal::clamp(halfSize.y * 0.49, 1.65, 4.99);
                float _e169 = visibility;
                float _e174 = sat(metal::length(gap) / reach_8);
                float _e177 = sq(1.0 - _e174);
                visibility = metal::min(_e169, 1.0 - ((0.61 * weight) * _e177));
            }
            LOOP_IS_BOUNDED
        }
    }"""
    fn = _replace_once(
        sc_fn,
        "metal::float3 street_contact(",
        "inline metal::float3 f1_b3_street_contact(",
        "street_contact sig",
    )
    fn = _replace_once(fn, old, new, "street_contact body")
    return fn


def _build_f1_b3_kovik_helpers(kv_fn: str) -> str:
    tile_anchor = """    metal::float2 tangent_1 = metal::normalize(metal::float2(n_15.z, -(n_15.x)) + metal::float2(0.00001));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9) - 0.5);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6) - 0.5);
        float detail_1 = 1.0 - metal::smoothstep(0.07, 0.38, fp_9);
        float _e45 = noise(metal::floor(metal::float2(u_9 * 2.9, p_45.y * 4.6)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0, ((0.88 + (0.23 * _e45)) - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam_2)))) + (0.1 * metal::smoothstep(0.3, 0.5, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
        return _e67;
    }"""
    masonry_anchor = """    metal::float4 _e127 = kovik_pane(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::float2(u_9, p_45.y - 22.25) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::float2(0.5));
    metal::float2 aa_3 = metal::clamp(metal::float2(0.47 * fp_9) / pitch_3, metal::float2(0.002), metal::float2(0.39));
    metal::float2 cover_2 = metal::float2(1.0) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::float2(1.0) - metal::smoothstep((halfPane_1 + metal::float2(0.038)) - aa_3, (halfPane_1 + metal::float2(0.038)) + aa_3, f_8);
    float avg = (4.0 * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49, 2.44, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074, blur_1);
    metal::float3 frames = (k_5 >= 57.0) ? metal::float3(0.075, 0.084, 0.085) : metal::float3(0.64, 0.605, 0.518);
    metal::float2 bars = metal::float2(1.0) - metal::smoothstep(metal::float2(0.009) - aa_3, metal::float2(0.017) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0 - metal::smoothstep(0.07, 0.48, fp_9));
    float lintel = 1.0 - metal::smoothstep(0.01, 0.043 + metal::min(0.2, fp_9 * 0.25), metal::abs(metal::fract(uv_22.y) - 0.168));
    float _e234 = noise(metal::float2(u_9, p_45.y) * 0.28, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92 + (0.16 * _e234))) * (1.0 - ((0.24 * lintel) * (1.0 - blur_1)));
    metal::float3 _e250 = land_radiance(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
    float _e257 = noise(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun(g);
    float facing = _e268 ? 0.0 : (_e265 * sun_3);
    metal::float3 aperture = (metal::float3(0.02, 0.044, 0.066) * (0.56 + cell_5)) * (1.0 + (facing * 0.35));
    metal::float3 sash = frames * (0.135 + (0.68 * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);"""
    _demand(kv_fn.count(tile_anchor) == 1, "kovik_surface tile block")
    _demand(kv_fn.count(masonry_anchor) == 1, "kovik_surface masonry block")
    masonry_body = _replace_once(
        masonry_anchor,
        "metal::float3 _e250 = land_radiance(",
        "metal::float3 _e250 = f1_b3_land_radiance(",
        "kovik masonry land_radiance",
    )
    tile_fn = """inline metal::float3 f1_b3_kovik_tile(
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float2 tangent_1 = metal::normalize(metal::float2(n_15.z, -(n_15.x)) + metal::float2(0.00001));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    float rib_1 = metal::abs(metal::fract(u_9 * 2.9) - 0.5);
    float seam_2 = metal::abs(metal::fract(p_45.y * 4.6) - 0.5);
    float detail_1 = 1.0 - metal::smoothstep(0.07, 0.38, fp_9);
    float _e45 = noise(metal::floor(metal::float2(u_9 * 2.9, p_45.y * 4.6)), noise_tex, repeat_samp);
    float tile_3 = metal::mix(1.0, ((0.88 + (0.23 * _e45)) - (0.16 * (1.0 - metal::smoothstep(0.02, 0.13, seam_2)))) + (0.1 * metal::smoothstep(0.3, 0.5, rib_1)), detail_1);
    metal::float3 _e67 = f1_b3_land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
    return _e67;
}"""
    masonry_fn = f"""inline metal::float3 f1_b3_kovik_masonry(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex
) {{
    metal::float2 tangent_1 = metal::normalize(metal::float2(n_15.z, -(n_15.x)) + metal::float2(0.00001));
    float u_9 = metal::dot(p_45.xz, tangent_1);
{masonry_body}
}}"""
    return tile_fn + "\n\n" + masonry_fn


def _build_f1_b3_roof6(dp_fn: str) -> str:
    roof_anchor = """        if (((((k_6 == 6.0) || (k_6 == 12.0)) || (k_6 == 11.0)) || (k_6 == 7.0)) || (k_6 == 19.0)) {
            float _e768 = noise(p_42.xz * 0.43, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0) ? metal::float2(2.82, 3.21) : metal::float2(0.72, 1.35);
            metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * scale) - metal::float2(0.5));
            float _e795 = curb_line(metal::min(gap_3.x, gap_3.y), 0.038, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86 + (0.19 * _e768)) - ((0.25 * near_2) * _e795));
            if ((k_6 == 6.0) && (n_12.y > 0.85)) {
                metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::float2(p_42.y, 0.0)) / metal::float2(3.77, 7.55)) - metal::float2(0.5));
                float _e826 = curb_line(metal::min(panels.x, panels.y), 0.052, fp_6 * 0.23);
                float _e840 = noise(metal::floor((p_42.xz + metal::float2(p_42.y, 0.0)) / metal::float2(3.77, 7.55)) + metal::float2(0.13), noise_tex, repeat_samp);
                float _e846 = noise(p_42.xz * 0.23, noise_tex, repeat_samp);
                float _e852 = noise(p_42.xz * 0.064, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54, 0.86, (_e846 * 0.54) + (_e852 * 0.46));
                float _e860 = noise(p_42.xz * 0.069, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67 + (0.26 * _e860)) + (0.17 * _e768)) - (0.29 * _e826)) + (0.28 * (_e840 - 0.5))) - (0.27 * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise(metal::float2(metal::floor(p_42.y * 0.51), 0.2), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::float3(1.26, 1.09, 0.81), 0.53 * _e895);
            }"""
    _demand(
        dp_fn.count("    float near_2 = 1.0 - metal::smoothstep(0.35, 1.8, fp_6);") == 1,
        "district_paving near_2",
    )
    _demand(dp_fn.count(roof_anchor) == 1, "district_paving roof6 block")
    return """inline metal::float3 f1_b3_roof6(
    metal::float3 c_19,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float near_2 = 1.0 - metal::smoothstep(0.35, 1.8, fp_6);
    float _e768 = noise(p_42.xz * 0.43, noise_tex, repeat_samp);
    metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * metal::float2(0.72, 1.35)) - metal::float2(0.5));
    float _e795 = curb_line(metal::min(gap_3.x, gap_3.y), 0.038, fp_6);
    c_19 = c_19 * ((0.86 + (0.19 * _e768)) - ((0.25 * near_2) * _e795));
    if (n_12.y > 0.85) {
        metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::float2(p_42.y, 0.0)) / metal::float2(3.77, 7.55)) - metal::float2(0.5));
        float _e826 = curb_line(metal::min(panels.x, panels.y), 0.052, fp_6 * 0.23);
        float _e840 = noise(metal::floor((p_42.xz + metal::float2(p_42.y, 0.0)) / metal::float2(3.77, 7.55)) + metal::float2(0.13), noise_tex, repeat_samp);
        float _e846 = noise(p_42.xz * 0.23, noise_tex, repeat_samp);
        float _e852 = noise(p_42.xz * 0.064, noise_tex, repeat_samp);
        float stain = metal::smoothstep(0.54, 0.86, (_e846 * 0.54) + (_e852 * 0.46));
        float _e860 = noise(p_42.xz * 0.069, noise_tex, repeat_samp);
        c_19 = c_19 * (((((0.67 + (0.26 * _e860)) + (0.17 * _e768)) - (0.29 * _e826)) + (0.28 * (_e840 - 0.5))) - (0.27 * stain));
        float _e895 = noise(metal::float2(metal::floor(p_42.y * 0.51), 0.2), noise_tex, repeat_samp);
        c_19 = metal::mix(c_19, c_19.zyx * metal::float3(1.26, 1.09, 0.81), 0.53 * _e895);
    }
    return c_19;
}"""


def _transform_f1_forward(fwd_fn: str) -> str:
    m = re.search(r"                float _e2486 = (g\.sun\.w|0\.24f);\n", fwd_fn)
    _demand(m is not None, "f1_forward metal sun.w anchor")
    sun_w_expr = m.group(1)

    entry_anchor = "    metal::float3 finish = {};\n    if ((s_22.paint.w >= 47.0) && (s_22.paint.w <= 53.0)) {"
    fast_block = f"""    metal::float3 finish = {{}};
    uint _b3_wbits = as_type<uint>(s_22.paint.w);
    uint _b3_w0bits = metal::simd_broadcast_first(_b3_wbits);
    if (metal::simd_all(_b3_wbits == _b3_w0bits)) {{
        float _b3_w0 = as_type<float>(_b3_w0bits);
        float _b3_m0 = metal::rint(_b3_w0);
        metal::float3 _b3_lit = metal::float3(0.0);
        bool _b3_done = false;
        if (((_b3_w0 >= 38.0) && (_b3_w0 <= 45.0)) || (_b3_m0 == 64.0)) {{
            metal::float3 _b3_wf = wall_finish((_b3_m0 == 64.0) ? 39.0 : _b3_w0, c_23, p_72, n_27, footprint_1, noise_tex, repeat_samp);
            metal::float3 _b3_rad = f1_b3_land_radiance(_b3_wf, p_72, n_27, dist_16, light_5 * vis_3, s_22.part, c_23, g, height_tex);
            _b3_lit = _b3_rad * (1.0 - (0.18 * s_22.occlusion.y));
            _b3_done = true;
        }} else if ((_b3_m0 >= 54.0) && (_b3_m0 <= 58.0)) {{
            _b3_lit = f1_b3_kovik_masonry(_b3_m0, c_23, p_72, n_27, dist_16, footprint_1, light_5 * vis_3, g, noise_tex, repeat_samp, height_tex);
            _b3_done = true;
        }} else if (_b3_m0 == 60.0) {{
            _b3_lit = f1_b3_kovik_tile(c_23, p_72, n_27, dist_16, footprint_1, light_5 * vis_3, g, noise_tex, repeat_samp, height_tex);
            _b3_done = true;
        }} else if (((_b3_w0 == 33.0) || (_b3_w0 == 34.0)) || (_b3_w0 == 35.0)) {{
            metal::float3 _b3_fin = f1_b3_land_radiance(c_23, p_72, n_27, dist_16, light_5 * vis_3, s_22.part, c_23, g, height_tex);
            if (_b3_w0 == 33.0) {{
                metal::float4 _e2427 = g.eye;
                metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
                metal::float3 ray_13 = metal::reflect(view_1, n_27);
                float _e2436 = sat(metal::abs(metal::dot(view_1, n_27)));
                metal::float4 _e2439 = g.sun;
                float _e2442 = sat(metal::dot(ray_13, _e2439.xyz));
                float _e2451 = sat(metal::dot(n_27, _e2439.xyz));
                float glint_1 = metal::pow(_e2442, 68.0) * _e2451;
                float rim_6 = 0.046 + (0.34 * metal::pow(1.0 - _e2436, 4.0));
                float _e2480 = sat(ray_13.y + 0.28);
                float _e2486 = {sun_w_expr};
                _b3_fin = _b3_fin + ((metal::mix(metal::float3(0.076, 0.066, 0.054), metal::float3(0.38, 0.46, 0.52), _e2480) * rim_6) * _e2486);
                metal::float3 _e2490 = sunColor(g);
                _b3_fin = _b3_fin + ((((_e2490 * glint_1) * light_5) * vis_3) * 0.44);
            }} else if (_b3_w0 == 35.0) {{
                float _e2511 = noise((p_72.xz * 2.4) + metal::float2(p_72.y * 1.8), noise_tex, repeat_samp);
                _b3_fin = _b3_fin * (0.71 + (0.48 * _e2511));
            }} else {{
                _b3_fin = _b3_fin * 0.78;
            }}
            _b3_lit = _b3_fin;
            _b3_done = true;
        }} else if ((_b3_w0 >= 24.0) && (_b3_w0 <= 28.0)) {{
            metal::float3 _b3_rd = district_road(_b3_m0, c_23, p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 _b3_sc = f1_b3_street_contact(p_72, dist_16, blocks, _buffer_sizes);
            return F1Surface {{ metal::float4(_b3_rd * _b3_sc.x, 0.0), false }};
        }} else if (_b3_w0 == 6.0) {{
            metal::float3 _b3_rf = f1_b3_roof6(c_23, p_72, footprint_1, n_27, noise_tex, repeat_samp);
            return F1Surface {{ metal::float4(_b3_rf, 0.0), false }};
        }}
        if (_b3_done) {{
            metal::float3 _b3_fog = fog(_b3_lit, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _b3_tm = tonemap(_b3_fog);
            return F1Surface {{ _b3_tm, true }};
        }}
    }}
    if ((s_22.paint.w >= 47.0) && (s_22.paint.w <= 53.0)) {{"""

    out = _replace_once(fwd_fn, entry_anchor, fast_block, "f1_forward entry")
    out = _replace_once(
        out,
        "metal::float3 _e2467 = land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);",
        "metal::float3 _e2467 = f1_b3_land_radiance(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);",
        "f1_forward fallback metal land_radiance",
    )
    out = _replace_once(
        out,
        "metal::float3 _e2395 = land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);",
        "metal::float3 _e2395 = f1_b3_land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);",
        "f1_forward fallback wall land_radiance",
    )
    out = _replace_once(
        out,
        "metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);",
        "metal::float3 _e2549 = f1_b3_street_contact(p_72, dist_16, blocks, _buffer_sizes);",
        "f1_forward fallback street_contact",
    )
    return out


def _transform_f1_landscape(ls_fn: str) -> str:
    # Ensure derivatives occur strictly before the shadow/eclipse/forward call sites.
    deriv_pos = ls_fn.index("metal::float3 _e54 = metal::fwidth(s_22.local);")
    town_pos = ls_fn.index("float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);")
    eclipse_pos = ls_fn.index("float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);")
    fwd_pos = ls_fn.index("const F1Surface valueF1 = f1_forward(")
    gr_pos = ls_fn.index("metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);")
    _demand(
        deriv_pos < town_pos < eclipse_pos < fwd_pos < gr_pos,
        "f1_landscape derivative ordering invariant",
    )
    out = _replace_once(
        ls_fn,
        "float _e176 = town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);",
        "float _e176 = f1_b3_town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);",
        "f1_landscape town_sun",
    )
    out = _replace_once(
        out,
        "float _e213 = building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);",
        "float _e213 = f1_b3_building_eclipse(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);",
        "f1_landscape building_eclipse",
    )
    out = _replace_once(
        out,
        "metal::float3 _e3040 = ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);",
        "metal::float3 _e3040 = f1_b3_ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);",
        "f1_landscape ground_radiance",
    )
    return out


def transform(src: str, lib: str) -> str:
    """Apply B3 SIMD homogeneous fast paths & thread collaboration to F daylight/clear_dusk MSL."""
    _demand(isinstance(src, str) and len(src) > 0, "src must be non-empty str")
    _demand(
        isinstance(lib, str) and len(lib) > 0 and "." not in lib and "/" not in lib,
        "lib must be bare name without extension",
    )
    if lib not in _TARGET_LIBS:
        return src

    # Reject non-F / already-patched inputs.
    _demand("// language: metal2.4\n" in src, "missing metal2.4 header")
    _demand(src.count("// duo219 F1 on\n") == 1, "expected frozen F marker '// duo219 F1 on'")
    _demand("f1_b3_" not in src, "input already contains f1_b3_ symbols")
    _demand("struct F1Surface {" in src, "missing struct F1Surface")

    # Verify exclusive main-view call graph: facade_fs -> f1_landscape -> f1_forward.
    facade_fn = _extract_function(src, "fragment facade_fsOutput facade_fs(")
    _demand(
        "    f_2.part = 3.5;\n    Surface _e4 = f_2;\n    metal::float4 _e5 = f1_landscape(_e4, g," in facade_fn,
        "facade_fs must set f_2.part = 3.5 and call f1_landscape",
    )
    _demand(len(re.findall(r"\bf1_landscape\b", src)) == 2, "f1_landscape must have sole caller facade_fs")
    _demand(len(re.findall(r"\bf1_forward\b", src)) == 2, "f1_forward must have sole caller f1_landscape")

    # Extract frozen F reference helpers and build dedicated main-view f1_b3_* clones.
    bed_fn = _extract_function(src, "float bed(")
    gr_fn = _extract_function(src, "metal::float3 ground_radiance(")
    lr_fn = _extract_function(src, "metal::float3 land_radiance(")
    ts_fn = _extract_function(src, "float town_sun(")
    re_fn = _extract_function(src, "float ridge_eclipse(")
    be_fn = _extract_function(src, "float building_eclipse(")
    sc_fn = _extract_function(src, "metal::float3 street_contact(")
    kv_fn = _extract_function(src, "metal::float3 kovik_surface(")
    dp_fn = _extract_function(src, "metal::float3 district_paving(")
    fwd_fn = _extract_function(src, "inline F1Surface f1_forward(")
    ls_fn = _extract_function(src, "inline metal::float4 f1_landscape(")

    helpers_block = "\n\n".join(
        [
            _build_f1_b3_bed(bed_fn),
            _build_f1_b3_ground_radiance(gr_fn),
            _build_f1_b3_land_radiance(lr_fn),
            _build_f1_b3_town_sun(ts_fn),
            _build_f1_b3_ridge_eclipse(re_fn),
            _build_f1_b3_building_eclipse(be_fn),
            _build_f1_b3_street_contact(sc_fn),
            _build_f1_b3_kovik_helpers(kv_fn),
            _build_f1_b3_roof6(dp_fn),
        ]
    )

    new_fwd = _transform_f1_forward(fwd_fn)
    new_ls = _transform_f1_landscape(ls_fn)

    out = _replace_once(src, "// duo219 F1 on\n", "// duo219 F1 on\n// duo228 B3 simd\n", "header marker")
    out = _replace_once(out, "struct F1Surface {", helpers_block + "\n\nstruct F1Surface {", "insert helpers")
    out = _replace_once(out, fwd_fn, new_fwd, "replace f1_forward")
    out = _replace_once(out, ls_fn, new_ls, "replace f1_landscape")
    return out
