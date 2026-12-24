"""Fail closed on drift, release/probe mix-ups and changes outside glass."""
from collections import Counter
import json
from pathlib import Path
import sys
import patch
import probe
from check import fn, must_fail
from freeze import A1,D,JOB,PLANES,MODES,digest,production,planes


def audit_formal(a,s,mode):
    e0 = fn(a,"city_reflection")
    e = fn(s,"city_reflection")
    prefix, suffix = e0.split(next(x for x in e0.splitlines() if patch._CALL in x))
    assert e.startswith(prefix) and e.endswith(suffix)
    assert patch._one(s,e,e0)==a
    assert s.count(patch._MARK)==1 and s.count("scene_ray(")==3
    assert e.count("flying(")==e.count("city_ray(")==e.count("building_light(")==1
    assert e.count("reliefHit(")==e.count("terrainReturn(")==1
    assert "surfaceColors[" not in e and "vehicleColors[" not in e
    assert "const bool water_1 = false;" in e
    assert "float limit_6 = metal::min(reach_5, g3Limit);" in e
    assert "if (_e43.d < limit_6) {" in e
    assert "if (((r_3.y <= 0.78)" in e and "(_e65 > 6.0)" in e
    assert "reliefHit(p_20, r_3, _e70, 6.0, nativeRelief)" in e
    seq=["flying(", "city_ray(", "reliefHit(", "terrainReturn(", "extinction_1 = ", "return metal::mix(background,"]
    if mode=="split":
        seq.insert(2,"building_light(")
        assert "g3City" not in e
    else:
        seq[2:2]=["hit_3.d = _e43.d;", "g3City = true;"]
        seq[-2:-2]=["hit_3 = _e89;", "g3City = false;", "if (g3City) {", "building_light("]
        assert e.count("g3City = false;")==2
        e=e.replace("bool g3City = false;","")
    positions=[e.index(token) for token in seq]
    assert positions==sorted(positions)
    scene=fn(a,"scene_ray")
    for first in ("metal::float3 _e47 = building_light(", "hit_3 = Bounce {_e43.d,",
                  "float _e95 =", "float _e102 =", "float extinction_1 =", "hit_3.weight = "):
        assert next(line.strip() for line in scene.splitlines() if first in line) in e
    for token in ("tracer.intersect(", "opaque.intersect(", "intersection_query<triangle_data>",
                  "force_opacity(", "accept_any_intersection(true)", "commit_triangle_intersection(",
                  "sample(", "dfdx(", "dfdy(", "fwidth(", "[[buffer(", "[[sampler(", "[[texture("):
        assert a.count(token)==s.count(token),token


def guard(a,s):
    for name in ("air_intersection","flying","vehiclePaint","city_query","city_ray","reflectedHit",
                 "material","surface_hit","building_light","reliefHit","terrainReturn","bed",
                 "scene_ray","water_radiance","airHit","nativeHit","nativeAny"):
        assert fn(a,name)==fn(s,name),name
    assert "g3Unused" not in s and "g3_glass_ray(" not in s and "vehiclePaint(-" not in s
    assert "g3_air_shade" not in s and "f4Glass" not in s and "g3_frame" not in s


def main():
    if not __debug__: raise SystemExit("requires asserts")
    manifest=(A1.parent/"A1.sha256").read_bytes()
    assert digest(manifest)=="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
    for row in manifest.decode().splitlines():
        h,name=row.split()
        assert digest((A1/name).read_bytes())==h
    for root in (JOB,D/"baseline/src218"):
        must_fail(lambda:patch.apply(root))
    assert digest((JOB/"patch.py").read_bytes())==probe.PATCH
    production(); planes()
    results=json.loads((JOB/"gc3.json").read_text())
    assert len({x for plane in results.values() for x in plane.values()})==20
    if "--m1" in sys.argv[1:] or "--m1-r3" in sys.argv[1:]:
        revision="R3" if "--m1-r3" in sys.argv[1:] else "R2"
        sys.path.insert(0,str(D/"jobs/MSL"/revision/"M1"))
        import msl219 as m
        print("M1",digest(Path(m.__file__).read_bytes()))
    else:
        m=None
    for name in ("apple.metal","post.metal"):
        a=(A1/name).read_text()
        for mode,_ in MODES:
            assert patch.transform(a,mode)==a
        for plane in PLANES:
            assert probe.diagnostic(a,plane[0],"M5-ID" if plane[-1]=="E" else "G3-MAT")==a
        print("PASS unchanged",name)
    for i,name in enumerate(patch._RT,1):
        a=(A1/name).read_text()
        variants={}
        for mode,tag in MODES:
            s=patch.transform(a,mode)
            must_fail(lambda:patch.transform(a+" ",mode))
            must_fail(lambda:patch.transform(a.replace("0.002f","0.003f",1),mode))
            if mode=="off":
                assert a==s
            else:
                assert s==(JOB/"full"/tag/name).read_text()
                audit_formal(a,s,mode)
                guard(a,s)
                for other,_ in MODES:
                    must_fail(lambda:patch.transform(s,other))
                must_fail(lambda:probe.diagnostic(s,"A"))
            variants[tag]=s
        for old in ("G","GI","GC","GH","GCS3","GC3","R1","R2","on "):
            must_fail(lambda:patch.transform(a,old))
        for bad,what in (("G","RGB"),("GI","M5-ID"),("GC","G3-MAT")):
            must_fail(lambda:probe.diagnostic(a,bad,what))
        for tag in PLANES:
            s=probe.diagnostic(a,tag[0],"M5-ID" if tag[-1]=="E" else "G3-MAT")
            assert digest(s)==results[tag][str(i)]
            assert (JOB/"diagnostic/GC3"/tag/name).read_text()==s
            guard(a,s)
            assert s.count("g3_commit(obs,")==1 and s.count("g3_encode(obs,")==24
            assert s.count("g3obs_flying(")==2 and s.count("g3obs_city_ray(")==2
            entry=fn(s,"city_reflection")
            assert entry.index("return background;")<entry.index("G3Candidate winner =")<entry.index("g3_commit(obs,")<entry.index("return metal::mix(background,")
            assert ("g3obs_scene_ray(winner," in entry)==(tag[0]=="A")
            variants[tag]=s
        for tag in ("A","G"):
            e,c=variants[tag+"-E"],variants[tag+"-C"]
            assert patch._one(patch._one(e,"uint word = 0xe0000000u","uint word = 0xc0000000u"),
                              "as_type<float>(word), obs.distance","as_type<float>(word), obs.tag")==c
        for helper in ("g3obs_terrainReturn","g3obs_flying","g3obs_air_intersection","g3obs_city_query","g3obs_city_ray"):
            assert len({fn(variants[key],helper) for key in PLANES})==1
        for field in ("gc3.json","gc3_production.json","gc3_deltas.json"):
            if "--peers" in sys.argv[1:]:
                assert (JOB/field).read_bytes()==(JOB.parent/"G1"/field).read_bytes()
        print("PASS",name,"only glass statement changed; symmetric GP helpers and E/C encoding")
        if m:
            for tag,s in variants.items():
                issues=m.check(a,s,dict((label,mode) for mode,label in MODES).get(tag,"on"),name[:-6])
                assert not [x for x in issues if x["level"]=="FAIL"],issues
                warnings=Counter((x["cat"],x["where"]) for x in issues if x["level"]=="WARN")
                print(" ",name,tag,"WARN",dict(warnings),flush=True)
    if "--peers" in sys.argv[1:]:
        print("PASS G1 copies: 3 byte-identical registries")
    print("PASS static; no Metal compilation or GPU results")


if __name__=="__main__":
    main()
