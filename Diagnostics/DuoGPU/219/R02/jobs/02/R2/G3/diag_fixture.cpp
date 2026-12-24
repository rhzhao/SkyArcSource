static void test_probes(const Log& a){
    int k=a.final.kind==5?int(a.queries!=0):a.final.kind+2;
    uint id=k<2?0u:uint(a.final.id);
    for (int j=0;j<4;j++) {
        trace=Log{};
        G3Observation obs{};
        auto entry=j==0?da_entry:(j==1?dg_entry:(j==2?dia_entry:dig_entry));
        float3 rgb=entry(obs,f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
        REQUIRE(same(rgb,a.color));
        REQUIRE(trace.queries==a.queries);
        for (int i=0;i<a.queries;i++) {
            const auto &x=a.calls[i], &y=trace.calls[i];
            REQUIRE(x.kind==y.kind && same(x.origin,y.origin) && same(x.dir,y.dir));
            REQUIRE(x.lo==y.lo && x.hi==y.hi && x.d==y.d && x.id==y.id);
        }
        float4 color=metal::v4(rgb,1.f);
        float4 e=g3_encode(obs,219.f,color),c=g3_encodeC(obs,219.f,color);
        REQUIRE(bits(e.x)==(0xe0000000u|(uint(k)<<24u)|id));
        REQUIRE(bits(c.x)==(0xc0000000u|(uint(k)<<24u)|id));
        REQUIRE(bits(e.y)==bits(k<2?0.f:a.final.d));
        if(k==6) {
            REQUIRE(c.y==1.f||c.y==2.f||c.y==3.f);
            if (metal::fixedHeight>=0)
                REQUIRE(c.y==(metal::fixedHeight<.2f?1.f:((metal::fixedHeight>.2f && metal::fixedHeight<90.f)?3.f:2.f)));
        }
        else REQUIRE(bits(c.y)==bits(k<2?0.f:(k==5?f.city[id].w:f.air[id+18].w)));
        REQUIRE(same(g3_encode(obs,0.f,color).xyz,rgb) && g3_encodeC(obs,0.f,color).w==1.f);
        if(k>0) {
            entry(obs,f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
            REQUIRE(obs.kind==7u);
        }
    }
    for(int j=0;j<3;j++){
        trace=Log{};
        auto entry=j==0?gi_entry:(j==1?gis_entry:gt_entry);
        trace.color=entry(f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
        compare(a,trace);
        REQUIRE(trace.shades==(j==1?a.shades:(k>=2)));
        if(j==2) REQUIRE(trace.cityReads<=1);
        if(j==0) REQUIRE(same(a.final,trace.pick));
    }
    // Also exercise the two literal true-water consumers' shared body.
    Log ref;
    for (int j=0;j<3;j++){
        trace=Log{};
        auto ray=j==0?scene_ray:(j==1?gis_ray:gi_ray);
        trace.bounce=ray(f.pos,f.dir,.49f,130.f,true,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});
        trace.color=trace.bounce.rgb;
        if(!j) ref=trace;
        else {
            compare(ref,trace);
            REQUIRE(trace.shades==ref.shades && trace.airReads==ref.airReads &&
                    trace.cityReads==ref.cityReads && trace.decodes==ref.decodes);
        }
    }
}
