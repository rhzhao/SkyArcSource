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
