"""Run static A1 invariants and CPU-only fixtures. All writes stay in this job."""
from collections import defaultdict, Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import patch as p

J = Path(__file__).resolve().parent
B = p.D / "baseline/A1"
T = J / "tmp"


def digest(text):
    return sha256(text.encode()).hexdigest()


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("unexpected acceptance")


def host(split, on, glass):
    def take(s, *names):
        return "\n".join(p._func(s, n) for n in names)
    common = take(split,"rotate","sat","noise","noise3_","fbm","bed","snow_coverage","slope_albedo")
    ridge = ("crags","snowpack","resort_sand","ridge_color","rock_face","night_rock")
    ref = take(split,*ridge,"f4HillsOriginal","hills","f4Slopes","f4TerrainMaterial","terrainReturn")
    trial = take(on,*ridge,"hills","f4Octaves","f4Slopes","f4TerrainMaterial","terrainReturn")
    reuse = p._part(glass,"struct F4BedCross {","Bounce f4GlassRay(")
    body = common + "\nnamespace reference {\n" + ref + "\n}\nnamespace trial {\n" + trial + "\n}\nnamespace glass {\n" + reuse + "\n}\n"
    body = body.replace("thread ", "").replace("constant ", "const ").replace("device ", "")
    for name, ctor in (("float2","v2"),("float3","v3"),("float4","v4"),("uint2","u2"),("int2","i2")):
        body = body.replace("metal::"+name+"(", "metal::"+ctor+"(")
    for typ in ("int2","float2"):
        body = body.replace("static_cast<metal::"+typ+">(", "metal::as_"+typ+"(")
    body = re.sub(r"(?<![\w.])(\d+\.\d+)(?![\w.])", r"\1f",body)
    return body


def run_fixture(body, names):
    source = (J/"fixture.cpp").read_text().replace("// @MSL@",body)
    binary = T/("fixture-"+digest(source)[:16])
    print("fixture", binary.name, *names, flush=True)
    env = dict(os.environ, TMPDIR=str(T), CLANG_MODULE_CACHE_PATH=str(T/"modules"))
    subprocess.run(["clang++","-std=c++17","-fno-modules","-ffp-contract=off","-fno-fast-math","-O0",
                    "-x","c++","-","-o",str(binary)],input=source.encode(),cwd=J,env=env,check=True)
    subprocess.run([str(binary)],cwd=J,env=env,check=True)


