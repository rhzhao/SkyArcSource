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
kernel void check(BND_ARGS){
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
    uint2 got=proof?uint2(o.w,0xffffffffu):query_city(o,r,nativeScene);
    bool false_skip=bool(proof) && ((r.w&256u)!=0u || ref.y!=0xffffffffu || ref.x!=o.w);
    count_add(acc,16,uint(false_skip));
    count_add(acc,19,1);count_add(acc,20,uint(got.y!=ref.y));
    count_add(acc,21,uint(got.x!=ref.x));
    count_add(acc,22,uint((got.y==0xffffffffu)!=(ref.y==0xffffffffu)));
    dst[p.y*sizes.x+p.x]=got;
}
kernel void prove(BND_ARGS){
    COMPUTE_VERDICT;
    if(!lane)dst[block.y*((sizes.x+sizes.z-1)/sizes.z)+block.x]=uint2(tags[0],proof);
}
kernel void hybrid(BND_ARGS){
    COMPUTE_VERDICT;
    if(target(r.w))dst[p.y*sizes.x+p.x]=proof?uint2(o.w,0xffffffffu):query_city(o,r,nativeScene);
}
