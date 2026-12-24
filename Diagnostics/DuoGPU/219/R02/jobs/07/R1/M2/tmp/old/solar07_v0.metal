
// 07/M2 R1. Aggregated city sun-visibility certificate (C02 semantics).
// t07 [[buffer(8)]]: table words, k07 [[buffer(9)]]: host control written per bind.
// k07.words is the trusted bound from the bound buffer length. k07.snapshot is the
// AS generation; the host clears flags whenever the table is not of that generation.
// Codes: -1 outside/mismatch, 0 ambiguous, 1 certainly lit, 2 certainly near-dark.
struct M2Control07 { uint words; uint snapshot; uint flags; uint version; };
#define M2_LAYOUT_SS07 31u
inline int m2_classify07(metal::float2 range, float z) {
    // Comparisons certify only when true: NaN, +-Inf and equality stay ambiguous.
    if (range.x < z + 0.49f) return 1;
    if (range.y > z + 0.67f && range.x < z + 965.85f) return 2;
    return 0;
}
// SS07 grid.rs layout: 2 heads x 4 float4 (day at 0, low sun at 16 floats), then float2
// cells. base.w is the float2 index of the first cell of that head's section.
inline int m2_ss07(device const uint* t, uint words, metal::float3 o, metal::float3 ray, uint head) {
    if (words < 32u || !metal::all(metal::abs(o) < metal::float3(32768.f))) return -1;
    device const metal::float4* h = reinterpret_cast<device const metal::float4*>(t) + head;
    const metal::float4 base = h[0];
    if (!(base.w >= 16.0f) || !(base.w < 16777216.0f) ||
        metal::any(as_type<metal::uint3>(ray) != as_type<metal::uint3>(base.xyz))) return -1;
    const metal::float4 u = h[1], v = h[2], dim = h[3];
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz)) - metal::float2(u.w, v.w)) / dim.zw;
    if (!(dim.x * dim.y < 16777216.0f) || !metal::all((cell >= metal::float2(0.f)) & (cell < dim.xy))) return -1;
    const uint index = uint(base.w) + uint(cell.y) * uint(dim.x) + uint(cell.x);
    if (index >= (words >> 1u)) return -1;
    const metal::float2 range = as_type<metal::float2>(metal::uint2(t[2u * index], t[2u * index + 1u]));
    return m2_classify07(range, metal::dot(o, ray));
}
inline int m2_lookup07(device const uint* t07, constant M2Control07& k07, metal::float3 o, metal::float3 ray, float optics) {
    if (!(optics > 0.5f)) return -1;
    const bool day = ray.y > 0.5f;
    /*M2_PERIOD*/
    if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;
    if (k07.version == M2_LAYOUT_SS07) return m2_ss07(t07, k07.words, o, ray, day ? 0u : 4u);
    /*M2_S4*/
    return -1;
}
