// ============================================================================
// CBD217 / G2 · district_paving -> facade_glass nested window_sky sharing
// 2026-12-19 static draft. NOT compiled, NOT run, NOT timed.
// Base text: Sprint217 stock/proof/M03stable/hardware.metal (217 B),
//   facade_glass 2744-2852, district_paving 2854, nested call 3017,
//   shared producer window_sky call 2993.
// Same text applies verbatim to daylight / night / nocturnal (function
// bodies diff = 0). clear_dusk: derive from clear_dusk's own facade_glass
// (its literal folds are already applied there), see g2_insert_draft.py.
// All math FP32. No half, no new samples, no derivatives.
//
// Part A (insert right after the closing brace of facade_glass and before
// "metal::float3 district_paving("). With G2_NESTED_SKY 0 the preprocessed
// library is the B text again (entry removed, call site restored).
// Keep this header out of the library if the clear_dusk text identity is
// checked on the raw source; the inserted code itself contains no folded
// uniform tokens apart from those copied from facade_glass.
// ============================================================================
#ifndef G2_NESTED_SKY
#define G2_NESTED_SKY 1
#endif

#if G2_NESTED_SKY
// Body = B facade_glass verbatim except:
//   1. name and two appended params (original 18 params kept in order);
//   2. exposure is the caller's value (same product, commuted operands);
//   3. the window_sky call is replaced by the caller's result.
// eyeRay / ray_9 are recomputed with the original expression so that no
// extra value has to stay live across district_paving.
metal::float3 g2_facade_glass_nested(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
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
    constant _mslBufferSizes& _buffer_sizes,
    float g2_exposure,
    metal::float3 g2_sky
) {
    /*G2NESTED*/
    metal::float3 environment = {};
    float ridge = -2.0;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun(g);
    float exposure_2 = g2_exposure;
    metal::float3 _e28 = g2_sky;
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow(g);
    if (((_e33 > 0.5) && (ray_9.y > 0.025)) && !(_e40)) {
        metal::float3 _e52 = wind_coord(p_41 + (ray_9 * metal::max(1.0, (2450.0 - p_41.y) / ray_9.y)), g);
        float _e53 = mass(_e52, noise_tex, repeat_samp);
        metal::float3 _e54 = environment;
        float _e62 = g.sun.w;
        float _e73 = g.climate.x;
        environment = metal::mix(_e54, metal::float3(0.69, 0.74, 0.79) * (0.44 + (0.56 * _e62)), 0.64 * metal::smoothstep(0.43, 0.68, _e53 + (0.035 * _e73)));
    }
    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);
    float _e88 = g.optics.x;
    float _e94 = g.optics.x;
    float _e100 = g.origin.w;
    if ((_e88 >= 0.0) && ((_e94 < 0.5) || (_e100 > 0.5))) {
        bool loop_init_7 = true;
        while(true) {
            if (!loop_init_7) {
                int _e135 = i_11;
                i_11 = _e135 + 1;
            }
            loop_init_7 = false;
            int _e109 = i_11;
            if (_e109 < 3) {
            } else {
                break;
            }
            {
                int _e116 = i_11;
                float d_10 = metal::float3(420.0, 2250.0, 6380.0)[_e116];
                float _e118 = ridge;
                float _e127 = bed(p_41.xz + (metal::normalize(ray_9.xz + metal::float2(0.00001)) * d_10), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0) - p_41.y) / d_10);
            }
            LOOP_IS_BOUNDED
        }
        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001);
        metal::float3 _e147 = environment;
        float _e148 = ridge;
        float _e151 = ridge;
        environment = metal::mix(metal::float3(0.073, 0.112, 0.12), _e147, metal::smoothstep(_e148 - 0.017, _e151 + 0.017, slope_3));
    } else {
        if (ray_9.y < 0.0) {
            metal::float3 _e163 = environment;
            environment = metal::mix(metal::float3(0.042, 0.097, 0.105), _e163, blend_1);
        }
    }
    metal::float3 _e165 = environment;
    metal::float3 _e166 = city_reflection(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055 + (0.945 * metal::pow(1.0 - _e169, 5.0));
    metal::float4 _e180 = g.sun;
    float _e183 = sat(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0 : metal::pow(_e183, 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28 + (0.23 * _e198))) + metal::float3(0.009, 0.016, 0.021);
    float clear_3 = 1.0 - metal::smoothstep(0.049, 0.084, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5) ? (0.25 + (0.39 * clear_3)) : (0.15 + (0.18 * clear_3));
    float _e235 = twilight(g);
    metal::float3 _e250 = sunColor(g);
    metal::float4 _e257 = g.sun;
    metal::float3 glass_2 = metal::mix(back * (0.5 + (0.71 * exposure_2)), _e166 * (1.0 - (_e235 * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure_2))))), metal::mix(faceWeight, 0.965, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0, 0.07, metal::dot(n_11, _e257.xyz))) * (0.69 + (1.6 * fresnel))) * blend_1);
    if (framed) {
        float _e276 = g.sun.w;
        float _e279 = sq(1.0 - _e276);
        float occupied = metal::smoothstep(0.103, 0.131, tint_3.x) * _e279;
        return glass_2 + ((metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel));
    }
    metal::float2 cells = metal::float2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::float2(2.55, 3.35);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
    float _e313 = curb_line(joint.x, 0.009, fp_5 / 2.55);
    float _e318 = curb_line(joint.y, 0.009, fp_5 / 3.35);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp_5)));
}
#endif

// ============================================================================
// Part B (district_paving, replaces exactly the line at B 3017; indentation
// as in the library). Producer values at the call:
//   _e483      = window_sky(p_42, dir_2, exposure_3, ...)   (B 2993)
//   exposure_3 = no_direct_sun ? 0 : sat(dot(n_12, sun.xyz)) * light_1
//   dir_2      = reflect(normalize((p_42 - origin.xyz) - eye.xyz), n_12)
// Both values are already live here because the sibling low-glare branch
// (a.w - k > 0.3125) reads them, so the non-nested paths gain no live value.
// ============================================================================
#if G2_NESTED_SKY
                metal::float3 _e632 = g2_facade_glass_nested(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes, exposure_3, _e483);
#else
                metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
#endif

// ============================================================================
// Original signature, kept for the other three callers (unchanged):
//   kovik_surface  B 3294  facade_glass(..., framed = true)
//   landscape      B 5683  facade_glass(..., material_1 == 37.0)
//   landscape      B 5823  facade_glass(..., false)   part 8 terminal
// metal::float3 facade_glass(float3 p_41, float3 n_11, float3 tint_3,
//     float light, float fp_5, bool framed, constant Globals& g,
//     noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors,
//     nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask,
//     _buffer_sizes)
// g2_facade_glass_nested(<same 18>, float g2_exposure, float3 g2_sky)
// ============================================================================
