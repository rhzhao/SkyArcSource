// SkyArc 219 · 07 · P1 · sun-space index layout v1, MSL side.
// Constants and a step-by-step reference lookup for S4 and M2. Mirrors layout.rs `query`.
// NOT compiled and never run on a GPU. S4 owns the optimised `sun219`, which may
// reorder reads but must return the same value for every input.
// Paste after the generated helpers. Needs only <metal_stdlib>, no new bindings by itself.
//
// DIR  : device const uint*  header 32 words, then one uint4 per coarse cell.
// POOL : device const uint*  132 words per page: code, owner, valid lo, valid hi, 64 x [hi, lo].
// Thresholds are C02's. Replace l07_classify_ref with C02's l07_classify when both are pasted.

static constant uint S219_MAGIC = 0x07219001u;
static constant uint S219_HEAD_VEC4 = 8u;      // 32 words
static constant uint S219_PAGE_WORDS = 132u;
static constant uint S219_H_SNAPSHOT = 16u;
static constant uint S219_H_EPOCH = 17u;
static constant uint S219_H_CW = 18u;
static constant uint S219_H_MAGIC = 20u;
static constant uint S219_H_PAGE_CAP = 21u;

// -1 outside, 0 ambiguous, 1 certainly lit, 2 certainly dark.
inline int l07_classify_ref(float hi, float lo, float z) {
    if (hi < z + 0.49f) return 1;
    if (lo > z + 0.67f && hi < z + 965.85f) return 2;
    return 0;
}

// `o` is the shaded point already lifted by 0.12 m, `ray` is g.sun.xyz of this frame.
inline int sun219_ref(device const uint* dir, device const uint* pool, metal::float3 o, metal::float3 ray) {
    device const metal::float4* h = reinterpret_cast<device const metal::float4*>(dir);
    const metal::float4 base = h[0];
    // 1. Header. A zero buffer fails base.w and the magic. The sun must match bit for bit.
    if (!(base.w >= 16.0f) || dir[S219_H_MAGIC] != S219_MAGIC ||
        metal::any(as_type<metal::uint3>(ray) != as_type<metal::uint3>(base.xyz)) ||
        !metal::all(metal::abs(o) < metal::float3(32768.0f))) return -1;
    // 2. Fine cell, same expression and order as SS07 solar31.
    const metal::float4 u = h[1], v = h[2], dim = h[3];
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz)) - metal::float2(u.w, v.w)) / dim.zw;
    if (!metal::all((cell >= metal::float2(0.0f)) & (cell < dim.xy))) return -1;
    const metal::uint2 f = metal::uint2(cell);
    // 3. One 16-byte coarse read. Coarse cell = fine cell >> 3, exact.
    const uint ci = (f.y >> 3u) * dir[S219_H_CW] + (f.x >> 3u);
    const metal::uint4 e = reinterpret_cast<device const metal::uint4*>(dir)[S219_HEAD_VEC4 + ci];
    if ((e.w & 3u) == 0u) return 0;                       // unknown: neither bounds nor page
    // 4. Coarse bounds hold for every point of the 8x8 block.
    const float z = metal::dot(o, ray);
    const int c = l07_classify_ref(as_type<float>(e.x), as_type<float>(e.y), z);
    if (c != 0) return c;
    // 5. Page fault is ambiguous, never empty. page == 0 wraps to 0xffffffff.
    const uint slot = e.z - 1u;
    if (slot >= dir[S219_H_PAGE_CAP]) return 0;
    // 6. Code, owner and per-cell valid bit.
    device const uint* p = pool + slot * S219_PAGE_WORDS;
    const uint k = (f.y & 7u) * 8u + (f.x & 7u);
    const uint bit = (k < 32u ? p[2] >> k : p[3] >> (k - 32u)) & 1u;
    if (p[0] != (e.w >> 2u) || p[1] != ci || bit == 0u) return 0;
    // 7. Fine cell, bit-identical to the dense SS07 value.
    return l07_classify_ref(as_type<float>(p[4u + 2u * k]), as_type<float>(p[5u + 2u * k]), z);
}
