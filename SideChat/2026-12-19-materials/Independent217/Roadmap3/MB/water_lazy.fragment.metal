// MB · Roadmap3 · W-lazy (water-branch deferred building shading). STATIC DRAFT.
// Not compiled, not run. Target: stock/baseline (217 Arc07) hardware.metal scene_ray (line 1897),
// same body in daylight / clear_dusk / nocturnal / night (216 and 217 normalized hashes equal).
// Idea = FGL `lazy` (jobs/FGL/report.md), which deliberately left water_1 == true untouched.
// Only the colour of an accepted building hit is computed later, and only if no terrain hit
// replaces it. Ray order, origins, directions, bias, bounds, the 0.26 m shore rule, weights,
// extinction and fades are unchanged. building_light is pure (no side effects), so the
// result is the same expression evaluated on the same inputs.
// Conflict: FGL / H03 / H04 / URBAN-02 edit the same function. Generate ONE merged patch
// from the same base (FGL lazy for water_1 == false + this for water_1 == true); never stack.
// Source-count asserts (pipeline.rs:281-288: 5/1/1/2) unchanged: no new intersect sites.
// g.climate.x / g.atmosphere.x / g.sun.w counts unchanged (clear_dusk fold still holds).

    // --- replaces the city block of scene_ray ---------------------------------
    bool cityPending = false;                 // NEW
    CityHit cityHit = {};                     // NEW (live across reliefHit: register cost, see R2)
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            if (water_1) {
                // distance and weight written now (reliefHit bound and extinction read them)
                hit_3 = Bounce {_e43.d, {}, metal::float3(0.0), 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
                cityPending = true;
                cityHit = _e43;
            } else {
                metal::float3 _e47 = building_light(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
                hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};
            }
        }
    }
    // --- relief block: unchanged except clearing the pending flag on replacement
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (_e65 > 6.0)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit(p_20, r_3, _e70, 6.0, nativeRelief);
        if ((_e72.y >= 0.0) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))) {
            Bounce _e89 = terrainReturn(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
            cityPending = false;              // NEW: building colour would be dead
        }
    }
    if (cityPending) {                        // NEW: same call, same arguments as the original
        hit_3.rgb = building_light(p_20, r_3, cityHit, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
    }
    // --- extinction tail unchanged ---------------------------------------------
