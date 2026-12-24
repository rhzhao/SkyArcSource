// BOUND · conservative city-empty test for the 02 glass bypass (diagnostic).
//
// city_empty(start, dir, cap, table) == true only when NO triangle of the
// city acceleration structure can be hit by the original query
//   ray(start, dir), min_distance 0.11, max_distance max(cap, 0.111)
// (two-sided, opaque, primitive_acceleration_structure as in reflectedHit).
// false means "unknown": run the original path. It never reads hits,
// colours, textures or the AS, and says nothing about relief or aircraft.
//
// `table` is the buffer from bounds.rs::build for the SAME city AS snapshot.
// The caller skips the city query of a block only if every ray of a complete
// 4x4 / 8x8 same-material block returned true. Format: see bounds.rs.
//
// Margins: every stored bound is already rounded outward on the CPU; here
// each comparison adds m = 0.02 m + 1e-6 * (|start|max + tmax*|dir|), the
// segment is extended by m at both ends, and every cell is sampled grown by
// 0.4 * pad (pad = 0.05 m from the header). Written to stay correct under
// Metal fast-math: no inf/NaN sentinels, finiteness via bit tests, divisions
// only by components with |d| >= 1e-20 (smaller ones are treated as 0).

#ifndef SKYARC_BOUND_METAL
#define SKYARC_BOUND_METAL

#include <metal_stdlib>

#define BND_MAGIC 0x31444E42u
#define BND_VERSION 1u
#define BND_EMPTY 0xFFFFFFFFu
#define BND_REC 8u
#define BND_COARSE 4u
#define BND_MAX_STEPS 2048u
#define BND_BIG 1.0e30f
#define BND_M_ABS 0.02f
#define BND_M_REL 1.0e-6f
#define BND_G_FRACTION 0.4f

static inline bool bnd_finite(float x) {
    return (as_type<uint>(x) & 0x7f800000u) != 0x7f800000u;
}

static inline float bnd_word(device const uint* t, uint i) {
    return as_type<float>(t[i]);
}

// t-range where o + t*d lies in [a, b] on one axis (empty when x > y).
static inline float2 bnd_axis(float o, float d, float a, float b) {
    if (d == 0.0f) {
        return (o >= a && o <= b) ? float2(-BND_BIG, BND_BIG) : float2(BND_BIG, -BND_BIG);
    }
    float t1 = (a - o) / d;
    float t2 = (b - o) / d;
    return float2(metal::min(t1, t2), metal::max(t1, t2));
}

static inline float2 bnd_rect(float3 o, float3 d, float x0, float x1, float z0, float z1,
                              float tlo, float thi) {
    float2 a = bnd_axis(o.x, d.x, x0, x1);
    float2 b = bnd_axis(o.z, d.z, z0, z1);
    return float2(metal::max(metal::max(a.x, b.x), tlo), metal::min(metal::min(a.y, b.y), thi));
}

static inline bool bnd_overlap(float va, float vb, float lo, float hi, float m) {
    return metal::max(va, vb) >= lo - m && metal::min(va, vb) <= hi + m;
}

static inline int bnd_sign(float x) {
    return x > 0.0f ? 1 : (x < 0.0f ? -1 : 0);
}

// Fine DDA inside one coarse block over [a, b]. true = no cell may be hit.
static inline bool bnd_fine(float3 o, float3 d, float a, float b, float tlo, float thi,
                            float x0, float z0, float f, int res, uint base,
                            device const uint* t, float m, float g2, thread uint& steps) {
    float px = o.x + d.x * a;
    float pz = o.z + d.z * a;
    int fx = int(metal::clamp(metal::floor((px - x0) / f), 0.0f, float(res - 1)));
    int fz = int(metal::clamp(metal::floor((pz - z0) / f), 0.0f, float(res - 1)));
    int sx = bnd_sign(d.x);
    int sz = bnd_sign(d.z);
    for (;;) {
        if (++steps > BND_MAX_STEPS) {
            return false;
        }
        float cx0 = x0 + float(fx) * f;
        float cz0 = z0 + float(fz) * f;
        float2 iv = bnd_rect(o, d, cx0 - g2, cx0 + f + g2, cz0 - g2, cz0 + f + g2, tlo, thi);
        if (iv.x <= iv.y) {
            uint r = base + (uint(fz) * uint(res) + uint(fx)) * BND_REC;
            float ya = o.y + iv.x * d.y;
            float yb = o.y + iv.y * d.y;
            if (bnd_overlap(ya, yb, bnd_word(t, r + 5u), bnd_word(t, r + 6u), m)) {
                float3 n = float3(bnd_word(t, r), bnd_word(t, r + 1u), bnd_word(t, r + 2u));
                float3 oc = float3(o.x - (cx0 + 0.5f * f), o.y, o.z - (cz0 + 0.5f * f));
                float s0 = metal::dot(n, oc);
                float sd = metal::dot(n, d);
                if (bnd_overlap(s0 + iv.x * sd, s0 + iv.y * sd,
                                bnd_word(t, r + 3u), bnd_word(t, r + 4u), m)) {
                    return false;
                }
            }
        }
        float tx = sx > 0 ? (cx0 + f - o.x) / d.x : (sx < 0 ? (cx0 - o.x) / d.x : BND_BIG);
        float tz = sz > 0 ? (cz0 + f - o.z) / d.z : (sz < 0 ? (cz0 - o.z) / d.z : BND_BIG);
        if (metal::min(tx, tz) > b) {
            return true;
        }
        if (tx <= tz) {
            fx += sx;
        } else {
            fz += sz;
        }
        if (fx < 0 || fx >= res || fz < 0 || fz >= res) {
            return true;
        }
    }
}

