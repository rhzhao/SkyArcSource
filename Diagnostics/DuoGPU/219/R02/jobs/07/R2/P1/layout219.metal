// SkyArc 219 · 07 · P1 · sun-space index layout v2, MSL side.
// Layout constants, the near-column reader for S5 and a step-by-step reference
// lookup that mirrors layout.rs `query`. NOT compiled, never run on a GPU.
// S4 owns the production kernel (`sun219_checked`). This file defines no
// bindings: DIR is buffer 8, POOL buffer 9, the M2 control block buffer 10.
//
// frame = (snapshot, epoch, DIR words really bound, POOL words really bound),
// supplied by the host from S6. No length is ever taken from the table.
// Every value is tested on its bit pattern before any floating point
// comparison, so the result does not depend on fast-math NaN or infinity rules.

static constant uint S219_MAGIC = 0x07219001u;
static constant uint S219_HEAD = 32u;
static constant uint S219_PAGE_WORDS = 132u;
static constant uint S219_AXIS_MAX = 2048u;
static constant uint S219_H_SNAPSHOT = 16u;
static constant uint S219_H_EPOCH = 17u;
static constant uint S219_H_CW = 18u;
static constant uint S219_H_CH = 19u;
static constant uint S219_H_MAGIC = 20u;
static constant uint S219_H_PAGE_CAP = 21u;
static constant uint S219_H_PAGE_WORDS = 22u;
static constant uint S219_H_FLAGS = 23u;      // 2 or 3 only
static constant uint S219_H_DIR_WORDS = 24u;  // 32 + 4*CW*CH, columns not counted
static constant uint S219_H_NEAR_BASE = 26u;  // 0 = no all-caster minimum column
static constant uint S219_H_AUX_BASE = 27u;   // 0 = no J07-01 mask column
static constant uint S219_H_AUX_MODE = 29u;   // 1 day empty mask, 2 dusk cover mask
static constant uint S219_NEAR_XOR = 0xff800000u;
static constant uint S219_EMPTY = 0xc7c35000u;   // -100000.0f
static constant uint S219_INF = 0x7f800000u;
static constant uint S219_NEG_INF = 0xff800000u;

// Finite and |x| <= 65536.
inline bool s219_depth(uint bits) { return (bits & 0x7fffffffu) <= 0x47800000u; }
inline bool s219_finite(uint bits) { return (bits & 0x7fffffffu) < 0x7f800000u; }

// C02 classify on a pair that is already known to be EMPTY or a depth each.
// 0 ambiguous, 1 lit, 2 dark. `cover` false ignores the lower bound.
inline int s219_classify(uint hiBits, uint loBits, float z, bool cover) {
    if (!(hiBits == S219_EMPTY || s219_depth(hiBits))) return 0;
    const float hi = as_type<float>(hiBits);
    if (!cover || loBits == S219_EMPTY) return hi < z + 0.49f ? 1 : 0;
    if (!s219_depth(loBits)) return 0;
    const float lo = as_type<float>(loBits);
    if (lo > hi) return 0;
    if (hi < z + 0.49f) return 1;
    if (lo > z + 0.67f && hi < z + 965.85f) return 2;
    return 0;
}

// Complete all-caster minimum of coarse cell `ci`, for S5 only. Call it after
// the lookup returned 0 for the same ray and gave this `ci`. false: no proof.
// The stored zero word decodes to -inf and is refused.
inline bool near219(device const uint* dir, metal::uint4 frame, uint ci, thread float& allMin) {
    const uint base = dir[S219_H_NEAR_BASE];
    const uint cw = dir[S219_H_CW], ch = dir[S219_H_CH];
    if (base == 0u || cw == 0u || ch == 0u || cw > S219_AXIS_MAX || ch > S219_AXIS_MAX) return false;
    const uint cells = cw * ch;
    if (ci >= cells || base < dir[S219_H_DIR_WORDS] || base > frame.z || cells > frame.z - base) return false;
    const metal::uint4 e = metal::uint4(dir[S219_HEAD + 4u * ci], dir[S219_HEAD + 4u * ci + 1u],
                                        dir[S219_HEAD + 4u * ci + 2u], dir[S219_HEAD + 4u * ci + 3u]);
    if ((e.w & 3u) < 2u) return false;
    const uint word = dir[base + ci];
    const uint bits = word ^ S219_NEAR_XOR;
    if (word == 0u || !s219_depth(bits)) return false;
    const bool partial = (e.w & 3u) == 2u && e.x == S219_INF && e.y == S219_NEG_INF;
    if (!partial && (!s219_depth(e.x) || as_type<float>(bits) > as_type<float>(e.x))) return false;
    allMin = as_type<float>(bits);
    return true;
}

// J07-01 trial column. 1 or 2: the same answer the fine cell would give.
// 0: the fine cell cannot certify, skip the page. -2: no claim, read the page.
inline int aux219(device const uint* dir, metal::uint4 frame, uint ci, uint k, float z) {
    const uint base = dir[S219_H_AUX_BASE], mode = dir[S219_H_AUX_MODE];
    if (base == 0u || base < dir[S219_H_DIR_WORDS] || base > frame.z || 4u * ci + 4u > frame.z - base) return -2;
    device const uint* a = dir + base + 4u * ci;
    if ((a[0] | a[1] | a[2] | a[3]) == 0u) return -2;
    const bool bit = ((k < 32u ? a[2] >> k : a[3] >> (k - 32u)) & 1u) != 0u;
    if (mode == 1u) {
        if (bit) return 1;
        // +inf is a legal a0 here: no occupied cell. NaN must not pass.
        if ((a[0] & 0x7fffffffu) > S219_INF || (a[1] & 0x7fffffffu) > S219_INF) return -2;
        const float a0 = as_type<float>(a[0]), a1 = as_type<float>(a[1]);
        return (a0 >= z + 0.49f && (a1 <= z + 0.67f || a0 >= z + 965.85f)) ? 0 : -2;
    }
    if (mode == 2u && (dir[S219_H_FLAGS] & 1u) != 0u && bit && s219_depth(a[0]) && s219_depth(a[1])) {
        const float a0 = as_type<float>(a[0]), a1 = as_type<float>(a[1]);
        if (a0 <= a1 && a0 > z + 0.67f && a1 < z + 965.85f) return 2;
    }
    return -2;
}

