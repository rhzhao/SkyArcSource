metal::float4 hills(
    Surface s, float fp, constant Globals& g,
    metal::texture2d<float, metal::access::sample> tex, metal::sampler smp,
    metal::texture2d<float, metal::access::sample> twilightMap,
    metal::texture2d<float, metal::access::sample> sky,
    metal::raytracing::primitive_acceleration_structure scene,
    device type_15 const& colors, device type_15 const& blocks,
    constant _mslBufferSizes& sizes
) {
    metal::float3 n = metal::normalize(s.n);
    metal::float3 p = s.local;
    metal::float2 q = p.xz - g.pavement.inner[0].xy;
    bool airport = (metal::abs(q.x + 150.0) < 710.0) && (metal::abs(q.y) < 2210.0) && (s.local[1] > 20.0);
    if (at_night(g)) {
        if (airport || metal::all(metal::abs(p.xz - metal::float2(2496.0, -3072.0)) < metal::float2(2048.0, 2560.0))) {
            metal::float3 c = night_scene(s, p, n, fp, g, tex, smp, twilightMap, scene, colors, blocks, sizes);
            return tonemap(fog(c, s.p, g, tex, smp, twilightMap, sky));
        }
        metal::float3 c = night_rock(p, n, metal::normalize(g.eye.xyz - s.p), g, tex, smp);
        return tonemap(fog(c, s.p, g, tex, smp, twilightMap, sky));
    }
    metal::float3 ridge = ridge_color(p, n, g, tex, smp);
    metal::float3 rock = city_floor(ridge, p, fp, g, tex, smp, blocks, sizes);
    if (airport) {
        rock = runway(rock, q, 0.5, metal::length(s.p - g.eye.xyz), fp, g, tex, smp);
    }
    bool dark = no_direct_sun(g);
    float direct = 0.0, cloud = 1.0;
    if (!dark) {
        metal::float2 probe = (p.xz + ((g.sun.xz * (2600.0 - s.local[1])) / metal::float2(metal::max(0.02, g.sun.y)))) * 0.0005;
        float cover = noise(probe, tex, smp);
        direct = sat(metal::dot(n, g.sun.xyz)) * (1.0 - (0.97 * s.paint.w));
        cloud = 1.0 - (0.52 * metal::smoothstep(0.42, 0.72, cover));
    }
    float dusk = twilight(g);
    metal::float3 sun = sunColor(g) * ((direct * (1.19 + (0.64 * dusk))) * cloud);
    metal::float3 fill = ((late_fill(g) * metal::float3(0.184, 0.225, 0.266)) * (0.67 + (0.33 * n.y)))
                         * (1.0 - (dusk * (dark ? 0.24 : (0.51 - (0.31 * direct)))));
    metal::float3 lit = (rock * (1.0 - (s.paint.w * 0.2))) * (sun + fill);
    return tonemap(fog(lit, s.p, g, tex, smp, twilightMap, sky));
}
