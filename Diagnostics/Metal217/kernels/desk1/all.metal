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
// Independent block proof. The production hit record is inaccessible to decide().
// A lane is eligible using its material and city-request bit only. No later decision
// is derived from stored hits, including fallback for partial screen groups.
inline uint decide(uint lane,uint b,uint4 limits,uint4 r, uint4 o,device const uint *table,
                   threadgroup uint *tags,threadgroup uint *free_lanes) {
    tags[lane]=target(r.w)?(r.w&255u):0u;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if(lane==0){
        uint id=tags[0];
        if(id)for(uint i=1;i<b*b;++i){if(tags[i]!=id) {id=0u;break;}}
        tags[0]=id;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    bool clear=false;
    if(tags[0]) clear=city_empty(as_type<float3>(o.xyz),as_type<float3>(r.xyz),as_type<float>(o.w),table);
    free_lanes[lane]=uint(clear);
    threadgroup_barrier(mem_flags::mem_threadgroup);
    if(lane==0){
        uint yes=tags[0];
        if(yes)for(uint i=0;i<b*b;++i)if(!free_lanes[i]){yes=0u;break;}
        tags[1]=yes;
    }
    threadgroup_barrier(mem_flags::mem_threadgroup);
    return tags[1];
}
#define BND_ARGS INPUTS THREADS, device const uint* table [[buffer(5)]]
#define COMPUTE_VERDICT \
    threadgroup uint tags[64];threadgroup uint free_lanes[64]; \
    bool inside=all(p<sizes.xy);uint4 r=inside?rb.read(p):uint4(0); \
    uint4 o=target(r.w)?oa.read(p):uint4(0); \
    uint proof=decide(lane,sizes.z,sizes,r,o,table,tags,free_lanes)
kernel void auditclass(BND_ARGS){
    COMPUTE_VERDICT;
    if(!target(r.w))return;
    count_add(acc,0,1);
    count_add(acc,17,uint(table[0]!=BND_MAGIC || table[1]!=1u || table[15]!=BND_VERSION));
    count_add(acc,18,free_lanes[lane]);
    if(!lane){
        count_add(acc,12,uint(tags[0]!=0u));
        count_add(acc,15,uint(proof!=0u));
    }
    // Only the validator reads hit data. This compares to the initial city hit,
    // NOT to the winning material after relief, aircraft and weight resolution.
    uint2 ref=refHit.read(p).xy;
    uint2 got=query_city(o,r,nativeScene);
    bool false_skip=bool(free_lanes[lane]) && ((r.w&256u)!=0u || ref.y!=0xffffffffu || ref.x!=o.w);
    count_add(acc,16,uint(false_skip || (bool(proof)&& !free_lanes[lane]) ||
       got.y!=ref.y || got.x!=ref.x || table[0]!=BND_MAGIC || table[1]!=1u || table[15]!=BND_VERSION));
    if(lane==0u)count_add(acc,11,uint(tags[0]!=0u && proof==0u));
    count_add(acc,1,uint(proof!=0u));
    count_add(acc,2,uint((r.w&256u)!=0u));
    count_add(acc,3,uint((r.w&512u)!=0u));
    count_add(acc,4,uint((r.w&1024u)!=0u));
    count_add(acc,5,uint((r.w&2048u)!=0u));
    count_add(acc,6,uint((r.w&4096u)!=0u));
    uint won=(r.w>>16)&7u;
    if(won>=1 && won<=4)count_add(acc,6+won,1);
    else count_add(acc,16,1);
    count_add(acc,19,1);count_add(acc,20,uint(got.y!=ref.y));
    count_add(acc,21,uint(got.x!=ref.x));
    count_add(acc,22,uint((got.y==0xffffffffu)!=(ref.y==0xffffffffu)));
    dst[p.y*sizes.x+p.x]=got;
}
kernel void prove(BND_ARGS){
    COMPUTE_VERDICT;
    if(!lane)dst[block.y*((sizes.x+sizes.z-1)/sizes.z)+block.x]=uint2(tags[0],proof);
}
inline uint q03_use(uint tag) {
    uint t = tag & 255u;
    if (t == 32u || t == 37u || t == 63u) return 0u; // facade
    if (t == 59u)                         return 1u; // Kovik glass
    if (t == 7u)                          return 2u; // lake
    if (t == 31u)                         return 3u; // river
    if (t >= 1u && t <= 5u)               return 4u; // tower
    if (t == 100u)                        return 5u; // procedural windows
    if (t == 108u)                        return 6u; // other glazing
    if (t == 118u)                        return 7u; // sea
    return 8u;
}

// Octahedral 4x4 direction cell. Non-finite directions go to cell 0.
inline uint q03_dir(float3 d) {
    float3 a = abs(d);
    float s = a.x + a.y + a.z;
    if (!(s > 0.0f) || !all(isfinite(d))) return 0u;
    float2 p = d.xy / s;
    if (d.z < 0.0f) {
        p = (1.0f - abs(p.yx)) * select(float2(-1.0f), float2(1.0f), p >= 0.0f);
    }
    uint2 c = uint2(clamp((p * 0.5f + 0.5f) * 4.0f, 0.0f, 3.0f));
    c = min(c, uint2(3u));
    return c.y * 4u + c.x;
}

// This kernel characterizes an 8 x 8 compute replay of the current depth
// winners. It cannot observe fragment SIMD occupancy, helper lanes, or overdraw.
// Count distinct keys on this dispatch, using exactly Q03's quantization.
inline uint unique31(uint key, bool live){
    uint n=0;
    for (;;) {
        uint pending=uint(static_cast<simd_vote::vote_t>(simd_ballot(live)));
        if (!pending)break;
        uint x=simd_shuffle(key,ushort(ctz(pending)));
        live=live && key!=x;
        ++n;
    }
    return n;
}
inline uint vote31(bool value){
    return popcount(uint(static_cast<simd_vote::vote_t>(simd_ballot(value))));
}
kernel void phase(INPUTS, uint lane [[thread_index_in_simdgroup]], uint width [[threads_per_simdgroup]]){
    uint4 r=all(p<sizes.xy)?rb.read(p):uint4(0);
    bool live=(r.w&8192u)!=0u;
    uint t=q03_use(r.w), d=q03_dir(as_type<float3>(r.xyz));
    uint na=vote31(live), nu=unique31(t,live), nd=unique31(d,live), nc=unique31(t*16u+d,live);
    uint nt=vote31(target(r.w)), h=vote31(live && (r.w&256u)), l=vote31(live && t==2u);
    if(lane)return;
    count_add(acc,0,1);
    count_add(acc,1,na);count_add(acc,2,uint(na!=0u));count_add(acc,3,uint(na==width));
    count_add(acc,4,nu);count_add(acc,5,nd);count_add(acc,6,nc);
    count_add(acc,7,uint(nu>1));count_add(acc,8,uint(nc>nu));
    count_add(acc,9,nt);count_add(acc,10,uint(nt>0));count_add(acc,11,uint(nt==width));
    count_add(acc,12,h);count_add(acc,13,uint(h>0));count_add(acc,14,l);count_add(acc,15,uint(l>0));
    count_add(acc,16,uint(width!=32u || nu>na || nd>na || nc>na || nc<nu || nc<nd));
    count_add(acc,17,uint(na>0 && na<width && nu==1));
    if(na){
       uint z=32u*(1u+(na-1u)/4u);
       count_add(acc,z,1);count_add(acc,z+1u,na);count_add(acc,z+2u,nu);count_add(acc,z+3u,nd);
       count_add(acc,z+4u,nc);count_add(acc,z+5u,nt);count_add(acc,z+6u,h);count_add(acc,z+7u,l);
    }
}