// -1 outside, 0 ambiguous, 1 certainly lit, 2 certainly dark.
// `o` is the shaded point already lifted by 0.12 m, `ray` is g.sun.xyz of this frame.
inline int sun219_ref(device const uint* dir, device const uint* pool, metal::uint4 frame,
                      metal::float3 o, metal::float3 ray) {
    // 1. Host key and lengths first. Nothing below reads beyond frame.z / frame.w.
    if (frame.x == 0u || frame.y == 0u || frame.z < S219_HEAD) return -1;
    if (dir[S219_H_SNAPSHOT] != frame.x || dir[S219_H_EPOCH] != frame.y ||
        dir[S219_H_MAGIC] != S219_MAGIC || dir[3] != as_type<uint>(32.0f) ||
        dir[S219_H_PAGE_WORDS] != S219_PAGE_WORDS || (dir[S219_H_FLAGS] & ~1u) != 2u) return -1;
    const uint cw = dir[S219_H_CW], ch = dir[S219_H_CH];
    if (cw == 0u || ch == 0u || cw > S219_AXIS_MAX || ch > S219_AXIS_MAX) return -1;
    const uint table = S219_HEAD + 4u * cw * ch;
    if (dir[S219_H_DIR_WORDS] != table || table > frame.z ||
        dir[S219_H_PAGE_CAP] > frame.w / S219_PAGE_WORDS) return -1;
    // 2. Sun bit for bit, above the horizon, origin inside the 32768 domain.
    if (metal::any(as_type<metal::uint3>(ray) != metal::uint3(dir[0], dir[1], dir[2])) ||
        !(ray.y > 0.0f) ||
        metal::any((as_type<metal::uint3>(o) & metal::uint3(0x7fffffffu)) >= metal::uint3(0x47000000u))) return -1;
    for (uint i = 0u; i < 16u; ++i) if (!s219_finite(dir[i])) return -1;
    const metal::float4 u = as_type<metal::float4>(metal::uint4(dir[4], dir[5], dir[6], dir[7]));
    const metal::float4 v = as_type<metal::float4>(metal::uint4(dir[8], dir[9], dir[10], dir[11]));
    const metal::float4 dim = as_type<metal::float4>(metal::uint4(dir[12], dir[13], dir[14], dir[15]));
    if (!metal::all(dim.zw > metal::float2(0.0f))) return -1;
    // 3. Fine cell, same expression and order as SS07 solar31. dx and dy are independent.
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz)) - metal::float2(u.w, v.w)) / dim.zw;
    if (metal::any((as_type<metal::uint2>(cell) & metal::uint2(0x7fffffffu)) >= metal::uint2(S219_INF)) ||
        !metal::all((cell >= metal::float2(0.0f)) & (cell < dim.xy))) return -1;
    const metal::uint2 f = metal::uint2(cell);
    const float z = metal::dot(o, ray);
    if ((as_type<uint>(z) & 0x7fffffffu) >= 0x47800000u) return -1;
    // 4. One 16-byte coarse read. Coarse cell = fine cell >> 3, exact.
    const uint ci = (f.y >> 3u) * cw + (f.x >> 3u);
    device const uint* e = dir + S219_HEAD + 4u * ci;
    const uint seal = e[3], state = seal & 3u;
    if (state == 0u) return 0;                             // unknown: no bounds, no page, no columns
    if (state == 1u) return (e[0] == S219_EMPTY && e[1] == S219_EMPTY && e[2] == 0u && seal == 1u) ? 1 : 0;
    const bool lower = (dir[S219_H_FLAGS] & 1u) != 0u;
    const bool partial = state == 2u && e[0] == S219_INF && e[1] == S219_NEG_INF;
    if (!partial) {
        // A built non-empty coarse entry carries a real depth, never EMPTY.
        const bool cover = state == 3u && lower;
        if (!s219_depth(e[0]) || (cover && !s219_depth(e[1]))) return 0;
        const int c = s219_classify(e[0], e[1], z, cover);
        if (c != 0) return c;
    }
    // 5. Optional mask column, then the page. A page fault is ambiguous, never empty.
    const uint k = (f.y & 7u) * 8u + (f.x & 7u);
    const int m = aux219(dir, frame, ci, k, z);
    if (m != -2) return m;
    const uint page = e[2], code = seal >> 2u;
    if (page == 0u || page > dir[S219_H_PAGE_CAP] || code == 0u) return 0;
    device const uint* p = pool + (page - 1u) * S219_PAGE_WORDS;
    const uint bit = (k < 32u ? p[2] >> k : p[3] >> (k - 32u)) & 1u;
    if (p[0] != code || p[1] != ci || bit == 0u) return 0;
    // 6. Fine cell. -inf as a fine lower bound reads as "no cover" (R1 pages never store it).
    const uint lo = p[5u + 2u * k];
    return s219_classify(p[4u + 2u * k], lo == S219_NEG_INF ? S219_EMPTY : lo, z, lower);
}
