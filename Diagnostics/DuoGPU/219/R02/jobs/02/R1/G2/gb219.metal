// G-B: proposal only. The diagnostic never commits hits or replaces the
// original +/- 0.002 query. No hardware precision contract is assumed.
inline uint gb219Proposal(device type_15 const& surfaces, uint bytes,
                          uint id, float distance, metal::float2 uv,
                          metal::float3 origin, metal::float3 direction,
                          float lo, float hi) {
    if ((bytes & 15u) != 4u || bytes < 52u) return 0u;
    uint rows = bytes >> 4u;
    metal::uint4 h = as_type<metal::uint4>(surfaces[rows - 1u]);
    if (h.x != 0x47423231u || h.w != ~0x47423231u ||
        h.y == 0u || h.y > 16777216u || id >= h.y ||
        h.z != (h.y + 63u) / 64u || h.y + h.z + 1u != rows) return 0u;
    if (!(distance >= 0.0f && distance <= 8192.0f &&
          lo <= distance && distance <= hi &&
          distance - lo <= 0.00390625f && hi - distance <= 0.00390625f &&
          metal::all(metal::abs(origin) <= metal::float3(65536.0f)) &&
          metal::all(metal::abs(direction) <= metal::float3(2.0f)))) return 4u;
    metal::uint4 mask = as_type<metal::uint4>(surfaces[h.y + (id >> 6u)]);
    uint code = (mask[(id >> 4u) & 3u] >> (2u * (id & 15u))) & 3u;
    if (code == 1u) return 5u;
    if (code == 2u && uv.x >= 0.125f && uv.y >= 0.125f &&
        uv.x + uv.y <= 0.875f) return 6u;
    return 4u;
}
