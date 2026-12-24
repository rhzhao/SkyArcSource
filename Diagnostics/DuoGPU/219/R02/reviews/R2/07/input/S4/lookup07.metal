// R02 07/S4 R2. The only inputs are the two immutable P1 buffers, lifted
// origin, exact sun direction and the trusted S6 binding for this frame.
// C02 public result: -1 invalid, 0 unresolved, 1 lit, 2 near dark.
// 4 is private to the coarse/fine transition. It is never a ray verdict.
inline bool s4_depth07(uint bits) {
    return (bits & 0x7fffffffu) < 0x47800000u; // |projection| < 65536
}

inline bool s4_finite4_07(metal::uint4 bits) {
    return metal::all((bits & metal::uint4(0x7fffffffu)) < metal::uint4(0x7f800000u));
}

// Both lanes have been checked as integer bits. For ordered finite
// bounds, a near-cover proof and an empty-ray proof are disjoint.
inline int s4_pair07(float upper, float lower, float z, bool day) {
    if (lower > upper) return -1;
    if (day) {
        if (upper < z + 0.49f) return 1;
        if (lower > z + 0.67f && upper < z + 965.85f) return 2;
    } else {
        if (lower > z + 0.67f && upper < z + 965.85f) return 2;
        if (upper < z + 0.49f) return 1;
    }
    return 0;
}

struct S4Work07 {
    uint ci;
    uint k;
    uint slot;
    uint code;
    float z;
    bool lower;
    bool complete;
};

// J07-01 P1 optional tail. A cleared summary makes no claim. The only
// negative shortcut is 0 (the full original query), never lit or dark.
// 4 means still unresolved: try a page if one exists.
inline int s4_summary07(device const uint* aux, S4Work07 q, bool day,
                        uint state, float ceiling) {
    const uint a = aux[0], b = aux[1];
    const uint low = aux[2], high = aux[3];
    if ((a | b | low | high) == 0u) return 4;
    const uint word = q.k < 32u ? low : high;
    const bool marked = (word & (1u << (q.k & 31u))) != 0u;
    if (day) {
        if (!s4_depth07(a) || (b != as_type<uint>(-100000.0f) && !s4_depth07(b))) return 0;
        const float minOccupied = as_type<float>(a);
        const float maxCover = as_type<float>(b);
        if (minOccupied > ceiling || maxCover > ceiling ||
            (state == 3u && (low | high) != 0u)) return 0;
        if (marked) return 1;
        if (minOccupied >= q.z + 0.49f &&
            (maxCover <= q.z + 0.67f || minOccupied >= q.z + 965.85f)) return 0;
    } else if (marked && q.lower) {
        if (!s4_depth07(a) || !s4_depth07(b) || (a | b) == 0u) return 0;
        const float coverLo = as_type<float>(a);
        const float coverHi = as_type<float>(b);
        if (coverLo > coverHi || coverHi > ceiling) return 0;
        if (coverLo > q.z + 0.67f && coverHi < q.z + 965.85f) return 2;
    }
    return 4;
}

