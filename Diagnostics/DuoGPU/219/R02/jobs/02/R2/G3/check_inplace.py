"""Check the four-plane wire and prove the production water specialization by removal of literal false blocks."""
import json
from pathlib import Path
import re
import sys
from textwrap import dedent
from collections import Counter
import patch
import check
import inplace

ENTRY = "metal::float3 city_reflection"
KERNELS = ("airHit", "nativeHit", "nativeAny", "reliefHit", "reflectedHit", "vehicleBox")


def section(text,start):
    b = text.index("{", start)
    n = 0
    for i in range(b,len(text)):
        n += (text[i] == "{") - (text[i] == "}")
        if n==0:
            return text[b+1:i],i+1
    raise ValueError("unclosed block")


def project_water(msg):
    # Set !water_1 to false, remove its dead branch and dead local state.
    body = msg[:msg.index(inplace.GATE)] + msg[msg.index(inplace.START):]
    assert body.count("if (g3Glass)") == 5
    while "if (g3Glass)" in body:
        start=body.index("if (g3Glass)")
        _,end=section(body,start)
        keep=""
        if body.startswith(" else {",end):
            keep,end=section(body,end)
        body=body[:start]+keep+body[end:]
    assert "best" not in body and "g3" not in body
    return body


def compact(s):
    return re.findall(r"[A-Za-z0-9_.]+|[!=><&|]{1,2}|[^\s]",s)


def proof(a):
    c=inplace.transform(a,"split")
    g=inplace.transform(a)
    baseline=check.fn(a,"scene_ray")
    restored=check.fn(c,"scene_ray").replace(inplace.GATE,"").replace("g3Glass","!(water_1)")
    assert restored==baseline
    assert compact(project_water(check.fn(g,"scene_ray"))) == compact(baseline)
    for s in (c,g):
        before=a[:a.index(baseline)]
        after=a[a.index(baseline)+len(baseline):]
        assert s.startswith(before) and s.endswith(after)
        assert s.count("scene_ray(")==4 and not any(
            k in s for k in ("g3_glass_ray", "g3obs_", "as_type<float>(word)", "G3Observation"))
        for n in KERNELS+("traffic_fs","city_reflection","sea_fs","water_radiance","terrainReturn"):
            assert check.fn(a,n)==check.fn(s,n),n
        for mode in ("off","split","on"):
            check.must_fail(lambda:inplace.transform(s,mode))
            check.must_fail(lambda:inplace.transform(a+" ",mode))


def main():
    if not __debug__:
        raise SystemExit("assertions required")
    sys.path.insert(0, str(check.D/"jobs/MSL/R2/M1"))
    import msl219 as m
    print("M1",check.HASH(Path(m.__file__).read_text()))
    prod=json.loads((check.JOB/"gi_production.json").read_text())
    assert check.HASH((check.JOB/"inplace.py").read_text())==prod["inplace"]
    assert check.HASH((check.JOB/"patch.py").read_text())==prod["patch"]
    print("inplace.py",prod["inplace"])
    for tag in ("apple","post"):
        a=(check.A1/(tag+".metal")).read_text()
        for mtype in ("off","split","on"):
            assert inplace.transform(a,mtype)==a
        for arm in ("A","G"):
            assert inplace.diagnostic(a,arm)==a
    r1=(check.D/"jobs/02/R1/G3/replay.log").read_text()
    for i,name in enumerate(patch._RT,1):
        a=(check.A1/name).read_text()
        assert f"{name} GS {check.HASH(patch.r1_transform(a,'split'))} G {check.HASH(patch.r1_transform(a))}" in r1
        assert inplace.transform(a,"off")==a
        proof(a)
        print("PASS",name,"R1 GS/G SHA, GIS inverse, GI true-water token stream, production callers unchanged",flush=True)
        variants={"GIS":inplace.transform(a,"split"),"GI":inplace.transform(a)}
        for key,s in variants.items():
            assert prod["production"][key][str(i)]==check.HASH(s)
        for family,mod in (("g3",patch),("gi",inplace)):
            table=json.loads((check.JOB/(family+".json")).read_text())
            for arm in ("A","G"):
                e=mod.diagnostic(a,arm,"M5-ID")
                c=mod.diagnostic(a,arm,"G3-MAT")
                assert e.replace("0xe0000000u","0xc0000000u").replace("as_type<float>(word), obs.distance,","as_type<float>(word), obs.tag,")==c
                for key,s in ((arm+"-E",e),(arm+"-C",c)):
                    assert check.HASH(s)==table[key][str(i)]
                    for n in KERNELS:
                        assert check.fn(a,n)==check.fn(s,n)
                    assert s.count("g3_encode(obs,")==24
                    assert s.count("G3Observation obs = {};")==13
                    assert "g3_encode(" not in check.fn(s,"facade_clip_fs")
                    assert "g3_encode(" not in check.fn(s,"mirror_land_fs")
                    for call, count in (("city_reflection",2),("facade_glass",4),
                                        ("district_paving",1),("kovik_surface",1),("landscape",5)):
                        assert s.count("= "+call+"(obs, ")==count
                    if family=="gi":
                        assert s.count("= scene_ray(g3Unused, ")==2 and s.count("= scene_ray(obs, ")==1
                        variants[key]=s
        for key,s in variants.items():
            seen=m.check(a,s,"split" if key=="GIS" else "on",name[:-6])
            warnings=Counter((r["cat"],r["msg"].split()[0]) for r in seen if r["level"]=="WARN")
            print(name,key,"WARN",dict(warnings))
            assert not [r for r in seen if r["level"]=="FAIL"],seen
            if key=="GIS": assert not warnings
        print("PASS",name,"GI/GIS, A/G and A/GI E/C wire + M1 unwaived GI checks",flush=True)


if __name__=="__main__":
    main()
