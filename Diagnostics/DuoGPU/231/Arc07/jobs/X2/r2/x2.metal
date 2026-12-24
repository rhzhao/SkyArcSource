// X2 round 2 · X1's proxy material and light, forward vs single-pass deferred.
// Proxy colours only. This is not F's shading and its cost is not F's cost.
#include <metal_stdlib>
using namespace metal;

struct X2Params {
    float4 eye_world;              // camera in world space
    float4 right, up, look;        // local = t * (look + ndc.x*right + ndc.y*up)
    float4 full;                   // 1536, 1081, crop.x, crop.y
    float4 cell;                   // 128, 96, extra lighting loops, 0
};
struct X2Attr { float3 local, n, base; float raw, fp; };

//X2_SHARED_BEGIN
inline float x2_smooth(float a, float b, float x) { float u = metal::clamp((x - a) / (b - a), 0.f, 1.f); return (u * u) * (3.f - 2.f * u); }
inline float x2_frac(float x) { return x - metal::floor(x); }
inline float x2_cell(float a, float b) {
    int x = int(a) & 63, y = int(b) & 63;
    return float((x * 73 + y * 151 + (x ^ y) * 37 + x * y * 19) & 255) / 255.f;
}
inline float x2_noise(float u, float v) {
    float x = metal::floor(u), y = metal::floor(v), fu = u - x, fv = v - y;
    float a = x2_cell(x, y) * (1.f - fu) + x2_cell(x + 1.f, y) * fu;
    float b = x2_cell(x, y + 1.f) * (1.f - fu) + x2_cell(x + 1.f, y + 1.f) * fu;
    return a * (1.f - fv) + b * fv;
}
inline float3 x2_material(float3 p, float3 n, float3 base, float raw, float fp) {
    bool folded = metal::rint(raw) == 64.f;
    float k = folded ? 39.f : raw;
    if (raw == 33.f) return base * .87f + float3(.031f, .045f, .062f);
    if (!(folded || (raw >= 38.f && raw <= 45.f))) return base;
    float horizontal = (metal::abs(n.x) > metal::abs(n.z)) ? p.z : p.x;
    bool flat_face = metal::abs(n.y) > .71f;
    float u = flat_face ? p.x : horizontal, v = flat_face ? p.z : p.y;
    if (k == 43.f || k == 44.f) {
        float x = (k == 44.f) ? v : u, y = (k == 44.f) ? u : v, spacing = (k == 44.f) ? .208f : .169f;
        float row = x / spacing, d = metal::abs(x2_frac(row) - .5f);
        float fade = 1.f - x2_smooth(.17f, .87f, fp / spacing), gap = x2_smooth(.405f, .495f, d);
        float bevel = 1.f - x2_smooth(.013f, .061f, metal::abs(d - .376f));
        float fibre = x2_noise(x * 45.f, y * 1.73f) - .5f;
        float board = x2_noise(metal::floor(row) * 7.1f, y * .2f) - .5f;
        float wear = x2_noise(x * .94f, y * .27f) - .5f;
        return base * ((1.f + .094f * wear) + fade * (((.15f * board - .36f * gap) + .124f * bevel) + .13f * fibre));
    }
    if (k == 38.f || k == 39.f || k == 41.f || k == 42.f || k == 45.f) return base;   // X1's proxy leaves these flat
    bool brick = k == 40.f;                                                          // anything else is a near miss: plain bond
    float sx = brick ? .356f : 1.44f, sy = brick ? .132f : .68f, yy = v / sy;
    float xx = u / sx + (brick ? x2_frac(metal::floor(yy) * .5f) : 0.f);
    float seam = metal::min((.5f - metal::abs(x2_frac(xx) - .5f)) * sx, (.5f - metal::abs(x2_frac(yy) - .5f)) * sy);
    float clarity = 1.f - x2_smooth(.23f, .98f, fp / sy), hw = brick ? .008f : .019f, radius = metal::max(.012f, fp * .5f);
    float joint = ((1.f - x2_smooth(hw - radius, hw + radius, metal::abs(seam))) * metal::clamp(hw / radius, 0.f, 1.f)) * clarity;
    float c = x2_noise(metal::floor(xx) + .23f, metal::floor(yy) + .23f);
    float h = x2_noise(horizontal * 1.31f, v * .078f), q = x2_noise(u * 11.f, v * 11.f);
    float variation = (1.f + (.31f * (c - .5f) + .084f * (q - .5f)) * clarity) + .12f * (h - .5f);
    return base * (variation + (brick ? .44f : -.39f) * joint);
}
// `loops` repeats the same shading on a moved point. Every arm uses the same count, so it
// only sets how dear one lighting lane is. No derivative is taken in here.
inline float4 x2_light(X2Attr a, constant X2Params& g) {
    float3 p = a.local + g.eye_world.xyz;
    float lit = .28f + .72f * metal::clamp((a.n.x * -.36f + a.n.y * .8f) + a.n.z * .48f, 0.f, 1.f);
    float3 c = x2_material(p, a.n, a.base, a.raw, a.fp) * lit;
    for (int i = 0; i < int(g.cell.z); i++) c = c * .75f + x2_material(p + c, a.n, a.base, a.raw, a.fp) * (lit * .25f);
    return float4(metal::sqrt(metal::clamp(c, float3(0.f), float3(1.f))), 1.f);
}
inline float2 x2_fold(float3 n) {
    float2 q = n.xy / ((metal::abs(n.x) + metal::abs(n.y)) + metal::abs(n.z));
    return (n.z >= 0.f) ? q : float2((1.f - metal::abs(q.y)) * (q.x >= 0.f ? 1.f : -1.f), (1.f - metal::abs(q.x)) * (q.y >= 0.f ? 1.f : -1.f));
}
inline float3 x2_unfold(float2 q) {
    float z = (1.f - metal::abs(q.x)) - metal::abs(q.y);
    float2 s = (z >= 0.f) ? q : float2((1.f - metal::abs(q.y)) * (q.x >= 0.f ? 1.f : -1.f), (1.f - metal::abs(q.x)) * (q.y >= 0.f ? 1.f : -1.f));
    return metal::normalize(float3(s, z));
}
inline uint x2_mix(uint h, float v) { h ^= as_type<uint>(v); h *= 16777619u; return h ^ (h >> 13); }
inline uint x2_hash(X2Attr a) {
    uint h = 2166136261u;
    h = x2_mix(h, a.local.x); h = x2_mix(h, a.local.y); h = x2_mix(h, a.local.z);
    h = x2_mix(h, a.n.x); h = x2_mix(h, a.n.y); h = x2_mix(h, a.n.z);
    h = x2_mix(h, a.base.x); h = x2_mix(h, a.base.y); return x2_mix(h, a.base.z);
}
inline uint4 x2_words(X2Attr a, uint id) { return uint4(id, as_type<uint>(a.raw), as_type<uint>(a.fp), x2_hash(a)); }

