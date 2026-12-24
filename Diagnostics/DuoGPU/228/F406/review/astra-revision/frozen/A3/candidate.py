"""A3 neighbor-building hit shading rework candidate (v2) built on frozen R2 F.

Pure, side-effect-free MSL source transform:
    transform(src: str, lib: str) -> str

Rework changes vs v1 (addressing F-group Astra5 review):
- Strict target lock: verifies BOTH library name (`daylight` or `clear_dusk`)
  AND full UTF-8 byte SHA-256 against frozen 227 R2 F (`pins.json`) before
  applying any transformation. Rejects wrong lib, R3, truncated input, single-site
  mutations anywhere in the file, and re-applied input. Non-target libraries are
  returned verbatim (byte-for-byte pass-through).
- Removes the `building_sky_cached` copy and the `0.80` sun-disc power cutoff
  (and any non-zero truncation): calls original `sky_from` verbatim when
  `filtered > 0.0`, preserving exact mathematical expression trees and evaluation
  order under both step-by-step rounding and default FMA contraction.
- Removes zero-weight-to-black rewrite in `scene_ray`: preserves exact `Bounce.rgb`
  and `Bounce.weight` even when `city_d < reach_5` yields `smoothstep == 1.0`.
- Keeps provable `scene_ray` deferred city shading (`flying -> reflectedHit ->
  reliefHit` order unchanged; `reflectedHit` coplanar tie-breaker unchanged),
  true-zero (`filtered == 0.0`) window sky pruning, `sunColor(g)` reuse with
  original FMA tree preserved, `q_14` sinking, and `hit_3.weight > 0.0`
  extinction guard.
"""

from __future__ import annotations

import hashlib

_TARGET_LIBS = {
    "daylight": {
        "sha256": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
        "climate_x": "g.climate.x",
        "atm_x": "g.atmosphere.x",
    },
    "clear_dusk": {
        "sha256": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
        "climate_x": "0.0f",
        "atm_x": "0.0f",
    },
}

_REFLECTED_HIT_ANCHOR = """__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::float2(closest, float(index));
}"""

_SURFACE_HIT_ANCHOR = """CityHit surface_hit(
    float d_2,
    metal::float3 ray_2,
    metal::float4 tint_2
) {
    metal::float3 n_5 = {};
    uint packed = static_cast<uint>(tint_2.w);
    metal::float2 q_13 = (metal::float2(static_cast<float>(packed & 255u), static_cast<float>((packed >> 8u) & 255u)) * 0.007843138) - metal::float2(1.0);
    n_5 = metal::float3(q_13, (1.0 - metal::abs(q_13.x)) - metal::abs(q_13.y));
    float _e29 = n_5.z;
    if (_e29 < 0.0) {
        metal::float2 xy = (metal::float2(1.0) - metal::abs(q_13.yx)) * metal::select(metal::float2(-1.0), metal::float2(1.0), q_13 >= metal::float2(0.0));
        float _e47 = n_5.z;
        n_5 = metal::float3(xy, _e47);
    }
    metal::float3 _e49 = n_5;
    n_5 = metal::normalize(_e49);
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return CityHit {d_2, {}, (metal::dot(_e54, ray_2) > 0.0) ? -(_e52) : _e51, metal::float4(tint_2.xyz, static_cast<float>(packed >> 16u) - 2.0)};
}"""

_BUILDING_LIGHT_OLD_TEMPLATE = """metal::float3 building_light(
    metal::float3 o_1,
    metal::float3 ray_5,
    CityHit hit_2,
    float fp,
    float dist_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {{
    metal::float3 result = {{}};
    metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
    metal::float4 _e11 = g.sun;
    float _e14 = sat(metal::dot(hit_2.face, _e11.xyz));
    bool _e16 = sunset(g);
    float sun_4 = _e16 ? 0.0 : _e14;
    metal::float3 _e26 = sunColor(g);
    metal::float3 wall_1 = hit_2.color.xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun_4) * _e26));
    if (hit_2.color.w < 0.0) {{
        return wall_1;
    }}
    result = wall_1;
    if (metal::abs(hit_2.face.y) < 0.5) {{
        metal::float2 uv_10 = metal::float2(metal::dot(q_14.xz, metal::float2(hit_2.face.z, -(hit_2.face.x))), q_14.y) / metal::float2(3.4, 3.65);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::float2(0.5));
        metal::float2 band_1 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
        if ((hit_2.color.w >= 1.0) && (hit_2.color.w <= 5.0)) {{
            metal::float3 finish_1 = (hit_2.color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            metal::float3 _e97 = sunColor(g);
            result = metal::mix(wall_1, finish_1 * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun_4) * _e97)), 0.64);
        }}
        float filtered = metal::mix(band_1.x * band_1.y, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2)))));
        metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 glazing = metal::float3(0.022, 0.048, 0.072) + (_e124 * 0.19);
        metal::float3 _e128 = result;
        result = metal::mix(_e128, glazing, filtered * ((hit_2.color.w > 0.0) ? 0.91 : 0.51));
    }} else {{
        result = metal::mix(wall_1, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun_4)), 0.51);
    }}
    float _e154 = {climate_x};
    float haze_3 = metal::exp(-(hit_2.d) * (0.00075 + (0.0006 * _e154)));
    metal::float3 _e161 = horizon(g);
    metal::float3 _e162 = result;
    return metal::mix(_e161, _e162, haze_3);
}}"""

