
// X2 · single-pass deferred facade. Appended to an unmodified F library by gen.py.
// Attachments 1.. are memoryless and die with this pass. color(0) is F's scene target.
// Owner = stencil 1 (facade) / 0 (every other opaque draw).
// Every opaque pipeline writes every attachment. A shader that skips one counts as write
// masking and weakens hidden surface removal (WWDC20-10632), so gen.py also emits x2_<fs>60/24
// for the other opaque fragments: F's body, plus zeros in 1..4.
struct X2View { metal::float4 right, up, look; };  // xyz scaled so local = t*(look + ndc.x*right + ndc.y*up)

//X2_CODEC_BEGIN
inline metal::float2 x2_fold(metal::float3 n) {
    metal::float2 q = n.xy / (metal::abs(n.x) + metal::abs(n.y) + metal::abs(n.z));
    metal::float2 s = metal::select(metal::float2(-1.0), metal::float2(1.0), q >= metal::float2(0.0));
    return (n.z >= 0.0) ? q : ((metal::float2(1.0) - metal::abs(q.yx)) * s);
}
inline metal::float3 x2_unfold(metal::float2 q) {
    metal::float3 n = metal::float3(q, (1.0 - metal::abs(q.x)) - metal::abs(q.y));
    metal::float2 s = metal::select(metal::float2(-1.0), metal::float2(1.0), q >= metal::float2(0.0));
    return metal::normalize((n.z >= 0.0) ? n : metal::float3((metal::float2(1.0) - metal::abs(q.yx)) * s, n.z));
}
//X2_CODEC_END

struct X2G60 {                              // 56 B + color0 4 B = 60 B per pixel, all values as F computed them
    metal::float4 a [[color(1)]];           // s.p, footprint
    metal::float4 b [[color(2)]];           // s.local, raw paint.w (never rint)
    metal::float4 c [[color(3)]];           // district_normal result, paint.r
    metal::float2 d [[color(4)]];           // paint.gb
};
struct X2G24 {                              // 20 B + 4 B = 24 B per pixel, lossy
    float t [[color(1)]];                   // R32Float   distance along the view axis
    float raw [[color(2)]];                 // R32Float   raw paint.w
    metal::float4 tint [[color(3)]];        // RGBA16Float paint.rgb, footprint
    metal::float2 n [[color(4)]];           // RG16Snorm  octahedral normal
};
struct X2Out60 { metal::float4 scene [[color(0)]]; metal::float4 a [[color(1)]]; metal::float4 b [[color(2)]]; metal::float4 c [[color(3)]]; metal::float2 d [[color(4)]]; };
struct X2Out24 { metal::float4 scene [[color(0)]]; float t [[color(1)]]; float raw [[color(2)]]; metal::float4 tint [[color(3)]]; metal::float2 n [[color(4)]]; };
inline X2Out60 x2_other60(metal::float4 c) { return X2Out60 { c, metal::float4(0.0), metal::float4(0.0), metal::float4(0.0), metal::float2(0.0) }; }
inline X2Out24 x2_other24(metal::float4 c) { return X2Out24 { c, 0.0, 0.0, metal::float4(0.0), metal::float2(0.0) }; }
struct X2Screen { metal::float4 pos [[position]]; };

inline Surface x2_surface(facade_fsInput v, metal::float4 clip) {
    return Surface { clip, v.p, v.n, v.paint, v.local, 3.5, v.occlusion };
}
inline float x2_foot(metal::float3 local) { return metal::max(0.01, metal::length(metal::fwidth(local))); }

fragment X2Out60 x2_store60(facade_fsInput v [[stage_in]], constant Globals& g [[buffer(1)]]) {
    metal::float3 n = district_normal(v.n, v.local, true, g);
    return X2Out60 { metal::float4(0.0), metal::float4(v.p, x2_foot(v.local)), metal::float4(v.local, v.paint.w), metal::float4(n, v.paint.x), v.paint.yz };
}
fragment X2Out24 x2_store24(facade_fsInput v [[stage_in]], constant Globals& g [[buffer(1)]], constant X2View& view [[buffer(21)]]) {
    metal::float3 n = district_normal(v.n, v.local, true, g);
    return X2Out24 { metal::float4(0.0), metal::dot(v.local, view.look.xyz), v.paint.w, metal::float4(v.paint.xyz, x2_foot(v.local)), x2_fold(n) };
}
vertex X2Screen x2_screen(uint i [[vertex_id]]) {
    return X2Screen { metal::float4((i == 1u) ? 3.0 : -1.0, (i == 2u) ? 3.0 : -1.0, 0.0, 1.0) };
}

#define X2_RESOURCES \
  constant Globals& g [[buffer(1)]] \
, metal::texture2d<float, metal::access::sample> noise_tex [[texture(0)]] \
, metal::sampler repeat_samp [[sampler(0)]] \
, metal::texture2d<float, metal::access::sample> height_tex [[texture(1)]] \
, metal::texture2d<float, metal::access::sample> twilight_map [[texture(11)]] \
, metal::depth2d<float, metal::access::sample> shadow_tex [[texture(5)]] \
, metal::sampler shadow_sampler [[sampler(1)]] \
, metal::texture2d<float, metal::access::sample> sky_volume [[texture(6)]] \
, metal::depth2d<float, metal::access::sample> district_depth [[texture(7)]] \
, device type_15 const& vehicleColors [[buffer(7)]] \
, metal::raytracing::primitive_acceleration_structure nativeVehicle [[buffer(6)]] \
, metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]] \
, device type_15 const& surfaceColors [[buffer(3)]] \
, metal::raytracing::primitive_acceleration_structure nativeRelief [[buffer(5)]] \
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]] \
, device type_15 const& blocks [[buffer(4)]] \
, metal::depth2d<float, metal::access::sample> leafDepth [[texture(9)]] \
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
#define X2_LIGHT(s, n, fp) x2_landscape(s, n, fp, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes)

fragment facade_fsOutput x2_resolve60(X2Screen v [[stage_in]], X2G60 q, X2_RESOURCES) {
    const Surface s = { v.pos, q.a.xyz, q.c.xyz, metal::float4(q.c.w, q.d, q.b.w), q.b.xyz, 3.5, metal::float2(0.0) };
    return facade_fsOutput { X2_LIGHT(s, q.c.xyz, q.a.w) };
}
fragment facade_fsOutput x2_resolve24(X2Screen v [[stage_in]], X2G24 q, constant X2View& view [[buffer(21)]], X2_RESOURCES) {
    metal::float2 ndc = ((v.pos.xy / g.size.xy) * metal::float2(2.0, -2.0)) + metal::float2(-1.0, 1.0);
    metal::float3 local = ((view.look.xyz + (view.right.xyz * ndc.x)) + (view.up.xyz * ndc.y)) * q.t;
    metal::float3 n = x2_unfold(q.n);
    const Surface s = { v.pos, local + g.eye.xyz, n, metal::float4(q.tint.xyz, q.raw), local, 3.5, metal::float2(0.0) };
    return facade_fsOutput { X2_LIGHT(s, n, q.tint.w) };
}
// Fixed-cost control: same store, stencil, screen draw and attachment reads, no lighting. Never shown.
fragment facade_fsOutput x2_empty60(X2Screen v [[stage_in]], X2G60 q) {
    return facade_fsOutput { metal::float4(q.c.w, q.d, 1.0) + (metal::float4(q.a.w + q.b.w) * 0.0000001) };
}
