"""DuoGPU 228 F4-6 B3 (Rework v2): Main-view (facade_fs) 6-class SIMD homogeneous fast paths only.

Pure, side-effect-free transformation `transform(src: str, lib: str) -> str` on frozen 227 R2 F sources.
- Strictly binds target library name (`daylight` / `clear_dusk`) to exact full-file R2 F SHA-256.
- Rejects wrong library, R3, truncated files, any mutation, re-applied / chained inputs.
- Returns all other bare library names unchanged (passthrough).
- Modifies ONLY `f1_forward` (plus 3 dedicated RT-free helpers) with 1 `simd_broadcast_first` + 1 `simd_all`.
- Leaves F's `blocks[]` indexing, `bed`, `town_sun`, `ridge_eclipse`, `building_eclipse`,
  `street_contact`, `ground_radiance`, `land_radiance`, `f1_landscape`, and all 52 other entry points untouched.
"""

from __future__ import annotations

import hashlib
import re

_FROZEN_F_SHA256 = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}
_EXPECTED_SUN_W = {
    "daylight": "g.sun.w",
    "clear_dusk": "0.24f",
}


def _demand(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(f"B3 v2 gate failed: {msg}")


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
    raise ValueError(f"B3 v2 gate failed: unclosed function '{sig}'")


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    _demand(count == 1, f"{label}: expected 1 match, found {count}")
    return text.replace(old, new, 1)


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
    metal::float3 _e67 = land_radiance(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5, albedo_2, g, height_tex);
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
{masonry_anchor}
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


def _transform_f1_forward(fwd_fn: str, lib: str) -> str:
    sun_w_expr = _EXPECTED_SUN_W[lib]
    _demand(
        fwd_fn.count(f"                float _e2486 = {sun_w_expr};\n") == 1,
        f"f1_forward sun.w mismatch for {lib}",
    )
    _demand(
        fwd_fn.count("                    finish = _e2519 * 0.78;\n") == 1,
        "f1_forward roof 34 constant anchor",
    )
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
            metal::float3 _b3_rad = land_radiance(_b3_wf, p_72, n_27, dist_16, light_5 * vis_3, s_22.part, c_23, g, height_tex);
            _b3_lit = _b3_rad * (1.0 - (0.18 * s_22.occlusion.y));
            _b3_done = true;
        }} else if ((_b3_m0 >= 54.0) && (_b3_m0 <= 58.0)) {{
            _b3_lit = f1_b3_kovik_masonry(_b3_m0, c_23, p_72, n_27, dist_16, footprint_1, light_5 * vis_3, g, noise_tex, repeat_samp, height_tex);
            _b3_done = true;
        }} else if (_b3_m0 == 60.0) {{
            _b3_lit = f1_b3_kovik_tile(c_23, p_72, n_27, dist_16, footprint_1, light_5 * vis_3, g, noise_tex, repeat_samp, height_tex);
            _b3_done = true;
        }} else if (((_b3_w0 == 33.0) || (_b3_w0 == 34.0)) || (_b3_w0 == 35.0)) {{
            metal::float3 _b3_fin = land_radiance(c_23, p_72, n_27, dist_16, light_5 * vis_3, s_22.part, c_23, g, height_tex);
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
            metal::float3 _b3_sc = street_contact(p_72, dist_16, blocks, _buffer_sizes);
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
    return _replace_once(fwd_fn, entry_anchor, fast_block, "f1_forward entry")


def transform(src: str, lib: str) -> str:
    """Apply B3 v2 6-class SIMD homogeneous fast paths to frozen 227 R2 F daylight/clear_dusk MSL."""
    _demand(isinstance(src, str) and len(src) > 0, "src must be non-empty str")
    _demand(
        isinstance(lib, str) and len(lib) > 0 and "." not in lib and "/" not in lib,
        "lib must be bare name without extension",
    )
    if lib not in _FROZEN_F_SHA256:
        return src

    # Hard cryptographic lock: bind target lib name to exact frozen 227 R2 F bytes.
    actual_sha = hashlib.sha256(src.encode("utf-8")).hexdigest()
    expected_sha = _FROZEN_F_SHA256[lib]
    _demand(
        actual_sha == expected_sha,
        f"input SHA-256 mismatch for {lib}: got {actual_sha}, expected frozen R2 F {expected_sha}",
    )

    # Defense-in-depth structural & derivative-ordering verification.
    _demand("// language: metal2.4\n" in src, "missing metal2.4 header")
    _demand(src.count("// duo219 F1 on\n") == 1, "expected frozen F marker '// duo219 F1 on'")
    _demand("f1_b3_" not in src, "input already contains f1_b3_ symbols")
    _demand("struct F1Surface {" in src, "missing struct F1Surface")

    facade_fn = _extract_function(src, "fragment facade_fsOutput facade_fs(")
    _demand(
        "    f_2.part = 3.5;\n    Surface _e4 = f_2;\n    metal::float4 _e5 = f1_landscape(_e4, g," in facade_fn,
        "facade_fs must set f_2.part = 3.5 and call f1_landscape",
    )
    _demand(len(re.findall(r"\bf1_landscape\b", src)) == 2, "f1_landscape must have sole caller facade_fs")
    _demand(len(re.findall(r"\bf1_forward\b", src)) == 2, "f1_forward must have sole caller f1_landscape")

    # Verify derivative ordering in untouched f1_landscape: district_normal & fwidth strictly precede f1_forward.
    ls_fn = _extract_function(src, "inline metal::float4 f1_landscape(")
    dn_pos = ls_fn.index("metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5, g);")
    fw_pos = ls_fn.index("metal::float3 _e54 = metal::fwidth(s_22.local);")
    fwd_pos = ls_fn.index("const F1Surface valueF1 = f1_forward(")
    _demand(dn_pos < fw_pos < fwd_pos, "f1_landscape derivative ordering invariant")

    kv_fn = _extract_function(src, "metal::float3 kovik_surface(")
    dp_fn = _extract_function(src, "metal::float3 district_paving(")
    fwd_fn = _extract_function(src, "inline F1Surface f1_forward(")

    helpers_block = "\n\n".join(
        [
            _build_f1_b3_kovik_helpers(kv_fn),
            _build_f1_b3_roof6(dp_fn),
        ]
    )
    new_fwd = _transform_f1_forward(fwd_fn, lib)

    out = _replace_once(src, "// duo219 F1 on\n", "// duo219 F1 on\n// duo228 B3 fast6\n", "header marker")
    out = _replace_once(out, "struct F1Surface {", helpers_block + "\n\nstruct F1Surface {", "insert helpers")
    out = _replace_once(out, fwd_fn, new_fwd, "replace f1_forward")
    return out
