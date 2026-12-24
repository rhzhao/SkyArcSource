"""R6 two separate CPU probes. Neither probe is a generator arm or export."""
import os
import subprocess
import sys
import re
from textwrap import indent
import core as c
import check
import cpu

J=check.J


def trial(prefix,arm):
    if arm=="A":
        return prefix
    if arm=="split":
        return prefix+"\n    // identical control\n"
    if arm=="Cloud":
        assert prefix.count("_e226")==prefix.count("_e231")==2
        start=prefix.index("    float _e226 = fbm(")
        active=prefix[start:].replace("float light_5 =","light_5 =")
        return prefix[:start]+"    float light_5 = 1.0;\n    if (!(_e90)) {\n"+indent(active,"    ")+"\n    }\n"
    assert arm=="Zero"
    for token,end in (("157","158"),("167","168"),("176","177")):
        pattern=r"^( +)float _e"+token+r" = [^\n]+\n +float _e"+end+r" = vis_3;\n +vis_3 = _e"+end+" \\* _e"+token+";"
        match=list(re.finditer(pattern,prefix,re.M))
        assert len(match)==1,pattern
        a=match[0].group(1)
        block=match[0].group()
        prefix=c._edit(prefix,block,a+"if (vis_3 != 0.0) {\n"+indent(block,"    ")+"\n"+a+"}")
    return prefix


def subset(s,arm):
    # The night path is only counted as a bypass. The selected non-night paths
    # retain A1 runway, slope, transition and actual ground/water finish.
    land=c._func(s,"landscape")
    assert len(re.findall(r"\b_e226\b",land))==len(re.findall(r"\b_e231\b",land))==2
    begin=c._part(land,"    metal::float3 n_27 = {};", "    if (_e60) {")
    begin+="    if (_e60) { obs.route=1; return metal::float4(0.0); }\n"
    begin+=c._part(land,"    metal::float4 _e70 = g.pavement.inner[0];","    bool _e90 =")
    begin=c._edit(begin,"        return _e89;","        obs.route=2; return _e89;")
    prefix=c._part(land,"    bool _e90 =","    if (s_22.part == 7.0) {")
    gate=trial(prefix,arm)
    gate=c._edit(gate,"        if (landing_1) {","        obs.flight=_e128;\n        if (landing_1) {")
    gate=c._edit(gate,"        vis_3 = (landing_1 ? 1.0 : _e128) * _e131;",
                      "        vis_3 = (landing_1 ? 1.0 : _e128) * _e131;\n        obs.initial=vis_3;")
    gate+="""
    obs.route=3;
    obs.airport=airport_2;
    obs.dist=dist_16;
    obs.landing=landing_1;
    obs.direct=!_e90;
    obs.light=light_5;
    obs.vis=vis_3;
    obs.jet=jet_1;
    obs.cloudReads=trace.count;
"""
    body=c._part(land,"    if (s_22.part == 7.0) {","\n        } else {\n            if (s_22.part >= 90.0)")
    body=c._edit(body,"                return _e1074;","                obs.route=4; return _e1074;")
    body=c._edit(body,"                return metal::mix(_e1815", "                obs.route=5; return metal::mix(_e1815")
    body+="\n        } else {\n"
    for a,b in (("            if (s_22.part >= 90.0)", "            } else {\n                if (s_22.part == 88.0)"),
                ("                        if (s_22.part == 86.0)", "                        } else {\n                            if (s_22.part == 85.0)"),
                ("                                        if (s_22.part == 1.0)", "                                        } else {\n                                            if (s_22.part == 8.0)")):
        body+=c._part(land,a,b)+"}\n"
    body+="        }\n    }\n"+land[land.index("    if (landing_1) {\n        float _e3030"):]
    # No other part in this fixture may enter the omitted facade/rail branches.
    return """metal::float4 render(Surface s_22, constant Globals& g, Tex noise_tex,
                    device type_15 const& blocks, Depth shadow_tex, Depth leafDepth, Depth district_depth) {
    assert(s_22.part==0 || (s_22.part==1 && s_22.n.y>=0.7) || s_22.part==3 ||
           s_22.part==7 || s_22.part==86 || s_22.part==89 || s_22.part==90);
    auto height_tex=noise_tex, twilight_map=noise_tex, sky_volume=noise_tex, ridge_mask=noise_tex;
    int nativeScene=0,nativeRelief=0,nativeVehicle=0;
    auto& surfaceColors=blocks;
    auto& vehicleColors=blocks;
    metal::sampler repeat_samp,shadow_sampler;
    _mslBufferSizes _buffer_sizes;
"""+begin+gate+body


