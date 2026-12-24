metal::float3 crags(
    metal::float3 p, float fp,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    // Start the 3D joint field while the 2D displacement is outstanding.
    float warp = noise((p.xz * 0.011) + metal::float2(p.y * 0.004), tex, smp) - 0.5;
    float vein = noise3_(p * metal::float3(0.017, 0.016, 0.013), tex, smp);
    metal::float2 axis = metal::float2((0.77 * p.x) - (0.64 * p.z), ((0.81 * p.y) + (0.17 * p.x)) + (0.072 * p.z));
    metal::float2 q = axis + metal::float2(warp * 14.0, 5.0 * warp);
    float seam = noise(q * metal::float2(0.053, 0.014), tex, smp);
    float fracture = noise3_((p * 0.098) + metal::float3(warp), tex, smp);
    float joint = (0.54 * seam) + (0.46 * vein);
    float fold = metal::abs(noise(metal::float2((q.x * 0.021) + (joint * 0.58), (q.y * 0.087) + warp), tex, smp) - 0.49);
    float scoring = noise(metal::float2(0.096 * q.x, (0.37 * q.y) + (1.18 * fracture)), tex, smp);
    float grain = noise3_(p * metal::float3(0.67, 0.88, 0.59), tex, smp);
    float strata = noise3_(p * 0.0037, tex, smp);
    float cut = metal::smoothstep(0.014, 0.108, metal::abs(joint - 0.44));
    float stone = ((0.72 + (0.34 * cut)) + (0.63 * (fracture - 0.5))) + (0.5 * (fold - 0.21));
    float fine = 1.0 + ((1.0 - metal::smoothstep(0.7, 6.0, fp)) * ((0.59 * (scoring - 0.5)) + (0.34 * (grain - 0.5))));
    float bedrock = (((p.y + (0.26 * p.x)) - (0.11 * p.z)) + (75.0 * strata)) + (13.0 * vein);
    float layer = noise(metal::float2(0.049 * bedrock, (0.007 * q.x) + (vein * 0.25)), tex, smp);
    float splits = metal::abs(noise(metal::float2((q.x * 0.043) + warp, 0.005 * p.y), tex, smp) - 0.49);
    metal::float3 patina = metal::mix(metal::float3(0.087, 0.105, 0.126), metal::float3(0.231, 0.204, 0.18),
        metal::smoothstep(0.14, 0.86, ((0.37 * layer) + (0.41 * joint)) + (0.22 * vein)));
    float ledge = 1.0 - metal::smoothstep(0.03, 0.12, metal::abs(layer - 0.48));
    return ((patina * stone) * fine) * ((0.72 + (0.33 * metal::smoothstep(0.012, 0.095, splits))) + (0.1 * ledge));
}

metal::float4 snowpack(
    metal::float3 p, metal::float3 n, float variation,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    float drift = noise3_((p * 0.036) + metal::float3(variation), tex, smp);
    float slab = noise((p.xz * 0.015) + metal::float2(p.y * 0.026), tex, smp);
    float chips = noise3_(p * metal::float3(0.17, 0.09, 0.18), tex, smp);
    float snow = snow_coverage(p.xz, p.y, tex, smp);
    metal::float3 ice = metal::mix(metal::float3(0.407, 0.524, 0.642), metal::float3(0.855, 0.88, 0.91),
        metal::smoothstep(0.21, 0.77, (drift * 0.63) + (slab * 0.37)));
    float relief = 1.0 - ((0.34 * (1.0 - metal::smoothstep(0.1, 0.62, n.y))) * (0.46 + (0.54 * drift)));
    return metal::float4((ice * relief) * (0.94 + (0.14 * chips)), snow);
}

metal::float3 resort_sand(
    metal::float3 base, metal::float3 p, metal::float3 n,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    if (p.x < -805.0 || p.x > 429.0 || p.z < -2410.0 || p.z > -1210.0 || p.y > 6.8) {
        return base;
    }
    float drift = noise(p.xz * 0.043, tex, smp);
    float grain = noise(p.xz * 0.121, tex, smp);
    float shelf = ((1.0 - metal::smoothstep(3.0, 5.85, (p.y + (1.33 * (drift - 0.5))) + (0.64 * (grain - 0.5))))
                    * metal::smoothstep(0.924, 0.991, n.y)) * metal::smoothstep(-0.42, 0.36, p.y);
    metal::float3 sand = (metal::float3(0.74, 0.56, 0.33) * ((0.77 + (0.23 * drift)) + (0.18 * grain)))
                         * (0.52 + (0.48 * metal::smoothstep(0.26, 1.95, p.y)));
    return metal::mix(base, sand, shelf);
}