_BUILDING_LIGHT_NEW_TEMPLATE = """metal::float3 building_light(
    metal::float3 o_1,
    metal::float3 ray_5,
    CityHit hit_2,
    float fp,
    float dist_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {{
    metal::float3 result = {{}};
    metal::float4 _e11 = g.sun;
    float _e14 = sat(metal::dot(hit_2.face, _e11.xyz));
    bool _e16 = sunset(g);
    float sun_4 = _e16 ? 0.0 : _e14;
    metal::float3 _e26 = sunColor(g);
    metal::float3 wall_1 = hit_2.color.xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun_4) * _e26));
    if (hit_2.color.w < 0.0) {{
        return wall_1;
    }}
    result = wall_1;
    if (metal::abs(hit_2.face.y) < 0.5) {{
        if ((hit_2.color.w >= 1.0) && (hit_2.color.w <= 5.0)) {{
            metal::float3 finish_1 = (hit_2.color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            result = metal::mix(wall_1, finish_1 * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun_4) * _e26)), 0.64);
        }}
        metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
        metal::float2 uv_10 = metal::float2(metal::dot(q_14.xz, metal::float2(hit_2.face.z, -(hit_2.face.x))), q_14.y) / metal::float2(3.4, 3.65);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::float2(0.5));
        float band_prod = 0.0;
        if ((window.x < 0.351) && (window.y < 0.37)) {{
            metal::float2 band_1 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
            band_prod = band_1.x * band_1.y;
        }}
        float filtered = metal::mix(band_prod, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2)))));
        if (filtered > 0.0) {{
            metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
            metal::float3 glazing = metal::float3(0.022, 0.048, 0.072) + (_e124 * 0.19);
            metal::float3 _e128 = result;
            result = metal::mix(_e128, glazing, filtered * ((hit_2.color.w > 0.0) ? 0.91 : 0.51));
        }}
    }} else {{
        result = metal::mix(wall_1, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun_4)), 0.51);
    }}
    float _e154 = {climate_x};
    float haze_3 = metal::exp(-(hit_2.d) * (0.00075 + (0.0006 * _e154)));
    metal::float3 _e161 = horizon(g);
    metal::float3 _e162 = result;
    return metal::mix(_e161, _e162, haze_3);
}}"""

_SCENE_RAY_OLD_TEMPLATE = """    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {{
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {{
            metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {{_e43.d, {{}}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)}};
        }}
    }}
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {{
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {{
            Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
        }}
    }}
    float _e95 = {atm_x};
    float _e102 = {atm_x};
    float extinction_1 = (_e102 > 0.0) ? (3.912 / metal::max(1.0, _e95)) : 0.000035;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);"""

_SCENE_RAY_NEW_TEMPLATE = """    bool city_pending = false;
    float city_d = 0.0;
    metal::float4 city_tint = metal::float4(0.0);
    float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {{
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        metal::float2 _e39 = reflectedHit(p_20, r_3, limit_6, 0.11, nativeScene);
        if ((_e39.y >= 0.0) && (_e39.x < limit_6)) {{
            metal::float4 _e44 = material(_e39.y, surfaceColors, _buffer_sizes);
            if (!(_e44.w < 0.5)) {{
                city_pending = true;
                city_d = _e39.x;
                city_tint = _e44;
                hit_3.d = _e39.x;
            }}
        }}
    }}
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {{
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {{
            Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
            city_pending = false;
        }}
    }}
    if (city_pending) {{
        CityHit _e43 = surface_hit(city_d, r_3, city_tint);
        metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {{city_d, {{}}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, city_d)}};
    }}
    if (hit_3.weight > 0.0) {{
        float _e95 = {atm_x};
        float _e102 = {atm_x};
        float extinction_1 = (_e102 > 0.0) ? (3.912 / metal::max(1.0, _e95)) : 0.000035;
        float _e108 = hit_3.d;
        float _e112 = hit_3.weight;
        hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    }}"""


def _require_once(src: str, needle: str, label: str) -> None:
    count = src.count(needle)
    if count != 1:
        raise ValueError(f"A3-v2 anchor mismatch for {label}: expected 1 occurrence, found {count}")


def transform(src: str, lib: str) -> str:
    """Transform frozen R2 F MSL source for neighbor-building hit shading (A3 v2).

    Only modifies `daylight` and `clear_dusk` after strict library-name and
    full-file SHA-256 verification against 227 R2 F. Returns `src` verbatim for
    all non-target libraries.
    """
    if not isinstance(src, str) or not isinstance(lib, str):
        raise ValueError("A3-v2 transform requires (str, str) inputs")
    if lib not in _TARGET_LIBS:
        return src

    cfg = _TARGET_LIBS[lib]
    actual_sha = hashlib.sha256(src.encode("utf-8")).hexdigest()
    if actual_sha != cfg["sha256"]:
        raise ValueError(
            f"A3-v2 SHA-256 lock mismatch for {lib}: expected {cfg['sha256']}, got {actual_sha}"
        )

    _require_once(src, "// duo219 F1 on", f"{lib}:F-header")
    _require_once(src, _REFLECTED_HIT_ANCHOR, f"{lib}:reflectedHit")
    _require_once(src, _SURFACE_HIT_ANCHOR, f"{lib}:surface_hit")

    old_bl = _BUILDING_LIGHT_OLD_TEMPLATE.format(**cfg)
    new_bl = _BUILDING_LIGHT_NEW_TEMPLATE.format(**cfg)
    old_sr = _SCENE_RAY_OLD_TEMPLATE.format(**cfg)
    new_sr = _SCENE_RAY_NEW_TEMPLATE.format(**cfg)

    _require_once(src, old_bl, f"{lib}:building_light")
    _require_once(src, old_sr, f"{lib}:scene_ray")

    out = src.replace(old_bl, new_bl, 1)
    out = out.replace(old_sr, new_sr, 1)
    return out