def shared(lib,src):
    common=cpu.source(lib,False).split("namespace split {")[0]
    common=c._edit(common,"canopy_origin,parallel_field;","canopy_origin,parallel_field,optics,controls,power,flap,leaf_center; float4x4 light,district;")
    common=c._edit(common,"struct Globals {",(J/"light_types.cpp").read_text()+"\nstruct Globals {")
    common=c._edit(common,"return {600000,visible?1.f:0.f,0,0};","return {600000,visible?1.f:0.f,16777215.f,0};")
    common+=(J/"fixture.cpp").read_text().split("// @MSL@")[1]
    common+=(J/"light_stubs.cpp").read_text()
    helpers=cpu.take(src,"afterglow","marine_drift","wind_coord","mass","sun_visibility","flight_sun",
                         "leaf_space","canopy_visibility","crown_sun","district_shadow","detail_sun")
    # Use only city_query(shadow=true), with a deterministic CPU RT boundary.
    query=c._func(src,"city_query")
    helpers+="\n"+query[:query.index("    metal::float2 _e39 = reflectedHit")]+"    assert(false);return miss;\n}\n"
    helpers+=cpu.take(src,"town_sun","architectural_surface","ground_radiance","land_radiance",
                          "packet","swell","surface_swell","gradient","water_light")
    for name,field in (("detail_sun","detail"),("town_sun","town"),("district_shadow","district")):
        old=c._func(helpers,name)
        helpers=c._edit(helpers,old,old.replace(") {\n",") {\n    ++obs."+field+";\n",1))
    common+=cpu.translate(helpers)
    return common


def source(lib,kind):
    assert kind in ("Cloud","Zero")
    src=(check.B/(lib+".metal")).read_text()
    assert check.sha(src.encode())==c.HASHES[lib]
    common=shared(lib,src)
    for label,arm in (("reference","A"),("control","split"),("candidate",kind)):
        common+="\nnamespace "+label+" {\nusing namespace base;\n"+cpu.translate(subset(src,arm))+"\n}\n"
    common+="\nconstexpr bool cloudTrial="+("true" if kind=="Cloud" else "false")+";\n"
    common+="constexpr int library="+str(list(c.HASHES).index(lib))+";\n"
    return (common+(J/"lighting.cpp").read_text()).encode()


if __name__=="__main__":
    if not __debug__: raise RuntimeError("assertions required")
    env=dict(os.environ,TMPDIR=str(check.T),CLANG_MODULE_CACHE_PATH=str(check.T/"modules"))
    for kind in ("Cloud","Zero"):
        if "--only" in sys.argv and sys.argv[-1]!=kind:continue
        for lib in c.HASHES:
            raw=source(lib,kind)
            for flags in cpu.FLAGS:
                key=check.sha(raw+" ".join(flags).encode())[:16]
                out=check.T/("light-"+key)
                print(kind,lib,key,*flags,flush=True)
                subprocess.run(["clang++","-std=c++17","-fno-modules",*flags,"-x","c++","-","-o",str(out)],
                               input=raw,env=env,cwd=J,check=True)
                subprocess.run([str(out)],env=env,cwd=J,check=True)
            if "--one" in sys.argv:break
