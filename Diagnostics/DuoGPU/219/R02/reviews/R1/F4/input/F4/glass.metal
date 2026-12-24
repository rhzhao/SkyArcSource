// G3 side experiment. The four differences must share actual integer texel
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

inline F4BedCross f4GlassBed(metal::float2 xz, metal::texture2d<float, metal::access::sample> height) {
    const metal::float2 step = metal::float2(16.0, 0.0);
    float edge = static_cast<float>(metal::uint2(height.get_width(0), height.get_height(0)).x - 1u);
    metal::float2 center = f4BedUV(xz, edge);
    metal::float2 xp = f4BedUV(xz + step, edge);
    metal::float2 xm = f4BedUV(xz - step, edge);
    metal::float2 zp = f4BedUV(xz + step.yx, edge);
    metal::float2 zm = f4BedUV(xz - step.yx, edge);
    metal::int2 m = static_cast<metal::int2>(center);
    const metal::int2 x = metal::int2(1, 0);
    const metal::int2 z = metal::int2(0, 1);
    if (metal::all(static_cast<metal::int2>(xp) == (m + x)) &&
        metal::all(static_cast<metal::int2>(xm) == (m - x)) &&
        metal::all(static_cast<metal::int2>(zp) == (m + z)) &&
        metal::all(static_cast<metal::int2>(zm) == (m - z))) {
        // a b    Center reads belong to this invocation only. Outside
        // c e    pairs are the two unshared corners of each neighbor.
        float a = height.read(metal::uint2(m), 0).x;
        float b = height.read(metal::uint2(m + x), 0).x;
        float c = height.read(metal::uint2(m + z), 0).x;
        float e = height.read(metal::uint2(m + x + z), 0).x;
        float right0 = height.read(metal::uint2(m + x + x), 0).x;
        float right1 = height.read(metal::uint2(m + x + x + z), 0).x;
        float left0 = height.read(metal::uint2(m - x), 0).x;
        float left1 = height.read(metal::uint2(m - x + z), 0).x;
        float h = f4BedTriangle(center, a, b, c, e);
        float dx = f4BedTriangle(xp, b, right0, e, right1) - f4BedTriangle(xm, left0, a, left1, c);
        float top0 = height.read(metal::uint2(m + z + z), 0).x;
        float top1 = height.read(metal::uint2(m + z + z + x), 0).x;
        float bottom0 = height.read(metal::uint2(m - z), 0).x;
        float bottom1 = height.read(metal::uint2(m - z + x), 0).x;
        float dz = f4BedTriangle(zp, c, e, top0, top1) - f4BedTriangle(zm, bottom0, bottom1, a, b);
        return F4BedCross {h, dx, dz};
    }
    float h = bed(xz, height);
    float right = bed(xz + step, height);
    float left = bed(xz - step, height);
    float top = bed(xz + step.yx, height);
    float bottom = bed(xz - step.yx, height);
    return F4BedCross {h, right - left, top - bottom};
}