inline bool city_empty(float3 start, float3 dir, float cap, device const uint* table) {
    using namespace metal;
    device const uint* t = table;
    if (t[0] != BND_MAGIC || t[1] != 1u || t[15] != BND_VERSION) {
        return false;
    }
    if (!bnd_finite(start.x) || !bnd_finite(start.y) || !bnd_finite(start.z) ||
        !bnd_finite(dir.x) || !bnd_finite(dir.y) || !bnd_finite(dir.z) || !bnd_finite(cap)) {
        return false;
    }
    float3 o = start;
    float3 d = select(dir, float3(0.0f), abs(dir) < float3(1.0e-20f));
    float dm = max(max(abs(d.x), abs(d.y)), abs(d.z));
    float om = max(max(abs(o.x), abs(o.y)), abs(o.z));
    float pad = bnd_word(t, 11u);
    if (!(dm > 0.0f) || dm > 1.0e18f || om > 1.0e7f || cap > 1.0e8f || !(pad >= 0.01f)) {
        return false;
    }
    float g2 = BND_G_FRACTION * pad;
    float len = sqrt(dot(d, d));
    float tmax = max(cap, 0.111f);
    float m = BND_M_ABS + BND_M_REL * (om + tmax * len);
    float tm = m / len;
    float tlo = 0.11f - tm;
    float thi = tmax + tm;
    if (!bnd_overlap(o.y + tlo * d.y, o.y + thi * d.y, bnd_word(t, 13u), bnd_word(t, 14u), m)) {
        return true;
    }
    int ncx = int(t[2]);
    int ncz = int(t[3]);
    float ox = bnd_word(t, 4u);
    float oz = bnd_word(t, 5u);
    float f = bnd_word(t, 6u);
    int res = int(t[7]);
    uint coff = t[8];
    uint foff = t[9];
    float c = f * float(res);
    float2 g = bnd_rect(o, d, ox - g2, ox + float(ncx) * c + g2,
                        oz - g2, oz + float(ncz) * c + g2, tlo, thi);
    if (g.x > g.y) {
        return true;
    }
    float px = o.x + d.x * g.x;
    float pz = o.z + d.z * g.x;
    int cx = int(clamp(floor((px - ox) / c), 0.0f, float(ncx - 1)));
    int cz = int(clamp(floor((pz - oz) / c), 0.0f, float(ncz - 1)));
    int sx = bnd_sign(d.x);
    int sz = bnd_sign(d.z);
    uint steps = 0u;
    for (;;) {
        if (++steps > BND_MAX_STEPS) {
            return false;
        }
        float x0 = ox + float(cx) * c;
        float z0 = oz + float(cz) * c;
        float2 iv = bnd_rect(o, d, x0 - g2, x0 + c + g2, z0 - g2, z0 + c + g2, tlo, thi);
        if (iv.x <= iv.y) {
            uint ci = coff + (uint(cz) * uint(ncx) + uint(cx)) * BND_COARSE;
            uint blk = t[ci];
            if (blk != BND_EMPTY &&
                bnd_overlap(o.y + iv.x * d.y, o.y + iv.y * d.y,
                            bnd_word(t, ci + 1u), bnd_word(t, ci + 2u), m)) {
                uint base = foff + blk * uint(res * res) * BND_REC;
                if (!bnd_fine(o, d, iv.x, iv.y, tlo, thi, x0, z0, f, res, base, t, m, g2, steps)) {
                    return false;
                }
            }
        }
        float tx = sx > 0 ? (x0 + c - o.x) / d.x : (sx < 0 ? (x0 - o.x) / d.x : BND_BIG);
        float tz = sz > 0 ? (z0 + c - o.z) / d.z : (sz < 0 ? (z0 - o.z) / d.z : BND_BIG);
        if (min(tx, tz) > thi) {
            return true;
        }
        if (tx <= tz) {
            cx += sx;
        } else {
            cz += sz;
        }
        if (cx < 0 || cx >= ncx || cz < 0 || cz >= ncz) {
            return true;
        }
    }
}

#endif // SKYARC_BOUND_METAL
