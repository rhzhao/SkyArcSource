"""Independent city-only fixture, including in-place control, shadowed aircraft and water."""
import json
from pathlib import Path
import sys
from collections import Counter
from difflib import unified_diff
import check
import check_diag
import check_inplace
import inplace
import patch
import city_only as gc
from check import JOB,A1,HASH,fn,must_fail


def water(body):
    s=body[:body.index(inplace.GATE)]+body[body.index("    if (!(water_1) || (metal::abs(p_20.z)"):]
    while "if (g3Glass" in s:
        start=s.index("if (g3Glass")
        _,end=check_inplace.section(s,start)
        keep=""
        if s.startswith(" else {",end):
            keep,end=check_inplace.section(s,end)
        s=s[:start]+keep+s[end:]
    assert "gcCity" not in s and "g3" not in s
    return check_inplace.compact(s)


def build(a):
    # Select only A/GIS/GC, the raw terrain helpers, E/C and their observers.
    t=check_diag.build(a)
    src=gc.transform(a)
    dg=gc.diagnostic(a,"G")
    body=fn(src,"scene_ray").replace("Bounce scene_ray(","Bounce gi_ray(")
    probe=fn(dg,"scene_ray").replace("Bounce scene_ray(","Bounce dig_ray(")
    t=patch._one(t,fn(t,"gi_ray"),check_diag.convert(body))
    t=patch._one(t,fn(t,"dig_ray"),check_diag.convert(probe))
    t=t.replace("for (int j=0;j<4;j++)","for (int j=2;j<4;j++)")
    t=t.replace("for(int j=0;j<3;j++){\n        trace=Log{};\n        auto entry=",
                "for(int j=0;j<2;j++){\n        trace=Log{};\n        auto entry=")
    t=patch._one(t,"REQUIRE(trace.shades==(j==1?a.shades:(k>=2)));","""REQUIRE(trace.airReads==a.airReads);
        REQUIRE(trace.shades==a.shades-(j==0 && k==6 && a.shades>a.airReads+1 ? 1 : 0));
        if(!j) REQUIRE(trace.decodes==trace.airReads+(k==5));""")
    t=t.replace("if(j==0) REQUIRE(same(a.final,trace.pick));","")
    t=t.replace("Log a=run(0),gs=run(1),g=run(2);","Log a=run(0),g=a;")
    t=t[:t.index("    compare(a,gs);")]+"""    test_probes(a);
    if(kind>=0) REQUIRE(a.final.kind==kind&&a.final.id==id);
    if(kind>=0) printf("  %-27s kind=%d id=%d d=%.9g\\n",name,kind,id,a.final.d);
"""+t[t.index("    n++;\n    return g;"):]
    t=t.replace("A/GS/G/GIS/GI/GT, true-water, four GP observers","A/GIS/GC, true-water, two GP observers")
    return t


def main():
    if not __debug__: raise SystemExit("assertions required")
    sys.path.insert(0,str(check.D/"jobs/MSL/R2/M1"))
    import msl219 as m
    print("M1",HASH(Path(m.__file__).read_text()))
    table={key:{} for key in ("A-E","G-E","A-C","G-C")}
    production={}
    for n in ("apple.metal","post.metal"):
        a=(A1/n).read_text()
        assert gc.transform(a)==gc.diagnostic(a,"A")==gc.diagnostic(a,"G")==a
    cases={}
    for i,name in enumerate(patch._RT,1):
        a=(A1/name).read_text()
        s=gc.transform(a)
        assert gc.transform(a,"off")==a and gc.transform(a,"split")==inplace.transform(a,"split")
        for mode in ("off","split","on"):
            must_fail(lambda:gc.transform(a+" ",mode))
            must_fail(lambda:gc.transform(s,mode))
        production[str(i)]=HASH(s)
        assert water(fn(s,"scene_ray"))==check_inplace.compact(fn(a,"scene_ray"))
        assert s.replace("// duo219 G3 GC glass city only\n"+fn(s,"scene_ray"),fn(a,"scene_ray"))==a
        assert s.count("scene_ray(")==4 and "g3_glass_ray" not in s
        if i==1:
            (JOB/"GC.hardware.diff").write_text("".join(unified_diff(a.splitlines(True),s.splitlines(True),"A/"+name,"GC/"+name)))
        variants={"GC":s}
        for label,row in table.items():
            d=gc.diagnostic(a,label[0],"M5-ID" if label[-1]=="E" else "G3-MAT")
            row[str(i)]=HASH(d)
            variants[label]=d
        for key,v in variants.items():
            results=m.check(a,v,"on",name[:-6])
            assert not [r for r in results if r["level"]=="FAIL"],results
            print(name,key,"WARN",dict(Counter((r["cat"],r["msg"].split()[0]) for r in results if r["level"]=="WARN")),flush=True)
        cases.setdefault(build(a),[]).append(name)
    for body,names in cases.items():
        for flags in (["-O0","-ffp-contract=off"],["-O1","-ffp-contract=fast"],["-O1","-ffast-math","-ffp-contract=fast"]):
            print(*names,*flags,flush=True)
            check.compile_run(body,flags)
    for filename,payload in (("gc.json",table),("gc_production.json",production)):
        data=json.dumps(payload,indent=2)+"\n"
        dest=JOB/filename
        if dest.exists(): assert dest.read_text()==data
        else: dest.write_text(data)
        print(filename,HASH(data))


if __name__=="__main__":
    main()