// Only a complete coarse certificate can skip the POOL. The paired
// infinity sentinel in a partial page is metadata, never a float bound.
inline int s4_coarse07(device const uint* dir, bool day, uint cap, uint auxBase,
                       thread S4Work07& q) {
    device const uint* entry = dir + 32u + 4u * q.ci;
    const uint seal = entry[3];
    const uint state = seal & 3u;
    if (state == 0u) return 0;
    const uint emptyBits = as_type<uint>(-100000.0f);
    const uint page = entry[2];
    const uint code = seal >> 2u;
    if (page > cap || ((page == 0u) != (code == 0u))) return -1;
    if (state == 1u) {
        return page == 0u && entry[0] == emptyBits && entry[1] == emptyBits ? 1 : -1;
    }

    // Read the promising lane first. A tagged UPPER never implies cover.
    q.complete = true;
    if (state == 2u) {
        const uint hi = entry[0];
        if (entry[1] != 0xff800000u) return -1;
        if (hi == 0x7f800000u) {
            q.complete = false;
        } else {
            if (!s4_depth07(hi)) return -1;
            if (as_type<float>(hi) < q.z + 0.49f) return 1;
        }
    } else {
        if (!q.lower) return -1;
        const uint a = entry[day ? 0u : 1u];
        if (!s4_depth07(a)) return -1;
        const uint b = entry[day ? 1u : 0u];
        if (!s4_depth07(b) || (a | b) == 0u) return -1;
        const int cert = s4_pair07(as_type<float>(day ? a : b),
                                   as_type<float>(day ? b : a), q.z, day);
        if (cert != 0) return cert;
    }
    // S3 mirrors only allocated pages into AUX. No page, no child proof.
    if (page == 0u) return 0;
    if (auxBase != 0u && q.complete) {
        const int summary = s4_summary07(dir + auxBase + 4u * q.ci, q, day,
                                         state, as_type<float>(entry[0]));
        if (summary != 4) return summary;
    }
    q.slot = page - 1u;
    q.code = code;
    return 4;
}

// Assumes the host has validated the sealed CPU DIR including the
// projection basis and has acquired the same pair for all frame passes.
inline int s4_prepare07(device const uint* dir, metal::float3 o, metal::float3 ray,
                        metal::uint4 frame, thread S4Work07& q) {
    if (frame.x == 0u || frame.y == 0u || frame.z < 32u) return -1;
    if (dir[16] != frame.x || dir[17] != frame.y ||
        dir[20] != 0x07219001u || dir[3] != as_type<uint>(32.0f) ||
        dir[22] != 132u || (dir[23] & ~1u) != 2u) return -1;
    const uint logical = dir[24], cap = dir[21];
    if (logical < 32u || logical > frame.z || cap >= (1u << 24u) ||
        cap > frame.w / 132u) return -1;
    const uint cw = dir[18], ch = dir[19];
    if (cw == 0u || ch == 0u || cw > 2048u || ch > 2048u ||
        logical != 32u + 4u * cw * ch ||
        dir[12] != as_type<uint>(float(cw << 3u)) ||
        dir[13] != as_type<uint>(float(ch << 3u))) return -1;

    // Validate the optional columns against actual capacity AND each
    // other. At most 2048^2 entries; every computed end fits in uint.
    const uint count = cw * ch;
    const uint nearBase = dir[26], auxBase = dir[27], used = dir[28], mode = dir[29];
    if (nearBase != 0u && nearBase != logical) return -1;
    const uint afterNear = logical + (nearBase != 0u ? count : 0u);
    if (auxBase != 0u && auxBase != afterNear) return -1;
    const uint end = afterNear + (auxBase != 0u ? 4u * count : 0u);
    if (mode > 2u || end > frame.z || used != (end == logical ? 0u : end) ||
        ((auxBase == 0u) != (mode == 0u)) || dir[30] != 0u) return -1;

    const metal::uint3 sun = as_type<metal::uint3>(ray);
    if (metal::any(sun != metal::uint3(dir[0], dir[1], dir[2])) ||
        metal::any((sun & metal::uint3(0x7fffffffu)) >= metal::uint3(0x40000000u)) ||
        metal::any((as_type<metal::uint3>(o) & metal::uint3(0x7fffffffu))
                    >= metal::uint3(0x47000000u))) return -1;
    if (!(ray.y > 0.0f) || !(metal::abs(metal::dot(ray, ray) - 1.0f) <= 4e-6f)) return -1;
    const metal::uint4 ub(dir[4], dir[5], dir[6], dir[7]);
    const metal::uint4 vb(dir[8], dir[9], dir[10], dir[11]);
    const metal::uint4 db(dir[12], dir[13], dir[14], dir[15]);
    if (!s4_finite4_07(ub) || !s4_finite4_07(vb) || !s4_finite4_07(db)) return -1;
    const metal::float4 u = as_type<metal::float4>(ub);
    const metal::float4 v = as_type<metal::float4>(vb);
    const metal::float4 dim = as_type<metal::float4>(db);
    if (metal::any(dim.zw < metal::float2(0.125f)) ||
        metal::any(dim.zw > metal::float2(16.0f)) ||
        metal::any(dim.xy * dim.zw > metal::float2(65536.0f))) return -1;

    // Preserve SS07 FP32 arithmetic, including independent pitches.
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz))
                               - metal::float2(u.w, v.w)) / dim.zw;
    if (metal::any((as_type<metal::uint2>(cell) & metal::uint2(0x7fffffffu))
                    >= metal::uint2(0x7f800000u)) ||
        !metal::all((cell >= metal::float2(0.0f)) & (cell < dim.xy))) return -1;
    const metal::uint2 fine = static_cast<metal::uint2>(cell);
    q.z = metal::dot(o, ray);
    if (!s4_depth07(as_type<uint>(q.z))) return -1;
    q.ci = (fine.y >> 3u) * cw + (fine.x >> 3u);
    if (q.ci >= count) return -1;
    q.k = ((fine.y & 7u) << 3u) | (fine.x & 7u);
    q.lower = (dir[23] & 1u) != 0u;
    const bool day = ray.y > 0.5f;
    const uint selected = mode == (day ? 1u : 2u) ? auxBase : 0u;
    return s4_coarse07(dir, day, cap, selected, q);
}