struct X2Vary { float4 pos [[position]]; float3 local; float4 paint; };
struct X2Screen { float4 pos [[position]]; };
struct X2G60 { float4 a [[color(1)]]; float4 b [[color(2)]]; float4 c [[color(3)]]; float2 d [[color(4)]]; };
struct X2G24 { float t [[color(1)]]; float raw [[color(2)]]; float4 tint [[color(3)]]; float2 n [[color(4)]]; };
struct X2Out60 { float4 scene [[color(0)]]; float4 a [[color(1)]]; float4 b [[color(2)]]; float4 c [[color(3)]]; float2 d [[color(4)]]; };
struct X2Out24 { float4 scene [[color(0)]]; float t [[color(1)]]; float raw [[color(2)]]; float4 tint [[color(3)]]; float2 n [[color(4)]]; };
struct X2Id60 { uint4 scene [[color(0)]]; float4 a [[color(1)]]; float4 b [[color(2)]]; float4 c [[color(3)]]; float2 d [[color(4)]]; };
struct X2Id24 { uint4 scene [[color(0)]]; float t [[color(1)]]; float raw [[color(2)]]; float4 tint [[color(3)]]; float2 n [[color(4)]]; };

// The only derivatives in the file, on the interpolated camera-relative position.
inline X2Attr x2_attr(X2Vary v) {
    float3 dx = metal::dfdx(v.local), dy = metal::dfdy(v.local), n = metal::cross(dy, dx);
    n = n * metal::rsqrt(metal::max(1e-18f, metal::dot(n, n)));
    n = (metal::dot(n, v.local) > 0.f) ? -n : n;
    return X2Attr { v.local, n, v.paint.xyz, v.paint.w, metal::max(.01f, metal::length(metal::abs(dx) + metal::abs(dy))) };
}
inline X2Out60 x2_pack60(X2Attr a, constant X2Params& g) { return X2Out60 { float4(0.f), float4(a.local + g.eye_world.xyz, a.fp), float4(a.local, a.raw), float4(a.n, a.base.x), a.base.yz }; }
inline X2Out24 x2_pack24(X2Attr a, constant X2Params& g) { return X2Out24 { float4(0.f), metal::dot(a.local, g.look.xyz), a.raw, float4(a.base, a.fp), x2_fold(a.n) }; }
inline X2Attr x2_open60(X2G60 q) { return X2Attr { q.b.xyz, q.c.xyz, float3(q.c.w, q.d), q.b.w, q.a.w }; }
inline X2Attr x2_open24(X2G24 q, float4 pos, constant X2Params& g) {
    float2 local_px = float2(pos.x - metal::floor(pos.x / g.cell.x) * g.cell.x, pos.y - metal::floor(pos.y / g.cell.y) * g.cell.y);
    float2 ndc = ((local_px + g.full.zw) / g.full.xy) * float2(2.f, -2.f) + float2(-1.f, 1.f);
    return X2Attr { ((g.look.xyz + g.right.xyz * ndc.x) + g.up.xyz * ndc.y) * q.t, x2_unfold(q.n), q.tint.xyz, q.raw, q.tint.w };
}

