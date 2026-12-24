"""Independent final-RGB check without the host fixture's per-candidate logging."""
import patch
import check


def build(a):
    # Keep triangle and texture inputs, remove synthetic recording and test counters.
    body=(check.JOB/"fixture.cpp").read_text()
    start=body[:body.index("static Bounce rawTerrainReturn(")]
    start=patch._one(start,"template<class T,access A> struct texture2d {};",
                     (check.JOB/"texture.cpp").read_text().replace("++reads;",""))
    start=start.replace("trace.landId=t.id;","").replace("record(k,r,t);","")
    start=start.replace("record(6,r,{0,-1});","").replace("trace.skies++;","")
    start=start[:start.index("struct Pick {")]+start[start.index("struct Triangle {"):]
    start=start[:start.index("static void record(")]+start[start.index("template<class T> struct intersector"):]
    helpers=[line for line in a.splitlines() if line.startswith(
        ("constant float SNOW_","constant uint PERIOD_SUNSET_RIDGES"))]
    names=("rotate","sat","vehicleBox","airHit","vehiclePaint","surface_hit","air_intersection",
           "flying","nativeAny","nativeHit","reflectedHit","material","city_query","city_ray",
           "building_light","reliefHit","period_has","no_direct_sun","noise","bed","snow_coverage",
           "slope_albedo","terrainReturn","scene_ray")
    helpers.extend(check.fn(a,n) for n in names)
    for mode,tag in (("off","a"),("split","gs"),("on","g")):
        entry=check.fn(patch.transform(a,mode),"city_reflection")
        helpers.append(entry.replace("city_reflection(",tag+"_entry("))
    source=start+check.convert("\n".join(helpers))
    assert all(word not in source for word in ("trace.","note(","record(","G3Observation","G3Candidate"))
    source+="\n"+body[body.index("static uint seed="):body.index("int main()")]
    source+="""static uint bits(float x){return __builtin_bit_cast(uint,x);}
int main(){
    uint delta[2]={};
"""+body[body.index("    for(int i=0;i<32768;i++){"):body.index('        Log sample=check("seeded");')]
    for tag in ("a","gs","g"):
        source+="        auto "+tag+"="+tag+"_entry(f.pos,f.normal,f.dir,.49f,f.sky,f.g,{},{},{},{},f.air,{0},{3},f.city,{4},{},{});\n"
    return source+r"""
        for(int j=0;j<2;j++) {
            auto candidate=j==0?gs:g;
            for(int k=0;k<3;k++) {
                if(bits(a[k])!=bits(candidate[k])) {
                    if(!delta[j]) printf("first differing RGB arm=%d seed=%d channel=%d %08x vs %08x\n",
                                         j,i,k,bits(a[k]),bits(candidate[k]));
                    ++delta[j];
                    break;
                }
            }
        }
    }
    printf("CPU no internal observer, 32768 inputs: GCS3 delta %u GC3 delta %u\n",delta[0],delta[1]);
    return int(delta[0]||delta[1]);
}
"""


if __name__=="__main__":
    if not __debug__: raise SystemExit("assertions required")
    cases={}
    for name in patch._RT:
        cases.setdefault(build((check.A1/name).read_text()),[]).append(name)
    for content,names in cases.items():
        for flags in (["-O1","-ffast-math","-ffp-contract=fast"],["-O2","-ffast-math","-ffp-contract=fast"]):
            print(*names,*flags,check.HASH(content),flush=True)
            check.compile_run(content,flags)