// S5 may consume ci/hi/z only after an unresolved, valid fine sample.
// S4 never turns a missing page, mask shortcut or a malformed pair into
// a near-free assertion. No lower bound for one face is exported.
inline int s4_fine07(device const uint* pool, S4Work07 q, bool day,
                     thread uint& ci, thread float& hi, thread float& z) {
    device const uint* body = pool + q.slot * 132u;
    if (body[0] != q.code || body[1] != q.ci) return 0;
    if ((body[2u + (q.k >> 5u)] & (1u << (q.k & 31u))) == 0u) return 0;
    device const uint* pair = body + 4u + 2u * q.k;
    const uint a = pair[day ? 0u : 1u];
    const uint b = pair[day ? 1u : 0u];
    const uint h = day ? a : b;
    const uint l = day ? b : a;
    const uint emptyBits = as_type<uint>(-100000.0f);
    if (h == emptyBits) return l == emptyBits ? 1 : -1;
    if (!s4_depth07(h) || (h | l) == 0u) return -1;
    const float upper = as_type<float>(h);
    int cert;
    if (l == emptyBits) {
        cert = upper < q.z + 0.49f ? 1 : 0;
    } else {
        if (!q.lower || !s4_depth07(l)) return -1;
        cert = s4_pair07(upper, as_type<float>(l), q.z, day);
    }
    if (cert == 0 && q.complete) {
        ci = q.ci;
        hi = upper;
        z = q.z;
    }
    return cert;
}

inline int sun219_residual(device const uint* dir, device const uint* pool,
                           metal::float3 o, metal::float3 ray, metal::uint4 frame,
                           thread uint& ci, thread float& hi, thread float& z) {
    ci = 0xffffffffu;
    hi = 0.0f;
    z = 0.0f;
    S4Work07 q = {};
    const int stage = s4_prepare07(dir, o, ray, frame, q);
    // S4_WAVE_POINT
    if (stage != 4) return stage;
    return s4_fine07(pool, q, ray.y > 0.5f, ci, hi, z);
}

inline int sun219_checked(device const uint* dir, device const uint* pool,
                          metal::float3 o, metal::float3 ray, metal::uint4 frame) {
    uint ci;
    float hi, z;
    return sun219_residual(dir, pool, o, ray, frame, ci, hi, z);
}

// Same checked ABI for callers using the shorter name.
inline int sun219(device const uint* dir, device const uint* pool,
                  metal::float3 o, metal::float3 ray, metal::uint4 frame) {
    return sun219_checked(dir, pool, o, ray, frame);
}
