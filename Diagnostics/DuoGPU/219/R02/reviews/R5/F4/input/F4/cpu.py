"""Translate frozen expressions to host fp32. Does not invoke Metal or a device."""
from pathlib import Path
import os
import sys
import subprocess
import re
import core as c
import check
import patch
import glass_patch

J,T,B=check.J,check.T,check.B
FLAGS=(["-O0","-fno-fast-math","-ffp-contract=off"],
       ["-O1","-DPROBE","-ffast-math","-ffp-contract=fast"],
       ["-O2","-DPROBE","-ffast-math","-ffp-contract=fast"])


def take(s,*names):
    return "\n".join(c._func(s,n) for n in names)


def translate(body):
    body=body.replace("thread ","").replace("constant ","const ").replace("device ","")
    for name, ctor in (("float2","v2"),("float3","v3"),("float4","v4"),("uint2","u2"),("int2","i2")):
        body=body.replace("metal::"+name+"(", "metal::"+ctor+"(")
    for typ in ("int2","float2","uint2"):
        body=body.replace("static_cast<metal::"+typ+">(", "metal::as_"+typ+"(")
    return re.sub(r"(?<![\w.])(\d+\.\d+)(?![\w.])",r"\1f",body)


R=c.D/"reviews/R4/F4/input/F4"


def frozen(file):
    digest=check.sha((R/file).read_bytes())
    if (digest+"  F4/"+file) not in (R.parent.parent/"input.sha256").read_text().splitlines():
        raise ValueError("R4 evidence drift: "+file)
    return (R/file).read_text()


def source(lib,glass,barrier=False,prior=False):
    src=(B/(lib+".metal")).read_text()
    common=take(src,"rotate","sat","noise","noise3_","fbm","bed","snow_coverage","slope_albedo",
                "no_direct_sun","period_has","sunset","at_night","city_halo")
    if glass:
        # Water fallback resolves to the unchanged A1 function.
        common+="\n"+take(src,"terrainReturn")
        common+="\nnamespace control {\n"+glass_patch.glass_block(src,"split")+"\n}\n"
        common+="namespace glass {\n"+glass_patch._block(src,"on",barrier)+"\n}\n"
        main="gh_edges.cpp"
    else:
        common+="\n"+take(src,"sq","street_contact","park_turf","curb_line","digit","runway","slab_finish","city_floor")
        # Copy the A1 branch directly, not from f4Slopes or any split output.
        land=c._func(src,"landscape")
        block=c._part(land,"            float _e1088 = fbm(","\n            if ((dist_16 > 2170.0)")
        a="""void original(Surface s_22, metal::float3 p_72, thread metal::float3& n_27,
            thread metal::float3& c_23, float footprint_1,float dist_16,thread float& vis_3,
            constant Globals& g,metal::texture2d<float, metal::access::sample> noise_tex,
            metal::sampler repeat_samp,device type_15 const& blocks,constant _mslBufferSizes& _buffer_sizes) {
    float exposed = 1.0;
"""+block+"\n}"
        assert c._func(src,"landscape").count("float exposed = 1.0;")==1
        def scope(name,s,slopes):
            night=c._func(s,"night_scene").split("    if ((s_20.part == 3.5)")[0]
            night+="    assert(false); return metal::float3(0.0);\n}"
            pre=take(s,"f4Paving")+"\n" if "inline bool f4Paving(" in s else ""
            return ("\nnamespace "+name+" {\n"+pre+take(s,"crags","snowpack","resort_sand","ridge_color",
                            "rock_face","night_rock","neighbourhood")+"\n"+night+"\n"+take(s,"hills")+"\n"+slopes+"\n}\n")
        common+=scope("base",src,a)
        split=patch.transform(src,"split")
        common+=scope("split",split,take(split,"f4Slopes"))
        arms=("F4","Shore","Pave","Far","Sand","City","Runway","Fine") if prior else (
              "F4","Pave","Far","FarNight","Sand","City","Runway")
        for tag in arms:
            s=frozen(f"evidence/{tag}-on/{lib}.metal") if prior else check.ARMS[tag](src)
            wrapper=take(s,"f4Slopes") if "inline void f4Slopes(" in s else a.replace("void original(","void f4Slopes(")
            common+=scope(tag,s,wrapper)
        if prior:
            for tag,mode in (("blendSplit","split"),("blendOn","on")):
                helper=take(frozen(f"evidence/Blend-{mode}/{lib}.metal"),"f4BlendHills")
                common+="\nnamespace "+tag+" {\nusing namespace base;\n"+helper+"\n}\n"
        test="at_night()" if "bool at_night(\n)" in src else "at_night(g)"
        common+="\nbool isNight(const Globals& g){return "+test+";}\n"
        main="terrain.cpp"
    if prior:
        return frozen("fixture.cpp").replace("// @MSL@",translate(common))+frozen(main)
    return ("#define BARRIER 1\n" if barrier else "")+(J/"fixture.cpp").read_text().replace("// @MSL@",translate(common))+(J/main).read_text()


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    T.mkdir(exist_ok=True)
    env=dict(os.environ,TMPDIR=str(T),CLANG_MODULE_CACHE_PATH=str(T/"modules"))
    barrier="--volatile" in sys.argv
    glass="--glass" in sys.argv or barrier
    for lib in c.HASHES:
        code=source(lib,glass,barrier).encode()
        for flags in FLAGS:
            key=check.sha(code+" ".join(flags).encode())[:16]
            print(lib,"volatile" if barrier else "glass" if glass else "terrain",key,*flags,flush=True)
            binary=T/("probe-"+key)
            subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(binary)],
                           input=code,env=env,cwd=J,check=True)
            subprocess.run([str(binary)],env=env,cwd=J,check=True)
        if "--one" in sys.argv:
            break


if __name__=="__main__":
    main()
