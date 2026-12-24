// F4 R3. One terrain hit, one immutable mip-zero grid. Round each world
// offset before scaling. Do not derive any neighbor from center UV.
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

inline F4BedCross f4GlassBed(metal::float2 xz, metal::texture2d<float, metal::access::sample> height_tex) {
    // Identical square R32Float binding contract to A1 bed(). Sharing is
    // guarded separately. Never publish an invalid or incomplete grid.
    const metal::int2 x = metal::int2(1, 0);
    const metal::int2 z = metal::int2(0, 1);
    metal::uint2 size = metal::uint2(height_tex.get_width(0), height_tex.get_height(0));
    float edge = static_cast<float>(size.x - 1u);
    bool share = size.x == size.y && size.x >= 3u;
    metal::float2 center = f4BedUV(xz, edge);
    metal::int2 m = static_cast<metal::int2>(center);
    float a = height_tex.read(metal::uint2(m), 0).x;
    float b = height_tex.read(metal::uint2(m + x), 0).x;
    float c = height_tex.read(metal::uint2(m + z), 0).x;
    float e = height_tex.read(metal::uint2(m + x + z), 0).x;
    float h = f4BedTriangle(center, a, b, c, e);
    float dx;
    {
        float xp;
        {
            volatile float rounded = xz.x + 16.0;
            metal::float2 uv = f4BedUV(metal::float2(rounded, xz.y), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m + x));
            float v0 = adjacent ? b : height_tex.read(metal::uint2(cell), 0).x;
            float v1 = height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = adjacent ? e : height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = height_tex.read(metal::uint2(cell + x + z), 0).x;
            xp = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        float xm;
        {
            volatile float rounded = xz.x - 16.0;
            metal::float2 uv = f4BedUV(metal::float2(rounded, xz.y), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m - x));
            float v0 = height_tex.read(metal::uint2(cell), 0).x;
            float v1 = adjacent ? a : height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = adjacent ? c : height_tex.read(metal::uint2(cell + x + z), 0).x;
            xm = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        dx = xp - xm;
    }
    float dz;
    {
        float zp;
        {
            volatile float rounded = xz.y + 16.0;
            metal::float2 uv = f4BedUV(metal::float2(xz.x, rounded), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m + z));
            float v0 = adjacent ? c : height_tex.read(metal::uint2(cell), 0).x;
            float v1 = adjacent ? e : height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = height_tex.read(metal::uint2(cell + x + z), 0).x;
            zp = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        float zm;
        {
            volatile float rounded = xz.y - 16.0;
            metal::float2 uv = f4BedUV(metal::float2(xz.x, rounded), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m - z));
            float v0 = height_tex.read(metal::uint2(cell), 0).x;
            float v1 = height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = adjacent ? a : height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = adjacent ? b : height_tex.read(metal::uint2(cell + x + z), 0).x;
            zm = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        dz = zp - zm;
    }
    return F4BedCross {h, dx, dz};
}
