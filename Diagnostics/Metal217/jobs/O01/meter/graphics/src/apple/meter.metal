#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace metal::raytracing;
// Native functions copied verbatim, including immutable-index tie break.
metal::float2 nativeAny(
    metal::float3 rayStart_1,
    metal::float3 rayVector_1,
    float rayBound_1,
    float rayBias_1,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_1;
    r.direction = rayVector_1;
    r.min_distance = rayBias_1;
    r.max_distance = metal::max(rayBound_1, rayBias_1 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_1, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

metal::float2 nativeHit(
    metal::float3 rayStart_2,
    metal::float3 rayVector_2,
    float rayBound_2,
    float rayBias_2,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_2;
    r.direction = rayVector_2;
    r.min_distance = rayBias_2;
    r.max_distance = metal::max(rayBound_2, rayBias_2 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_2, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::float2(closest, float(index));
}


kernel void nop(uint i [[thread_position_in_grid]]) {}
kernel void writes(device uint4* dst [[buffer(0)]],uint i [[thread_position_in_grid]]) {
    dst[i]=uint4(i, i+1u, i+2u, i+3u);
}
kernel void alu(device uint4* dst [[buffer(0)]],device const uint4* src [[buffer(1)]],constant uint& iterations [[buffer(3)]],uint i [[thread_position_in_grid]]) {
    float4 x=float4(src[i]&0xffffu)*(1.0f/65536.0f);
    float4 y=float4(.001117f, .001391f, .001709f, .000793f);
    for(uint n=0;n<iterations;++n) {
        x=fma(x.yzwx,float4(.99891f,.99875f,.99831f,.99901f),y);
    }
    dst[i]=as_type<uint4>(x);
}
kernel void contiguous(device uint4* dst [[buffer(0)]],device const uint4* src [[buffer(1)]],uint i [[thread_position_in_grid]]) {
    dst[i]=src[i];
}
inline uint scatter(uint i, uint n) {
    return ((i*2654435761u)+0x3abc91u)&(n-1u);
}
kernel void scattered(device uint4* dst [[buffer(0)]],device const uint4* src [[buffer(1)]],constant uint& n [[buffer(3)]],uint i [[thread_position_in_grid]]) {
    dst[i]=src[scatter(i,n)];
}
kernel void texlin(device uint4* dst [[buffer(0)]],texture2d<uint,access::read> src [[texture(0)]],uint i [[thread_position_in_grid]]) {
    dst[i]=src.read(uint2(i&1023u,i>>10));
}
kernel void texrand(device uint4* dst [[buffer(0)]],texture2d<uint,access::read> src [[texture(0)]],constant uint& n [[buffer(3)]],uint i [[thread_position_in_grid]]) {
    uint j=scatter(i,n);
    dst[i]=src.read(uint2(j&1023u,j>>10));
}
// Identical 64x64 cells. Vary which point within its central area is sampled.
// Horizontal direction components change sign and are permuted for divergent lanes.
inline void probe(uint i, bool spread, thread float3& org, thread float3& dir) {
    uint j=(spread?scatter(i,262144u):i);
    uint c=j&4095u;
    float2 target=float2(c&63u,c>>6)+.5f+ (float2((j>>12)&7u,(j>>15)&7u)-3.5f)*.024f;
    float2 off=spread?(float2(int((j>>1)&15u)-7,int((j>>5)&15u)-7)*.089f):float2(.05f,.15f);
    org=float3(target-off,2.f);
    dir=normalize(float3(off,-2.f));
}
#define TRACE(NAME,FUNC,VARIED) \
kernel void NAME(device uint4* dst [[buffer(0)]],primitive_acceleration_structure scene [[buffer(2)]],uint i [[thread_position_in_grid]]) { \
    float3 org,dir; probe(i,VARIED,org,dir); \
    float2 h=FUNC(org,dir,2.36f,0.11f,scene); \
    dst[i]=uint4(as_type<uint>(h.x),uint(int(h.y)),as_type<uint>(dir.z),i); \
}
TRACE(anyCoherent,nativeAny,false)
TRACE(closestCoherent,nativeHit,false)
TRACE(narrowCoherent,reflectedHit,false)
TRACE(anySpread,nativeAny,true)
TRACE(closestSpread,nativeHit,true)
TRACE(narrowSpread,reflectedHit,true)

// ===== O01 correctness-only kernel. Compiled only when the correctness test prepends
// `#define METER_CHECK 1`; the timing library from `standalone` never sees it.
#if defined(METER_CHECK)
// Rays come from the host ([origin,bound],[direction,bias]) so the reference never depends on
// GPU arithmetic. One thread runs all three native queries on the same ray and snapshot.
kernel void checkTrace(device uint4* dst [[buffer(0)]],device const float4* rays [[buffer(1)]],primitive_acceleration_structure scene [[buffer(2)]],uint i [[thread_position_in_grid]]) {
    float4 a=rays[2u*i];
    float4 b=rays[2u*i+1u];
    float2 hitAny=nativeAny(a.xyz,b.xyz,a.w,b.w,scene);
    float2 hitNear=nativeHit(a.xyz,b.xyz,a.w,b.w,scene);
    float2 hitTie=reflectedHit(a.xyz,b.xyz,a.w,b.w,scene);
    dst[2u*i]=uint4(as_type<uint>(hitAny.x),uint(int(hitAny.y)),as_type<uint>(hitNear.x),uint(int(hitNear.y)));
    dst[2u*i+1u]=uint4(as_type<uint>(hitTie.x),uint(int(hitTie.y)),as_type<uint>(b.z),i);
}
#endif
