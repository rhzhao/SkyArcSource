// Standalone F4 glass research path. The four differences must share actual integer texel
// addresses with the center cell. Never infer a neighbor's fraction from it.
struct F4BedCross {
    float h;
    float dx;
    float dz;
};

inline metal::float2 f4BedUV(metal::float2 xz, float edge) {
    return metal::clamp((xz * (edge / 49152.0)) + metal::float2(0.5 * edge),
                        metal::float2(0.0), metal::float2(edge - 0.001));
}

inline float f4BedTriangle(metal::float2 uv, float a, float b, float c, float e) {
    metal::float2 d = metal::fract(uv);
    return ((d.x + d.y) > 1.0)
        ? ((e + ((c - e) * (1.0 - d.x))) + ((b - e) * (1.0 - d.y)))
        : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}

inline float f4ReadCell(metal::float2 uv, metal::texture2d<float, metal::access::sample> height) {
    metal::int2 m = static_cast<metal::int2>(uv);
    float a = height.read(metal::uint2(m), 0).x;
    float b = height.read(metal::uint2(m + metal::int2(1, 0)), 0).x;
    float c = height.read(metal::uint2(m + metal::int2(0, 1)), 0).x;
    float e = height.read(metal::uint2(m + metal::int2(1)), 0).x;
    return f4BedTriangle(uv, a, b, c, e);
}

inline F4BedCross f4GlassBed(metal::float2 xz, metal::texture2d<float, metal::access::sample> height) {
    // The same square R32Float grid as A1 bed(). The original path is used
    // outside that frozen resource contract. Do not bind undersized grids.
    const metal::float2 step = metal::float2(16.0, 0.0);
    const metal::int2 x = metal::int2(1, 0);
    const metal::int2 z = metal::int2(0, 1);
    metal::uint2 size = metal::uint2(height.get_width(0), height.get_height(0));
    float edge = static_cast<float>(size.x - 1u);
    bool share = size.x == size.y && size.x >= 3u;
    metal::float2 center = f4BedUV(xz, edge);
    metal::int2 m = static_cast<metal::int2>(center);
    float a = height.read(metal::uint2(m), 0).x;
    float b = height.read(metal::uint2(m + x), 0).x;
    float c = height.read(metal::uint2(m + z), 0).x;
    float e = height.read(metal::uint2(m + x + z), 0).x;
    float h = f4BedTriangle(center, a, b, c, e);
    float dx, dz;
    {
        metal::float2 xp = f4BedUV(xz + step, edge);
        metal::float2 xm = f4BedUV(xz - step, edge);
        if (share && metal::all(static_cast<metal::int2>(xp) == (m + x)) &&
                     metal::all(static_cast<metal::int2>(xm) == (m - x))) {
            float r0 = height.read(metal::uint2(m + x + x), 0).x;
            float r1 = height.read(metal::uint2(m + x + x + z), 0).x;
            float l0 = height.read(metal::uint2(m - x), 0).x;
            float l1 = height.read(metal::uint2(m - x + z), 0).x;
            dx = f4BedTriangle(xp, b, r0, e, r1) - f4BedTriangle(xm, l0, a, l1, c);
        } else {
            dx = f4ReadCell(xp, height) - f4ReadCell(xm, height);
        }
    }
    {
        metal::float2 zp = f4BedUV(xz + step.yx, edge);
        metal::float2 zm = f4BedUV(xz - step.yx, edge);
        if (share && metal::all(static_cast<metal::int2>(zp) == (m + z)) &&
                     metal::all(static_cast<metal::int2>(zm) == (m - z))) {
            float t0 = height.read(metal::uint2(m + z + z), 0).x;
            float t1 = height.read(metal::uint2(m + z + z + x), 0).x;
            float b0 = height.read(metal::uint2(m - z), 0).x;
            float b1 = height.read(metal::uint2(m - z + x), 0).x;
            dz = f4BedTriangle(zp, c, e, t0, t1) - f4BedTriangle(zm, b0, b1, a, b);
        } else {
            dz = f4ReadCell(zp, height) - f4ReadCell(zm, height);
        }
    }
    return F4BedCross {h, dx, dz};
}
