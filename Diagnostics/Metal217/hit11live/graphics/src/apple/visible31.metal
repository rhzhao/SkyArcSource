#include <metal_stdlib>
using namespace metal;
// Only the second pass reads these codes. No atomics in any fragment.
// Each thread covers 8 x 8 pixels, produces 8 counters, and updates its own shard.
kernel void collect31(texture2d<uint,access::read> code [[texture(0)]],
                      device atomic_uint *bins [[buffer(0)]],
                      uint2 id [[thread_position_in_grid]]) {
    uint2 lo=id*8u;
    uint2 hi=min(lo+8u,uint2(code.get_width(),code.get_height()));
    if (any(lo>=hi))return;
    uint counts[8]={};
    for(uint y=lo.y;y<hi.y;++y){
        for(uint x=lo.x;x<hi.x;++x){
            uint c=code.read(uint2(x,y)).x;
            for(uint i=0;i<8;++i)counts[i] += (c>>i)&1u;
        }
    }
    uint shard=((id.x*71u+id.y*367u)&1023u)*8u;
    for(uint i=0;i<8;++i)if(counts[i])
       atomic_fetch_add_explicit(bins+shard+i,counts[i],memory_order_relaxed);
}
