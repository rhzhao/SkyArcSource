"""End-to-end host replay of the composed GH glass consumer, including world changes."""
import os
import subprocess
import tempfile
from pathlib import Path
import check
from check import fn,JOB,A1
import check_diag
import gh
import patch


def build(a):
    g=gh.winner(a,"split")
    h=gh.transform(a)
    gs=gh.transform(a,"split")
    t=check_diag.texture_shim(a,check.host_source(a,gs,g))
    t=patch._one(t,"static uint grid=","static unsigned long long addresses[20];\nstatic uint grid=")
    t=patch._one(t,"        ++reads;","""        REQUIRE(reads<20);
        addresses[reads++]=(static_cast<unsigned long long>(p.x)<<32u)|p.y;""")
    # The material and winning call are taken directly from the combined text.
    block=h[h.index("// Standalone F4 glass research path."):h.index("Bounce g3_glass_ray(")]
    block=block.replace("Bounce f4GlassReturn(", "Bounce exactF4GlassReturn(")
    hook="""static Bounce f4GlassReturn(float3 p,float3 r,float d,bool water,const Globals& g,Texture n,metal::sampler s,Texture h,Texture mask){
    REQUIRE(!water);
    auto out=exactF4GlassReturn(p,r,d,water,g,n,s,h,mask);
    note(4,trace.landId,d,metal::v4(out.rgb,float(water)),{});
    return out;
}
"""
    new=fn(h,"g3_glass_ray").replace("g3_glass_ray(","gh_ray(")
    new=patch._one(new,"if (best.kind == terrainKind)","trace.pick={int(best.kind),int(best.primId),best.d}; if (best.kind == terrainKind)")
    entry=fn(h,"city_reflection").replace("city_reflection(","gh_entry(").replace("g3_glass_ray(","gh_ray(")
    entry=patch._one(entry,"return metal::mix(background, _e41.rgb,", "trace.bounce=_e41; return metal::mix(background, _e41.rgb,")
    t=patch._one(t,"/* MORE */",check_diag.convert(block)+hook+check_diag.convert(new+"\n"+entry))
    t=patch._one(t,"static int n=0;",(JOB/"gh_fixture.cpp").read_text()+"\nstatic int n=0;")
    t=patch._one(t,"    trace=Log{};\n    auto entry=mode", "    trace=Log{}; metal::reads=0;\n    auto entry=mode")
    t=patch._one(t,"    compare(a,gs);compare(a,g);","""    compare(a,gs);
    compare_gh(a,g);
#ifdef LOCALIZE_FAST
    if(a.final.kind<3){Log aa=a;aa.bounce.rgb=g.bounce.rgb;aa.color=g.color;compare(aa,g);}
    else compare(a,g);
#else
    compare(a,g);
#endif""")
    return t[:t.index('    printf("PASS')]+(JOB/"gh_cases.cpp").read_text()+"}\n"


def negatives(body):
    for label,old,new in (("wrong shared corner","(side == 1) ? b :","(side == 1) ? c :"),
                          ("wrong clamp gate","bool adjacent = share && metal::all(static_cast",None)):
        if new is None:
            start=body.index("bool adjacent = share")
            end=body.index(";",start)
            text=body[:start]+"bool adjacent = true"+body[end:]
        else:
            text=patch._one(body,old,new)
        tmp=JOB/"tmp"
        target=Path(tempfile.mkdtemp(prefix="gh-mut-",dir=tmp))/"host"
        subprocess.run(["clang++","-std=c++17","-fno-modules","-O0","-ffp-contract=off","-x","c++","-","-o",str(target)],
            input=text.encode(),cwd=JOB,env=dict(os.environ,TMPDIR=str(tmp)),check=True)
        result=subprocess.run([str(target)],capture_output=True,text=True,cwd=JOB)
        assert result.returncode==1 and "failed" in result.stderr
        print("REJECT",label,result.stderr.strip())


def main():
    if not __debug__: raise SystemExit("assertions required")
    cases={}
    for name in patch._RT:
        a=(A1/name).read_text()
        cases.setdefault(build(a),[]).append(name)
    print("distinct CPU bodies",len(cases))
    for t,names in cases.items():
        for flags in (["-O0","-ffp-contract=off"],["-O1","-ffp-contract=fast"],
                      ["-O1","-ffast-math","-ffp-contract=fast","-DLOCALIZE_FAST"]):
            print(*names,*flags,flush=True)
            check.compile_run(t,flags)
    negatives(next(iter(cases)))


if __name__=="__main__": main()
