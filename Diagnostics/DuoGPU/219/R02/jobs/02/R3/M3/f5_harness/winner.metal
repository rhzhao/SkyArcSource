// JF5-01A. Ray-local state. Keep each local ray and part index for shading.
struct F5Air {
    float d;
    float primitive;
    uint part;
    metal::float3 origin;
    metal::float3 direction;
    metal::float3 sun;
};

@GEOMETRY@

__attribute__((always_inline)) Bounce f5_air_shade(
    F5Air air,
    constant Globals& g,
    device type_15 const& vehicleColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    uint id_1 = air.part;
    float d_9 = air.d;
    metal::float3 o = air.origin;
    metal::float3 r = air.direction;
    metal::float3 sun_1 = air.sun;
    metal::float3 color_3 = {};
@AIR_SHADE@

@SCENE_HEAD@
    Bounce hit_3 = Bounce {12600.0, {}, metal::float3(0.0), 0.0};
    if (g.optics.x < 0.5) {
        return hit_3;
    }
    F5Air air = F5Air {12600.0, -1.0, 0u, metal::float3(0.0), metal::float3(0.0), metal::float3(0.0)};
    if (g.canopy_origin.z < 0.5) {
        f5_flying(p_20, r_3, hit_3, g, vehicleColors, nativeVehicle, _buffer_sizes, air);
    }
    float best = air.d;
    float cityID = -1.0;
    float terrainID = -1.0;
    float reach = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0)) {
        float limit = metal::min(reach, best);
        metal::float2 city = reflectedHit(p_20, r_3, limit, 0.11, nativeScene);
        if (!(city.y < 0.0)) {
            // Reject rock/coral before tightening the terrain query. This is a
            // validity lane in the same buffer, not a promise of a narrow GPU fetch.
            float admission = surfaceColors[static_cast<uint>(city.y)].w;
            if (!(admission < 0.5) && (city.x < limit)) {
                best = city.x;
                cityID = city.y;
            }
        }
    }
    if (((r_3.y <= 0.78) && (!(water_1) || (r_3.y > 0.0))) && (best > 6.0)) {
        metal::float2 land = reliefHit(p_20, r_3, best, 6.0, nativeRelief);
        if ((land.y >= 0.0) && (!(water_1) || ((p_20.y + (land.x * r_3.y)) > (p_20.y + 0.26)))) {
            best = land.x;
            terrainID = land.y;
        }
    }
    if (terrainID >= 0.0) {
        hit_3 = terrainReturn(p_20, r_3, best, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
    } else if (cityID >= 0.0) {
        CityHit building = surface_hit(best, r_3, material(cityID, surfaceColors, _buffer_sizes));
        metal::float3 rgb = building_light(p_20, r_3, building, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
        hit_3 = Bounce {best, {}, rgb, 1.0 - metal::smoothstep(0.8 * reach, reach, best)};
    } else if (!(air.primitive < 0.0)) {
        hit_3 = f5_air_shade(air, g, vehicleColors, _buffer_sizes);
    }
@EXTINCTION@
