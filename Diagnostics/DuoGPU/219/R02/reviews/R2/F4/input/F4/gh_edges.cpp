// Supplied winner inputs only. Outside the active view is still a valid input.
// This check cannot assert whether a device ray actually selects this hit.
int main() {
    int n=0,counts[3]={};
    float ds[]={6.f,6.001f,500.f,1100.f,2350.f,3200.f,8200.f,12600.f};
    float2 sites[]={v2(-24576.f,-24576.f),v2(24576.f,24576.f),v2(-24560.f,24560.f),
                    v2(24560.f,-24560.f),v2(-8192.0009765625f,8207.998046875f),
                    v2(-16368.0009765625f,-8176.0009765625f),v2(-6800,4340),
                    v2(8920,-7930),v2(2160,-2430),v2(2160+1730*.71f,-2430),
                    v2(2160,-2430-3370*1.22f),v2(25000,-25000),v2(8,8)};
    float ys[]={.2f,90.f,738.f,1264.f,1340.f,1860.f};
    float angles[]={-.99f,0.f,.78f};
    for(auto center:sites) for(float dist:ds) for(float angle:angles)
    for(int j=0;j<3;j++) for(int k=0;k<3;k++) for(int m=0;m<7;m++) {
        float d=edge(dist,j), y=edge(angle,k);
        float3 ray=v3(-std::sqrt(1-y*y),y,0);
        float3 target=v3(edge(center.x,k),-3.f,edge(center.y,j));
        float3 start=target-ray*d;
        unsigned epoch=unsigned(1+n%41);
        Tex tex={256,epoch},height={3073,epoch,m<6,m<6?edge(ys[m],k):0.f},ridge={1024,epoch+11};
        Globals g={};
        g.sun={.1f,.04f,.97f,k*.5f}; g.climate.x=j*.5f;
        g.eye={80,30,-35,0}; g.canopy_origin.w=k?8.f:1.f;
        trace={}; addressCount=0;
        auto a=reference::terrainReturn(start,ray,d,false,g,tex,sampler{},height,ridge);
        assert(addressCount==20);
        uint64_t addresses[20];
        std::copy(heightAddr,heightAddr+20,addresses);
        auto before=trace;
        trace={};addressCount=0;
        auto b=glass::f4GlassReturn(start,ray,d,false,g,tex,sampler{},height,ridge);
        assert(addressCount==12||addressCount==16||addressCount==20);
        ++counts[(addressCount-12)/4];
        // All distinct addresses must be the same. No invented texels,
        // no lost corner, no reliance on the hash or height being unique.
        std::sort(addresses,addresses+20);
        std::sort(heightAddr,heightAddr+addressCount);
        auto endA=std::unique(addresses,addresses+20);
        auto endB=std::unique(heightAddr,heightAddr+addressCount);
        assert(endA-addresses==endB-heightAddr);
        assert(std::equal(addresses,endA,heightAddr));
        phase=Glass;
        same(a,b);
        before.check(trace);
        ++n;
    }
    std::printf("winner inputs=%d full/partial/fallback=%d/%d/%d FP differences=%d\n",
                n,counts[0],counts[1],counts[2],deltas);
    assert(counts[0] && counts[1] && counts[2] && deltas==0);
}
