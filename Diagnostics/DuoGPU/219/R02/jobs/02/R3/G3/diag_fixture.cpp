static void invalid_observations(){
    G3Candidate cases[]={
        {6,0,6,0},{6,0,6,4},{5,.5f,12,65536},{5,0,12,.5f},
        {2,0,1,65536},{5,-2,12,65536},{5,16777216,12,65536},
        {6,0,12601,1},{6,0,5.99f,3},{5,0,12,16777216},
        {2,0,0,131072},{6,0,6,3.5f},{6,as_type<float>(0x7fc00001u),6,2},
        {6,0,as_type<float>(0x7f800000u),2}
    };
    for(auto w:cases){
        G3Observation obs{};
        g3_commit(obs,w,w.distance); REQUIRE(obs.kind==7u);
        g3_commit(obs,{6,7,6,2},6); REQUIRE(obs.kind==7u);
    }
    G3Observation d{};
    g3_commit(d,{5,1,12,65536},nextafterf(12,0)); REQUIRE(d.kind==7u);
    puts("REJECT 14 malformed winners + d mismatch; sticky invalid on repeated emit");
}

static void test_probes(const Log& a){
    uint k=a.final.kind==5?uint(a.queries!=0):uint(a.final.kind+2);
    uint id=k<2?0u:uint(a.final.id);
    float packed=k==5?f.city[id].w:(k>=2&&k<5?f.air[id+18].w:0.f);
    bool bad=id>=16777216 || (k>=2&&k<=5&&(packed<65536.f||packed>=16777216.f));
    uint landTag=0;
    for (int j=0;j<2;j++) {
        trace=Log{};
        G3Observation obs{};
        auto entry=j==0?da_entry:dg_entry;
        float3 rgb=entry(obs,f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
        REQUIRE(same(rgb,a.color));
        REQUIRE(trace.queries==a.queries && trace.airReads==a.airReads && trace.cityReads==a.cityReads);
        for (int i=0;i<a.queries;i++) {
            const auto &x=a.calls[i], &y=trace.calls[i];
            REQUIRE(x.kind==y.kind && same(x.origin,y.origin) && same(x.dir,y.dir));
            REQUIRE(x.lo==y.lo && x.hi==y.hi && x.d==y.d && x.id==y.id);
        }
        float4 color=metal::v4(rgb,1.f);
        float4 e=g3_encode(obs,219.f,color),c=g3_encodeC(obs,219.f,color);
        if(bad){
            REQUIRE(bits(e.x)==0xe7000000u && bits(c.x)==0xc7000000u);
            continue;
        }
        REQUIRE(bits(e.x)==(0xe0000000u|(k<<24u)|id));
        REQUIRE(bits(c.x)==(0xc0000000u|(k<<24u)|id));
        REQUIRE(bits(e.y)==bits(k<2?0.f:a.final.d));
        if(k==6) {
            REQUIRE(c.y==1.f||c.y==2.f||c.y==3.f);
            if(j==0) landTag=bits(c.y); else REQUIRE(landTag==bits(c.y));
        } else REQUIRE(bits(c.y)==bits(packed));
        REQUIRE(same(g3_encode(obs,0.f,color).xyz,rgb) && g3_encodeC(obs,0.f,color).w==1.f);
        if(k>0) {
            trace=Log{};
            entry(obs,f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
            REQUIRE(obs.kind==7u);
        }
    }
}
