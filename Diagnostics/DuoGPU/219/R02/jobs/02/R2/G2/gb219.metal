// G-B: proposal only. The diagnostic never commits hits or replaces the
// original +/- 0.002 query. No hardware precision contract is assumed.
inline uint gb219Proposal(device type_15 const& surfaces, metal::uint4 sizes,
                          uint id, float distance, metal::float2 uv,
                          metal::float3 origin, metal::float3 direction,
                          float lo, float hi) {
    if (id >= sizes.x) return 32u;
    if (sizes.y == sizes.x * 16u) return 0u;
    uint rows = (sizes.x + 63u) / 64u;
    if (sizes.y != 16u * (sizes.x + rows + 2u)) return 32u;
    metal::uint4 h = as_type<metal::uint4>(surfaces[sizes.x + rows]);
    metal::uint4 g = as_type<metal::uint4>(surfaces[sizes.x + rows + 1u]);
    if (h.x != 0x47423232u || h.w != ~0x47423232u || h.y != sizes.x ||
        h.z != rows || g.x != sizes.z || g.y != ~sizes.z || g.z != 0u || g.w != 0u)
        return 32u;
    if (!(distance >= 0.0f && distance <= 8192.0f &&
          lo <= distance && distance <= hi &&
          distance - lo <= 0.00390625f && hi - distance <= 0.00390625f &&
          metal::all(metal::abs(origin) <= metal::float3(65536.0f)) &&
          metal::all(metal::abs(direction) <= metal::float3(2.0f)))) return 4u;
    metal::uint4 mask = as_type<metal::uint4>(surfaces[h.y + (id >> 6u)]);
    uint code = (mask[(id >> 4u) & 3u] >> (2u * (id & 15u))) & 3u;
    if (code == 3u) return 32u;
    if (code == 1u) return 5u;
    if (code == 2u && uv.x >= 0.125f && uv.y >= 0.125f &&
        uv.x + uv.y <= 0.875f) return 6u;
    return 4u;
}
