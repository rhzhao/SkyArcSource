"""Read-only replay. Use python3 -B verify.py. No SDK, compiler or GPU required."""
import hashlib
import json
import re
import argparse
import boundary
import group_gate
import pow_patch
from copy import deepcopy
from pathlib import Path
import patch

JOB = Path(__file__).resolve().parent

LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
DIGESTS = {"218": "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6",
           "A1": "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def checksums(base):
    for kind, expected in DIGESTS.items():
        raw = (base / (kind + ".sha256")).read_bytes()
        assert digest(raw) == expected, kind
        selected = []
        for line in raw.decode().splitlines():
            sha, path = line.split("  ", 1)
            if kind == "218" and path.split("/")[-1] not in (
                    "district.wgsl", "scene.wgsl", "city_rays.wgsl", "lighting.wgsl", "common.wgsl", "pipeline.rs"):
                continue
            file = base / ("src218" if kind == "218" else "A1") / path
            assert digest(file.read_bytes()) == sha, path
            selected.append(path)
        assert len(selected) == (6 if kind == "218" else 7)
        yield kind, selected


def body(s, name):
    a = s.index(" " + name + "(\n")
    p = s.index("\n) {\n", a) + 5
    return [x.strip() for x in s[p:s.index("\n}", p)].splitlines()
            if x.strip() and not x.strip().startswith("//")]


def arguments(src, fn):
    """Yield declarations and calls, respecting nested calls and template commas."""
    for match in re.finditer(r"\b"+fn+r"\(",src):
        start = match.end()
        stack = []
        args = []
        for pos in range(start,len(src)):
            c = src[pos]
            if c == ')' and not stack:
                args.append(src[start:pos].strip())
                yield args
                break
            if c in '([{':
                stack.append(c)
            elif c == '<' and src[:pos].endswith(("texture2d","depth2d")):
                stack.append(c)
            elif c in ')]}' or (c == '>' and stack and stack[-1]=='<'):
                assert stack.pop() == {')':'(',']':'[','}':'{','>':'<'}[c]
            elif c == ',' and not stack:
                args.append(src[start:pos].strip())
                start = pos+1
        else:
            raise ValueError("unbalanced arguments")


def pipeline_sets(bases,libs,raster):
    # Mirror src218 graphics/src/apple/pipeline.rs native_programs_never_trace_in_software.
    assert len(set(libs.values())) == 5
    for name in ("daylight","nocturnal"):
        specialized = libs["hardware"]
        for predicate in ("at_night","period_has","no_direct_sun"):
            if name == "nocturnal" and predicate == "no_direct_sun":
                continue
            start = specialized.index("\n) {\n",specialized.index("bool "+predicate+"(\n"))+5
            end = specialized.index("\n}",start)
            value = "true" if name=="nocturnal" and predicate=="at_night" else "false"
            specialized = specialized[:start]+"    return "+value+";"+specialized[end:]
        assert libs[name] == specialized, name
    assert libs["clear_dusk"] == (libs["daylight"].replace("g.sun.w","0.24f")
        .replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f"))
    for predicate in ("at_night","period_has"):
        assert body(libs["nocturnal"],predicate)==["return true;" if predicate=="at_night" else "return false;"]
        assert body(libs["daylight"],predicate)==["return false;"]
    assert "metal_raytracing" not in raster and "intersection_query<" not in raster
    for lib,s in libs.items():
        for predicate in ("no_direct_sun","at_night","period_has"):
            assert body(s,predicate)==body(bases[lib],predicate)
        assert (body(s,"no_direct_sun")==["return false;"]) == (lib in ("daylight","clear_dusk"))
        for name,n in (("tracer.intersect(",5),("opaque.intersect(",1),
                       ("intersection_query<triangle_data>",1),("forced_opacity::non_opaque",1),
                       ("commit_triangle_intersection(",0),("accept_any_intersection(true)",2)):
            assert s.count(name)==n
        assert "distance == closest && candidate < index" in s
        for name in ("nativeScene","nativeRelief","nativeVehicle"):
            assert "primitive_acceleration_structure "+name in s and name not in raster
    for s in [*libs.values(),raster]:
        assert "flight_hit(" not in s and "relief_hit(" not in s



import csv
import difflib
import strict_patch
import entry_patch
import fog_patch
from control220 import driver

BUILDS = {"probe": (patch, ".", "minimal.patch"),
          "strict": (strict_patch, "strict", "strict.patch"),
          "power": (pow_patch, "power", "power.patch"),
          "entry": (entry_patch, "entry", "entry.patch"),
          "fog": (fog_patch, "fog", "fog.patch")}
COUNTS = ("window_sky(", "scene_ray(", "LOOP_IS_BOUNDED", "g.sun.w", "g.climate.x",
          "g.atmosphere.x", "metal::dfdy(", "metal::dfdx(", "metal::fwidth(", "metal::pow(",
          ".sample(", "metal::mix(", "no_direct_sun(", "metal::smoothstep(")


def section(s, start, end):
    i = s.index(start)
    return s[i:s.index(end, i + len(start))]


def fn(s, name):
    pos = s.index(" " + name + "(")
    q = s.index(") {\n", pos) + 4
    return s[q:s.index("\n}", q)]


def require_order(s, *tokens):
    assert all(s.count(t) == 1 for t in tokens), tokens
    indices = [s.index(t) for t in tokens]
    assert indices == sorted(indices), tokens


def sig(s,name):
    return next(arguments(s,name))


def signatures(a,z,v,mode):
    """Independent ordered declaration and argument contract, including types."""
    facade=sig(a,"facade_glass")
    city=sig(a,"city_reflection")
    env=[facade[i] for i in (0,)] + ["metal::float3 ray_9",facade[1],facade[3]] + facade[6:11]
    finish=facade[:7]+["float _e169","metal::float3 ray_9","bool _e18","float exposure_2",
                      "float blend_1","metal::float3 _e166"]
    types={"fog":{},"probe":{"f2_original":facade,"f2_environment":env,"f2_finish":finish,
                    "f2_probe":city[:4]+["float dist_15"]+city[5:],"f2_curtain":facade},
           "strict":{"f2_original":facade,"f2_framed":facade[:5]+facade[6:]},
           "power":{"f2_window_sky":sig(a,"window_sky")},
           "entry":{"f2_facade_landscape":sig(a,"landscape")}}[v]
    assert set(re.findall(r"\b(f2_\w+)\(",z))==set(types)
    for name,params in types.items():
        calls=list(arguments(z,name))
        assert calls[0]==params, (name,calls[0],params)
        assert len(calls)>1 and all(len(q)==len(params) for q in calls)
        fbody=fn(z,name)
        if name=="f2_facade_landscape" and mode=="on":
            assert fbody.count("metal::fwidth(s_22.local)")==1
            fbody=fbody.replace("metal::fwidth(s_22.local)","")
        assert not re.search(r"dfdx|dfdy|fwidth|\[\[|\.sample(?:_compare)?\s*\(|\bhalf[234]?\b|@",fbody)
        assert fbody.count("{")==fbody.count("}") and fbody.count("(")==fbody.count(")")
        # Check all generated Naga temporaries are defined before first use.
        for match in re.finditer(r"\b_e[0-9]+\b",fbody):
            ident=match[0]
            assert any(q.endswith(" "+ident) for q in params) or re.search(
                r"(?:float\d?|int|bool|Bounce|uint)\s+"+ident+r"\b", fbody[:match.end()])
    return types


def check_schedule(a,z,mode,v):
    old=fn(a,"facade_glass")
    assert fn(z,"f2_original")==old
    assert fn(z,"city_reflection")==fn(a,"city_reflection")
    assert fn(z,"landscape")==fn(a,"landscape")
    assert sig(a,"facade_glass")==sig(z,"facade_glass")
    raw=list(arguments(a,"facade_glass"))
    names=[x.split()[-1] for x in raw[0]]
    assert list(arguments(z,"f2_original"))[1:]==[names,raw[2]]
    assert list(arguments(z,"facade_glass"))[1:]==([raw[3],raw[4]] if v=="probe" else [raw[1],raw[3],raw[4]])
    target="f2_curtain" if v=="probe" else "f2_framed"
    call=names if v=="probe" else names[:5]+names[6:]
    assert list(arguments(z,target))[1:]==([call,raw[1]] if v=="probe" else [call])
    assert fn(z,"facade_glass").strip()==("if (framed) {\n        return "+target+"("+", ".join(call)+");\n    }\n"
                                        "    return f2_original("+", ".join(names)+");")
    start=z.index("metal::float3 f2_original(")
    end=z.index("\n}",z.index("metal::float3 facade_glass("))+2
    restored=z[:start]+patch._function(a,"facade_glass")+z[end:]
    assert restored.replace("f2_original(","facade_glass(").replace("f2_curtain(","facade_glass(")==a
    city=section(old,"    metal::float3 _e166 =","    float _e169 =")
    if v=="probe":
        d=fn(z,"f2_curtain")
        # Reconstruct the complete city_reflection arithmetic and gate.
        first=section(d,"    metal::float4 f2Origin","        F2Environment sky")
        first=first.replace("f2Origin","_e7").replace("p_41","p_30")
        ray=fn(z,"f2_probe").replace("return metal::float4(_e41.rgb,", "return metal::mix(background, _e41.rgb,")
        assert first+"        return background;\n    }\n"+ray==fn(a,"city_reflection")
        source=list(arguments(a,"city_reflection"))[1]
        assert list(arguments(z,"f2_probe"))[1:]==[source[:4]+["dist_15"]+source[5:]]
        env=fn(z,"f2_environment")
        exp=section(old,"    bool _e18",city)
        assert env==old.split("    metal::float4 _e8")[0]+exp+"    return F2Environment{_e165, blend_1, exposure_2, _e18};"
        assert fn(z,"f2_finish")==old[old.index("    float fresnel ="):]
        args="p_41 ray_9 n_11 light g noise_tex repeat_samp height_tex twilight_map".split()
        assert list(arguments(z,"f2_environment"))[1:]==[args,args]
        args="p_41 n_11 tint_3 light fp_5 framed g _e169 ray_9 sky.noSun sky.exposure sky.blend".split()
        assert list(arguments(z,"f2_finish"))[1:]==[args+["sky.sky"],args+["_e166"]]
        assert d.startswith(section(old,"    metal::float4 _e8 =", "    bool _e18")+
                            "    float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));\n")
        assert "eyeRay" not in d[d.index("float dist_15"):]
        skip,active=d.split("\n    }\n")
        require_order(skip,"dist_15 >= 3200.0","f2_environment(","return f2_finish(")
        assert "hit" not in skip and "f2_probe(" not in skip
        order=["f2_probe(","f2_environment("]
        if mode=="split":
            order.reverse()
        require_order(active,*order,"metal::mix(sky.sky, hit.xyz, hit.w)","return f2_finish(")
    else:
        framed=fn(z,"f2_framed")
        assert "framed" not in framed and "mullion" not in framed
        dots=["float _e169 =","metal::float4 _e180 =","float _e183 =","metal::float4 _e257 =","float f2Incidence ="]
        require_order(framed,*([city]+dots if mode=="split" else dots+[city]),"float fresnel =","float gloss_1 =","float occupied =")
        assert "    float f2Incidence = metal::dot(n_11, _e257.xyz);" in framed
        assert "n_11" not in framed[framed.index("    float fresnel ="):]
        # Put angle declarations back in their A order, then match the complete framed branch.
        lines=framed.splitlines()
        saved=[]
        for marker in dots:
            line=next(l for l in lines if marker in l)
            saved.append(line)
            lines.remove(line)
        for needle,values in (("float fresnel =",saved[:1]),("float gloss_1 =",saved[1:3]),("metal::float3 glass_2 =",saved[3:4])):
            i=next(i for i,l in enumerate(lines) if needle in l)
            lines[i:i]=values
        recovered="\n".join(lines).replace("f2Incidence","metal::dot(n_11, _e257.xyz)")
        assert recovered==old.split("    if (framed) {")[0]+"\n".join(l[4:] for l in old.split("    if (framed) {\n")[1].split("\n    }")[0].splitlines())


def check_power(a,z,mode):
    w=fn(z,"f2_window_sky")
    sky=fn(a,"sky_from")
    assert fn(z,"sky_from")==sky and fn(z,"window_sky")==fn(a,"window_sky")
    assert w.startswith("    if (no_direct_sun(g)) {\n        return window_sky(p_40, dir_1, exposure, g, noise_tex, repeat_samp, twilight_map);\n    }\n")
    assert "metal::float3 rd_6 = dir_1;" in w
    assert section(sky,"    metal::float4 _e17 =", "    bool _e56 =") in w
    assert w.endswith(fn(a,"window_sky").split("twilight_map);\n")[1])
    pows=[f"metal::pow(_e20, {n}.0)" for n in (23,162,920)]
    decl="metal::float3 discPowers = metal::float3("+", ".join(pows)+");"
    disc=next(l.strip()[6:] for l in fn(a,"window_sky").splitlines() if "float disc_2 =" in l).replace("_e8,","_e20,")
    x,y=w.split("    } else {\n")
    for branch, anchor, end in [(x,"_e116 = sunColor(g);","metal::float3 disc ="),(y,"_e164 = sunColor(g);","c_13 = _e185 +")]:
        require_order(branch,anchor,decl,"disc_2 =",end)
        row=next(l.strip() for l in branch.splitlines() if "disc_2 =" in l)
        original=next(l.strip() for l in sky.splitlines() if end in l)
        line=next(l.strip() for l in branch.splitlines() if end in l)
        for var,p in zip("xyz",pows):
            tag="discPowers."+var
            assert line.count(tag)==1 and row.count(tag)==int(mode=="on")
            row=row.replace(tag,p)
            line=line.replace(tag,p)
        assert row==disc and line==original
    old=list(arguments(a,"window_sky"))
    assert list(arguments(z,"f2_window_sky"))[1:]==old[1:3]
    assert list(arguments(z,"window_sky"))[-1]==old[3]
    restored=z.replace("\n\n"+patch._function(z,"f2_window_sky"),"").replace("f2_window_sky(","window_sky(")
    assert restored==a


def check_entry(a,z,mode):
    assert fn(z,"landscape")==fn(a,"landscape")
    for name,var,id_ in (("facade_fs","_e4","2"),("facade_clip_fs","_e13","3")):
        d=fn(z,name)
        require_order(d,"f_"+id_+".part = 3.5;","Surface "+var+" = f_"+id_+";", "f2_facade_landscape("+var+",")
        assert d.replace("f2_facade_landscape(","landscape(")==fn(a,name)
    item=section(z,"inline metal::float4 f2_facade_landscape(","\n}\n")+"\n}"
    assert z.replace("\n\n"+item,"").replace("f2_facade_landscape(","landscape(")==a
    s=fn(z,"f2_facade_landscape")
    if mode=="split":
        assert s=="    return landscape("+", ".join(x.split()[-1] for x in sig(a,"landscape"))+");"
        return
    orig=fn(a,"landscape")
    prefix=orig.split("    metal::float4 _e70 =")[0]
    unused={"foam_1","froth_color","surface","exposed","reflectedSky"}
    kept=[l for l in prefix.splitlines(True) if not any(" "+n+" =" in l for n in unused)]
    assert len(prefix.splitlines())-len(kept)==5
    assert s.startswith("".join(kept))
    assert "bool _e60 = at_night(g);" in s and "f2Gain" not in s
    assert "float jet_1 = 1.0;" in s and "float contact_1 = 1.0;" in s
    assert s.count("jet_1 =")==s.count("contact_1 =")==1
    assert "vis_3 = _e128 * _e131;" in s
    assert "landing_1" not in s
    require_order(s,"district_normal(","metal::fwidth(","if (_e60)","night_scene(",
                  "bool _e90 = no_direct_sun(g);","if (!(_e90)) {","flight_sun(","crown_sun(",
                  "district_shadow(","town_sun(","building_eclipse(","c_23 = s_22.paint.xyz;",
                  "fbm(","sun_visibility(","paint.w == 51.0","paint.w == 52.0","paint.w == 47.0",
                  "paint.w == 53.0","paint.w == 49.0","float material_1 =","kovik_surface(",
                  "facade_glass(","district_paving(","ground_radiance(")
    direct=section(s,"    bool _e90 =","    if (s_22.paint.w == 51.0)")
    # Construct the original straight path by eliminating only proven-false guards.
    source=section(orig,"    bool _e90 =", "    if (s_22.part == 7.0)")
    for start,end in [("    float _e99 =","    if (!(_e90))"),
                      ("        if (landing_1)", "        float _e131 ="),
                      ("        if ((((((base_5","        float _e163 ="),
                      ("        if (((s_22.part == 7.0)", "        bool _e199 =")]:
        source=source.replace(section(source,start,end),"")
    assert direct==source.replace("(landing_1 ? 1.0 : _e128)","_e128")
    assert s=="".join(kept)+direct+s[s.index("    if (s_22.paint.w == 51.0)"):]
    unlit=section(s,"    if (s_22.paint.w == 51.0)", "    float material_1 =")
    lit=section(s,"    float material_1 =", "    metal::float3 _e3031 =")
    assert not re.search(r"\b(vis_3|light_5|dist_16)\b",unlit)
    assert unlit.count("return ")==4
    expected=section(orig,"                                    if (s_22.paint.w == 51.0)",
                     "                                } else {\n                                    float _e2577")
    assert unlit+lit=="".join(l[32:] for l in expected.splitlines(True))
    assert s.endswith(orig[orig.index("    metal::float3 _e3031"):])
    assert not any(n in s for n in ("detail_sun(","water_radiance(","gear_contact(","hills("))
    assert section(orig,"        float _e163 =", "        if (((s_22.part == 7.0)") in s
    assert section(orig,"        bool _e199 =", "    c_23 = s_22.paint.xyz;") in s
    assert section(orig,"    float _e226 = fbm(", "    if (s_22.part == 7.0)") in s


def check_fog(a,z,mode):
    # Independently compare the complete sequence of reachable statements.
    # Outside these two exits the library must be byte-identical.
    start = "                                    if (((material_1 == 32.0)"
    if mode=="on":
        newstart = "                                    metal::float3 f2Rgb = {};"
    else:
        newstart = start
    end = "                                } else {\n                                    float _e2577"
    old,new=section(a,start,end),section(z,newstart,end)
    assert z.replace(new,old)==a
    rows=[l.strip() for l in old.splitlines()]
    out=[l.strip() for l in new.splitlines()]
    j=rows.index("return _e2368;")
    k=rows.index("float _e2559 = n_27.y;")
    assert rows[j-2:j+2]==[
        "metal::float3 _e2367 = fog(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);",
        "metal::float4 _e2368 = tonemap(_e2367);","return _e2368;","}"]
    assert rows[k+1]=="if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) || (s_22.paint.w == 31.0)) {"
    assert rows[k+2:]==["metal::float3 _e2569 = c_23;",
        "metal::float3 _e2571 = fog(_e2569, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);",
        "metal::float4 _e2572 = tonemap(_e2571);","return _e2572;","}"]
    def use(value, name):
        if mode=="on":
            return ["f2Rgb = "+value+";", "f2Ready = true;"]
        return ["metal::float3 "+name+" = "+value+";"]+finish(name)
    def finish(value):
        return [rows[j-2].replace("_e2367","f2Haze").replace("_e2365",value),
                "metal::float4 f2Mapped = tonemap(f2Haze);","return f2Mapped;"]
    want=rows[:j-2]+use("_e2365","f2Tower")+["} else {"]+rows[j+2:k+1]
    want+=["if (s_22.paint.w == 31.0) {"]+rows[k+2:]
    want+=["if (((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) {",
           rows[k+2]]+use("_e2569","f2Side")+["}","}"]
    if mode=="on":
        want=["metal::float3 f2Rgb = {};","bool f2Ready = false;"]+want
        want+=["if (f2Ready) {"]+finish("f2Rgb")+["}"]
    assert out==want
    assert not re.search(r"dfdx|dfdy|fwidth|\.sample\(|\bhalf\b|discard_fragment",new)
    for n in ("fog","tonemap","aerial_clouds","district_paving","facade_glass","street_contact"):
        assert fn(z,n)==fn(a,n)
    assert new.count(" = fog(")==old.count(" = fog(")+int(mode=="split")


def fog_boundaries():
    # Trace only selection and exit ownership, not shader arithmetic or pixels.
    from collections import Counter
    from itertools import product
    tags={v for i in range(1,66) for delta in (0.,.3125,.5)
          for v in boundary.adjacent(i+delta)}
    slopes=[sign*v for sign in (-1,1) for v in boundary.adjacent(.58)]
    traces=Counter()
    for raw,y in product(sorted(tags),slopes):
        material=round(raw)
        if raw in (51,52,47,53,49) or 54<=material<=60:
            traces["prior_exit"]+=1
            continue
        glass=material in (32,37,63)
        early=38<=raw<=45 or material==64 or raw in (33,34,35)
        side=1<=material<=5 and abs(y)<boundary.f(.58)
        water=raw==31.
        contact=24<=raw<=28 or raw in (46,48)
        old="tower" if glass else "finish" if early else "paving" if side or water else "ground"
        ready=None
        if glass:
            ready="tower"
        elif early:
            route="finish"
        elif water:
            route="water"
        elif side:
            ready="side"
        else:
            route="ground"
        if ready:
            route=ready
        assert old==({"water":"paving","side":"paving"}.get(route,route))
        assert not (contact and route!="ground")
        assert (route=="water")==water
        assert (route=="side")==side
        if material==31 and not water:
            assert route=="ground"
            traces["rounded31_nonwater"]+=1
        if 1<=material<=5 and abs(y)==boundary.f(.58):
            assert route=="ground"
            traces["slope_equal"]+=1
        traces[route]+=1
    return dict(samples=len(tags)*len(slopes),counts=dict(traces))


def guard_tests(a):
    failed=0
    for lib in LIBS[:4]:
        whole=a[lib]
        land=section(whole,"metal::float4 landscape(\n","\n}\n")+"\n}"
        arm=patch._part35(land,3.5)
        assert arm.count("district_paving(")==1 and arm.count("street_contact(")==1
        for part in (None,True,0.,1.,7.,8.,91.,*boundary.adjacent(3.5)[::2]):
            rejects(patch._part35,land,part)
            failed+=1
        for x,y in (("s_22.part == 1.0","s_22.paint.w == 1.0"),
                    ("if (s_22.part == 7.0) {","if (s_22.part == 7.0) {\n        jet_1 = 0.0;"),
                    ("if (s_22.part == 88.0)","if (s_22.part == 3.5)"),
                    ("bool base_5 = s_22.part < 0.5;","bool base_5 = s_22.part < 4.5;"),
                    ("if (landing_1) {","if (s_22.paint.w == 24.0) {"),
                    ("float _e3030 = gear_contact","contact_1 = 0.0;\n        float _e3030 = gear_contact"),
                    ("s_22.part == 89.0","s_22.part == 3.5")):
            assert x in land
            rejects(patch._part35,land.replace(x,y,1),3.5)
            failed+=1
        for name in ("n_27","c_23","p_72","jet_1","contact_1","vis_3"):
            damaged=land.replace("    bool _e90 =",f"    {name} = {name};\n    bool _e90 =")
            rejects(patch._part35,damaged,3.5)
            failed+=1
        for var in ("f_2","f_3"):
            damaged=whole.replace(var+".part = 3.5;",var+".part = s_16.part;")
            rejects(patch._entry,damaged,"on")
            failed+=1
    return failed


def check_night(a,z,mode,v):
    if v not in ("entry","fog"):
        for name in set(re.findall(r"\b(f2_\w+)\(",z["hardware"])):
            assert fn(z["hardware"],name)==fn(z["night"],name)
        return "chain"
    assert z["night"]==a["night"]
    for lib in LIBS[:4]:
        if v=="entry" and mode=="on":
            assert "bool _e60 = at_night(g);" in fn(z[lib],"f2_facade_landscape")
    for lib,expected in (("daylight",False),("clear_dusk",False),("nocturnal",True),("night",True)):
        assert body(z[lib],"at_night")==["return "+str(expected).lower()+";"]
        assert "bool _e60 = at_night("+("" if lib=="night" else "g")+");" in fn(z[lib],"landscape")
    # A drifted uniform must not bypass a literal predicate. Show R4 counterexamples.
    assert (boundary.f(1e-7)==0.) is False and body(z["nocturnal"],"at_night")==["return true;"]
    assert (boundary.f(0.)==0.) is True and body(z["daylight"],"at_night")==["return false;"]
    return "a1"


def check(a,z,mode,variant):
    signatures(a,z,variant,mode)
    if variant=="fog":
        check_fog(a,z,mode)
    elif variant=="entry":
        check_entry(a,z,mode)
    elif variant=="power":
        check_power(a,z,mode)
    else:
        check_schedule(a,z,mode,variant)
    assert fn(z,"scene_ray")==fn(a,"scene_ray")
    assert fn(z,"city_reflection")==fn(a,"city_reflection")
    assert fn(z,"district_normal")==fn(a,"district_normal")
    assert fn(z,"sea_fs")==fn(a,"sea_fs") and "sky_from(" in fn(a,"sea_fs")
    assert "sky_from(" not in fn(a,"standby")
    assert z.count("metal::fwidth(")==a.count("metal::fwidth(")+int(variant=="entry" and mode=="on")
    assert z.count("{")==z.count("}") and z.count("(")==z.count(")")
    return {t:z.count(t)-a.count(t) for t in COUNTS}
def rejects(fn, *args):
    try:
        fn(*args)
    except (ValueError, AssertionError):
        return
    raise AssertionError("negative control was accepted")


def mutants(a,z,mode,v):
    changes=[]
    def alter(old,new,where=None):
        region=z if where is None else fn(z,where)
        assert old in region and old!=new,old
        changes.append(z.replace(region,region.replace(old,new,1),1))
    # A type-preserving declaration swap. All generated functions and
    # mutated call sites are checked even where an MSL compiler might accept them.
    for name,params in signatures(a,z,v,mode).items():
        start=z.index(" "+name+"(")
        end=z.index(") {",start)
        header=z[start:end]
        i,j=next((i,j) for i,x in enumerate(params) for j,y in enumerate(params)
                 if i<j and x.rsplit(" ",1)[0]==y.rsplit(" ",1)[0])
        swapped=header.replace(params[i],"@TEMP@").replace(params[j],params[i]).replace("@TEMP@",params[j])
        changes.append(z[:start]+swapped+z[end:])
        changes.append(z[:end+4]+"    half bad = 0.0;\n"+z[end+4:])
    alter("mask_1 > 0.025","mask_1 >= 0.025")
    alter("distance == closest && candidate < index","distance <= closest")
    if v=="power":
        for coeff,comp in (("0.295","x"),("0.454","x"),("0.81","y"),("1.02","z")):
            token=coeff+" * discPowers."+comp
            w=fn(z,"f2_window_sky")
            n=w.rindex(token)
            changes.append(z.replace(w,w[:n]+w[n:].replace(token,coeff+" * discPowers.w",1)))
        alter("pow(_e20, 920.0)","pow(_e20, 919.0)","f2_window_sky")
        alter("if (no_direct_sun(g))","if (false)","f2_window_sky")
        w=fn(z,"f2_window_sky")
        seq=w.splitlines()
        i=next(i for i,l in enumerate(seq) if "discPowers =" in l)
        seq[i],seq[i+1]=seq[i+1],seq[i]
        changes.append(z.replace(w,"\n".join(seq)))
    elif v=="fog":
        for x,y in (("s_22.paint.w == 31.0","material_1 == 31.0"),
                    ("metal::abs(_e2559) < 0.58","metal::abs(_e2559) <= 0.58"),
                    ("_e2551 * _e2549.x","_e2551"),("light_5 * _e2361","light_5"),
                    ("f2Mapped = tonemap(f2Haze)","f2Mapped = tonemap(c_23)")):
            alter(x,y,"landscape")
        if mode=="on":
            alter("if (f2Ready)","if (true)","landscape")
            alter("f2Rgb = _e2365;","f2Rgb = c_23;","landscape")
            alter("f2Rgb = _e2569;","f2Rgb = _e2365;","landscape")
            alter("fog(f2Rgb, s_22.p","fog(f2Rgb, p_72","landscape")
        else:
            alter("f2Side = _e2569","f2Side = _e2365","landscape")
    elif v=="entry":
        alter("f_2.part = 3.5;","f_2.part = 3.0;")
        alter("f_3.part = 3.5;","f_3.part = 7.0;")
        alter("f_2.part = 3.5;","f_2.part = s_16.part;")
        alter("metal::cross(_e3, _e4)","metal::cross(_e4, _e3)","district_normal")
        alter("(s_17.p.y + _e6) < 0.0","(s_17.p.y + _e6) <= 0.0","facade_clip_fs")
        if mode=="on":
            item=fn(z,"f2_facade_landscape")
            unlit=section(item,"    if (s_22.paint.w == 51.0)", "    float material_1 =")
            for point in ("    bool _e90 =","        float _e131 =","        float _e163 ="):
                changes.append(z.replace(item,item.replace(unlit,"").replace(point,unlit+point)))
            alter("leafDepth.sample_compare(","shadow_tex.sample_compare(","canopy_visibility")
            alter("shadow_tex.sample_compare(","leafDepth.sample_compare(","flight_sun")
            alter("district_depth.sample_compare(","leafDepth.sample_compare(","district_shadow")
            for x,y in (("metal::fwidth(s_22.local)","metal::fwidth(s_22.p)"),
                        ("bool _e60 = at_night(g);","bool _e60 = (g.sun.w == 0.0);"),
                        ("vis_3 = _e128 * _e131;","vis_3 = _e131;"),
                        ("metal::fwidth(s_22.local)","(s_22.paint.w > 0.3125 ? metal::fwidth(s_22.local) : s_22.local)"),("paint.w == 49.0","paint.w >= 49.0"),
                        ("_e200 > 0.04","_e200 >= 0.04"),("light_5 * _e2361","light_5")):
                alter(x,y,"f2_facade_landscape")
    else:
        alter("f2_original(p_45,","facade_glass(p_45,")
        alter("if (framed) {","if (!framed) {","facade_glass")
        if v=="probe":
            alter("dist_15 >= 3200.0","dist_15 > 3200.0","f2_curtain")
            alter("metal::mix(sky.sky, hit.xyz, hit.w)","hit.xyz","f2_curtain")
            alter("2350.0","2390.0","f2_probe")
            alter("ray_9, n_11, light","n_11, ray_9, light","f2_curtain")
            alter("6380.0","6390.0","f2_environment")
        else:
            alter("float f2Incidence = metal::dot(n_11, _e257.xyz);","float f2Incidence = 0.0;","f2_framed")
            alter("0.103, 0.131","0.102, 0.131","f2_framed")
    for mutated in changes:
        assert mutated!=z
        rejects(check,a,mutated,mode,v)
    rejects(check,a,z,"split" if mode=="on" else "on",v)
    return len(changes)+1


def selection_tests():
    choose=group_gate.expected_lib_id
    cases=0
    for platform in ("ios","macos"):
        for p in range(4):
            for q in (1,2):
                for w in (0,1,2):
                    for vis in (0,16000,8000,3500):
                        lid,frame=group_gate.preset(platform,p,q,w,vis)
                        expected=(2,3 if not(w or vis) else 2,1,4 if platform=="ios" else 1)[p] if q==1 else 1
                        assert lid==expected
                        # Independent predicates, including mirror inheritance after a single frame pick.
                        kw=dict(clear_weather=not(w or vis),flight=True,rt=True)
                        assert choose(platform,p,q,mirror=True,**kw)==lid
                        assert choose(platform,p,q,map_view=True,**kw)==1
                        assert choose(platform,p,q,hardware=False,**kw)==0
                        assert choose(platform,p,q,preview=True,**kw)==0
                        assert choose(platform,p,q,**dict(kw,rt=False))==0
                        assert choose(platform,p,q,**dict(kw,flight=False))==1
                        assert choose(platform,p,0,**kw)==0
                        gain=frame["sun"][3]
                        purple=bool(int(frame["canopy_w"]) & 1)
                        night=(gain==0 and not purple)
                        assert night==(p==3)
                        if lid==4:
                            assert night and not purple and frame["optics"]==[1.,1.]
                        if lid in (2,3):
                            assert not night and gain>0 and not purple
                        assert (gain<=0)==(night or (purple and gain<=0))
                        cases+=1
    return cases

def group_tests(expected, variant, mode):
    bad = good = 0
    def preregister(rows):
        # Synthetic registrar freezes the ticket list before constructing readbacks.
        return hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    for platform, states in group_gate.STATE.items():
        plan=dict(period=1,quality=1,weather=0,visibility=0)
        template = dict(fixed_sha256=group_gate.FROZEN.copy(),
                   atomic=True,late_rejected=True,retire_after_last_use=True,requested="F2", actual="F2", epoch=10, variant=variant, mode=mode, platform=platform,
                   lib_id=3, active_sha256=expected["clear_dusk.metal"], fallback="none", partial="",
                   seal="abcdef1234567890", libs={n:dict(id=i, arm="F2", epoch=10, variant=variant, mode=mode,
                       source_sha256=expected[n], compiled=states[i-1], loaded=states[i-1]=="ok", note="",
                       origin="F2" if states[i-1]=="ok" else "-", sha256=expected[n] if states[i-1]=="ok" else "") for i,n in group_gate.LIBRARY.items()})
        def registered(cfg, index, combined=False):
            run=f"{platform}-{variant}-{mode}-"+'-'.join(str(cfg[k]) for k in ("period","quality","weather","visibility"))
            roles=[["main","shadow","mirror"]] if combined else [["main"],["shadow"],["mirror"]]
            return dict(run_id=run,frame_index=index,submission_id=f"submit-{index}",scene_epoch=41,
                        commands=[dict(command_id=f"cmd-{index}-{n}",passes=p) for n,p in enumerate(roles)])
        def sample(cfg,ticket):
            # Synthetic producer. Distinct receipts for each preset, frame and command.
            lid,frame=group_gate.preset(platform,**cfg)
            item=deepcopy(template)
            key={k:v for k,v in ticket.items() if k!="commands"}
            item.update(key,frame=frame,lib_id=lid,active_sha256=expected[group_gate.LIBRARY[lid]])
            key.update(epoch=10,arm="F2",platform=platform,variant=variant,mode=mode,
                       seal="abcdef1234567890",lib_id=lid,active_sha256=item["active_sha256"],plan=cfg.copy())
            item["route"]=dict(binding=deepcopy(key),frame=deepcopy(frame))
            item["snapshot"]=dict(binding=deepcopy(key),versions=dict.fromkeys(group_gate.SCENE,ticket["scene_epoch"]))
            item["execution"]=[dict(deepcopy(c),binding=deepcopy(key),completed=True,foreground=True,
                               cancelled=False,gpu_error=False,late=False) for c in ticket["commands"]]
            return item
        ticket=registered(plan,0)
        ticket_pin=preregister([ticket])
        obs=sample(plan,ticket)
        def test(accept, obj=obs, ref=expected, *, run=None, registration=None, pin=ticket_pin, reason=None, **kw):
            nonlocal good,bad
            args = dict(plan=plan,scene_epoch=41, epoch=10, platform=platform, variant=variant, mode=mode, expected_seal="abcdef1234567890", source_failures=[])
            args.update(kw)
            if registration is None:
                registration=[ticket]
            if run is None:
                run=dict(run_id=registration[0]["run_id"],closed=True,frames=[obj])
            result = group_gate.decide("F2", ref, run, registration=registration, registration_sha256=pin, **args)
            if reason:
                assert result["reasons"]==[reason], result
            assert result["accepted_frames"]==(len(registration) if accept else 0), result
            assert result["valid_sample"] == accept and result["group_failed"] != accept
            assert result["publish"] == ("F2" if accept else "A")
            assert result["invalidated_ids"] == ([] if accept else [1,2,3,4,5])
            good += int(accept)
            bad += int(not accept)
        for i, name in group_gate.LIBRARY.items():
            # Replaying the readback as the "expected" ID must not authorize a mismatch.
            test(i==3, dict(obs, lib_id=i, active_sha256=expected[name]), required_id=i)
            for field,value in (("epoch",9),("epoch",10.0),("sha256","0"*64),("arm","A"),
                                ("loaded",None),("note","compile"),("origin","A"),("source_sha256","0"*64),
                                ("id",True),("compiled",True),("compiled","failed"),("variant","GI"),("mode","off")):
                altered = deepcopy(obs)
                altered["libs"][name][field] = value
                test(False, altered)
            altered = deepcopy(obs)
            del altered["libs"][name]
            test(False, altered)
        for epoch in (True,0,-1,10.0,"10",None):
            altered = deepcopy(obs)
            altered["epoch"] = epoch
            for r in altered["libs"].values():
                r["epoch"] = epoch
            test(False, altered, epoch=epoch)
        for failed in ("", b"", None, {}, False, ["mismatch"]):
            test(False,source_failures=failed)
        for key,val in (("actual","GI"),("partial","compile"),("fallback","night"),("seal","abcdef1234567891"),
                        ("partial",True),("lib_id",3.0),("active_sha256",""),("requested","FS")):
            test(False,dict(obs,**{key:val}))
        mixed = deepcopy(obs)
        mixed["libs"]["nocturnal.metal"]["compiled"]="failed"
        mixed["libs"]["night.metal"]["compiled"]="ok"
        test(False,mixed)
        test(False,ref=dict(expected, **{"night.metal":"0"*64}))
        test(False,platform="unknown")
        test(False,required_id=True)
        for q in (1,2):
            for period in range(4):
                for weather,vis in [(0,0),(1,0),(0,16000)]:
                    cfg=dict(period=period,quality=q,weather=weather,visibility=vis)
                    k,frame=group_gate.preset(platform,**cfg)
                    reg=registered(cfg,0)
                    reg_pin=preregister([reg])
                    actual=sample(cfg,reg)
                    test(not (period==3 and variant in ("entry","fog")),actual,plan=cfg,registration=[reg],pin=reg_pin)
                    wrong=3 if k==1 else 1
                    test(False,dict(actual,lib_id=wrong,active_sha256=expected[group_gate.LIBRARY[wrong]]),plan=cfg,required_id=wrong,registration=[reg],pin=reg_pin)
        for key,val in (("period",0),("quality",2),("rt",False),("hardware",False),("internal",[1535,1081]),
                        ("spatial",False),("output",[2853,2006]),("weather",2),("visibility",8000),
                        ("map_view",True),("flight",False),("mirror",True),("preview",True),
                        ("optics",[0.,1.]),("climate_x",1.),("atmosphere_x",16000.),("origin_w",1.),
                        ("canopy_w",23.),("sun",[0.,1.,0.,.24]),("quality",True)):
            test(False,dict(obs,frame=dict(obs["frame"],**{key:val})))
        night_cfg=dict(period=3,quality=1,weather=0,visibility=0)
        idx,frame=group_gate.preset(platform,**night_cfg)
        frame["sun"][3]=boundary.f(1e-7)
        nt=registered(night_cfg,0)
        night_pin=preregister([nt])
        invalid=sample(night_cfg,nt)
        invalid["frame"]=frame
        invalid["route"]["frame"]=frame
        test(False,invalid,plan=night_cfg,registration=[nt],pin=night_pin)
        for name in group_gate.SCENE:
            altered=deepcopy(obs)
            altered["snapshot"]["versions"][name]=40
            test(False,altered)
        test(False,dict(obs,execution=None))
        test(False,dict(obs,execution=dict(completed=True,foreground=True,cancelled=False,gpu_error=False)))
        schedule=[ticket,registered(plan,1)]
        full_pin=preregister(schedule)
        run=dict(run_id=ticket["run_id"],closed=True,frames=[obs,sample(plan,schedule[1])])
        def batch(ok=False,data=run,reg=schedule,pin=full_pin,**kw):
            test(ok,run=data,registration=reg,pin=pin,**kw)
        batch(True)
        single=registered(plan,0,combined=True)
        single_pin=preregister([single])
        test(True,sample(plan,single),registration=[single],pin=single_pin)
        reverse=deepcopy(run)
        reverse["frames"][1]["execution"].reverse()
        batch(True,reverse)  # successful callbacks need not arrive in command order
        batch(data=dict(run,closed=False))
        batch(data=dict(run,run_id="other"))
        batch(data=dict(run,frames=[obs]))
        batch(data=dict(run,frames=[obs,obs]))
        batch(data=dict(run,frames=list(reversed(run["frames"]))))
        batch(reg=[])
        batch(reg=[ticket,ticket])
        for key,val in (("run_id","other"),("frame_index",True),("frame_index",0),
                        ("submission_id",ticket["submission_id"]),("scene_epoch",True),
                        ("commands",ticket["commands"]),("commands",schedule[1]["commands"][:-1])):
            batch(reg=[ticket,dict(schedule[1],**{key:val})])
        for field in ("execution","route","snapshot"):
            swapped=deepcopy(run)
            x,y=swapped["frames"]
            x[field],y[field]=y[field],x[field]
            batch(data=swapped)
            replay=deepcopy(run)
            replay["frames"][1][field]=deepcopy(obs[field])
            batch(data=replay)
        for n in range(3):
            def mutate():
                data=deepcopy(run)
                return data,data["frames"][1]["execution"]
            data,cbs=mutate()
            del cbs[n]
            batch(data=data)
            data,cbs=mutate()
            cbs[n]=deepcopy(obs["execution"][n])
            batch(data=data)
            data,cbs=mutate()
            cbs[n]=deepcopy(cbs[(n+1)%3])
            batch(data=data)
            data,cbs=mutate()
            cbs.append(deepcopy(cbs[n]))
            batch(data=data)
            for key in ("completed","foreground","cancelled","gpu_error","late"):
                for wrong in (None,not cbs[n][key],int(cbs[n][key])):
                    data,cbs=mutate()
                    cbs[n][key]=wrong
                    batch(data=data)
            for key,val in (("run_id","prior"),("frame_index",0),("frame_index",True),
                            ("submission_id","submit-0"),("scene_epoch",40),("epoch",9),("lib_id",1),
                            ("active_sha256","0"*64),("plan",dict(plan,quality=2)),("mode","off"),
                            ("variant","FS"),("arm","A"),("seal","1"*16)):
                data,cbs=mutate()
                cbs[n]["binding"][key]=val
                batch(data=data)
            for key,val in (("passes",["other"]),("command_id","unknown"),("binding",None)):
                data,cbs=mutate()
                cbs[n][key]=val
                batch(data=data)
        # A new scene may legitimately publish at a frame boundary, never mid-frame.
        advanced=[ticket,dict(schedule[1],scene_epoch=42)]
        advanced_pin=preregister(advanced)
        data=dict(run,frames=[obs,sample(plan,advanced[1])])
        batch(True,data,advanced,pin=advanced_pin,scene_epoch=None)
        batch(False,run,advanced,pin=advanced_pin,scene_epoch=None)
        # All internal stamps and command completions match. Even a matching
        # digest cannot authorize a rollback, a gap or a frame renumbering.
        for invalid_schedule in (advanced+[registered(plan,2)], [ticket,registered(plan,2)]):
            invalid_pin=preregister(invalid_schedule)
            stale=dict(run,frames=[sample(plan,t) for t in invalid_schedule])
            batch(False,stale,invalid_schedule,pin=invalid_pin,scene_epoch=None,reason="registration")
        # Keep the original registrar's pin. A selected success subset, a
        # new self-consistent scene or a collector's own digest cannot replace it.
        for subset in ([ticket],[schedule[1]],advanced):
            selected=dict(run,frames=[sample(plan,t) for t in subset])
            batch(False,selected,subset,scene_epoch=None,reason="registration_sha256")
        for bad_pin in (None,"","0"*64,full_pin.upper(),full_pin+"\n",full_pin.encode(),True):
            batch(pin=bad_pin,reason="registration_sha256")
        batch(data=dict(run,registration_sha256=full_pin),pin=None,reason="registration_sha256")
        batch(data=dict(run,registration_sha256=full_pin),reason="run_incomplete")
        for name in group_gate.FROZEN:
            test(False,dict(obs,fixed_sha256=dict(obs["fixed_sha256"],**{name:"0"*64})))
        for key in ("scene_epoch","atomic","late_rejected","retire_after_last_use","frame","snapshot"):
            altered=deepcopy(obs)
            del altered[key]
            test(False,altered)
        test(False,scene_epoch=0)
        test(False,scene_epoch=True)
        test(False,plan=None)
    return dict(approved=good, rejected=bad)


def tables():
    fixture = json.loads((JOB/"dynamic_fixture.json").read_text())
    rows = list(csv.DictReader((JOB/"frame_gate.csv").open()))
    impacts = list(csv.DictReader((JOB/"impact.csv").open()))
    expected = {(e["id"],obj,e["from"],e["to"]) for e in fixture["events"] for obj in e["receivers"]}
    assert all(o in fixture["objects"] for _,o,_,_ in expected)
    assert set(fixture["builds"]["variants"])==set(BUILDS)
    assert len(rows)==2*len(BUILDS)*len(expected)
    assert len({r["change_id"] for r in impacts})==len(impacts)
    for v in BUILDS:
        receivers = {r["receiver"] for r in impacts if r["variant"] == v}
        assert {"整趟逐帧登记","material-3","59 kovik_surface","航站楼 part=8","普通墙窗 part<1.5",
                "低眩光塔","镜面建筑 facet","混合镜像地块","地面投影","街道投影","间接光接收面"} <= receivers
        if v=="power":
            assert {"sea_fs","water_radiance"} <= receivers and "standby" not in receivers
        for m in ("split","on"):
            sel=[r for r in rows if r["variant"]==v and r["mode"]==m]
            assert len(sel)==len(expected)
            assert {(r["case"],r["fixture_id"],int(r["source_epoch"]),int(r["target_epoch"])) for r in sel}==expected
            assert all(r["status"]=="待验" and all(r[x]=="待采" for x in
                       ("full","dynamic","switch_back","stable","actual_id","map_idle_stopped")) for r in sel)
    assert "ray_count" not in rows[0]
    assert all(all(q[k]=="待采" for k in ("shadow_ray_count","glass_ray_count","flight_compare_count","leaf_compare_count","district_compare_count",
          "run_id","frame_index","submission_id","registration_sha256","registered_count","previous_scene_epoch","required_commands","completed_commands","visibility","footprint","quad_active_mask")) for q in rows)
    for e in fixture["events"]:
        if e["id"] in ("E07","E10"):
            assert {"P","Tree","Mirror","Quad47","Quad49","Quad51","Quad52","Quad53"}<=set(e["receivers"])
        if e["id"] in ("E01","E02","E03"):
            assert {"Ground","Street","Indirect","Lake","Mirror"} <= set(e["receivers"])
        if e["id"]=="E07":
            assert {"Old","K","Terminal","Lake","Mirror","Moving","Flame","Flash","Blast"}<=set(e["receivers"])
        if e["id"]=="E12":
            assert {"Near31Lo","Near31Hi","SlopeEq","SlopeLo","SlopeHi","Mat31","Mat46","Mat48","Mirror"}<=set(e["receivers"])
        if e["id"]=="E09":
            assert {"R","M","Map","W"} <= set(e["receivers"])
    return dict(impacts=len(impacts),frames=len(rows),per_build=len(expected),status="pending")


def main(base):
    if not __debug__:
        raise ValueError("assertions required")
    result = {"inputs":dict(checksums(base)), "control220":{}, "variants":{}, "dynamic":tables(),
              "counterexample":boundary.affine_counterexample()}
    a = {lib:(base/"A1"/(lib+".metal")).read_text() for lib in LIBS}
    raster = (base/"A1/apple.metal").read_text()
    pinned = json.loads((JOB/"control220/expected.json").read_text())
    for m in ("split","on"):
        control=patch.fingerprints(patch.render(base,m,driver.transform))
        assert control == pinned[m]
        if m == "on" and (JOB/"control220/on").exists():
            assert not group_gate.inspect_group(JOB/"control220/on",control)
        result["control220"][m]=control
    result["preset_count"]=selection_tests()
    result["fog_boundaries"]=fog_boundaries()
    result["guard_rejected"]=guard_tests(a)
    for filename,sha in group_gate.FROZEN.items():
        assert digest((base/"A1"/filename).read_bytes())==sha
    result["coverage"]=boundary.gate_samples(a["hardware"])
    result["finite_lobby"]=boundary.lobby(a["hardware"])
    result["probe_cases"]=boundary.probe()
    for v,(mod,sub,filename) in BUILDS.items():
        modes={}
        result["variants"][v]={}
        for mode in ("split","on"):
            outputs = patch.render(base,mode,mod.transform)
            z = {lib:outputs[lib+".metal"].decode() for lib in LIBS}
            modes[mode] = z
            pipeline_sets(a,z,raster)
            for child in ("daylight","clear_dusk","nocturnal"):
                damaged=dict(z)
                damaged[child]+="\n"
                rejects(pipeline_sets,a,damaged,raster)
            expected=patch.fingerprints(outputs)
            assert expected == group_gate.reference(v,mode)
            if (JOB/"generated").exists():
                assert not group_gate.inspect_group(JOB/"generated"/sub/mode,expected)
            summary=dict(fingerprints=expected,group_tests=group_tests(expected,v,mode),libraries={})
            result["variants"][v][mode]=summary
            assert z["night"].count("at_night()")==a["night"].count("at_night()")
            summary["night_policy"]=check_night(a,z,mode,v)
            if v in ("entry","fog"):
                damaged=dict(z)
                damaged["night"]+="\n"
                rejects(check_night,a,damaged,mode,v)
            summary["chain_mutants_rejected"]=3
            for lib,s in z.items():
                assert mod.transform(a[lib],"off")==a[lib]
                assert mod.transform(a[lib])==(s if mode=="on" else mod.transform(a[lib],"on"))
                assert boundary.gate_samples(s)==result["coverage"]
                unchanged=lib=="night" and v in ("entry","fog")
                assert (s==a[lib])==unchanged
                if not unchanged:
                    for other,_,_ in BUILDS.values():
                        rejects(other.transform,s,"split")
                        rejects(other.transform,s,"on")
                for bad in (a[lib]+"\n",raster,(base/"A1/post.metal").read_text()):
                    rejects(mod.transform,bad,mode)
                rejects(mod.transform,a[lib],"invalid")
                if unchanged:
                    assert all(mod.transform(s,m)==s for m in ("on","split"))
                    summary["libraries"][lib]=dict(delta_bytes=0,mutants_rejected=0,original=True)
                    continue
                summary["libraries"][lib]=dict(delta_bytes=len(s.encode())-len(a[lib].encode()),
                    source_count_delta=check(a[lib],s,mode,v),mutants_rejected=mutants(a[lib],s,mode,v))
        diff=""
        for lib in LIBS:
            left,right=(modes[m][lib] for m in ("split","on"))
            diff+="".join(difflib.unified_diff(left.splitlines(True),right.splitlines(True),"a/"+lib+".metal","b/"+lib+".metal"))
            if v in ("entry","fog") and lib=="night":
                assert left==right==a[lib]
                continue
            if v=="fog":
                assert left.replace(fn(left,"landscape"),fn(right,"landscape"))==right
            elif v=="power":
                change=section(left,"metal::float3 f2_window_sky(","\n}")
                assert change.count("disc_2 =")==2
                rewritten=[]
                for l in change.splitlines(True):
                    if "disc_2 =" in l:
                        for c,e in zip("xyz",(23,162,920)):
                            l=l.replace(f"metal::pow(_e20, {e}.0)","discPowers."+c)
                    rewritten.append(l)
                assert left.replace(change,"".join(rewritten))==right
            elif v=="probe":
                curtain=fn(left,"f2_curtain")
                moved=next(l for l in curtain.splitlines(True) if "hit = f2_probe(" in l)
                i=curtain.index("\n    F2Environment sky =")+1
                assert left.replace(curtain,curtain[:i]+moved+curtain[i:].replace(moved,"",1))==right
            elif v=="strict":
                d=fn(left,"f2_framed")
                city=next(l for l in d.splitlines(True) if "_e166 = city_reflection(" in l)
                dots=section(d,"    float _e169 =","    float fresnel =")
                assert left.replace(city+dots,dots+city)==right
            else:
                assert left.replace(fn(left,"f2_facade_landscape"),fn(right,"f2_facade_landscape"))==right
        assert diff==(JOB/filename).read_text()
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path)
    main(patch.baseline(parser.parse_args().baseline))
