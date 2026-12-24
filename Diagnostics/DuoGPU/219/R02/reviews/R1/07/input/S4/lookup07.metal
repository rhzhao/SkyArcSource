// R02 07/S4. P1 v1, one light per immutable binding. Insert before town_sun.
// M2 validates the actual buffer sizes, header checksum, projection, epoch
// and AS snapshot BEFORE binding. On failure use A or the zero DIR stub.
// Returns C02 Cert only. No table data escapes into the residual RT query.
#define S4_LAYOUT07 119640065u
inline bool s4_finite07(uint bits) {
    return (bits & 0x7fffffffu) < 0x7f800000u;
}

// A finite projected depth is within +/-65536 (S3). Only P1's built
// EMPTY marker can fall below this range. Canonicalize the integer -Inf
// lower sentinel to "no cover" before doing any floating point work.
inline bool s4_depth07(uint bits) {
    return (bits & 0x7fffffffu) <= 0x47800000u || bits == as_type<uint>(-100000.0f);
}

template<bool Day, bool Fine>
inline int s4_bounds07(device const uint* bounds, float z, bool cover) {
    // A valid ordered pair cannot be both LIT and DARK. The first lane
    // accessed and the first comparison depend on the active light.
    if (Day || !cover) {
        const uint hi = bounds[0];
        if (!s4_depth07(hi) || (!Fine && hi == as_type<uint>(-100000.0f))) return -1;
        const float upper = as_type<float>(hi);
        const bool lit = upper < z + 0.49f;
        if (!cover) return lit ? 1 : 0;
        const uint lo = bounds[1];
        if (lo == 0xff800000u) return Fine ? (lit ? 1 : 0) : -1;
        if (!s4_depth07(lo) || (!Fine && lo == as_type<uint>(-100000.0f))) return -1;
        const float lower = as_type<float>(lo);
        if (lower > upper) return -1;
        if (lit) return 1;
        if (lower > z + 0.67f && upper < z + 965.85f) return 2;
    } else {
        const uint lo = bounds[1];
        if (!Fine && lo == as_type<uint>(-100000.0f)) return -1;
        if (!(Fine && lo == 0xff800000u) && !s4_depth07(lo)) return -1;
        const float lower = lo == 0xff800000u ? -100000.0f : as_type<float>(lo);
        const bool nearCover = lower > z + 0.67f;
        const uint hi = bounds[0];
        if (!s4_depth07(hi) || (!Fine && hi == as_type<uint>(-100000.0f))) return -1;
        const float upper = as_type<float>(hi);
        if (lower > upper) return -1;
        if (nearCover && upper < z + 965.85f) return 2;
        if (upper < z + 0.49f) return 1;
    }
    return 0;
}

template<bool Day>
inline int s4_walk07(device const uint* dir, device const uint* pool,
                     metal::uint2 fine, uint stride, float z) {
    const uint ci = (fine.y >> 3u) * stride + (fine.x >> 3u);
    device const uint* entry = dir + 32u + 4u * ci;
    const uint seal = entry[3];
    const uint state = seal & 3u;
    if (state == 0u) return 0; // UNKNOWN, even if an old page is still referenced
    if (state == 1u) {
        const uint emptyBits = as_type<uint>(-100000.0f);
        return entry[0] == emptyBits && entry[1] == emptyBits &&
               entry[2] == 0u && seal == 1u ? 1 : 0;
    }
    // UPPER and COVER refer to nonempty coarse cells. A mismatched
    // sentinel is a malformed record, not a reason to try a child page.
    const bool hasLower = (dir[23] & 1u) != 0u;
    // P1 commit_strip can keep a partially valid page: (+Inf,-Inf)
    // under UPPER makes no coarse claim. Only the verified child can win.
    const bool partial = state == 2u && entry[0] == 0x7f800000u && entry[1] == 0xff800000u;
    const int coarse = partial ? 0 : s4_bounds07<Day, false>(entry, z, hasLower && state == 3u);
    if (coarse != 0) return coarse;

    // Only an unresolved, built coarse cell may touch POOL. Pages are
    // one-based in DIR. Both the code and the owner must still match.
    const uint page = entry[2];
    const uint code = seal >> 2u;
    if (page == 0u || page > dir[21] || code == 0u) return 0;
    const uint slot = page - 1u;
    if (slot >= 0xffffffffu / 132u) return 0;
    device const uint* body = pool + slot * 132u;
    if (body[0] != code || body[1] != ci) return 0;
    const uint k = ((fine.y & 7u) << 3u) | (fine.x & 7u);
    if ((body[2u + (k >> 5u)] & (1u << (k & 31u))) == 0u) return 0;
    return s4_bounds07<Day, true>(body + 4u + 2u * k, z, hasLower);
}