metal::float3 ridge_color(
    metal::float3 p, metal::float3 n, constant Globals& g,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    float broad = noise(p.xz * 0.0024, tex, smp);
    float cover = noise((p.xz + metal::float2(p.y * 0.16, p.y * 0.1)) * 0.015, tex, smp);
    float leaves = noise((p.xz * 0.049) + metal::float2(broad, 0.08 * p.y), tex, smp);
    float scale = metal::length((p - g.origin.xyz) - g.eye.xyz) * 0.0013;
    float rock = metal::smoothstep(0.166, 0.51, (1.0 - n.y) + (0.163 * cover));
    metal::float3 grass = metal::mix(metal::float3(0.082, 0.123, 0.051), metal::float3(0.011, 0.056, 0.033),
        metal::smoothstep(0.39, 0.66, (0.4 * cover) + (0.6 * broad)));
    float trees = metal::mix(0.87 + (0.29 * broad), 0.49 + (0.92 * leaves),
        metal::smoothstep(0.09, 0.38, cover) * (1.0 - metal::smoothstep(700.0, 1120.0, p.y)));
    metal::float3 face = crags(p, scale, tex, smp);
    metal::float3 c = metal::mix(grass * trees, face * ((0.65 + (0.48 * cover)) + (0.31 * broad)), rock);
    if (p.y > SNOW_START) {
        metal::float4 snow = snowpack(p, n, cover, tex, smp);
        c = metal::mix(c, snow.xyz, snow.w);
    }
    metal::float3 beach = metal::mix(metal::float3(0.5, 0.376, 0.198), c, metal::smoothstep(0.55, 5.8, p.y + (2.0 * broad)));
    return resort_sand(beach, p, n, tex, smp);
}

metal::float3 rock_face(
    metal::float3 p, metal::float3 n, float fp,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    float alpine = metal::smoothstep(540.0, 1600.0, p.y) * metal::smoothstep(0.018, 0.31, 1.0 - n.y);
    if (alpine < 0.01 || fp > 15.0) {
        return n;
    }
    float bend = noise3_(p * 0.009, tex, smp) - 0.5;
    metal::float3 joint = metal::float3(0.684, 0.323, -0.655);
    metal::float3 fault = metal::float3(-0.269, 0.522, -0.796);
    metal::float2 uv = metal::float2(metal::dot(joint, p), metal::dot(fault, p));
    metal::float2 tilted = rotate(uv, 0.81);
    float a = noise((uv * metal::float2(0.048, 0.019)) + metal::float2(bend * 1.8), tex, smp);
    float b = noise((tilted * metal::float2(0.021, 0.064)) - metal::float2(bend * 1.4), tex, smp);
    metal::float2 edge = metal::float2(a, b) - metal::float2(0.5);
    metal::float3 chisel = (joint * edge.x) + (fault * edge.y);
    return metal::normalize(n + ((chisel - (n * metal::dot(n, chisel))) * ((0.33 * alpine) * (1.0 - metal::smoothstep(2.0, 15.0, fp)))));
}

metal::float3 night_rock(
    metal::float3 p, metal::float3 n, metal::float3 eye, constant Globals& g,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp
) {
    metal::float3 c = ridge_color(p, n, g, tex, smp);
    float snow = snow_coverage(p.xz, p.y, tex, smp);
    metal::float3 base = (c * metal::float3(0.011, 0.021, 0.043)) * (0.7 + (0.3 * n.y));
    if (snow <= 0.0) {
        return base;
    }
    float frost = noise3_(p * 0.021, tex, smp);
    float amount = (sat(metal::dot(n, MOON)) * moon_strength(g)) * snow;
    float spec = sat(metal::dot(metal::reflect(-eye, n), MOON));
    float ice = metal::pow(spec, 49.0) * metal::smoothstep(0.29, 0.77, frost);
    metal::float3 ambient = (c * metal::float3(0.012, 0.028, 0.064)) * (0.7 + (0.3 * n.y));
    metal::float3 lit = base + ((metal::float3(0.57, 0.74, 1.0) * amount) * ((c * (0.048 + (0.073 * frost))) + metal::float3(0.23 * ice)));
    return metal::mix(lit, ambient, 0.5 * snow);
}
