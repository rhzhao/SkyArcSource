// Scalar schedule. Explicit dependency chain, 5 samples, 4 advances.
inline float f4Single(
    metal::float2 u, metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    const metal::float2x2 turn = metal::float2x2(metal::float2(1.58, 1.29), metal::float2(-1.29, 1.58));
    float a = 0.0;
    float weight = 0.53;
    a = a + (weight * noise(u, tex, smp));
    u = (turn * u) + metal::float2(1.43);
    weight = weight * 0.5;
    a = a + (weight * noise(u, tex, smp));
    u = (turn * u) + metal::float2(1.43);
    weight = weight * 0.5;
    a = a + (weight * noise(u, tex, smp));
    u = (turn * u) + metal::float2(1.43);
    weight = weight * 0.5;
    a = a + (weight * noise(u, tex, smp));
    u = (turn * u) + metal::float2(1.43);
    weight = weight * 0.5;
    a = a + (weight * noise(u, tex, smp));
    return a;
}