def compare(src, result, glass, mode):
    for name in ("reliefHit","scene_ray","city_ray","district_normal","terrain_irradiance","bed","fbm",
                 "snow_coverage","slope_albedo","water_radiance","ground_radiance","land_radiance"):
        assert p._func(src,name) == p._func(result,name), name
    for token in ("tracer.intersect(","opaque.intersect(","intersection_query<triangle_data>",
                  "accept_any_intersection(true)","metal::discard_fragment()","metal::dfdx(","metal::dfdy("):
        assert src.count(token)==result.count(token),token
    assert re.findall(r"\[\[.*?\]\]",src)==re.findall(r"\[\[.*?\]\]",result)
    assert not re.search("@[A-Z]+@",result)
    assert result.count("// duo219 ")==1
    if glass:
        for f in ("terrainReturn","landscape","hills"):
            assert p._func(src,f)==p._func(result,f)
        assert p._func(result,"f4GlassRay").replace("f4GlassRay","scene_ray").replace("f4GlassReturn","terrainReturn")==p._func(src,"scene_ray")
        assert p._func(result,"city_reflection").replace("f4GlassRay","scene_ray")==p._func(src,"city_reflection")
        if mode=="split":
            assert p._func(result,"f4GlassReturn").replace("f4GlassReturn","terrainReturn")==p._func(src,"terrainReturn")
    elif mode=="split":
        assert p._func(result,"f4HillsOriginal").replace("inline ","").replace("f4HillsOriginal","hills")==p._func(src,"hills")
        assert p._func(result,"f4TerrainMaterial").replace("inline ","").replace("f4TerrainMaterial","terrainReturn")==p._func(src,"terrainReturn")
        block=p._part(src,"            float _e1088 = fbm(","\n            if ((dist_16 > 2170.0)")
        assert p._func(result,"f4Slopes")==p._SPLIT+p.indent(p.dedent(block),"    ")+"\n}"
        assert src.count("metal::fwidth(")==result.count("metal::fwidth(")
    else:
        assert p._func(result,"f4Slopes").count("f4Octaves(")==3
        for entry in ("land_fs","mirror_land_fs","facade_fs","facade_clip_fs","terrain_fs","ridge_fs","mirror_ridge_fs"):
            text = p._func(result,entry)
            assert text.count("metal::fwidth(")==1
            assert text.index("metal::fwidth(")<text.find("metal::discard_fragment(") or "metal::discard_fragment(" not in text
        for name in ("hills","f4Slopes","landscape"):
            assert "metal::fwidth(" not in p._func(result,name)


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    T.mkdir(exist_ok=True)
    reject(p.apply,J)
    reject(p.apply,p.D/"baseline/src218")
    assert digest((B.parent/"A1.sha256").read_text())=="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
    hosts = defaultdict(list)
    originals, sets = {}, defaultdict(dict)
    for row in (B.parent/"A1.sha256").read_text().splitlines():
        fingerprint,name=row.split()
        src=(B/name).read_bytes().decode()
        assert digest(src)==fingerprint
        lib=Path(name).stem
        originals[lib]=src
        for kind,func in (("F4",p.transform),("Glass",p.transform_glass)):
            assert func(src,"off")==src
            if lib not in p.HASHES:
                assert func(src,"split")==func(src)==src
                continue
            reject(func, src+"\n")
            reject(func, src,"other")
            for mode in ("split","on"):
                out=func(src,mode)
                reject(func,out)
                reject(p.transform,out)
                reject(p.transform_glass,out)
                assert func(src,mode)==out
                compare(src,out,kind=="Glass",mode)
                sets[kind+"-"+mode][lib]=out
                print("PASS",kind,mode,lib,digest(out))
        if lib not in p.HASHES:
            print("PASS untouched",name,fingerprint)
            continue
        serial=p.transform_serial(src)
        a,b=sets["F4-split"][lib],sets["F4-on"][lib]
        assert b.replace(p._func(b,"f4Octaves"),p._func(serial,"f4Octaves")).replace("// duo219 F4 on","// duo219 F4 serial")==serial
        sets['F4-serial'][lib]=serial
        print("PASS F4 serial",lib,digest(serial))
        hosts[host(a,b,sets["Glass-on"][lib])].append(lib)
    for source,names in hosts.items():
        run_fixture(source,names)
    if "--m1" in sys.argv or "--emit" in sys.argv:
        sys.path.insert(0,str(p.D/"jobs/MSL/R1/M1"))
        import msl219
        print("M1 SHA256",digest(Path(msl219.__file__).read_text()))
        review={}
        for tag,contents in sets.items():
            trial, mode = tag.split("-")
            for lib in reversed(p.HASHES):
                func = p.transform if trial=="F4" else p.transform_glass
                expected = p.transform_serial(originals[lib]) if mode=="serial" else func(originals[lib],mode)
                assert expected == contents[lib]
            findings=msl219.check_texts(originals,contents,"on" if mode=="serial" else mode)
            review[tag]=findings
            print(tag,dict(Counter(d["level"] for d in findings)),flush=True)
            for d in findings:
                if d["lib"]=="hardware" or d["level"]=="FAIL":
                    print(d)
            assert all(d["level"]!="FAIL" for d in findings)
        if "--emit" in sys.argv:
            target=J/"evidence"
            target.mkdir(exist_ok=False)
            for tag,contents in sets.items():
                folder=target/tag
                folder.mkdir()
                for lib,src in contents.items():
                    (folder/(lib+".metal")).write_bytes(src.encode())
            (target/"M1.json").write_text(json.dumps(review,ensure_ascii=False,indent=2)+"\n")
            print("Wrote five independent sets, 25 MSL files and M1 findings")


if __name__=="__main__":
    main()
