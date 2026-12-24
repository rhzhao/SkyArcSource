struct G3ReliefRow {
    metal::float4 originBound;
    metal::float4 directionBias;
    metal::float2 result;
    uint issued;
    uint reserved;
};

metal::float3 g3RceReflection(
    thread G3ReliefRow& record,
    metal::float3 p_30,
    metal::float3 n_8,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    record = G3ReliefRow {};
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_15 = metal::length((p_30 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5) || (_e25 > 0.5)) || (dist_15 >= 3200.0)) {
        return background;
    }
    metal::float3 o_3 = p_30 + (((metal::dot(n_8, ray_6) > 0.0) ? n_8 : -(n_8)) * 0.11);
    Bounce _e41;
    {
        // duo219 R02 GC3 glass local
        const metal::float3 p_20 = o_3;
        const metal::float3 r_3 = ray_6;
        const float fp_1 = fp_2;
        const float dist_3 = dist_15;
        const bool water_1 = false;
        Bounce hit_3 = Bounce {12600.0, {}, metal::float3(0.0), 0.0};
        float _e21 = g.canopy_origin.z;
        if (_e21 < 0.5) {
            Bounce _e24 = hit_3;
            Bounce g3Aircraft = flying(p_20, r_3, _e24, g, vehicleColors, nativeVehicle, _buffer_sizes);
            hit_3 = g3Aircraft;
        }
        float reach_5 = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
        CityHit _e43 = {};
        bool g3City = false;
        if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
            float g3Limit = hit_3.d;
            float limit_6 = metal::min(reach_5, g3Limit);
            _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
            if (_e43.d < limit_6) {
                hit_3.d = _e43.d;
                g3City = true;
            }
        }
        float _e65 = hit_3.d;
        if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
            float _e70 = hit_3.d;
            metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
            record = G3ReliefRow {metal::float4(p_20, _e70), metal::float4(r_3, 6.0), _e72, 1u, 0u};
            if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
                Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
                hit_3 = _e89;
                g3City = false;
            }
        }
        if (g3City) {
            metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
        }
        float _e95 = g.atmosphere.x;
        float _e102 = g.atmosphere.x;
        float extinction_1 = (_e102 > 0.0) ? (3.912 / metal::max(1.0, _e95)) : 0.000035;
        float _e108 = hit_3.d;
        float _e112 = hit_3.weight;
        hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
        Bounce _e114 = hit_3;
        _e41 = _e114;
    }
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0 - metal::smoothstep(2350.0, 3200.0, dist_15)));
}
