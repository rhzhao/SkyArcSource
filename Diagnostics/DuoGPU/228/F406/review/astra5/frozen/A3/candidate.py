"""A3 neighbor-building hit shading candidate built on F (R2).

Pure, side-effect-free MSL source transform:
    transform(src: str, lib: str) -> str

Scope:
- Transforms only `daylight` and `clear_dusk` (library names without `.metal`).
- All other libraries (`hardware`, `nocturnal`, `night`, etc.) are returned verbatim.
- Preserves hardware RT traversal order (`flying -> reflectedHit -> reliefHit`),
  `reflectedHit` coplanar tie-breaking (`distance`, then `primitive_id`),
  full material-ID classification (`hit.color.w < 0`, `== 0`, `1..5` with `3`, `> 5`),
  full float32 precision, constants, period/weather branches, and 0-ULP equivalence.
"""

from __future__ import annotations

_TARGET_LIBS = {
    "daylight": {
        "sun_w": "g.sun.w",
        "climate_x": "g.climate.x",
        "atm_x": "g.atmosphere.x",
    },
    "clear_dusk": {
        "sun_w": "0.24f",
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

_SKY_FROM_TEMPLATE = """    float _e35 = {sun_w};
    metal::float3 clear_1 = metal::mix(metal::float3(0.024, 0.096, 0.202), metal::float3(0.015, 0.094, 0.295), _e35);
    float _e40 = {climate_x};
    float _e43 = sat(_e40 * 0.5);"""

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

_BUILDING_LIGHT_NEW_TEMPLATE = """inline metal::float3 building_sky_cached(
    metal::float3 world,
    metal::float3 rd_6,
    metal::float3 sun_rgb,
    metal::float3 horizon_rgb,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {{
    bool _e2 = at_night(g);
    if (_e2) {{
        float y_2 = metal::max(0.0, rd_6.y);
        float air = metal::exp(-5.2 * y_2);
        return metal::mix(metal::float3(0.002, 0.0055, 0.019), horizon_rgb, air);
    }}
    bool _e56 = afterglow(g);
    if (_e56) {{
        if ((world.y > 0.0) && (rd_6.y < 0.0)) {{
            metal::float3 _e64 = twilight_distance(rd_6, world, g, noise_tex, repeat_samp, twilight_map);
            return _e64;
        }}
        metal::float3 _e65 = twilight_sky(rd_6, g);
        metal::float3 _e67 = twilight_clouds(_e65, world, rd_6, 1000000000.0, g, noise_tex, repeat_samp, twilight_map);
        return _e67;
    }}
    metal::float4 _e17 = g.sun;
    float _e20 = sat(metal::dot(rd_6, _e17.xyz));
    float y_3 = metal::max(rd_6.y, 0.0);
    float _e40 = {climate_x};
    float _e43 = sat(_e40 * 0.5);
    bool _e68 = sunset(g);
    if (_e68) {{
        float _e49 = g.origin.y;
        float _e53 = g.eye.y;
        float above = metal::smoothstep(2300.0, 4200.0, _e49 + _e53);
        float haze_2 = _e43 * (1.0 - above);
        metal::float3 violet = metal::mix(metal::float3(0.063, 0.052, 0.18), metal::float3(0.042, 0.032, 0.121), metal::smoothstep(0.31, 0.94, y_3));
        metal::float3 belt = metal::mix(horizon_rgb, violet, 1.0 - metal::exp(-(y_3) * 5.7));
        float _e100 = sq((y_3 - 0.115) * 7.4);
        metal::float3 rose = metal::float3(0.075, 0.019, 0.027) * metal::exp(-(_e100));
        metal::float3 glow = (metal::float3(0.55, 0.187, 0.036) * metal::pow(_e20, 6.0)) * metal::exp(-(y_3) * 3.2);
        metal::float3 disc = sun_rgb * (((0.295 * metal::pow(_e20, 23.0)) + (0.65 * metal::pow(_e20, 162.0))) + (1.22 * metal::pow(_e20, 920.0)));
        return metal::mix(((belt + rose) + glow) + disc, metal::float3(0.155, 0.127, 0.196) + (0.24 * disc), haze_2 * 0.88);
    }}
    metal::float3 c_13 = horizon_rgb;
    if (y_3 > 0.0) {{
        float _e35 = {sun_w};
        metal::float3 clear_1 = metal::mix(metal::float3(0.024, 0.096, 0.202), metal::float3(0.015, 0.094, 0.295), _e35);
        float _e49 = g.origin.y;
        float _e53 = g.eye.y;
        float above = metal::smoothstep(2300.0, 4200.0, _e49 + _e53);
        metal::float3 zenith_1 = metal::mix(clear_1, metal::float3(0.136, 0.206, 0.303), _e43 * (1.0 - above));
        c_13 = metal::mix(horizon_rgb, zenith_1, 1.0 - metal::exp(-(y_3) * metal::mix(6.2, 3.6, _e43)));
    }}
    if (_e20 > 0.0) {{
        float disc_sum = (0.166 * metal::pow(_e20, 4.0)) + (0.454 * metal::pow(_e20, 23.0));
        if (_e20 > 0.80) {{
            disc_sum = (disc_sum + (0.81 * metal::pow(_e20, 162.0))) + (1.02 * metal::pow(_e20, 920.0));
        }}
        c_13 = c_13 + (sun_rgb * disc_sum);
    }}
    return c_13;
}}

metal::float3 building_light(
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
    metal::float4 _e11 = g.sun;
    float _e14 = sat(metal::dot(hit_2.face, _e11.xyz));
    bool _e16 = sunset(g);
    float sun_4 = _e16 ? 0.0 : _e14;
    metal::float3 sun_rgb = sunColor(g);
    metal::float3 direct_sun = (0.95 * sun_4) * sun_rgb;
    metal::float3 wall_1 = hit_2.color.xyz * (metal::float3(0.135, 0.167, 0.215) + direct_sun);
    if (hit_2.color.w < 0.0) {{
        return wall_1;
    }}
    metal::float3 horizon_rgb = horizon(g);
    metal::float3 result = wall_1;
    if (metal::abs(hit_2.face.y) < 0.5) {{
        if ((hit_2.color.w >= 1.0) && (hit_2.color.w <= 5.0)) {{
            metal::float3 finish_1 = (hit_2.color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            result = metal::mix(wall_1, finish_1 * (metal::float3(0.15, 0.167, 0.215) + direct_sun), 0.64);
        }}
        metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
        metal::float2 uv_10 = metal::float2(metal::dot(q_14.xz, metal::float2(hit_2.face.z, -(hit_2.face.x))), q_14.y) / metal::float2(3.4, 3.65);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::float2(0.5));
        float blur_t = metal::smoothstep(0.48, 2.7, fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2))));
        float band_prod = 0.0;
        if ((window.x < 0.351) && (window.y < 0.37)) {{
            metal::float2 band_1 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
            band_prod = band_1.x * band_1.y;
        }}
        float filtered = metal::mix(band_prod, 0.35, blur_t);
        if (filtered > 0.0) {{
            metal::float3 _e124 = building_sky_cached(q_14, metal::reflect(ray_5, hit_2.face), sun_rgb, horizon_rgb, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 glazing = metal::float3(0.022, 0.048, 0.072) + (_e124 * 0.19);
            result = metal::mix(result, glazing, filtered * ((hit_2.color.w > 0.0) ? 0.91 : 0.51));
        }}
    }} else {{
        result = metal::mix(wall_1, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun_4)), 0.51);
    }}
    float _e154 = {climate_x};
    float haze_3 = metal::exp(-(hit_2.d) * (0.00075 + (0.0006 * _e154)));
    return metal::mix(horizon_rgb, result, haze_3);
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
        float city_weight = 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, city_d);
        if (city_weight > 0.0) {{
            CityHit _e43 = surface_hit(city_d, r_3, city_tint);
            metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {{city_d, {{}}, _e47, city_weight}};
        }} else {{
            hit_3 = Bounce {{city_d, {{}}, metal::float3(0.0), 0.0}};
        }}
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
        raise ValueError(f"A3 anchor mismatch for {label}: expected 1 occurrence, found {count}")


def transform(src: str, lib: str) -> str:
    """Transform F MSL source for neighbor-building hit shading (A3).

    Only modifies `daylight` and `clear_dusk` (lib without extension);
    returns `src` unchanged for all other libraries.
    """
    if not isinstance(src, str) or not isinstance(lib, str):
        raise ValueError("A3 transform requires (str, str) inputs")
    if lib not in _TARGET_LIBS:
        return src

    cfg = _TARGET_LIBS[lib]
    _require_once(src, "// duo219 F1 on", f"{lib}:F-header")
    _require_once(src, _REFLECTED_HIT_ANCHOR, f"{lib}:reflectedHit")
    _require_once(src, _SURFACE_HIT_ANCHOR, f"{lib}:surface_hit")
    _require_once(src, _SKY_FROM_TEMPLATE.format(**cfg), f"{lib}:sky_from")

    old_bl = _BUILDING_LIGHT_OLD_TEMPLATE.format(**cfg)
    new_bl = _BUILDING_LIGHT_NEW_TEMPLATE.format(**cfg)
    old_sr = _SCENE_RAY_OLD_TEMPLATE.format(**cfg)
    new_sr = _SCENE_RAY_NEW_TEMPLATE.format(**cfg)

    _require_once(src, old_bl, f"{lib}:building_light")
    _require_once(src, old_sr, f"{lib}:scene_ray")
    if "building_sky_cached(" in src:
        raise ValueError(f"A3 transform refuses already-patched input for {lib}")

    out = src.replace(old_bl, new_bl, 1)
    out = out.replace(old_sr, new_sr, 1)
    return out
