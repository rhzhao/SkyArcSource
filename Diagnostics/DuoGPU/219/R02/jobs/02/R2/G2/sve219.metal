// J02-02. Diagnostic clone only. The caller retains the exact original
// material read on unknown/dirty blocks and for the eventual city winner.
inline bool g2KnownValid(uint id, device type_15 const& table, uint bytes) {
    if ((bytes & 15u) != 8u || bytes < 72u) return false;
    uint rows = bytes >> 4u;
    metal::uint4 h = as_type<metal::uint4>(table[rows - 2u]);
    metal::uint4 stamp = as_type<metal::uint4>(table[rows - 1u]);
    if (h.x != 0x53564532u || stamp.x != ~0x53564532u || stamp.z == 0u ||
        stamp.w != ~stamp.z || h.y == 0u || h.y > 16777216u || id >= h.y ||
        h.z > h.w || h.w > h.y || stamp.y != (h.y + 131071u) / 131072u ||
        h.y + stamp.y + 2u != rows) return false;
    if (id < h.z || id >= h.w) return true;
    uint block = id >> 10u;
    metal::uint4 m = as_type<metal::uint4>(table[h.y + (block >> 7u)]);
    return (m[(block >> 5u) & 3u] & (1u << (block & 31u))) == 0u;
}
