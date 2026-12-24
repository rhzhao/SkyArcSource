// Compare an actual R1-G winner path with GH. Full-world inputs and
// scripted hardware returns enter at city_reflection in each case.
static int visit[3]={};
static int airDelta=0;
static bool equal_rgb(float3 a,float3 b){
    return bits(a.x)==bits(b.x) && bits(a.y)==bits(b.y) && bits(a.z)==bits(b.z);
}
static void compare_gh(const Log& a,const Log& g) {
    uint n=metal::reads;
    unsigned long long expected[20]{};
    for(uint j=0;j<n;j++) expected[j]=metal::addresses[j];
    metal::reads=0;
    trace=Log{};
    trace.color=gh_entry(f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
    const Log h=trace;
    compare(g,h);
    REQUIRE(same(g.pick,h.pick) && same(a.final,h.final));
    REQUIRE(g.shades==h.shades && g.airReads==h.airReads && g.cityReads==h.cityReads && g.decodes==h.decodes);
    REQUIRE(equal_rgb(g.bounce.rgb,h.bounce.rgb) && equal_rgb(g.color,h.color));
    REQUIRE(bits(g.bounce.weight)==bits(h.bounce.weight));
    REQUIRE(bits(g.bounce.d)==bits(h.bounce.d));
    uint r=metal::reads;
    if(g.final.kind==4){
        REQUIRE(n==20 && (r==12||r==16||r==20));
        visit[(r-12)/4]++;
        for(uint j=0;j<n;j++){
            bool seen=false;
            for(uint k=0;k<r;k++) seen|=expected[j]==metal::addresses[k];
            REQUIRE(seen);
        }
        for(uint k=0;k<r;k++){
            bool seen=false;
            for(uint j=0;j<n;j++) seen|=expected[j]==metal::addresses[k];
            REQUIRE(seen);
        }
    }else REQUIRE(!n && !r);
    if (!same(a.bounce.rgb,h.bounce.rgb) || !same(a.color,h.color)){
        // Only the known fast-math air discrepancy can be logged separately.
        // The isolated G-to-GH equality above remains mandatory for all cases.
#ifdef LOCALIZE_FAST
        REQUIRE(a.final.kind<3);
        ++airDelta;
#else
        REQUIRE(false);
#endif
    }
    metal::reads=0;
}
