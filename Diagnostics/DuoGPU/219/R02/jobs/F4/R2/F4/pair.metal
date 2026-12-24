inline metal::float2 f4Octaves(
    metal::float2 u, metal::float2 v,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    const metal::float2x2 turn = metal::float2x2(metal::float2(1.58, 1.29), metal::float2(-1.29, 1.58));
    float a = 0.0, b = 0.0, weight = 0.53;
    for (int octave = 0; octave < 5; ++octave) {
        float na = noise(u, tex, smp);
        float nb = noise(v, tex, smp);
        a = a + (weight * na);
        b = b + (weight * nb);
        if (octave < 4) {
            u = (turn * u) + metal::float2(1.43);
            v = (turn * v) + metal::float2(1.43);
            weight = weight * 0.5;
        }
    }
    return metal::float2(a, b);
}
