inline float f5_bed(
    metal::float2 xz,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::uint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv = metal::clamp((xz * (edge / 49152.0)) + metal::float2(0.5 * edge), metal::float2(0.0), metal::float2(edge - 0.001));
    metal::int2 m = static_cast<metal::int2>(uv);
    metal::float2 d = metal::fract(uv);
    // Same four integer texels and triangle diagonal as bed. No filtering or gather.
    metal::uint2 i00 = metal::uint2(m);
    metal::uint2 i10 = metal::uint2(m + metal::int2(1, 0));
    metal::uint2 i01 = metal::uint2(m + metal::int2(0, 1));
    metal::uint2 i11 = metal::uint2(m + metal::int2(1));
    float a = height_tex.read(i00, 0).x;
    float b = height_tex.read(i10, 0).x;
    float c = height_tex.read(i01, 0).x;
    float e = height_tex.read(i11, 0).x;
    return ((d.x + d.y) > 1.0) ? ((e + ((c - e) * (1.0 - d.x))) + ((b - e) * (1.0 - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
