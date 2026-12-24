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


def check_curtain(a, z, mode):
    ref = body(a, "facade_glass")
    env = body(z, "f2_environment")
    trace = body(z, "f2_trace")
    finish = body(z, "f2_finish_glass")
    assert env.pop() == "return F2Environment{_e165, blend_1};"
    assert trace.pop() == "return _e166;"
    for name in ("facade_glass", "f2_curtain"):
        driver = body(z, name)
        if mode == "on" and name == "f2_curtain":
            assert driver[4] == "float _e169 = sat(metal::abs(metal::dot(eyeRay, n_11)));"
            assert not any("eyeRay" in x for x in driver[5:])
            assert driver[11] == "float _e183 = _e18 ? 0.0 : sat(metal::dot(ray_9, g.sun.xyz));"
            assert not any("ray_9" in x for x in driver[13:])
            # Undo the two lifetime changes for the full A reconstruction.
            # For no sun, the unchanged gloss conditional ignores _e183.
            driver = (driver[:4] + driver[5:11] + driver[12:15] + [driver[4],driver[15],
                      "metal::float4 _e180 = g.sun;",
                      "float _e183 = sat(metal::dot(ray_9, _e180.xyz));"] + driver[16:])
        assert driver[14] == "float fresnel = f2_fresnel(_e169);"
        assert driver[17] == "float gloss_1 = f2_gloss(_e18, _e183, fp_5);"
        driver[14],ret = body(z,"f2_fresnel")
        assert ret=="return fresnel;"
        driver[17],ret = body(z,"f2_gloss")
        assert ret=="return gloss_1;"
        assert driver[8:13] == [
            "F2Environment horizon = f2_environment(p_41, ray_9, exposure_2, g,",
            "noise_tex, repeat_samp, height_tex, twilight_map);",
            "metal::float3 _e166 = f2_trace(p_41, n_11, ray_9, fp_5, horizon.sky,",
            "g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors,",
            "nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);"]
        assert driver[-2:] == [
            "return f2_finish_glass(p_41, n_11, tint_3, light, fp_5, framed, g,",
            "exposure_2, horizon.blend, _e166, fresnel, gloss_1);"]
        assert env[:3]+driver[:8]+env[3:]+trace+driver[13:-2]+finish == ref
    return len(ref)


def check_wall(a, z):
    ref = body(a, "district_paving")
    side = next(i for i,x in enumerate(ref) if x.startswith("metal::float2 tangent ="))
    stop = next(i for i,x in enumerate(ref) if x.startswith("return (frontage *")) + 1
    cover = body(z, "f2_coverage")
    window = body(z, "f2_window")
    front = body(z, "f2_frontage")
    assert cover.pop() == "return F2Pane{F2Coverage{cells_1, pitch_2, panes, w.y, _e366, _e379, mask_1, c_19}, fade_1};"
    assert re.findall(r"(?:metal::float[23]|float) (\w+);",
                      z.split("struct F2Coverage {")[1].split("};")[0]) == [
        "cells","pitch","panels","halfHeight","story","ribs","mask","wall"]
    assert window[:7] == [
        "F2Pane pane = f2_coverage(p_42, n_12, fp_6, k_6, baseColor, w);",
        "F2Coverage cover = pane.geometry;", "metal::float2 cells_1 = cover.cells;", "float fade_1 = pane.fade;",
        "float mask_1 = cover.mask;", "metal::float3 c_19 = cover.wall;",
        "metal::float3 glass = {};"]
    assert window[-2:] == [
        "return f2_frontage(cover, k_6, p_42, n_12, fp_6, light_1, near_2,",
        "glass, g, noise_tex, repeat_samp, height_tex);"]
    assert front[:8] == [
        "metal::float2 cells_1 = cover.cells;", "metal::float2 pitch_2 = cover.pitch;",
        "metal::float2 panes = cover.panels;", "float _e366 = cover.story;",
        "float _e379 = cover.ribs;", "float mask_1 = cover.mask;",
        "metal::float3 c_19 = cover.wall;", "float _e649 = cover.halfHeight;"]
    calc = cover + [x.replace("f2_curtain(", "facade_glass(") for x in window[7:-2]]
    calc += ["float _e649 = w.y;"] + front[8:]
    assert ref[side:stop] == calc, "wall arithmetic, order or gate drift"
    return len(calc)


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
            elif c == '<' and src[:pos].endswith("texture2d"):
                stack.append(c)
            elif c in ')]}' or (c == '>' and stack and stack[-1]=='<'):
                assert stack.pop() == {')':'(',']':'[','}':'{','>':'<'}[c]
            elif c == ',' and not stack:
                args.append(src[start:pos].strip())
                start = pos+1
        else:
            raise ValueError("unbalanced arguments")


