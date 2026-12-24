"""Offline F4 R3 source checks. Invoked only from this isolated job."""
import difflib
import json
import re
import sys
import tempfile
from collections import Counter
from hashlib import sha256
from pathlib import Path
from textwrap import dedent, indent
from unittest.mock import patch as mock
import core as c
import glass_patch
import patch

J=Path(__file__).resolve().parent
B=c.D/"baseline/A1"
T=J/"tmp"
ARMS={"F4":patch.transform, "Shore":patch.transform_shore, "Life":patch.transform_life,
      "Sand":patch.transform_sand, "City":patch.transform_city, "Runway":patch.transform_runway,
      "Fine":patch.transform_fine, "Blend":patch.transform_blend, "Glass":glass_patch.transform}


def sha(raw):
    return sha256(raw).hexdigest()


def reject(func,*args,err=ValueError):
    try:
        func(*args)
    except err:
        return
    raise AssertionError("unexpected acceptance")


def atomic_checks():
    for fn in (patch.apply,glass_patch.apply):
        reject(fn,J)
        reject(fn,c.D/"baseline/src218")
    trial=Path(tempfile.mkdtemp(dir=T))/"batch"
    paths={f"arm{i//5}/{i}.metal":str(i).encode() for i in range(10)}
    original=Path.open
    def fault(path,*args,**kwargs):
        if path.name=="5.metal":
            raise OSError("injected write failure")
        return original(path,*args,**kwargs)
    read=Path.read_bytes
    def corrupt(path):
        return b"bad" if path.name=="2.metal" else read(path)
    def race(path,target):
        target.mkdir()
        raise FileExistsError("injected race")
    for method,handler in (("open",fault), ("read_bytes",corrupt), ("rename",race)):
        with mock.object(Path,method,handler):
            reject(c._stage,trial,paths,err=OSError)
        assert not list(trial.parent.glob(".f4-unpublished-*"))
        if method=="rename":
            assert trial.is_dir() and not list(trial.iterdir())
            trial=trial.parent/"retry"
        else:
            assert not trial.exists()
    reject(c._stage,trial,{"../bad":b"x"})
    c._stage(trial,paths)
    reject(c._stage,trial,paths,err=FileExistsError)
    assert not list(trial.parent.glob(".f4-unpublished-*"))
    assert all((trial/name).read_bytes()==raw for name,raw in paths.items())
    print("PASS sixth-write error, corrupt read, competing rename, path escape, collision, retry and roots")


def compare(src,out,tag,mode):
    unchanged=["reliefHit","scene_ray","city_ray","district_normal","terrain_irradiance","bed","fbm",
               "snow_coverage","slope_albedo","water_radiance","ground_radiance","land_radiance",
               "terrainReturn","no_direct_sun","period_has","sunset","at_night","night_scene","hills",
               "snowpack","rock_face","night_rock","ridge_fs","mirror_ridge_fs","land_fs",
               "mirror_land_fs","terrain_fs","facade_fs","facade_clip_fs","sea_fs","land_vs",
               "street_contact","runway","park_turf","noise","noise3_"]
    for name,arm in (("city_reflection","Glass"),("ridge_color","F4"),("crags","Fine"),
                     ("resort_sand","Sand"),("neighbourhood","City")):
        if tag!=arm or (mode=="split" and tag!="Glass"):
            unchanged.append(name)
    for name in unchanged:
        assert c._func(src,name)==c._func(out,name),name
    assert re.findall(r"\[\[.*?\]\]",src)==re.findall(r"\[\[.*?\]\]",out)
    assert out.count("// duo219 ")==1
    for name in ("noise","noise3_"):
        assert "metal::level(0.0)" in c._func(src,name)
    if tag=="Glass":
        assert c._func(src,"landscape")==c._func(out,"landscape")
        ray=c._func(out,"f4GlassRay")
        assert ray.count("f4GlassReturn(p_20, r_3, _e72.x, false,")==1
        assert ray.replace("f4GlassRay","scene_ray").replace("f4GlassReturn(p_20, r_3, _e72.x, false,","terrainReturn(p_20, r_3, _e72.x, water_1,")==c._func(src,"scene_ray")
        assert out.count("f4GlassRay(")==out.count("f4GlassReturn(")==2
        assert out.count("f4GlassRay(o_3, ray_6, fp_2, dist_15, false,")==1
        assert c._func(out,"city_reflection").replace("f4GlassRay","scene_ray")==c._func(src,"city_reflection")
        block=glass_patch.glass_block(src,mode)
        assert block+"\n\nBounce f4GlassRay(" in out
        assert "[[" not in block and "reliefHit(" not in block and "duo219" not in block
        ret=c._func(out,"f4GlassReturn").replace("f4GlassReturn","terrainReturn")
        orig=c._func(src,"terrainReturn")
        if mode=="split":
            assert ret==orig
        else:
            assert "if (water) {\n        return terrainReturn(" in ret
            assert ret.split(") {")[0]==orig.split(") {")[0]
            assert ret.split("metal::float3 n_30 = ")[1]==orig.split("metal::float3 n_30 = ")[1]
            assert block.count("f4BedUV(")==6 and block.count("bool adjacent =")==4
            assert block.count("volatile float rounded =")==4
            assert block.count("height_tex.read(")==block.count(", 0).x;")==20
        return
    assert "f4Glass" not in out
    if tag=="Blend":
        assert "f4Slopes(" not in out
        clone=c._func(out,"f4BlendHills")
        if mode=="on":
            assert clone.index("metal::fwidth(")<clone.index("if (!_e31 && metal::smoothstep")
        else:
            assert clone.replace("inline metal::float4 f4BlendHills(\n    float f4Distance,","metal::float4 hills(")==c._func(src,"hills")
        assert c._func(out,"landscape").count("f4BlendHills(")==1
        return
    assert "f4BlendHills" not in out
    block=c._part(src,"            float _e1088 = fbm(","\n            if ((dist_16 > 2170.0)")
    if mode=="split" or tag in ("Fine","Sand","City"):
        assert c._func(out,"f4Slopes")==patch._SPLIT+indent(dedent(block),"    ")+"\n}"
    land=c._func(out,"landscape")
    assert "if ((dist_16 > 2170.0) && !(airport_2))" in land
    assert "metal::mix(_e1815, _e1816, metal::smoothstep(3290.0, 5180.0, dist_16))" in land
    if tag=="Life" and mode=="on":
        slopes=c._func(out,"f4Slopes")
        assert slopes.index("neighbourhood(")<slopes.index("street_contact(")
        for ident in ("_e1619","_e1624","_e1399"):
            assert slopes.count("float "+ident+" =")==1


