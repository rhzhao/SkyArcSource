"""R5 pair-only host probe. No rejected controls and no shader compilation."""
import os
import subprocess
import sys
import check
import cpu
import core as c
import patch


def source(lib):
    src=(check.B/(lib+".metal")).read_text()
    common=cpu.source(lib,False).split("namespace split {")[0]
    common=common.replace("canopy_origin,parallel_field;","canopy_origin,parallel_field,optics,controls,power;")
    common=common.replace("using std::floor;", """using std::floor;
float3 max(float3 a,float3 b){return {std::max(a.x,b.x),std::max(a.y,b.y),std::max(a.z,b.z)};}""")
    common+='\n'+cpu.translate(cpu.take(src,"architectural_surface","ground_radiance","land_radiance"))
    night="at_night()" if "bool at_night(\n)" in src else "at_night(g)"
    common+="\nbool nightDispatch(const Globals& g) {return "+night+";}\n"
    # Extract the actual landscape tail, including the original distance
    # condition, near lighting, fog, tonemap, hills and final mix.
    wrapper="""metal::float4 path(
    Surface s_22, thread metal::float3& n_27, thread metal::float3& c_23,
    float dist_16, thread float& vis_3, constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex, metal::sampler repeat_samp,
    device type_15 const& blocks, constant _mslBufferSizes& _buffer_sizes
) {
    metal::float3 p_72 = s_22.local;
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01, metal::length(_e54));
    float exposed = 1.0;
    bool airport_2 = false;
    float light_5 = 0.86;
    auto height_tex = noise_tex, twilight_map = noise_tex, sky_volume = noise_tex;
    int nativeScene = 0;
    auto& surfaceColors = blocks;
"""
    for name,mode in (("reference","off"),("control","split"),("reuse","on")):
        unit=patch.transform_rock_pair(src,mode)
        body=c._part(c._func(unit,"landscape"),"            float _e1088 = fbm(",
                     "\n        } else {\n            if (s_22.part >= 90.0)")
        generated=""
        if mode!="off":
            generated=patch._PAYLOAD+"\n"+cpu.take(unit,"f4PairNear","f4PairFar","f4PairRidge","f4PairHills")
        shader=generated+"\n"+wrapper+body+"\n    assert(false);return metal::float4(0.0);\n}"
        common+="\nnamespace "+name+" {\nusing namespace base;\n"+cpu.translate(shader)+"\n}\n"
    # Independent diagnostic crags clone records all ten scalar outputs and fine.
    rock=c._func(src,"crags")
    fn=c._edit(rock,"metal::float3 crags(","metal::float3 observe(\n    thread Details& d,")
    keys=("_e29","_e43","_e48","_e68","_e76","_e82","_e110","_e139","_e155","_e164")
    writes=["    d.v["+str(i)+"] = "+key+";" for i,key in enumerate(keys)]
    writes.extend(["    d.fine = fine;","    d.rock = reuse::F4RockData {patina_1, stone_2, _e110, _e82, splits, ledge};"])
    fn=c._edit(fn,"    return ((patina_1", "\n".join(writes)+"\n    return ((patina_1")
    common+="struct Details {float v[10],fine; reuse::F4RockData rock;};\n"+cpu.translate(fn)
    # cpu.source() puts host utility definitions after the extracted MSL section.
    common+=(check.J/"fixture.cpp").read_text().split("// @MSL@")[1]
    return (common+(check.J/"rock_cpu.cpp").read_text()).encode()


def main():
    if not __debug__: raise RuntimeError("assertions required")
    check.T.mkdir(exist_ok=True)
    env=dict(os.environ,TMPDIR=str(check.T),CLANG_MODULE_CACHE_PATH=str(check.T/"modules"))
    for lib in c.HASHES:
        raw=source(lib)
        for flags in cpu.FLAGS:
            token=check.sha(raw+" ".join(flags).encode())[:16]
            out=check.T/("rock-"+token)
            print(lib,token,*flags,flush=True)
            subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(out)],
                           input=raw,env=env,cwd=check.J,check=True)
            subprocess.run([str(out)],env=env,cwd=check.J,check=True)
        if "--one" in sys.argv:break


if __name__=="__main__":
    main()
