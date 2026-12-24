"""Host-only GI/GIS, GT, GP/EC replay from final regular and diagnostic functions."""
from pathlib import Path
import re
import check
import patch
import inplace
from check import fn, JOB, A1


def convert(s):
    s=check.convert(s)
    for old,new in (("static_cast<metal::float2>", "metal::v2"),
                    ("static_cast<metal::int2>", "metal::i2"),
                    ("metal::int2(", "metal::i2("),("metal::uint2(", "metal::u2(")):
        s=s.replace(old,new)
    return s


def texture_shim(a, body):
    template=(JOB/"fixture.cpp").read_text()
    template=patch._one(template,"template<class T,access A> struct texture2d {};",(JOB/"texture.cpp").read_text())
    template=template[:template.index("static Bounce terrainReturn(")] + """static Bounce rawTerrainReturn(float3,float3,float,bool,const Globals&,Texture,metal::sampler,Texture,Texture);
static Bounce terrainReturn(float3 p,float3 r,float d,bool water,const Globals& g,Texture n,metal::sampler s,Texture h,Texture mask){
    auto result=rawTerrainReturn(p,r,d,water,g,n,s,h,mask);
    note(4,trace.landId,d,metal::v4(result.rgb,float(water)),{});
    return result;
}
template<typename T> T as_type(uint x){return __builtin_bit_cast(T,x);}
static uint bits(float x){return __builtin_bit_cast(uint,x);}

""" + template[template.index("/* SELECTED MSL */"):]
    helpers=[line for line in a.splitlines() if line.startswith(("constant float SNOW_","constant uint PERIOD_SUNSET_RIDGES"))]
    helpers.extend(fn(a,n) for n in ("period_has","no_direct_sun","noise","bed","snow_coverage","slope_albedo"))
    helpers.append(fn(a,"terrainReturn").replace("Bounce terrainReturn(","Bounce rawTerrainReturn("))
    return template.replace("/* SELECTED MSL */",body+"\n"+convert("\n".join(helpers))+"\n/* MORE */")


def build(a):
    gs,g=patch.transform(a,"split"),patch.transform(a)
    template=texture_shim(a,check.host_source(a,gs,g))
    da,dg=patch.diagnostic(a,"A"),patch.diagnostic(a,"G")
    dia,dig=inplace.diagnostic(a,"A"),inplace.diagnostic(a,"G")
    dc=patch.diagnostic(a,"A","G3-MAT")
    extra=[da[da.index("struct G3Observation {"):da.index("Bounce g3obs_scene_ray(")],
           dc[dc.index("inline metal::float4 g3_encode"):dc.index("Bounce g3obs_terrainReturn(")].replace("g3_encode(","g3_encodeC("),
           fn(dg,"g3obs_g3_air_shade")]
    for prefix,s,name in (("da",da,"g3obs_scene_ray"),("dg",dg,"g3obs_g3_glass_ray"),
                          ("dia",dia,"scene_ray"),("dig",dig,"scene_ray"),
                          ("gi",inplace.transform(a),"scene_ray"),("gis",inplace.transform(a,"split"),"scene_ray"),
                          ("gt",patch.retain_tint(a,"on"),"g3_glass_ray")):
        body=fn(s,name).replace(name+"(",prefix+"_ray(")
        if prefix=="gi":
            body=body.replace(inplace.TAIL,"    if (g3Glass) trace.pick={int(best.kind),int(best.primId),best.d};\n"+inplace.TAIL)
        entry=fn(s,"city_reflection").replace("city_reflection(",prefix+"_entry(").replace(name+"(",prefix+"_ray(")
        if prefix in ("gi","gis","gt"):
            entry=entry.replace("return metal::mix(background, _e41.rgb,", "trace.bounce=_e41; return metal::mix(background, _e41.rgb,")
        extra.extend((body,entry))
    template=template.replace("/* MORE */",convert("\n".join(extra)))
    template=template.replace("static int n=0;",(JOB/"diag_fixture.cpp").read_text()+"\nstatic int n=0;")
    template=template.replace("compare(a,gs);compare(a,g);","compare(a,gs);compare(a,g);test_probes(a);")
    template=template.replace("int fixed=n;", """G3Observation obs{};
    g3_observe(obs,6u,16777215.f,12.f,3.f);REQUIRE(obs.prim==0xffffffu);
    g3_observe(obs,6u,16777216.f,12.f,3.f);REQUIRE(obs.kind==7u);
    g3_observe(obs,6u,2.f,12.f,3.f);REQUIRE(obs.kind==7u);
    float edges[]={0.f,nextafterf(.2f,0.f),.2f,nextafterf(.2f,1.f),nextafterf(90.f,0.f),90.f,1600.f};
    for(float h:edges){
        f=Fixture{};f.pos={2160,0,-2430};f.g.eye.z=-2430;f.g.eye.x=2160;
        f.land={6.01f,80};metal::fixedHeight=h;check("terrain-branch",4,80);
    }
    metal::fixedHeight=-1.f;
    f=Fixture{};f.land={10.f,9};f.pos.y=4096;f.g.eye.y=4096;f.dir.y=.026f;
    check("water-rise-rounded",4,9);
    f.dir.y=nextafterf(.026f,1.f);check("water-rise-plus-ulp",4,9);
    f.pos.z=7750;f.g.eye.z=7750;f.wall(7.f,8);check("water-city-cutoff",3,8);
    int fixed=n;""")
    return template.replace("A/GS/G CPU replays","A/GS/G/GIS/GI/GT, true-water, four GP observers, E/C CPU replays")


def main():
    if not __debug__: raise SystemExit("assertions required")
    cases={}
    for name in patch._RT:
        cases.setdefault(build((A1/name).read_text()),[]).append(name)
    print("distinct bodies",len(cases))
    for content,libs in cases.items():
        for flags in (["-ffp-contract=off","-O0"],["-ffp-contract=fast","-O1"]):
            print(*libs, *flags,flush=True)
            check.compile_run(content,flags)


if __name__=="__main__":
    main()
