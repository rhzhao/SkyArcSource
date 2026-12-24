"""Independent import of immutable F4 texts, build to private review files, and static checks."""
import sys
import json
from collections import Counter
from difflib import unified_diff
from pathlib import Path
import runpy
from hashlib import sha256
from argparse import ArgumentParser
import assemble
import check
import gh
import patch

F=check.D/"jobs/F4/R2/F4"


def take_material(emit):
    lock=gh._read(F/"gh/fingerprints.json",gh.F4_LOCK)
    meta=json.loads(lock)
    for name,sha in meta["sources"].items():
        gh._read(F/name,sha)
        print("F4 reference",name,sha)
    # Evaluate the sealed pure helper once as a cross-check. Assembly itself
    # takes only the locally pinned text, never an unversioned external plugin.
    helper=runpy.run_path(str(F/"glass_patch.py"))["glass_block"]
    assemble.put("f4/lock.json",lock,emit)
    for name in patch._RT:
        a=(check.A1/name).read_text()
        item=meta["libraries"][Path(name).stem]
        record=gh._read(F/"gh/on"/name,item["on"])
        assert check.HASH(a)==item["input"] and helper(a,"on")==record
        assert check.HASH(helper(a,"split"))==item["split"]
        assert helper(a,"off")==""
        assemble.put("f4/"+name,record,emit)
        print("F4 verified",name,item["on"])


def verify(name,emit):
    a=(check.A1/name).read_text()
    assert gh.transform(a,"off")==a
    g=gh.winner(a,"split")
    assert gh.transform(a,"split")==patch.r1_transform(a,"split")
    assert gh.winner(a)==a and gh.winner(a,"on")==gh.transform(a)
    h=gh.transform(a)
    assert g==patch.r1_transform(a,"on")
    assert h==gh.transform(a,"on")
    block=(check.JOB/"f4"/name).read_text()
    assert h.replace(block+"\n\n","").replace(gh.NEW,gh.OLD)==g
    assert check.fn(h,"city_reflection")==check.fn(g,"city_reflection")
    assert check.fn(h,"g3_glass_ray").replace(gh.NEW,gh.OLD)==check.fn(g,"g3_glass_ray")
    for fn in ("scene_ray","terrainReturn","water_radiance","sea_fs","traffic_fs","airHit",
               "nativeAny","nativeHit","reliefHit","reflectedHit","vehicleBox","bed"):
        assert check.fn(h,fn)==check.fn(a,fn)
    for mode in ("on","off","split"):
        for old in (a+" ",h,g,patch.transform(a),patch.transform(a,"split"),patch.diagnostic(a,"G")):
            check.must_fail(lambda:gh.transform(old,mode))
    check.must_fail(lambda:gh.transform(a,"bad"))
    start="    float _e7 = bed(h_4.xz,"
    end="    metal::float3 n_30 = "
    land=check.fn(a,"terrainReturn")
    material=check.fn(h,"f4GlassReturn").replace("f4GlassReturn(","terrainReturn(")
    assert land[:land.index(start)]==material[:material.index("    F4BedCross heights = ")]
    assert land[land.index(end):]==material[material.index(end):]
    for t in ("fwidth(","dfdx(","dfdy(","[[","tracer.intersect(","query.reset("):
        assert a.count(t)==h.count(t)
    assemble.put("gh-full/"+name,h,emit)
    diff="".join(unified_diff(g.splitlines(True),h.splitlines(True),"R1-G/"+name,"GH/"+name))
    assemble.put("gh-diff/"+name+".diff",diff,emit)
    return {k:check.HASH(s) for k,s in (("A",a),("R1-G",g),("GH",h),("insert",block))}


def main():
    if not __debug__: raise SystemExit("assertions required")
    p=ArgumentParser(description=__doc__);p.add_argument("--emit",action="store_true")
    emit=p.parse_args().emit
    take_material(emit)
    sys.path.insert(0,str(check.D/"jobs/MSL/R2/M1"))
    import msl219 as m
    print("M1",check.HASH(Path(m.__file__).read_text()))
    for tag in ("apple","post"):
        a=(check.A1/(tag+".metal")).read_text()
        for mode in ("off","split","on"): assert gh.transform(a,mode)==a
    report={}
    for name in patch._RT:
        report[name]=verify(name,emit)
        a=(check.A1/name).read_text()
        g=gh.winner(a,"split")
        h=gh.transform(a)
        # Record the rejected pre-contract mapping as a negative control.
        bad_split=[r for r in m.check(a,g,"split",name[:-6]) if r["level"]=="FAIL"]
        assert len(bad_split)==5 and all("38 → 28" in r["msg"] for r in bad_split)
        print(name,"REJECT R1-G as pure split",len(bad_split),"FAIL; kept for algorithm pairing only")
        tests=[("A→"+mode,a,gh.transform(a,mode),mode) for mode in ("off","split","on")]
        tests.extend((("A→R1-G",a,g,"on"),("R1-G→GH",g,h,"on")))
        for label,base,result,mode in tests:
            out=m.check(base,result,mode,name[:-6])
            bad=[r for r in out if r["level"]=="FAIL"]
            print(name,label,"FAIL",len(bad),"WARN",dict(Counter((r["cat"],r["msg"].split()[0]) for r in out if r["level"]=="WARN")),flush=True)
            if bad: raise AssertionError(bad)
    assemble.put("gh.json",json.dumps(report,indent=2)+"\n",emit)
    print("PASS sealed R1 G parent, exact inverse, common water and entry bytes, isolated terrain winner")


if __name__=="__main__":main()
