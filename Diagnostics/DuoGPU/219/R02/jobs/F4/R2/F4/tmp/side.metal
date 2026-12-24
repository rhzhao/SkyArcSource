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
