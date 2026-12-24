#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace metal::raytracing;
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

// Full results are available to the validator. The classifier has no hit input.
#define INPUTS texture2d<uint,access::read> oa [[texture(0)]], texture2d<uint,access::read> rb [[texture(1)]], texture2d<uint,access::read> refHit [[texture(2)]], device atomic_uint *acc [[buffer(0)]], device uint2 *dst [[buffer(1)]], primitive_acceleration_structure nativeScene [[buffer(2)]], constant uint4& sizes [[buffer(3)]], uint2 p [[thread_position_in_grid]]
inline uint group_for(uint mat){
    switch(mat){case 32u:return 1;case 37u:return 2;case 63u:return 3;case 59u:return 4;case 7u:return 5;case 31u:return 6;case 100u:return 7;case 108u:return 8;case 118u:return 9;default:return mat<=5?9+mat:0;}
}
inline void count_add(device atomic_uint* acc,uint i,uint value){
    if(value!=0u) atomic_fetch_add_explicit(acc+i,value,memory_order_relaxed);
}
inline void note(device atomic_uint* acc,uint tag){
   uint z=(tag>>16)&7u;
   count_add(acc,0,1);
   count_add(acc,1,(tag>>13)&1);count_add(acc,2,(tag>>8)&1);
   count_add(acc,3,(tag>>9)&1);count_add(acc,4,(tag>>10)&1);
   count_add(acc,5,(tag>>11)&1);count_add(acc,6,(tag>>12)&1);
   if(z>=1 && z<=4)count_add(acc,6+z,1);else count_add(acc,17,1);
   count_add(acc,23,(tag>>8)&1);
}
kernel void survey(INPUTS){
    if(any(p>=sizes.xy))return;
    uint tag=rb.read(p).w;
    if(!tag)return;
    uint group=group_for(tag&255u);
    if(group==0u){count_add(acc,17,1);return;}
    note(acc,tag);note(acc+32*group,tag);
}
kernel void empty(INPUTS) {if(all(p<sizes.xy))dst[p.y*sizes.x+p.x]=uint2(0);}
inline uint2 query_city(uint4 o,uint4 a,primitive_acceleration_structure city){
    float4 org=as_type<float4>(o);
    float2 h=reflectedHit(org.xyz,as_type<float3>(a.xyz),org.w,.11f,city);
    return uint2(as_type<uint>(h.x), h.y<0?0xffffffffu:uint(h.y));
}
inline bool target(uint tag){uint x=tag&255u;return (tag&8192u)!=0u && (x==32u||x==37u);}
kernel void direct(INPUTS){
   if(any(p>=sizes.xy))return;
   uint4 r=rb.read(p); if(!target(r.w))return;
   dst[p.y*sizes.x+p.x]=query_city(oa.read(p),r,nativeScene);
}
kernel void repeat(INPUTS){
   if(any(p>=sizes.xy))return;
   uint4 r=rb.read(p); if(!target(r.w))return;
   uint2 h=query_city(oa.read(p),r,nativeScene);
   uint2 ref=refHit.read(p).xy;
   count_add(acc,19,1);
   count_add(acc,20,uint(h.y!=ref.y));count_add(acc,21,uint(h.x!=ref.x));
   count_add(acc,22,uint((h.y==0xffffffffu)!=(ref.y==0xffffffffu)));
   dst[p.y*sizes.x+p.x]=h;
}
#define THREADS , uint lane [[thread_index_in_threadgroup]], uint2 block [[threadgroup_position_in_grid]]
// Only the class and per-lane eligibility are read in the organizing pass.
kernel void organize(INPUTS THREADS){
    threadgroup uint tags[64];
    uint x=all(p<sizes.xy)?rb.read(p).w:0u;
    tags[lane]=target(x)?(x&255u):0u;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if(!lane){
      uint common=tags[0],n=sizes.z*sizes.z,anytarget=0;
      for(uint j=0;j<n;j++){anytarget|=tags[j];if(tags[j]!=common)common=0;}
      dst[block.y*((sizes.x+sizes.z-1)/sizes.z)+block.x]=uint2(common,anytarget);
    }
}
kernel void audit(INPUTS THREADS){
   threadgroup uint tags[64];
   uint t=all(p<sizes.xy)?rb.read(p).w:0u;
   tags[lane]=target(t)?t:0u;
   threadgroup_barrier(mem_flags::mem_threadgroup);
   if(lane!=0u)return;
   uint n=sizes.z*sizes.z, first=tags[0]&255u, nt=0, bad=0, o=0, w=0;
   for(uint i=0;i<n;i++){uint q=tags[i];nt+=uint(q!=0);bad+=uint((q&255u)!=first);o|=(q&256u);w+=uint(((q>>16u)&7u)!=1u);}
   if(!nt)return;
   count_add(acc,0,nt);count_add(acc,11,1);
   if(nt!=n||bad!=0)return;
   count_add(acc,12,1);count_add(acc,13,uint(!o));count_add(acc,14,uint(!w));
}
