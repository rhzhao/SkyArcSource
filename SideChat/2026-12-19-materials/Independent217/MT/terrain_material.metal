// MT research draft. Fragment helper for Sprint217/baseline/hardware.metal
// (216 Arc49). Requires its preceding definitions. No entry point or bindings.
// Call only from the existing landscape part < 0.5 arm. See report.md.
// The caller retains all derivatives, early dispatch and three shading exits.
struct MTMaterial {
    metal::float3 color;
    metal::float3 normal;
    float visibility;
    bool solidRunway;
};

inline MTMaterial mt_terrain_material(
    metal::float3 p, metal::float3 n, float dist, float fp,
    metal::float2 runwayQ, float paintW, float vis,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> tex,
    metal::sampler smp,
    device type_15 const& blocks,
    constant _mslBufferSizes& sizes
) {
    // Solid pavement already has a separate shading exit in A.
    if (metal::all(metal::abs(runwayQ) < g.pavement.inner[0].zw)) {
        const float grit = noise(p.xz * 0.84f, tex, smp);
        metal::float3 pavement = runway(metal::float3(0.0f), runwayQ, grit, dist, fp, g, tex, smp);
        if (dist < 380.0f) {
            const float speck = noise(p.xz * 3.31f, tex, smp);
            pavement = pavement * (0.92f + (speck * 0.16f));
        }
        vis = vis * (1.0f - (0.97f * paintW));
        return MTMaterial{pavement, n, vis, true};
    }

    metal::float3 c;
    float straw, mulch;
    {
        // Only these three geology values feed the later field textures.
        float coarse, grove, gulley;
        {
            const float v = fbm((p.xz + metal::float2(p.y * 0.21f, p.y * 0.14f)) * 0.026f, tex, smp);
            const float rock = metal::smoothstep(0.196f, 0.517f, (1.0f - n.y) + (0.16f * v));
            coarse = fbm(p.xz * 0.0031f, tex, smp);
            {
                const metal::float3 fields = metal::mix(metal::float3(0.067f, 0.133f, 0.047f),
                    metal::float3(0.36f, 0.32f, 0.137f), coarse * coarse);
                c = metal::mix(fields, metal::float3(0.013f, 0.066f, 0.042f),
                    metal::smoothstep(0.46f, 0.66f, (v * 0.41f) + (coarse * 0.59f)));
                c = metal::mix(c, metal::float3(0.148f, 0.136f, 0.115f) * (0.53f + (v * 0.97f)), rock);
                c = metal::mix(metal::float3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * v)), c,
                    metal::smoothstep(0.55f, 5.8f, p.y + (2.0f * coarse)));
            }
            {
                const float detail = fbm(metal::float2((p.x * 0.031f) + (p.z * 0.026f),
                    (p.y * 0.064f) + (metal::sin(p.z * 0.004f) * 0.66f)), tex, smp);
                {
                    const float cliff = fbm(metal::float2((p.z + (p.x * 0.67f)) * 0.018f,
                        (p.y * 0.009f) + coarse), tex, smp);
                    {
                        const float strata = fbm(metal::float2((p.x - p.z) * 0.02f,
                            ((p.y + (p.x * 0.037f)) + (p.z * 0.17f)) * 0.151f), tex, smp);
                        c = c * ((0.4f + (v * 0.45f)) + (detail * 0.27f));
                        c = c * metal::mix(1.0f, (0.49f + (cliff * 0.52f)) + (strata * 0.44f), rock);
                    }
                    grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - n.y))
                        * metal::smoothstep(15.0f, 100.0f, p.y))
                        * (1.0f - metal::smoothstep(760.0f, 1190.0f, p.y));
                    {
                        const float leaf = noise(p.xz * 0.25f, tex, smp);
                        c = metal::mix(c, metal::float3(0.013f, 0.067f, 0.034f) * (0.48f + (leaf * 0.91f)),
                            grove * metal::smoothstep(0.32f, 0.65f, coarse));
                    }
                    gulley = fbm(metal::float2((((p.x * 0.75f) - p.z) * 0.0065f) + (coarse * 0.82f),
                        (p.y + (p.z * 0.26f)) * 0.019f), tex, smp);
                    const float crowns = noise((p.xz * 0.134f) + metal::float2(coarse), tex, smp);
                    const float gaps = noise(p.xz * 0.284f, tex, smp);
                    const float canopy = crowns + (0.39f * gaps);
                    const float cover = metal::mix(1.0f, 0.32f + (0.99f * canopy), grove);
                    c = c * ((cover * (0.75f + (0.43f * gulley))) * (0.88f + (0.22f * cliff)));
                }
                {
                    const metal::float3 stone = crags(p, fp, tex, smp);
                    const metal::float3 outcrop = stone * ((0.61f + (0.57f * gulley)) + (0.35f * v));
                    c = metal::mix(c, outcrop, (0.84f * rock) * (1.0f - metal::smoothstep(890.0f, 1270.0f,
                        (p.y - (400.0f * rock)) + ((v - 0.5f) * 262.0f))));
                }
                c = c * (1.0f - ((0.19f * metal::smoothstep(0.42f, 0.76f, detail)) * rock));
            }

            float exposed = 1.0f;
            if (p.y > SNOW_START) {
                const metal::float4 snow = snowpack(p, n, v, tex, smp);
                c = metal::mix(c, snow.xyz, snow.w);
                exposed = 1.0f - snow.w;
            }
            if ((rock * exposed) > 0.001f) {
                const metal::float3 face = rock_face(p, n, fp, tex, smp);
                n = metal::normalize(metal::mix(n, face, rock * exposed));
            }
        }
        vis = vis * (1.0f - (0.97f * paintW));
        c = c * (1.0f - (0.2f * paintW));

        float ridgelet;
        {
            const float salt = noise(p.xz * 0.72f, tex, smp);
            ridgelet = noise(p.xz * 0.121f, tex, smp);
            const float wetline = (p.y + (0.54f * salt)) + (0.71f * ridgelet);
            if ((p.y > 690.0f) && (p.y < 1292.0f)) {
                const bool west = (((p.x + 6800.0f) * (p.x + 6800.0f))
                    + ((p.z - 4340.0f) * (p.z - 4340.0f))) < 8317440.0f;
                const bool east = (((p.x - 8920.0f) * (p.x - 8920.0f))
                    + ((p.z + 7930.0f) * (p.z + 7930.0f))) < 7182400.0f;
                if (west || east) {
                    const float h = p.y - (west ? 738.0f : 1264.0f);
                    const float rim = (metal::smoothstep(-1.0f, 0.3f, h)
                        * (1.0f - metal::smoothstep(0.75f, 6.8f, h + (ridgelet * 2.0f)))) * 0.88f;
                    const metal::float3 gravel = metal::mix(metal::float3(0.14f, 0.127f, 0.095f),
                        metal::float3(0.32f, 0.285f, 0.216f), salt);
                    c = metal::mix(c, gravel * (0.55f + (0.45f * metal::smoothstep(0.2f, 2.1f, h))), rim);
                }
            }
            const float tide = (1.0f - metal::smoothstep(1.0f, 2.48f, wetline))
                * metal::smoothstep(-2.5f, 0.0f, p.y);
            c = c * (1.0f - (tide * 0.47f));
            if ((p.y < 5.9f) && (dist < 740.0f)) {
                const float beach = 1.0f - metal::smoothstep(1.9f, 5.9f, p.y);
                float dune;
                {
                    const metal::float2 dunes = rotate(p.xz, 0.61f) * metal::float2(0.57f, 2.29f);
                    const float phase = noise(dunes * 0.077f, tex, smp);
                    dune = metal::sin((dunes.y + (4.07f * ridgelet)) + (phase * 6.42f));
                }
                const float flecks = noise(p.xz * 7.25f, tex, smp);
                const float fade = 1.0f - metal::smoothstep(0.08f, 0.41f, fp);
                const float grain = ((0.28f * (flecks - 0.5f))
                    - (0.33f * metal::smoothstep(0.83f, 0.97f, flecks))) * fade;
                const float line = 0.16f * metal::smoothstep(0.66f, 0.81f, salt);
                c = c * (1.0f + ((beach * ((((0.064f * dune) + grain) + (0.14f * (ridgelet - 0.5f))) - line))
                    * (1.0f - metal::smoothstep(430.0f, 740.0f, dist))));
                c = c + ((metal::float3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
        }

        // Grove was evaluated before the normal change. Flats use the new n.
        const float flats = (metal::smoothstep(0.68f, 0.95f, n.y) * metal::smoothstep(2.0f, 8.0f, p.y))
            * (1.0f - metal::smoothstep(670.0f, 1010.0f, p.y));
        float rake;
        {
            const metal::float2 sward = rotate(p.xz, 0.417f);
            rake = noise((sward * metal::float2(0.064f, 0.48f)) + metal::float2(gulley), tex, smp);
            straw = noise((sward * 0.109f) + metal::float2(ridgelet * 0.24f), tex, smp);
            mulch = noise(sward * metal::float2(0.61f, 1.31f), tex, smp);
        }
        {
            const float wear = metal::smoothstep(0.43f, 0.8f,
                ((0.41f * coarse) + (0.35f * straw)) + (0.24f * ridgelet));
            const metal::float3 turf = metal::mix(metal::float3(0.041f, 0.088f, 0.034f),
                metal::float3(0.252f, 0.2f, 0.091f), wear);
            c = metal::mix(c, turf, (0.42f * flats) * (1.0f - (0.72f * grove)));
        }
        c = c * (1.0f + (flats * (((0.34f * (straw - 0.5f))
            + ((0.23f * (rake - 0.5f)) * (1.0f - metal::smoothstep(0.6f, 2.2f, fp))))
            + ((0.24f * (mulch - 0.5f)) * (1.0f - metal::smoothstep(0.18f, 0.8f, fp))))));
    }

    float streetVisibility;
    {
        const metal::float3 yard = street_contact(p, dist, blocks, sizes);
        c = neighbourhood(c, p, fp, n, tex, smp);
        const float lotMask = metal::smoothstep(0.87f, 0.98f, n.y) * metal::smoothstep(1.3f, 3.5f, p.y);
        c = metal::mix(c, metal::float3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * straw)),
            (yard.z * lotMask) * 0.93f);
        if (yard.y > 0.0f) {
            const metal::float2 slab = p.xz / metal::float2(3.6f);
            const metal::float2 joint = metal::abs(metal::fract(slab) - metal::float2(0.5f)) * 3.6f;
            const float cut = (1.0f - metal::smoothstep(0.009f, 0.024f + (fp * 0.45f), metal::min(joint.x, joint.y)))
                * (1.0f - metal::smoothstep(0.05f, 0.47f, fp));
            const float tile = noise(metal::floor(slab + metal::float2(0.5f)), tex, smp);
            const metal::float3 cement = metal::float3(0.272f, 0.264f, 0.244f)
                * (((0.73f + (0.18f * tile)) + (0.32f * mulch)) - (0.29f * cut));
            c = metal::mix(c, cement, yard.y * lotMask);
        }
        streetVisibility = yard.x;
    }
    c = city_floor(c, p, fp, g, tex, smp, blocks, sizes) * streetVisibility;
    c = resort_sand(c, p, n, tex, smp);
    {
        const metal::float4 pavement = g.pavement.inner[0];
        const float grit = noise(p.xz * 0.84f, tex, smp);
        c = runway(c, p.xz - pavement.xy, grit, dist, fp, g, tex, smp);
    }
    if (dist < 380.0f) {
        const float speck = noise(p.xz * 3.31f, tex, smp);
        c = c * (0.92f + (speck * 0.16f));
    }
    return MTMaterial{c, n, vis, false};
}
