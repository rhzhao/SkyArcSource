metal::float3 f5_river(
    float wallY,
    metal::float3 p_42,
    float light_1,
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
    float broad = noise((p_42.xz * 0.092) + metal::float2(g.eye.w * 0.094, -(g.eye.w) * 0.15), noise_tex, repeat_samp);
    float fine = noise((rotate(p_42.xz, 0.63) * 0.413) - metal::float2(g.eye.w * 0.28, 0.0), noise_tex, repeat_samp);
    metal::float3 ripple = metal::normalize(metal::float3((broad - 0.5) * 0.285, 1.0, (fine - 0.5) * 0.153));
    metal::float3 offset = (p_42 - g.origin.xyz) - g.eye.xyz;
    metal::float3 view = metal::normalize(offset);
    // Finish the two noise samples and incidence before entering scene_ray.
    float tintGain = (0.72 + (0.43 * broad)) + (0.19 * fine);
    float fresnel = 0.041 + (0.122 * metal::pow(1.0 - sat(metal::dot(-(view), ripple)), 3.0));
    float wall = metal::smoothstep(0.76, 1.0, metal::abs(wallY));
    metal::float3 reflected = water_radiance(p_42, metal::reflect(view, ripple), metal::length(offset), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 river = litWater ? metal::float3(0.031, 0.017, 0.039) : metal::float3(0.014, 0.077, 0.071);
    float sunGain = water_light(light_1);
    float exposure = no_direct_sun(g) ? 1.0 : (litWater ? sunGain : 1.0);
    metal::float3 body = (river * tintGain) * metal::mix(0.23, 1.0, light_1);
    return (body + ((reflected * (fresnel + (litWater ? 0.107 : 0.0))) * exposure)) * (1.0 - (0.46 * wall));
}

metal::float4 f5_lake(
    metal::float3 localPosition,
    metal::float3 normalIn,
    metal::float4 paint,
    metal::float3 p_72,
    float dist_16,
    float footprint_1,
    float light_5,
    float vis_3,
    bool noSun,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    // The caller computes footprint before the material branch, including mirror views.
    metal::float3 p = p_72;
    float dist = dist_16;
    metal::float3 wave = packet(p.xz, g.eye.w, metal::float4(0.106, 0.069, 0.043, 0.026), metal::float4(0.198, 0.276, 0.236, 0.406), metal::float4(-0.144, -0.118, -0.279, 0.082), metal::float4(3.24, 1.36, 4.91, 0.77));

    // Two bounded time phases, also used below for the breaking wave texture.
    float flow = sat(paint.x);
    float rapid = flow * metal::smoothstep(0.06, 0.42, paint.y);
    metal::float2 current = (metal::float2(metal::cos(paint.z), metal::sin(paint.z)) * (2.4 + (5.8 * rapid))) * flow;
    float phase = metal::fract(g.eye.w * 0.24);
    metal::float2 advect = (current * (phase - 0.5)) * 4.16667;
    metal::float2 alternate = (current * (metal::fract(phase + 0.5) - 0.5)) * 4.16667;
    float weight = metal::abs((phase * 2.0) - 1.0);
    float nearFlow = noise((p.xz - advect) * 0.115, noise_tex, repeat_samp);
    float farFlow = noise((p.xz - alternate) * 0.115, noise_tex, repeat_samp);
    float stream = metal::mix(nearFlow, farFlow, weight);
    metal::float2 longSlope = gradient((p.xz + (metal::float2(-0.31, 0.24) * g.eye.w)) / metal::float2(298.0), noise_tex, repeat_samp);
    metal::float2 shortSlope = gradient((rotate(p.xz, 1.6) + (metal::float2(0.27, -0.11) * g.eye.w)) / metal::float2(95.0), noise_tex, repeat_samp);
    metal::float2 micro = (longSlope * 0.14) + (shortSlope * 0.052);
    metal::float2 ripples = ((micro * metal::mix(0.44, 1.0, flow)) + ((current * (stream - 0.5)) * 0.055)) * (1.0 - metal::smoothstep(95.0, 675.0, dist));
    bool strong = period_has(PERIOD_STRONG_WAVES, g);
    float wind = strong ? metal::mix(1.62, 1.0, flow) : 1.0;
    float jitter = strong ? ((0.52 + (0.64 * stream)) * (1.0 - (0.8 * metal::smoothstep(300.0, 1800.0, dist)))) : 1.0;
    metal::float3 slopes = ((metal::float3(-(wave.y), 0.0, -(wave.z)) * metal::mix(0.42, 0.85, flow)) * jitter) + metal::float3(ripples.x, 0.0, ripples.y);
    metal::float3 incoming = metal::normalize(localPosition - g.eye.xyz);
    metal::float3 facing = (normalIn.y >= 0.0) ? normalIn : -(normalIn);
    metal::float3 normal = metal::normalize(facing + ((slopes * wind) * (1.0 - (0.64 * metal::smoothstep(0.7, 5.0, footprint_1)))));
    metal::float3 mirror_ray = metal::reflect(incoming, normal);

    // Bed return and absorption. Only the bottom inherits the sediment tint.
    float depth = metal::max(0.0, p.y - bed(p.xz, height_tex));
    float nv = sat(metal::dot(-(incoming), normal));
    float optical = depth * (1.0 + metal::rsqrt(0.44 + ((0.56 * nv) * nv)));
    float sediment = metal::smoothstep(0.02, 0.45, flow);
    metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::float3(0.33, 0.155, 0.147), metal::float3(0.64, 0.39, 0.44), sediment));
    metal::float3 bottom = metal::mix(metal::float3(0.172, 0.157, 0.118), metal::float3(0.113, 0.112, 0.085), sediment);
    metal::float3 scatter = metal::mix(metal::float3(0.009, 0.033, 0.046), metal::float3(0.015, 0.039, 0.038), sediment);
    metal::float3 fill = metal::mix(metal::float3(1.0), metal::float3(0.61, 0.48, 0.63), twilight(g));
    bool litWater = period_has(PERIOD_LIT_WATER, g);
    metal::float3 floorColor = metal::mix(scatter, bottom, transmission) * (litWater ? metal::float3(0.7, 0.34, 0.62) : fill);

    float crestNoise = noise((p.xz * 0.087) + (0.08 * metal::float2(wave.y, wave.z)), noise_tex, repeat_samp);
    float braid = metal::mix(crestNoise, stream, flow);
    float start = noise((p.xz - advect) * metal::float2(0.31, 0.135), noise_tex, repeat_samp);
    float end = noise((p.xz - alternate) * metal::float2(0.31, 0.135), noise_tex, repeat_samp);
    float riffles = (rapid * metal::mix(start, end, weight)) * metal::smoothstep(0.38, 0.74, braid);
    float flecks = noise((p.xz * 0.54) + metal::float2(wave.x), noise_tex, repeat_samp);
    float whitewater = metal::smoothstep(0.55, 0.81, stream) * (0.48 + (0.52 * flecks));
    float shallowFoam = ((1.0 - metal::smoothstep(0.16, 0.91, depth)) * metal::smoothstep(0.46, 0.81, braid)) * (0.34 + (0.23 * metal::sin((wave.x * 4.0) + g.eye.w)));
    float rapidFoam = (riffles * whitewater) * (0.2 + (0.56 * (1.0 - metal::smoothstep(1.0, 7.0, depth))));
    float foam = metal::max(shallowFoam, rapidFoam);
    float fresnel = (0.046 + (0.83 * metal::pow(1.0 - nv, 4.0))) * (1.0 - (0.58 * rapid));
    bool coast = period_has(PERIOD_COAST_SPRAY, g);
    if (((coast && (flow < 0.95)) && (depth < 4.2)) && (dist < 1960.0)) {
        float wash = shore_wash(p.xz, depth, dist, 1.0, braid, g, noise_tex, repeat_samp);
        foam = metal::max(foam, wash * (1.0 - flow));
    }

    // Resolve scalar weights before tracing. Preserve the Apple 218 shadow curve.
    float direct = light_5 * vis_3;
    float clipped = sat(direct);
    float sunGain = water_light(direct);
    float exposure = noSun ? 1.0 : (litWater ? sunGain : metal::mix(0.65, 1.0, clipped));
    float shade = metal::mix(litWater ? 0.24 : 0.46, 1.0, clipped);
    float reflectionGain = metal::mix(1.0, exposure, 0.14 + (0.6 * rapid));
    metal::float3 baseColor = (floorColor * (0.95 + (0.1 * braid))) * shade;
    metal::float2 foot = metal::abs(p.xz - metal::float2(-7936.0, 4912.0));
    float pier = metal::min(metal::max(foot.x - 18.0, foot.y - 4.0), metal::max(foot.x - 2.5, metal::abs(p.z - 4948.0) - 32.0));
    float pitch = metal::clamp(metal::rint(((p.x + 7936.0) / 4.8) + 2.5), 0.0, 5.0);
    metal::float2 mooring = p.xz - metal::float2(-7936.0 + (4.8 * (pitch - 2.5)), 4905.2);
    float hull = metal::length(mooring * metal::float2(1.04, 0.41));
    float hullAO = 0.44 + (0.56 * metal::smoothstep(0.32, 1.39, hull + (0.42 * wave.x)));
    float contact = (0.64 + (0.36 * metal::smoothstep(-1.0, 2.56, pier + (0.53 * wave.x)))) * hullAO;
    float alignment = sat(metal::dot(mirror_ray, g.sun.xyz));
    float rim = (metal::pow(alignment, 465.0) * 0.93) * (litWater ? metal::smoothstep(0.04, 0.45, vis_3) : 1.0);

    metal::float3 reflected = water_radiance(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    metal::float3 lake = metal::mix(baseColor, reflected * reflectionGain, fresnel) * contact;
    metal::float3 glint = ((rim * sunColor(g)) * light_5) * vis_3;
    metal::float3 frothColor = litWater ? metal::float3(0.5, 0.36, 0.51) : metal::float3(0.62, 0.75, 0.76);
    metal::float3 surface = metal::mix(lake + glint, frothColor * shade, foam);

    // Rapids and falls: four local coordinate frames, three layers of spray.
    // Keep the original clock load at each fall sample. Sharing g.eye.w here
    // changed the lace coordinate by one ULP with FP contraction.
    if (paint.w > 0.5) {
        float plunge = metal::smoothstep(0.52, 2.5, paint.y) * metal::smoothstep(0.14, 0.7, flow);
        bool east = p.x > 7300.0;
        bool upper = p.z < -5700.0;
        metal::float2 pivot = (p.x < 3500.0) ? metal::float2(3276.0, -4989.0) : (east ? metal::float2(9048.0, -4722.0) : (upper ? metal::float2(5071.0, -7345.0) : metal::float2(5637.0, -4207.0)));
        metal::float2 lateral = (p.x < 3500.0) ? metal::float2(0.9, 0.436) : (east ? metal::float2(0.841, 0.541) : (upper ? metal::float2(0.982, 0.189) : metal::float2(0.985, 0.173)));
        float turbulence = noise3_((p * 0.04) + metal::float3(0.0, g.eye.w * 0.45, 0.0), noise_tex, repeat_samp);
        float crossflow = metal::dot(p.xz - pivot, lateral) + (1.6 * turbulence);
        float burst = sat(paint.w - 1.0);
        float seam = noise(metal::float2(crossflow * 0.081, (p.y * 0.009) + (g.eye.w * 0.23)), noise_tex, repeat_samp);
        float rope = noise(metal::float2((crossflow * 0.32) + seam, (p.y + (31.0 * g.eye.w)) * 0.042), noise_tex, repeat_samp);
        float lace = noise(metal::float2((crossflow * 0.77) + (0.33 * seam), (p.y + (47.0 * g.eye.w)) * 0.078), noise_tex, repeat_samp);
        float strands = metal::smoothstep(0.22, 0.79, ((0.42 * seam) + (0.38 * rope)) + (0.2 * lace));
        metal::float3 aerated = metal::mix(metal::float3(0.037, 0.144, 0.165), metal::float3(0.53, 0.67, 0.725), 0.07 + (0.89 * strands));
        float wash = metal::smoothstep(0.034, 0.29, paint.y) * flow;
        float breaking = metal::smoothstep(0.44, 0.82, (stream + (0.18 * (braid - 0.5))) + (0.22 * (lace - 0.5)));
        surface = metal::mix(surface, metal::float3(0.52, 0.68, 0.73) * shade, (wash * breaking) * 0.57);
        float froth = metal::smoothstep(0.17, 0.81, (burst * 1.28) + (0.49 * (stream - 0.45))) * metal::smoothstep(0.01, 0.16, burst);
        float sprayNoise = noise((p.xz * 0.16) + metal::float2(g.eye.w * 0.83), noise_tex, repeat_samp);
        float spray = metal::smoothstep(0.22, 0.76, sprayNoise + (0.44 * (stream - 0.5)));
        surface = metal::mix(surface, metal::float3(0.57, 0.73, 0.77) * shade, froth * (0.51 + (0.49 * spray)));
        surface = metal::mix(surface, aerated * metal::mix(0.38, 1.0, light_5 * vis_3), plunge);
    }
    if (sunset(g) && (paint.w > 0.5)) {
        surface = surface * metal::float3(1.03, 0.67, 0.84);
    }
    return tonemap(fog(surface, localPosition, g, noise_tex, repeat_samp, twilight_map, sky_volume));
}
