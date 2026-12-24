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

inline float f4Neighbor(
    metal::float2 uv, metal::texture2d<float, metal::access::sample> height,
    int side, float a, float b, float c, float e
) {
    metal::int2 m = static_cast<metal::int2>(uv);
    // Each axis admits reuse only after both actual neighbor cells agree.
    float v00 = (side == 1) ? b : (side == 3) ? c : height.read(metal::uint2(m), 0).x;
    float v10 = (side == 2) ? a : (side == 3) ? e : height.read(metal::uint2(m + metal::int2(1,0)), 0).x;
    float v01 = (side == 1) ? e : (side == 4) ? a : height.read(metal::uint2(m + metal::int2(0,1)), 0).x;
    float v11 = (side == 2) ? c : (side == 4) ? b : height.read(metal::uint2(m + metal::int2(1)), 0).x;
    return f4BedTriangle(uv, v00, v10, v01, v11);
}

inline F4BedCross f4GlassBed(metal::float2 xz, metal::texture2d<float, metal::access::sample> height) {
    // Identical square R32Float binding contract to A1 bed(). Sharing is
    // guarded separately. Never publish an invalid or incomplete grid.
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
        bool adjacent = share && metal::all(static_cast<metal::int2>(xp) == (m + x)) &&
                                metal::all(static_cast<metal::int2>(xm) == (m - x));
        float positive = f4Neighbor(xp, height, adjacent ? 1 : 0, a, b, c, e);
        float negative = f4Neighbor(xm, height, adjacent ? 2 : 0, a, b, c, e);
        dx = positive - negative;
    }
    {
        metal::float2 zp = f4BedUV(xz + step.yx, edge);
        metal::float2 zm = f4BedUV(xz - step.yx, edge);
        bool adjacent = share && metal::all(static_cast<metal::int2>(zp) == (m + z)) &&
                                metal::all(static_cast<metal::int2>(zm) == (m - z));
        float positive = f4Neighbor(zp, height, adjacent ? 3 : 0, a, b, c, e);
        float negative = f4Neighbor(zm, height, adjacent ? 4 : 0, a, b, c, e);
        dz = positive - negative;
    }
    return F4BedCross {h, dx, dz};
}