def check_interfaces(z):
    r = "g noise_tex repeat_samp height_tex twilight_map vehicleColors nativeVehicle nativeScene surfaceColors nativeRelief ridge_mask _buffer_sizes"
    signatures = {
        "f2_environment": ("p_41 ray_9 exposure_2 g noise_tex repeat_samp height_tex twilight_map",2),
        "f2_fresnel": ("_e169",2),
        "f2_gloss": ("_e18 _e183 fp_5",2),
        "f2_trace": ("p_41 n_11 ray_9 fp_5 _e165 "+r,2),
        "f2_finish_glass": ("p_41 n_11 tint_3 light fp_5 framed g exposure_2 blend_1 _e166 fresnel gloss_1",2),
        "f2_curtain": ("p_41 n_11 tint_3 light fp_5 framed "+r,2),
        "facade_glass": ("p_41 n_11 tint_3 light fp_5 framed "+r,2),
        "f2_coverage": ("p_42 n_12 fp_6 k_6 c_19 w",1),
        "f2_frontage": ("cover k_6 p_42 n_12 fp_6 light_1 near_2 glass g noise_tex repeat_samp height_tex",1),
        "f2_window": ("a_8 p_42 fp_6 n_12 light_1 k_6 near_2 baseColor w "+r,1),
    }
    for fn,(names,count) in signatures.items():
        params,*calls = arguments(z,fn)
        assert [p.split()[-1] for p in params] == names.split(),fn
        assert len(calls) == count
        for call in calls:
            assert len(call) == len(params)
            if fn in ("f2_trace","f2_curtain","facade_glass","f2_window"):
                assert call[-12:] == r.split()
        if fn == "f2_window":
            assert calls[0][:9] == "a_8 p_42 fp_6 n_12 light_1 k_6 near_2 c_19 w".split()
        if fn == "f2_finish_glass":
            assert all(c[-2:] == ["fresnel","gloss_1"] for c in calls)


def check_scope(a,z):
    check_interfaces(z)
    wall = a[a.index("        metal::float2 tangent = metal::normalize(metal::float2(n_12.z,"):
             a.index("\n    } else {", a.index("return (frontage *")) + 1]
    start = z.index("// F2 R2.")
    end = z.index("metal::float3 district_paving(",start)
    mod = z[start:end]
    assert mod.count("city_reflection(")==1 and mod.count("window_sky(")==2
    assert not re.search(r"dfdx|dfdy|fwidth|\[\[|\.sample\(|\bhalf[234]?\b|@",mod)
    assert mod.count("{")==mod.count("}") and mod.count("(")==mod.count(")")
    old = z[:start]+patch._function(a,"facade_glass")+"\n\n"+z[end:]
    old = old.replace("f2_curtain(p_72,", "facade_glass(p_72,", 1)
    old = old.replace("    float k_6 = metal::rint(a_8.w);",
                      "    metal::float3 glass = {};\n    float k_6 = metal::rint(a_8.w);", 1)
    assert old.replace(patch._WINDOW,wall,1)==a
    assert all(a.count(x)==z.count(x) for x in COUNTS)


COUNTS = ("window_sky(","city_reflection(","LOOP_IS_BOUNDED","g.sun.w","g.climate.x",
          "g.atmosphere.x","metal::dfdy(","metal::dfdx(","metal::fwidth(","metal::pow(")


def pipeline_sets(bases,libs,raster):
    # Mirror src218 graphics/src/apple/pipeline.rs native_programs_never_trace_in_software.
    assert len(set(libs.values())) == 5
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


def check_power(a,z,mode):
    # Inline each packed value back into its two users to reconstruct A.
    sky = pow_patch.function(z,"f2_sky_disc")
    window = pow_patch.function(z,"window_sky")
    assert z.replace(sky+"\n\n"+window,pow_patch.function(a,"window_sky")) == a
    sky = sky.replace("f2_sky_disc(\n    metal::float3 discPowers,","sky_from(")
    window = window.replace("f2_sky_disc(discPowers, ","sky_from(")
    packed = "    metal::float3 discPowers = metal::float3(metal::pow(_e8, 23.0), metal::pow(_e8, 162.0), metal::pow(_e8, 920.0));\n"
    assert window.count(packed)==1
    window = window.replace(packed,"")
    for exp,axis in zip((23,162,920),"xyz"):
        key = "discPowers."+axis
        assert sky.count(key)==(2 if mode=="on" else 0)
        assert window.count(key)==1
        sky = sky.replace(key,f"metal::pow(_e20, {exp}.0)")
        window = window.replace(key,f"metal::pow(_e8, {exp}.0)")
    assert sky==pow_patch.function(a,"sky_from")
    assert window==pow_patch.function(a,"window_sky")
    assert "sky_from(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map)" in window
    # Same SSA input after parameter substitution: g.sun, dir_1, no renormalization.
    assert "sat(metal::dot(rd_6, _e17.xyz))" in sky and "metal::float4 _e17 = g.sun;" in sky
    assert "sat(metal::dot(dir_1, _e5.xyz))" in window and "metal::float4 _e5 = g.sun;" in window


def reject(fn,*args):
    try:
        fn(*args)
    except (ValueError,AssertionError):
        return
    raise AssertionError("negative control passed: "+fn.__name__)


