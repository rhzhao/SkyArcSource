// Two independent fBm chains, same five octaves per chain as fbm.
// Share the octave weight only. Never combine reductions across chains.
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
        u = (turn * u) + metal::float2(1.43);
        v = (turn * v) + metal::float2(1.43);
        weight = weight * 0.5;
        LOOP_IS_BOUNDED
    }
    return metal::float2(a, b);
}

inline void f4Slopes(
    Surface s, metal::float3 p, thread metal::float3& n, thread metal::float3& c,
    float fp, float dist, thread float& vis, constant Globals& g,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp,
    device type_15 const& blocks, constant _mslBufferSizes& sizes
) {
    // Pair 1. Both later pairs depend on the broad field, never each other.
    metal::float2 soil = f4Octaves(
        (p.xz + metal::float2(p.y * 0.21, p.y * 0.14)) * 0.026,
        p.xz * 0.0031, tex, smp);
    float grit = soil.x, broad = soil.y;
    float rock = metal::smoothstep(0.196, 0.517, (1.0 - n.y) + (0.16 * grit));
    c = metal::mix(metal::float3(0.067, 0.133, 0.047), metal::float3(0.36, 0.32, 0.137), broad * broad);
    c = metal::mix(c, metal::float3(0.013, 0.066, 0.042), metal::smoothstep(0.46, 0.66, (grit * 0.41) + (broad * 0.59)));
    c = metal::mix(c, metal::float3(0.148, 0.136, 0.115) * (0.53 + (grit * 0.97)), rock);
    c = metal::mix(metal::float3(0.61, 0.467, 0.261) * (0.79 + (0.26 * grit)), c, metal::smoothstep(0.55, 5.8, p.y + (2.0 * broad)));

    // Pair 2. Consume the first modulation before issuing pair 3.
    metal::float2 strata = f4Octaves(
        metal::float2((p.x * 0.031) + (p.z * 0.026), (p.y * 0.064) + (metal::sin(p.z * 0.004) * 0.66)),
        metal::float2((p.z + (p.x * 0.67)) * 0.018, (p.y * 0.009) + broad), tex, smp);
    c = c * ((0.4 + (grit * 0.45)) + (strata.x * 0.27));
    metal::float2 bands = f4Octaves(
        metal::float2((p.x - p.z) * 0.02, ((p.y + (p.x * 0.037)) + (p.z * 0.17)) * 0.151),
        metal::float2((((p.x * 0.75) - p.z) * 0.0065) + (broad * 0.82), (p.y + (p.z * 0.26)) * 0.019), tex, smp);
    c = c * metal::mix(1.0, (0.49 + (strata.y * 0.52)) + (bands.x * 0.44), rock);
    float grove = ((1.0 - metal::smoothstep(0.31, 0.58, 1.0 - n.y)) * metal::smoothstep(15.0, 100.0, p.y)) * (1.0 - metal::smoothstep(760.0, 1190.0, p.y));
    float trees = noise(p.xz * 0.25, tex, smp);
    float leaves = noise((p.xz * 0.134) + metal::float2(broad), tex, smp);
    float crowns = noise(p.xz * 0.284, tex, smp);
    c = metal::mix(c, metal::float3(0.013, 0.067, 0.034) * (0.48 + (trees * 0.91)), grove * metal::smoothstep(0.32, 0.65, broad));
    float canopy = leaves + (0.39 * crowns);
    float shade = metal::mix(1.0, 0.32 + (0.99 * canopy), grove);
    c = c * ((shade * (0.75 + (0.43 * bands.y))) * (0.88 + (0.22 * strata.y)));
    metal::float3 outcrop = crags(p, fp, tex, smp) * ((0.61 + (0.57 * bands.y)) + (0.35 * grit));
    c = metal::mix(c, outcrop, (0.84 * rock) * (1.0 - metal::smoothstep(890.0, 1270.0, (p.y - (400.0 * rock)) + ((grit - 0.5) * 262.0))));
    c = c * (1.0 - ((0.19 * metal::smoothstep(0.42, 0.76, strata.x)) * rock));
    float exposed = 1.0;
    if (p.y > SNOW_START) {
        metal::float4 snow = snowpack(p, n, grit, tex, smp);
        c = metal::mix(c, snow.xyz, snow.w);
        exposed = 1.0 - snow.w;
    }
    if ((rock * exposed) > 0.001) {
        metal::float3 face = rock_face(p, n, fp, tex, smp);
        n = metal::normalize(metal::mix(n, face, rock * exposed));
    }
    vis = vis * (1.0 - (0.97 * s.paint.w));
    c = c * (1.0 - (0.2 * s.paint.w));

    // The two mountain lakes have distinct datums. Preserve the west-first test.
    float fine = noise(p.xz * 0.72, tex, smp);
    float coarse = noise(p.xz * 0.121, tex, smp);
    float wetline = (p.y + (0.54 * fine)) + (0.71 * coarse);
    if ((p.y > 690.0) && (p.y < 1292.0)) {
        bool west = (((p.x + 6800.0) * (p.x + 6800.0)) + ((p.z - 4340.0) * (p.z - 4340.0))) < 8317440.0;
        bool east = (((p.x - 8920.0) * (p.x - 8920.0)) + ((p.z + 7930.0) * (p.z + 7930.0))) < 7182400.0;
        if (west || east) {
            float h = p.y - (west ? 738.0 : 1264.0);
            float rim = (metal::smoothstep(-1.0, 0.3, h) * (1.0 - metal::smoothstep(0.75, 6.8, h + (coarse * 2.0)))) * 0.88;
            metal::float3 gravel = metal::mix(metal::float3(0.14, 0.127, 0.095), metal::float3(0.32, 0.285, 0.216), fine);
            c = metal::mix(c, gravel * (0.55 + (0.45 * metal::smoothstep(0.2, 2.1, h))), rim);
        }
    }
    float tide = (1.0 - metal::smoothstep(1.0, 2.48, wetline)) * metal::smoothstep(-2.5, 0.0, p.y);
    c = c * (1.0 - (tide * 0.47));
    if ((p.y < 5.9) && (dist < 740.0)) {
        float beach = 1.0 - metal::smoothstep(1.9, 5.9, p.y);
        metal::float2 dunes = rotate(p.xz, 0.61) * metal::float2(0.57, 2.29);
        float ripples = noise(dunes * 0.077, tex, smp);
        float speckle = noise(p.xz * 7.25, tex, smp);
        float dune = metal::sin((dunes.y + (4.07 * coarse)) + (ripples * 6.42));
        float closeFade = 1.0 - metal::smoothstep(0.08, 0.41, fp);
        float grain = ((0.28 * (speckle - 0.5)) - (0.33 * metal::smoothstep(0.83, 0.97, speckle))) * closeFade;
        float line = 0.16 * metal::smoothstep(0.66, 0.81, fine);
        c = c * (1.0 + ((beach * ((((0.064 * dune) + grain) + (0.14 * (coarse - 0.5))) - line)) * (1.0 - metal::smoothstep(430.0, 740.0, dist))));
        c = c + ((metal::float3(0.004, 0.012, 0.02) * beach) * tide);
    }

    metal::float2 field = rotate(p.xz, 0.417);
    float rows = noise((field * metal::float2(0.064, 0.48)) + metal::float2(bands.y), tex, smp);
    float wear = noise((field * 0.109) + metal::float2(coarse * 0.24), tex, smp);
    float turfGrain = noise(field * metal::float2(0.61, 1.31), tex, smp);
    float flats = (metal::smoothstep(0.68, 0.95, n.y) * metal::smoothstep(2.0, 8.0, p.y)) * (1.0 - metal::smoothstep(670.0, 1010.0, p.y));
    float fieldWear = metal::smoothstep(0.43, 0.8, ((0.41 * broad) + (0.35 * wear)) + (0.24 * coarse));
    metal::float3 turf = metal::mix(metal::float3(0.041, 0.088, 0.034), metal::float3(0.252, 0.2, 0.091), fieldWear);
    c = metal::mix(c, turf, (0.42 * flats) * (1.0 - (0.72 * grove)));
    c = c * (1.0 + (flats * (((0.34 * (wear - 0.5)) + ((0.23 * (rows - 0.5)) * (1.0 - metal::smoothstep(0.6, 2.2, fp)))) + ((0.24 * (turfGrain - 0.5)) * (1.0 - metal::smoothstep(0.18, 0.8, fp))))));
    metal::float3 street = street_contact(p, dist, blocks, sizes);
    c = neighbourhood(c, p, fp, n, tex, smp);
    float lot = metal::smoothstep(0.87, 0.98, n.y) * metal::smoothstep(1.3, 3.5, p.y);
    c = metal::mix(c, metal::float3(0.029, 0.086, 0.024) * (0.66 + (0.72 * wear)), (street.z * lot) * 0.93);
    if (street.y > 0.0) {
        metal::float2 slab = p.xz / metal::float2(3.6);
        metal::float2 joint = metal::abs(metal::fract(slab) - metal::float2(0.5)) * 3.6;
        float cut = (1.0 - metal::smoothstep(0.009, 0.024 + (fp * 0.45), metal::min(joint.x, joint.y))) * (1.0 - metal::smoothstep(0.05, 0.47, fp));
        float tile = noise(metal::floor(slab + metal::float2(0.5)), tex, smp);
        metal::float3 cement = metal::float3(0.272, 0.264, 0.244) * (((0.73 + (0.18 * tile)) + (0.32 * turfGrain)) - (0.29 * cut));
        c = metal::mix(c, cement, street.y * lot);
    }
    c = city_floor(c, p, fp, g, tex, smp, blocks, sizes) * street.x;
    c = resort_sand(c, p, n, tex, smp);
    float stripSeed = noise(p.xz * 0.84, tex, smp);
    c = runway(c, p.xz - g.pavement.inner[0].xy, stripSeed, dist, fp, g, tex, smp);
    if (dist < 380.0) {
        float grain = noise(p.xz * 3.31, tex, smp);
        c = c * (0.92 + (grain * 0.16));
    }
}
