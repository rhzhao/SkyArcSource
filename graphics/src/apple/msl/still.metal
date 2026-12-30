// O5. Tall crowns in fixed light space, then the original window from them.
// still_vs and still_fs repeat leaf_vs / leaf_fs of arc07/daylight.metal for
// h >= 4, where no distance test applies. Only the origin and the depth range
// differ, and neither depends on the camera.
#include <metal_stdlib>
using namespace metal;
struct StillPage { float4 sun; float2 origin; float2 spare; };
struct StillStem {
    float3 p [[attribute(0)]];
    float3 n [[attribute(1)]];
    float4 c [[attribute(2)]];
    float part [[attribute(3)]];
};
struct StillLeaf { float4 position [[position]]; float2 uv; };
vertex StillLeaf still_vs(StillStem v [[stage_in]], uint i [[vertex_id]], constant StillPage& g [[buffer(1)]]) {
    const float2 corners[6] = {float2(-1,0),float2(1,0),float2(1,1),float2(-1,0),float2(1,1),float2(-1,1)};
    bool overhead = i >= 6u;
    float2 uv = corners[i % 6u];
    float2 axis = normalize(float2(g.sun.z, -g.sun.x));
    float2 side = (axis * uv.x) * v.n.y;
    float3 offset = float3(side.x, v.n.x * uv.y, side.y);
    if (overhead) {
        float a = 6.2831855 * fract(dot(v.p.xz, float2(0.12371, 0.39453)));
        float2 q = float2(uv.x, (uv.y * 2.0) - 1.0) * v.n.y;
        offset = float3((cos(a) * q.x) - (sin(a) * q.y), v.n.x * 0.625, (sin(a) * q.x) + (cos(a) * q.y));
    }
    float tile = v.c.x + (overhead ? 36.0 : 0.0);
    float2 st = float2((uv.x * 0.5) + 0.5, uv.y);
    float2 texel = ((float2(fmod(tile, 8.0), floor(tile / 8.0)) * float2(128.0, 112.0)) + (st * float2(127.0, 111.0))) + 0.5;
    float3 sun = g.sun.xyz;
    float3 right = normalize(cross(sun, float3(0.0, 1.0, 0.0)));
    float3 up = cross(right, sun);
    float3 p = v.p + offset;
    // origin is (right, -up) of the page centre. +up is +y in clip space.
    float2 delta = float2(dot(right, p) - g.origin.x, dot(up, p) + g.origin.y);
    return {float4(delta / 1536.0, 0.5 - dot(sun, p) / 65536.0, 1.0), texel / 1024.0};
}
fragment void still_fs(StillLeaf f [[stage_in]], sampler repeat_samp [[sampler(0)]],
                       texture2d<float> grove_atlas [[texture(3)]]) {
    if (grove_atlas.sample(repeat_samp, f.uv, level(0.0)).w < 0.415) { discard_fragment(); }
}
// One triangle at the far plane. Scissored, it erases a rectangle.
struct StillCover { float4 position [[position]]; };
vertex StillCover still_cover_vs(uint i [[vertex_id]]) {
    return {float4(float2((i << 1) & 2, i & 2) * float2(2, -2) + float2(-1, 1), 1, 1)};
}
struct StillResolve { uint2 origin; float center; float spare; };
struct StillDepth { float z [[depth(any)]]; };
fragment StillDepth still_resolve_fs(StillCover v [[stage_in]], constant StillResolve& r [[buffer(0)]],
                                     depth2d<float, access::read> still [[texture(0)]]) {
    uint2 q = uint2(v.position.xy) + r.origin;
    q -= select(uint2(0), uint2(3072), q >= 3072u);
    float s = still.read(q);
    // Same expression as leaf_space, after recovering dot(sun, p).
    return {s >= 1.0 ? 1.0 : saturate(0.5 - ((0.5 - s) * 65536.0 - r.center) / 4096.0)};
}