inline int sun219(device const uint* dir, device const uint* pool,
                  metal::float3 o, metal::float3 ray) {
    // Fail closed for NULL_DIR and non-finite values even with fast-math.
    if (dir[20] != S4_LAYOUT07 || dir[3] != as_type<uint>(32.0f) ||
        dir[17] == 0u || dir[22] != 132u || (dir[23] & ~1u) != 2u ||
        metal::any(as_type<metal::uint3>(ray) != metal::uint3(dir[0], dir[1], dir[2])) ||
        metal::any((as_type<metal::uint3>(o) & metal::uint3(0x7fffffffu))
                    >= metal::uint3(0x47000000u))) return -1;
    if (!s4_finite07(dir[0]) || !s4_finite07(dir[1]) || !s4_finite07(dir[2]) ||
        !(ray.y > 0.0f) || !(metal::abs(metal::dot(ray, ray) - 1.0f) <= 4e-6f)) return -1;

    // These limits make 32+4*CW*CH fit in uint and both fine sizes exact.
    const uint cw = dir[18], ch = dir[19];
    if (cw == 0u || ch == 0u || cw > 2048u || ch > 2048u ||
        dir[24] != 32u + 4u * cw * ch ||
        dir[12] != as_type<uint>(float(cw << 3u)) ||
        dir[13] != as_type<uint>(float(ch << 3u))) return -1;
    const metal::uint4 ub(dir[4], dir[5], dir[6], dir[7]);
    const metal::uint4 vb(dir[8], dir[9], dir[10], dir[11]);
    const metal::uint4 magnitude(0x7fffffffu), infinityBits(0x7f800000u);
    if (metal::any((ub & magnitude) >= infinityBits) ||
        metal::any((vb & magnitude) >= infinityBits)) return -1;
    const metal::float4 u = as_type<metal::float4>(ub);
    const metal::float4 v = as_type<metal::float4>(vb);
    const metal::float4 dim = as_type<metal::float4>(metal::uint4(dir[12], dir[13], dir[14], dir[15]));
    if (!s4_finite07(dir[14]) || !s4_finite07(dir[15]) ||
        !metal::all(dim.zw > metal::float2(0.0f))) return -1;

    // SS07 FP32 order. Exactly one continuous-to-integer conversion.
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz))
                               - metal::float2(u.w, v.w)) / dim.zw;
    if (metal::any((as_type<metal::uint2>(cell) & metal::uint2(0x7fffffffu))
                    >= metal::uint2(0x7f800000u)) ||
        !metal::all((cell >= metal::float2(0.0f)) & (cell < dim.xy))) return -1;
    const metal::uint2 fine = static_cast<metal::uint2>(cell);
    const float z = metal::dot(o, ray);
    if ((as_type<uint>(z) & 0x7fffffffu) >= 0x47800000u) return -1;
    if (ray.y > 0.5f) return s4_walk07<true>(dir, pool, fine, cw, z);
    return s4_walk07<false>(dir, pool, fine, cw, z);
}

// Optional checked entry for an independently supplied per-frame key.
// frame = (AS snapshot, publication epoch, actual DIR words, actual POOL
// words), never fields copied from an untrusted table. No additional slot
// is required for the standard four-argument, host-validated entry above.
inline int sun219_checked(device const uint* dir, device const uint* pool,
                          metal::float3 o, metal::float3 ray, metal::uint4 frame) {
    if (frame.z < 32u || frame.y == 0u) return -1;
    if (dir[16] != frame.x || dir[17] != frame.y ||
        dir[24] != frame.z || dir[21] > frame.w / 132u) return -1;
    return sun219(dir, pool, o, ray);
}

// M2 single-buffer transport: P1 DIR immediately followed by P1 POOL,
// no padding and no rebasing of page numbers. The host validates the
// immutable pair and gates the publication epoch before setting flags.
inline int s4_lookup07(device const uint* words, uint wordCount, uint snapshot, metal::float3 origin, metal::float3 ray) {
    if (wordCount < 32u) return -1;
    if (words[20] != S4_LAYOUT07 || words[16] != snapshot) return -1;
    const uint count = words[24];
    if (count < 32u || count > wordCount) return -1;
    const uint remaining = wordCount - count;
    if (words[21] != remaining / 132u || remaining % 132u != 0u) return -1;
    // With no pages, supply a valid address that cannot be dereferenced:
    // page > dir[21] is then true for every nonzero page number.
    device const uint* pool = remaining == 0u ? words : words + count;
    return sun219(words, pool, origin, ray);
}
