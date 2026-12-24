inline Bounce f4TerrainMaterial(
    metal::float3 p, metal::float3 rayDir, float hi, bool water, constant Globals& g,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp,
    metal::texture2d<float, metal::access::sample> height,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    metal::float3 hit = p + (hi * rayDir);
    metal::float2 xz = hit.xz;
    metal::float2 step = metal::float2(16.0, 0.0);
    float h = bed(xz, height);
    float low = noise(xz * 0.0059, tex, smp);
    float xp = bed(xz + step, height);
    float xm = bed(xz - step, height);
    float high = noise(xz * 0.023, tex, smp);
    float dx = xp - xm;
    float zp = bed(xz + step.yx, height);
    float zm = bed(xz - step.yx, height);
    float variation = low + (0.46 * high);
    float dz = zp - zm;
    metal::float3 n = metal::normalize(metal::float3(-dx, 32.0, -dz));
    float rock = metal::smoothstep(0.1, 0.58, 1.0 - n.y);
    float snow = snow_coverage(xz, h, tex, smp);
    metal::float3 slope = slope_albedo(xz, metal::min(970.0, h), tex, smp);
    metal::float3 albedo = metal::mix(metal::mix(slope, metal::float3(0.173, 0.162, 0.161), rock), metal::float3(0.73, 0.81, 0.87), snow);
    float facing = sat(metal::dot(n, g.sun.xyz));
    float sun = no_direct_sun(g) ? 0.0 : facing;
    bool ridges = period_has(PERIOD_SUNSET_RIDGES, g);
    if (water && ridges && (sun > 0.0)) {
        metal::float2 dim = static_cast<metal::float2>(metal::uint2(ridge_mask.get_width(), ridge_mask.get_height()));
        metal::float2 uv = ((metal::clamp((xz / metal::float2(49152.0)) + metal::float2(0.5), metal::float2(0.0), metal::float2(1.0))
                           * (dim - metal::float2(1.0))) + metal::float2(0.5)) / dim;
        metal::float4 mask = ridge_mask.sample(smp, uv, metal::level(0.0));
        sun = sun * (1.0 - (0.97 * mask.x));
    }
    metal::float3 shade = (albedo * (metal::float3(0.145, 0.194, 0.25) + (sunColor(g) * sun))) * (0.73 + (0.39 * variation));
    if (h < 0.2) {
        float down = sat(-rayDir.y);
        shade = metal::mix(metal::float3(0.015, 0.079, 0.109), horizon(g), 0.29 * metal::pow(1.0 - down, 3.0));
    }
    float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));
    if ((h > 0.2) && (h < 90.0) && (urban > 0.0)) {
        float lots = noise(xz * 0.013, tex, smp);
        float pavingNoise = noise(xz * 0.09, tex, smp);
        float block = lots + (0.38 * pavingNoise);
        metal::float3 paving = metal::mix(metal::float3(0.071, 0.117, 0.104), metal::float3(0.262, 0.269, 0.271), metal::smoothstep(0.24, 0.66, block));
        shade = metal::mix(shade, paving * (0.31 + (0.61 * sun)), urban);
    }
    float climate = g.climate.x;
    float haze = metal::exp(-hi * (0.000092 + (0.00024 * climate)));
    return Bounce {hi, {}, metal::mix(horizon(g), shade, haze), 1.0 - metal::smoothstep(8200.0, 12600.0, hi)};
}