def collect():
    files={}
    libs={}
    manifest=B.parent/"A1.sha256"
    assert sha(manifest.read_bytes())=="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
    assert sha((B.parent/"218.sha256").read_bytes())=="82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"
    inputs=B.parent/"src218/graphics/src/apple/inputs.rs"
    assert sha(inputs.read_bytes())=="7cf6294ac852899f0c9b5c5f114f30a3e7b63be90e8a7ea6848bbeee097a70b6"
    assert '"noise", [n, n], MTLPixelFormat::RG8Unorm' in inputs.read_text()
    lock={"sources":{n:sha((J/n).read_bytes()) for n in ("core.py","glass_patch.py","glass.metal")},"libraries":{}}
    for row in manifest.read_text().splitlines():
        digest,name=row.split()
        src=(B/name).read_bytes()
        assert sha(src)==digest
        libs[Path(name).stem]=src.decode()
    sets={}
    for lib,src in libs.items():
        for fn in [*ARMS.values(),glass_patch.glass_block]:
            assert fn(src,"off")==("" if fn==glass_patch.glass_block else src)
            for mode in ("off","split","on"):
                reject(fn,src+" ",mode)
            reject(fn,src,"bad")
            if lib not in c.HASHES:
                assert fn(src,"split")==fn(src,"off")==fn(src,"on")
        if lib not in c.HASHES:
            continue
        lock["libraries"][lib]={"input":sha(src.encode())}
        for mode in ("split","on"):
            raw=glass_patch.glass_block(src,mode).encode()
            files[f"gh/{mode}/{lib}.metal"]=raw
            lock["libraries"][lib][mode]=sha(raw)
    for tag,fn in ARMS.items():
        for mode in ("split","on"):
            key=tag+"-"+mode
            sets[key]={}
            for lib in c.HASHES:
                src=libs[lib]
                out=fn(src,mode)
                compare(src,out,tag,mode)
                for attempt in [*ARMS.values(),glass_patch.glass_block]:
                    reject(attempt,out)
                sets[key][lib]=out
                files[f"{key}/{lib}.metal"]=out.encode()
            for lib in reversed(c.HASHES):
                assert fn(libs[lib],mode)==sets[key][lib]
            diff=difflib.unified_diff(libs["hardware"].splitlines(True),sets[key]["hardware"].splitlines(True),
                                      "A1/hardware.metal",key+"/hardware.metal")
            files[f"patches/{key}.diff"]="".join(diff).encode()
        a,b=(tag+"-"+m for m in ("split","on"))
        diff=difflib.unified_diff(sets[a]["hardware"].splitlines(True),sets[b]["hardware"].splitlines(True),
                                  a+"/hardware.metal",b+"/hardware.metal")
        files[f"patches/{tag}-split-to-on.diff"]="".join(diff).encode()
    files["gh/fingerprints.json"]=(json.dumps(lock,sort_keys=True,indent=2)+"\n").encode()
    print("PASS A1 seven files, frozen RG8Unorm, off/split/on, anchors, order, duplicate, derivatives, hit and water isolation",flush=True)
    return libs,sets,files


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    T.mkdir(exist_ok=True)
    atomic_checks()
    libs,sets,files=collect()
    if "--m1" not in sys.argv and "--emit" not in sys.argv:
        return
    sys.path.insert(0,str(c.D/"jobs/MSL/R2/M1"))
    import msl219
    m1=sha(Path(msl219.__file__).read_bytes())
    assert m1=="2f66be5db56961524b82194e76ee609011aa066a3eaf8aa38483d4bedd66773b"
    print("M1",m1)
    review={}
    for key,group in sets.items():
        findings=msl219.check_texts(libs,group,key.split("-")[1])
        review[key]=findings
        print(key,dict(Counter((d["level"],d["cat"]) for d in findings)),flush=True)
        for f in findings:
            if f["level"]=="FAIL":
                print(f)
    assert not any(d["level"]=="FAIL" or (d["level"]=="WARN" and d["cat"] in ("导数","签名","求交"))
                   for fs in review.values() for d in fs)
    files["M1.json"]=(json.dumps(review,ensure_ascii=False,indent=2)+"\n").encode()
    if "--emit" in sys.argv:
        c._stage(J/"evidence",files)
        print("Published",len(files),"files")
    elif (J/"evidence").exists():
        assert all((J/"evidence"/name).read_bytes()==raw for name,raw in files.items())
        print("PASS regenerated artifacts match")


if __name__=="__main__":
    main()
