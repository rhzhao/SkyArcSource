inline float f5_lake_light(
    metal::float3 p,
    bool noSun,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    // Derive each coordinate from the previous one. Keep all five octaves.
    metal::float2x2 r = metal::float2x2(metal::float2(1.58, 1.29), metal::float2(-1.29, 1.58));
    metal::float2 u = p.xz * 0.00073;
    float n0 = noise(u, noise_tex, repeat_samp);
    u = (r * u) + metal::float2(1.43);
    float n1 = noise(u, noise_tex, repeat_samp);
    u = (r * u) + metal::float2(1.43);
    float n2 = noise(u, noise_tex, repeat_samp);
    u = (r * u) + metal::float2(1.43);
    float n3 = noise(u, noise_tex, repeat_samp);
    u = (r * u) + metal::float2(1.43);
    float n4 = noise(u, noise_tex, repeat_samp);
    // Original visibility owns both guards, wind_coord and the three noise3_ calls.
    float vis = sun_visibility(p, g, noise_tex, repeat_samp);
    float k = 0.53;
    float s = 0.0 + (k * n0);
    k = k * 0.5;
    s = s + (k * n1);
    k = k * 0.5;
    s = s + (k * n2);
    k = k * 0.5;
    s = s + (k * n3);
    k = k * 0.5;
    s = s + (k * n4);
    return noSun ? 1.0 : ((0.9 + (0.1 * s)) * vis);
}
