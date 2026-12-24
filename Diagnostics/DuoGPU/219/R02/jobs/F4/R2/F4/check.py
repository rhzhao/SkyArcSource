"""F4 R2. Static checks, extracted-expression host tests and optional export."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch as mock
from textwrap import dedent, indent
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile

import core as c
import patch
import glass_patch

J = Path(__file__).resolve().parent
B = c.D / "baseline/A1"
T = J / "tmp"
TRIALS = {"F4": patch.transform, "Extended": patch.transform_extended, "Serial": patch.transform_serial,
          "Pair": patch.transform_pair, "Glass": glass_patch.transform}


def digest(text):
    return sha256(text.encode()).hexdigest()


def reject(fn, *args, error=ValueError):
    try:
        fn(*args)
    except error:
        return
    raise AssertionError("unexpected acceptance")


def host(src, split, on, pair, serial, glass, extended):
    def take(s, *names):
        return "\n".join(c._func(s, n) for n in names)
    common=take(src,"rotate","sat","noise","noise3_","fbm","bed","snow_coverage","slope_albedo",
                "no_direct_sun","period_has","sunset","at_night","city_halo")
    def terrain(s):
        night=c._func(s,"night_scene").split("    if ((s_20.part == 3.5)")[0]
        assert "night_rock(" in night and "ridge_color(" in night
        night+="    assert(false); return metal::float3(0.0);\n}"
        return (take(s,"crags","snowpack","resort_sand","ridge_color","rock_face","night_rock")
                +"\n"+night+"\n"+take(s,"hills","f4Slopes","terrainReturn"))
    bodies={"reference":terrain(split),"trial":terrain(on),"extra":terrain(extended)+"\n"+take(extended,"f4BlendHills"),
            "paired":take(pair,"f4Octaves","f4Slopes"),
            "serial":take(serial,"f4Single","f4Octaves","f4Slopes"),
            "glass":c._part(glass,"struct F4BedCross {","Bounce f4GlassRay(")}
    body=common
    for ns,content in bodies.items():
        using = "using namespace reference;\n" if ns in ("paired","serial") else ""
        body += "\nnamespace "+ns+" {\n"+using+content+"\n}\n"
    body=body.replace("thread ", "").replace("constant ", "const ").replace("device ", "")
    for name, ctor in (("float2","v2"),("float3","v3"),("float4","v4"),("uint2","u2"),("int2","i2")):
        body=body.replace("metal::"+name+"(", "metal::"+ctor+"(")
    for typ in ("int2","float2"):
        body=body.replace("static_cast<metal::"+typ+">(", "metal::as_"+typ+"(")
    return re.sub(r"(?<![\w.])(\d+\.\d+)(?![\w.])", r"\1f",body)


def fixture(body, name, probe):
    source=(J/"fixture.cpp").read_text().replace("// @MSL@",body)
    flags=["-O1","-DPROBE","-ffast-math","-ffp-contract=fast"] if probe else ["-O0","-fno-fast-math","-ffp-contract=off"]
    binary=T/("fixture-"+digest(source+" ".join(flags))[:16])
    print("CPU",name,binary.name,*flags,flush=True)
    env=dict(os.environ,TMPDIR=str(T),CLANG_MODULE_CACHE_PATH=str(T/"modules"))
    subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(binary)],
                   input=source.encode(),cwd=J,env=env,check=True)
    run=subprocess.run([str(binary)],cwd=J,env=env,text=True,stdout=subprocess.PIPE)
    out=run.stdout
    print(out,end="")
    run.check_returncode()
    assert "primary and independent glass FP differences=0" in out
    if not probe:
        assert "fp32 deltas=0" in out
    return int(re.search(r"fp32 deltas=(\d+)",out).group(1))


def compare(src, out, tag, mode):
    keep = ["reliefHit","scene_ray","city_ray","district_normal","terrain_irradiance","bed","fbm",
            "snow_coverage","slope_albedo","water_radiance","ground_radiance","land_radiance",
            "terrainReturn","no_direct_sun","period_has","sunset","at_night","night_scene","hills",
            "snowpack","resort_sand","rock_face","night_rock","ridge_fs","mirror_ridge_fs",
            "land_fs","mirror_land_fs","terrain_fs","facade_fs","facade_clip_fs"]
    if tag!="Glass":
        keep+=["city_reflection"]
        assert "f4Glass" not in out
    if tag not in ("F4","Extended") or mode=="split":
        keep+=["crags","ridge_color"]
    for name in keep:
        assert c._func(src,name)==c._func(out,name),name
    assert re.findall(r"\[\[.*?\]\]",src)==re.findall(r"\[\[.*?\]\]",out)
    assert out.count("// duo219 ")==1
    if tag=="Glass":
        assert c._func(src,"landscape")==c._func(out,"landscape")
        assert c._func(out,"f4GlassRay").replace("f4GlassRay","scene_ray").replace("f4GlassReturn","terrainReturn")==c._func(src,"scene_ray")
        assert c._func(out,"city_reflection").replace("f4GlassRay","scene_ray")==c._func(src,"city_reflection")
        ret=c._func(out,"f4GlassReturn").replace("f4GlassReturn","terrainReturn")
        if mode=="split":
            assert ret==c._func(src,"terrainReturn")
        else:
            assert ret.split("metal::float3 n_30 = ")[1]==c._func(src,"terrainReturn").split("metal::float3 n_30 = ")[1]
            assert out.count("f4BedUV(")==6
        return
    if tag!="Extended":
        assert "f4BlendHills" not in out
    else:
        clone=c._func(out,"f4BlendHills")
        if mode=="on":
            assert clone.index("metal::fwidth(")<clone.index("if (!_e31 && metal::smoothstep")
        else:
            assert clone.replace("inline metal::float4 f4BlendHills(\n    float f4Distance,","metal::float4 hills(")==c._func(src,"hills")
        assert c._func(out,"landscape").count("f4BlendHills(")==1
        assert "if ((dist_16 > 2170.0) && !(airport_2))" in out
        assert "metal::mix(_e1815, _e1816, metal::smoothstep(3290.0, 5180.0, dist_16))" in out
    if mode=="split":
        block=c._part(src,"            float _e1088 = fbm(","\n            if ((dist_16 > 2170.0)")
        assert c._func(out,"f4Slopes")==patch._SPLIT+indent(dedent(block),"    ")+"\n}"
    elif tag in ("Pair","Serial"):
        body=c._func(out,"f4Octaves")
        assert "LOOP_IS_BOUNDED" not in body and "volatile" not in body
        assert c._func(out,"f4Slopes").count("f4Octaves(")==3
        if tag=="Serial":
            scalar=c._func(out,"f4Single")
            assert scalar.count("noise(")==5 and scalar.count("turn * u")==4
            assert "volatile" not in scalar and "LOOP_IS_BOUNDED" not in scalar
        else:
            assert "octave < 5" in body and "octave < 4" in body


def atomic_checks():
    for fn in (patch.apply,glass_patch.apply):
        reject(fn,J)
        reject(fn,c.D/"baseline/src218")
    trial=Path(tempfile.mkdtemp(dir=T))/"batch"
    paths={f"arm{i//5}/{i}.metal":str(i).encode() for i in range(10)}
    original=Path.open
    def fault(path,*args,**kwargs):
        if path.name=="5.metal":
            raise OSError("test: sixth file fault")
        return original(path,*args,**kwargs)
    with mock.object(Path,"open",fault):
        reject(c._stage,trial,paths,error=OSError)
    assert not trial.exists()
    c._stage(trial,paths)
    reject(c._stage,trial,paths,error=FileExistsError)
    assert all((trial/name).read_bytes()==raw for name,raw in paths.items())
    print("PASS same-volume batch, sixth-file fault hidden, retry complete, collision and out-of-scope rejected")


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    T.mkdir(exist_ok=True)
    atomic_checks()
    assert digest((B.parent/"A1.sha256").read_text())=="03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
    originals={}
    sets={tag+"-"+mode:{} for tag in TRIALS for mode in ("split","on")}
    for row in (B.parent/"A1.sha256").read_text().splitlines():
        fingerprint,name=row.split()
        src=(B/name).read_bytes().decode()
        assert digest(src)==fingerprint
        lib=Path(name).stem
        originals[lib]=src
        for tag,fn in TRIALS.items():
            assert fn(src,"off")==src
            if lib not in c.HASHES:
                assert fn(src,"split")==fn(src)==src
                continue
            reject(fn,src+"\n")
            reject(fn,src,"other")
            for mode in ("split","on"):
                out=fn(src,mode)
                for attempt in TRIALS.values():
                    reject(attempt,out)
                compare(src,out,tag,mode)
                sets[tag+"-"+mode][lib]=out
                print("PASS",tag,mode,lib,digest(out))
    for lib in reversed(c.HASHES):
        for key,libs in sets.items():
            tag,mode=key.split("-")
            assert TRIALS[tag](originals[lib],mode)==libs[lib]
    for lib in c.HASHES:
        body=host(originals[lib],*(sets[name][lib] for name in ("F4-split","F4-on","Pair-on","Serial-on","Glass-on","Extended-on")))
        fixture(body,lib,False)
        fixture(body,lib,True)
    if "--m1" not in sys.argv and "--emit" not in sys.argv:
        return
    sys.path.insert(0,str(c.D/"jobs/MSL/R1/M1"))
    import msl219
    print("M1 SHA256",digest(Path(msl219.__file__).read_text()))
    review={}
    for key,libs in sets.items():
        findings=msl219.check_texts(originals,libs,key.split("-")[1])
        review[key]=findings
        print(key,dict(Counter(d["level"] for d in findings)),flush=True)
        for f in findings:
            if f["level"]=="FAIL":
                print(f)
        assert not any(d["level"]=="FAIL" or (d["level"]=="WARN" and d["cat"] in ("导数","签名","求交")) for d in findings)
    if "--emit" in sys.argv:
        files={"M1.json":(json.dumps(review,ensure_ascii=False,indent=2)+"\n").encode()}
        for key,libs in sets.items():
            for lib,text in libs.items():
                files[f"{key}/{lib}.metal"]=text.encode()
            diff=difflib.unified_diff(originals["hardware"].splitlines(True),libs["hardware"].splitlines(True),
                                      "A1/hardware.metal",key+"/hardware.metal")
            files[f"patches/{key}.diff"]="".join(diff).encode()
        for tag in TRIALS:
            a,b=(tag+"-"+mode for mode in ("split","on"))
            diff=difflib.unified_diff(sets[a]["hardware"].splitlines(True),sets[b]["hardware"].splitlines(True),
                                      a+"/hardware.metal",b+"/hardware.metal")
            files[f"patches/{tag}-split-to-on.diff"]="".join(diff).encode()
        c._stage(J/"evidence",files)
        print("Published 10 independent five-library sets, hardware diffs and M1 findings")


if __name__=="__main__":
    main()