// Eleven floats a vertex: clip, local, paint. No index buffer, submission order is the file order.
vertex X2Vary x2_wall_vs(uint i [[vertex_id]], const device float* v [[buffer(0)]]) {
    const device float* q = v + i * 11u;
    return X2Vary { float4(q[0], q[1], q[2], q[3]), float3(q[4], q[5], q[6]), float4(q[7], q[8], q[9], q[10]) };
}
vertex X2Screen x2_screen_vs(uint i [[vertex_id]]) { return X2Screen { float4((i == 1u) ? 3.f : -1.f, (i == 2u) ? 3.f : -1.f, 0.f, 1.f) }; }

// F side
fragment float4 x2_f(X2Vary v [[stage_in]], constant X2Params& g [[buffer(1)]]) { return x2_light(x2_attr(v), g); }
fragment float4 x2_f_unlit(X2Vary v [[stage_in]]) { X2Attr a = x2_attr(v); return float4(a.base + (a.fp + a.raw + a.n) * 1e-9f, 1.f); }
fragment uint4 x2_f_words(X2Vary v [[stage_in]], uint id [[primitive_id]]) { return x2_words(x2_attr(v), id + 1u); }
fragment X2Out60 x2_f_attached(X2Vary v [[stage_in]], constant X2Params& g [[buffer(1)]]) { return X2Out60 { x2_light(x2_attr(v), g), float4(0.f), float4(0.f), float4(0.f), float2(0.f) }; }
// X2 store: every attachment is written, so hidden surface removal keeps working
fragment X2Out60 x2_store60(X2Vary v [[stage_in]], constant X2Params& g [[buffer(1)]]) { return x2_pack60(x2_attr(v), g); }
fragment X2Out24 x2_store24(X2Vary v [[stage_in]], constant X2Params& g [[buffer(1)]]) { return x2_pack24(x2_attr(v), g); }
fragment X2Id60 x2_store60_id(X2Vary v [[stage_in]], constant X2Params& g [[buffer(1)]]) { X2Out60 q = x2_pack60(x2_attr(v), g); return X2Id60 { uint4(0u), q.a, q.b, q.c, q.d }; }
fragment X2Id24 x2_store24_id(X2Vary v [[stage_in]], constant X2Params& g [[buffer(1)]]) { X2Out24 q = x2_pack24(x2_attr(v), g); return X2Id24 { uint4(0u), q.t, q.raw, q.tint, q.n }; }
// X2 screen: reads the attachments of the same pass
fragment float4 x2_resolve60(X2Screen v [[stage_in]], X2G60 q, constant X2Params& g [[buffer(1)]]) { return x2_light(x2_open60(q), g); }
fragment float4 x2_resolve24(X2Screen v [[stage_in]], X2G24 q, constant X2Params& g [[buffer(1)]]) { return x2_light(x2_open24(q, v.pos, g), g); }
fragment float4 x2_empty60(X2Screen v [[stage_in]], X2G60 q) { X2Attr a = x2_open60(q); return float4(a.base + (a.fp + a.raw + a.n) * 1e-9f, 1.f); }
fragment float4 x2_empty24(X2Screen v [[stage_in]], X2G24 q, constant X2Params& g [[buffer(1)]]) { X2Attr a = x2_open24(q, v.pos, g); return float4(a.base + (a.fp + a.raw + a.n) * 1e-9f, 1.f); }
fragment uint4 x2_words60(X2Screen v [[stage_in]], X2G60 q) { return x2_words(x2_open60(q), 1u); }
fragment uint4 x2_words24(X2Screen v [[stage_in]], X2G24 q, constant X2Params& g [[buffer(1)]]) { return x2_words(x2_open24(q, v.pos, g), 1u); }
// planted mistake: material identity rounded before lighting
fragment float4 x2_bad_rint60(X2Screen v [[stage_in]], X2G60 q, constant X2Params& g [[buffer(1)]]) { X2Attr a = x2_open60(q); a.raw = metal::rint(a.raw); return x2_light(a, g); }
// a later non-facade opaque draw
fragment float4 x2_other(X2Vary v [[stage_in]]) { return float4(v.paint.xyz, 1.f); }
fragment X2Out60 x2_other60(X2Vary v [[stage_in]]) { return X2Out60 { float4(v.paint.xyz, 1.f), float4(0.f), float4(0.f), float4(0.f), float2(0.f) }; }
fragment X2Out24 x2_other24(X2Vary v [[stage_in]]) { return X2Out24 { float4(v.paint.xyz, 1.f), 0.f, 0.f, float4(0.f), float2(0.f) }; }
//X2_SHARED_END
