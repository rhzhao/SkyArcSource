// Independent JF3-02 arm. The private query has already decoded the
// normal and finish once. The winning primitive is an unmodified table index.
metal::float3 f3_building_light(
    metal::float3 o_1,
    metal::float3 ray_5,
    F3City hit_2,
    float fp,
    float dist_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& surfaceColors
) {
    const uint cityID = hit_2.id;
    const float incidence = sat(metal::dot(hit_2.face, g.sun.xyz));
    const float sun = sunset(g) ? 0.0 : incidence;
    if (hit_2.tag < 0.0) {
        return surfaceColors[cityID].xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun) * sunColor(g)));
    }
    metal::float3 radiance = {};
    if (metal::abs(hit_2.face.y) < 0.5) {
        const metal::float3 point = o_1 + (ray_5 * hit_2.d);
        const metal::float2 tangent = metal::float2(hit_2.face.z, -(hit_2.face.x));
        const metal::float2 uv = metal::float2(metal::dot(point.xz, tangent), point.y) / metal::float2(3.4, 3.65);
        const metal::float2 edge = metal::abs(metal::fract(uv) - metal::float2(0.5));
        const metal::float2 band = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), edge);
        const float footprint = fp * (1.0 + (hit_2.d / metal::max(12.0, dist_2)));
        const float coverage = metal::mix(band.x * band.y, 0.35, metal::smoothstep(0.48, 2.7, footprint));
        const float weight = coverage * ((hit_2.tag > 0.0) ? 0.91 : 0.51);
        const metal::float3 sky = sky_from(point, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        const metal::float4 tint = surfaceColors[cityID];
        const float finish = f3_tag(tint.w);
        const metal::float3 wall = tint.xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun) * sunColor(g)));
        radiance = wall;
        if ((finish >= 1.0) && (finish <= 5.0)) {
            const metal::float3 coating = (finish == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            radiance = metal::mix(wall, coating * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun) * sunColor(g))), 0.64);
        }
        const metal::float3 glass = metal::float3(0.022, 0.048, 0.072) + (sky * 0.19);
        radiance = metal::mix(radiance, glass, weight);
    } else {
        const metal::float3 wall = surfaceColors[cityID].xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun) * sunColor(g)));
        radiance = metal::mix(wall, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun)), 0.51);
    }
    const float climate = g.climate.x;
    const float haze = metal::exp(-(hit_2.d) * (0.00075 + (0.0006 * climate)));
    return metal::mix(horizon(g), radiance, haze);
}