def group_tests(expected,arm):
    good = dict(actual=arm, requested=arm, epoch=18, lib_id=3, fallback="none",
                active_sha256=expected["clear_dusk.metal"],
                libs={n:dict(id=i,epoch=18,compiled=True,arm=arm,sha256=expected[n])
                      for i,n in group_gate.LIBRARY.items()})
    def check(row,fail=True,problems=()):
        verdict = group_gate.decide(arm,expected,row,required_id=3,epoch=18,source_failures=problems)
        assert verdict["group_failed"]==fail and verdict["valid_sample"]!=fail
        assert verdict["publish"]==("A" if fail else arm)
        assert verdict["invalidated_ids"]==([1,2,3,4,5] if fail else [])
    check(good,False)
    check(good,True,["source drift"])
    check(good,True,None)
    check(None)
    count = 3
    for name in expected:
        row = deepcopy(good)
        del row["libs"][name]
        check(row)
        count += 1
        for key,value in (("id",0),("epoch",17),("compiled",False),("arm","A"),("sha256","foreign")):
            row = deepcopy(good)
            row["libs"][name][key] = value
            check(row)
            count += 1
    for key,value in (("actual",arm+"*"),("requested","A"),("epoch",17),
                      ("lib_id",2),("active_sha256","wrong"),("fallback","compile")):
        check(dict(good,**{key:value}))
        count += 1
    return count


def main(base):
    if not __debug__:
        raise RuntimeError("run without -O")
    patch._sources(base/"src218")
    source_files = ("patch.py","f2.metal.in","pow_patch.py","verify.py","reproduce.py",
                    "boundary.py","group_gate.py","test_io.py")
    result = {"manifests":dict(checksums(base)),
              "source_sha256":{n:digest((JOB/n).read_bytes()) for n in source_files},
              "affine_counterexample":boundary.affine_counterexample()}
    a = {lib:(base/"A1"/(lib+".metal")).read_bytes().decode() for lib in LIBS}
    raster = (base/"A1/apple.metal").read_text()
    post = (base/"A1/post.metal").read_text()
    pipeline_sets(a,a,raster)
    assert list(arguments("f(floor(x), dot(a,b), max(g(k,h),p))","f"))==[
        ["floor(x)","dot(a,b)","max(g(k,h),p)"]]
    for title,mod in (("F2",patch),("JF2-01",pow_patch)):
        result[title] = {}
        for wrong in (raster,post):
            assert mod.transform(wrong,"off")==wrong
            for mode in ("split","on"):
                reject(mod.transform,wrong,mode)
        for mode in ("split","on"):
            outputs = patch.render(base,mode,mod.transform)
            hashes = patch.fingerprints(outputs)
            libs = {n:outputs[n+".metal"].decode() for n in LIBS}
            pipeline_sets(a,libs,raster)
            info = {"expected":hashes,"libraries":{}}
            result[title][mode]=info
            if mod is patch:
                info["group_failures_rejected"] = group_tests(hashes,"F2" if mode=="on" else "FS")
            for lib in reversed(LIBS):
                z,s = libs[lib],a[lib]
                assert mod.transform(s,"off")==s and z!=s
                assert mod.transform(s,mode)==z
                assert mode!="on" or mod.transform(s)==z
                reject(mod.transform,s+" ",mode)
                reject(mod.transform,s,"ON")
                for another in (patch,pow_patch):
                    reject(another.transform,z,"split")
                    reject(another.transform,z,"on")
                row = dict(off=digest(s.encode()),added_bytes=len(z.encode())-len(s.encode()),
                           counts_A={x:s.count(x) for x in COUNTS},
                           delta={x:z.count(x)-s.count(x) for x in COUNTS})
                if mod is patch:
                    check_scope(s,z)
                    row.update(curtain_lines=check_curtain(s,z,mode),window_lines=check_wall(s,z),
                               **boundary.gate_samples(z))
                else:
                    check_power(s,z,mode)
                info["libraries"][lib]=row
            if mode=="on":
                for lib in LIBS:
                    z = libs[lib]
                    split = mod.transform(a[lib],"split")
                    assert z != split
                    if mod is patch:
                        assert z.replace(patch._function(z,"f2_curtain"),
                                         patch._function(split,"f2_curtain")) == split
                    else:
                        assert z.replace(pow_patch.function(z,"f2_sky_disc"),
                                         pow_patch.function(split,"f2_sky_disc")) == split
                if mod is patch:
                    z=libs["hardware"]
                    for old,new in (("k_6 != 3.0","k_6 != 2.0"),("mask_1 > 0.025","mask_1 >= 0.025"),
                                    ("n_12.y) < 0.58","n_12.y) <= 0.58"),("rint(a_8.w)","floor(a_8.w)")):
                        reject(boundary.gate_samples,z.replace(old,new))
                    reject(check_interfaces,z.replace("_e166, fresnel, gloss_1);","_e166, gloss_1, fresnel);"))
                    reject(pipeline_sets,a,dict(libs,clear_dusk=libs["clear_dusk"]+" "),raster)
                    reject(pipeline_sets,a,dict(libs,hardware=z.replace("candidate < index","candidate > index")),raster)
    result["result"]="PASS static, CPU binary32 probes, synthetic group rejection only"
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path)
    main(patch.baseline(parser.parse_args().baseline))
