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
            elif c == '<' and src[:pos].endswith("texture2d"):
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
from control220 import driver

BUILDS = {"probe": (patch, ".", "minimal.patch"),
          "strict": (strict_patch, "strict", "strict.patch"),
          "power": (pow_patch, "power", "power.patch")}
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


def check_power(a, z, mode):
    win = fn(z, "window_sky")
    core = fn(z, "f2_sky_core")
    assert z.count("f2_sky_core(") == 3 and z.count("metal::float3 sky_from(") == 1
    assert fn(z, "sky_from") == "    return f2_sky_core(metal::float3(0.0), false, world, rd_6, g, noise_tex, repeat_samp, twilight_map);"
    require_order(win, "_e5 = g.sun;", "_e8 = sat(metal::dot(dir_1, _e5.xyz));",
                  "metal::float3 discPowers =", "float disc_2 =", "f2_sky_core(discPowers,")
    require_order(core, "bool _e2 = at_night(", "_e17 = g.sun;", "_e20 = sat(metal::dot(rd_6, _e17.xyz));",
                  "afterglow(g)", "sunset(g)")
    decl = "    metal::float3 discPowers = metal::float3(metal::pow(_e8, 23.0), metal::pow(_e8, 162.0), metal::pow(_e8, 920.0));\n"
    assert win.count(decl) == 1
    win = win.replace(decl, "")
    flag = {"on": "true", "split": "false"}[mode]
    win = win.replace("f2_sky_core(discPowers, " + flag + ", ", "sky_from(")
    for x, n in zip("xyz", (23, 162, 920)):
        p = f"metal::pow(_e20, {n}.0)"
        token = f"(usePowers ? discPowers.{x} : {p})"
        assert core.count(token) == 2 and win.count("discPowers." + x) == 1
        core = core.replace(token, p)
        win = win.replace("discPowers." + x, p.replace("_e20", "_e8"))
    assert core == fn(a, "sky_from") and win == fn(a, "window_sky")
    restored = z.replace(section(z, "inline metal::float3 f2_sky_core(", "metal::float3 sky_from("), "")
    for name in ("sky_from", "window_sky"):
        restored = restored.replace(patch._function(restored, name), patch._function(a, name))
    assert restored == a


def check_terms(old_tail, z):
    t = fn(z, "f2_terms")
    end = fn(z, "f2_finish")
    terms = section(t, "    F2Terms t = {", "};").split("{", 1)[1]
    back, scale, weight, spec, zero1, zero2 = next(arguments("vals(" + terms + ")", "vals"))
    assert zero1 == zero2 == "0.0"
    assert "        t.detail = occupied;\n        t.edge = 1.0 - fresnel;\n        return t;" in t
    base = t[:t.index("    F2Terms t = {")]
    warm = section(t, "    if (framed)", "        t.detail = occupied;")
    joint = section(t, "    metal::float2 cells =", "    t.detail = (0.67")
    mullion = t.split("    t.detail = ")[-1].split(";\n")[0]
    assert t.endswith("    t.detail = " + mullion + ";\n    return t;")
    first = end.splitlines()[0]
    assert first.endswith("metal::mix(t.back, _e166 * t.scale, t.weight) + t.spec;")
    for field, value in zip(("t.back", "t.scale", "t.weight", "t.spec"), (back, scale, weight, spec)):
        first = first.replace(field, value)
    add = end.splitlines()[2].replace("t.detail", "occupied").replace("t.edge", "(1.0 - fresnel)")
    close = end.splitlines()[4].replace("t.detail", mullion)
    assert len(end.splitlines()) == 5 and end.splitlines()[1:4:2] == ["    if (framed) {", "    }"]
    assert base + first + "\n" + warm + add + "\n    }\n" + joint + close == old_tail


def check_schedule(a, z, mode, variant):
    old = fn(a, "facade_glass")
    legacy, curtain = (fn(z, n) for n in ("facade_glass", "f2_curtain"))
    ray = section(old, "    metal::float4 _e8 = g.origin;", "    bool _e18")
    constants = old.split(ray)[0]
    exp = section(old, "    bool _e18", "    metal::float3 _e28")
    env = section(old, "    metal::float3 _e28", "    metal::float3 _e166")
    assert fn(z, "f2_environment") == exp + constants + env + "    return F2Environment{_e165, blend_1, exposure_2, _e18};"
    assert legacy.startswith(ray) and curtain.startswith(ray)
    city = section(old, "    metal::float3 _e166", "    float _e169")
    tail = old.split(city)[1]
    assert city in legacy
    require_order(legacy, "metal::reflect(", "f2_environment(", "city_reflection(", "f2_finish(")
    assert list(arguments(z,"facade_glass")) == list(arguments(a,"facade_glass"))[::2]
    orig = list(arguments(a, "facade_glass"))
    assert list(arguments(z, "f2_curtain")) == [orig[i] for i in (0, 1, 3)]
    for name in ("f2_environment", "f2_finish", "f2_terms", "f2_probe", "f2_composite"):
        calls = list(arguments(z, name))
        if calls:
            assert len(calls) == 3 and all(len(q) == len(calls[0]) for q in calls)
            if name in ("f2_environment", "f2_finish", "f2_terms"):
                assert calls[1] == calls[2]
    if variant == "probe":
        order = ["f2_environment(", "f2_probe("]
        if mode == "on":
            order.reverse()
        require_order(curtain, "metal::reflect(", *order, "f2_composite(_e165, hit)", "f2_finish(")
        assert fn(z, "f2_finish") == tail
        query = fn(z, "f2_probe")
        assert query.count("scene_ray(") == 1
        query = query.replace("return F2Hit{};", "return background;")
        query = query.replace("return F2Hit{_e41.rgb,", "return metal::mix(background, _e41.rgb,").replace(", true};", ");")
        assert query == fn(a, "city_reflection")
        assert fn(z, "f2_composite").strip() == """if (!hit.active) {
        return background;
    }
    return metal::mix(background, hit.rgb, hit.weight);"""
        ori = list(arguments(a, "city_reflection"))
        probe = list(arguments(z, "f2_probe"))
        assert probe[0] == ori[0][:4] + ori[0][5:] and probe[2] == ori[1][:4] + ori[1][5:]
        assert probe[1] == [param.split()[-1] for param in probe[0]]
        assert fn(z, "city_reflection") == "    return f2_composite(background, f2_probe(" + ", ".join(probe[1]) + "));"
        z = z.replace(section(z, "struct F2Hit {", "metal::float3 city_reflection("), "")
        z = z.replace(patch._function(z,"city_reflection"), patch._function(a,"city_reflection"))
    else:
        check_terms(tail, z)
        assert city in curtain
        require_order(legacy, "city_reflection(", "f2_terms(", "f2_finish(")
        order = ["city_reflection(", "f2_terms("]
        if mode == "on":
            order.reverse()
        require_order(curtain, "f2_environment(", *order, "f2_finish(")
    block = section(z, "struct F2Environment {", "metal::float3 district_paving(")
    assert block.count("{") == block.count("}") and block.count("(") == block.count(")")
    assert not re.search(r"dfdx|dfdy|fwidth|\[\[|\.sample\(|\bhalf[234]?\b|@",block)
    z = z.replace(block, patch._function(a,"facade_glass") + "\n\n")
    assert z.replace("f2_curtain(", "facade_glass(") == a


def check(a, z, mode, variant):
    if variant == "power":
        check_power(a, z, mode)
    else:
        check_schedule(a, z, mode, variant)
    assert all(a.count(t) == z.count(t) for t in COUNTS)
    assert fn(z, "scene_ray") == fn(a, "scene_ray")
    return {t: z.count(t) for t in COUNTS}

def rejects(fn, *args):
    try:
        fn(*args)
    except (ValueError, AssertionError):
        return
    raise AssertionError("negative control was accepted")


def mutants(a, z, mode, v):
    changes = [("mask_1 > 0.025", "mask_1 >= 0.025"),
               ("distance == closest && candidate < index", "distance <= closest")]
    if v == "power":
        changes.extend([("0.454 * discPowers.x", "0.454 * discPowers.y"),
                        ("metal::pow(_e8, 920.0)", "metal::pow(_e8, 919.0)"),
                        ("0.295 * (usePowers ? discPowers.x : metal::pow(_e20, 23.0))", "0.295 * metal::pow(_e20, 23.0)"),
                        ("false, world, rd_6, g,", "true, world, rd_6, g,")])
        win = fn(z, "window_sky")
        lines = win.splitlines()
        assert "discPowers =" in lines[2]
        for index in (3, 4):
            bad = lines.copy()
            bad.insert(index, bad.pop(2))
            changes.append((win, "\n".join(bad)))
    else:
        changes.extend([("facade_glass(p_45,", "f2_curtain(p_45,"),
                        ("facade_glass(p_72, _e2847,", "f2_curtain(p_72, _e2847,"),
                        ("420.0, 2250.0, 6380.0", "420.0, 2250.0, 6379.0")])
        if v == "probe":
            changes.extend([("return F2Hit{};", "return F2Hit{metal::float3(0.0), 0.0, true};"),
                            ("metal::mix(background, hit.rgb, hit.weight)", "hit.rgb"),
                            ("return F2Hit{_e41.rgb, _e41.weight *", "return F2Hit{_e41.rgb, 1.0 *")])
        else:
            changes.extend([("t.edge = 1.0 - fresnel;", "t.edge = 1.0;"),
                            ("_e166 * t.scale", "_e166"),
                            ("t.detail = (0.67 * mullion)", "t.detail = (0.66 * mullion)")])
    for old, new in changes:
        assert old in z and old != new, old
        rejects(check, a, z.replace(old, new, 1), mode, v)
    rejects(check, a, z, "split" if mode == "on" else "on", v)
    return len(changes) + 1


def group_tests(expected, variant, mode):
    bad = good = 0
    for platform, states in group_gate.STATE.items():
        obs = dict(requested="F2", actual="F2", epoch=10, variant=variant, mode=mode, platform=platform,
                   lib_id=3, active_sha256=expected["clear_dusk.metal"], fallback="none", partial="",
                   seal="abcdef1234567890", libs={n:dict(id=i, arm="F2", epoch=10, variant=variant, mode=mode,
                       source_sha256=expected[n], compiled=states[i-1], loaded=states[i-1]=="ok", note="",
                       origin="F2" if states[i-1]=="ok" else "-", sha256=expected[n] if states[i-1]=="ok" else "") for i,n in group_gate.LIBRARY.items()})
        def test(accept, obj=obs, ref=expected, **kw):
            nonlocal good,bad
            args = dict(required_id=3, epoch=10, platform=platform, variant=variant, mode=mode, expected_seal="abcdef1234567890", source_failures=[])
            args.update(kw)
            result = group_gate.decide("F2", ref, obj, **args)
            assert result["valid_sample"] == accept and result["group_failed"] != accept
            assert result["publish"] == ("F2" if accept else "A")
            assert result["invalidated_ids"] == ([] if accept else [1,2,3,4,5])
            good += int(accept)
            bad += int(not accept)
        for i, name in group_gate.LIBRARY.items():
            test(states[i-1] == "ok", dict(obs, lib_id=i, active_sha256=expected[name]), required_id=i)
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
    return dict(approved=good, rejected=bad)


def tables():
    fixture = json.loads((JOB/"dynamic_fixture.json").read_text())
    rows = list(csv.DictReader((JOB/"frame_gate.csv").open()))
    impacts = list(csv.DictReader((JOB/"impact.csv").open()))
    expected = {(e["id"],obj,e["from"],e["to"]) for e in fixture["events"] for obj in e["receivers"]}
    assert all(o in fixture["objects"] for _,o,_,_ in expected)
    for v in BUILDS:
        receivers = {r["receiver"] for r in impacts if r["variant"] == v}
        assert {"material-3","59 kovik_surface","航站楼 part=8","普通墙窗 part<1.5",
                "低眩光塔","镜面建筑 facet","混合镜像地块","地面投影","街道投影","间接光接收面"} <= receivers
        for m in ("split","on"):
            sel=[r for r in rows if r["variant"]==v and r["mode"]==m]
            assert len(sel)==len(expected)
            assert {(r["case"],r["fixture_id"],int(r["source_epoch"]),int(r["target_epoch"])) for r in sel}==expected
            assert all(r["status"]=="待验" and all(r[x]=="待采" for x in
                       ("full","dynamic","switch_back","stable","actual_id","map_idle_stopped")) for r in sel)
    for e in fixture["events"]:
        if e["id"] in ("E01","E02","E03"):
            assert {"Ground","Street","Indirect"} <= set(e["receivers"])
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
            rejects(pipeline_sets,a,dict(z,clear_dusk=z["clear_dusk"]+"\n"),raster)
            expected=patch.fingerprints(outputs)
            assert expected == group_gate.reference(v,mode)
            if (JOB/"generated").exists():
                assert not group_gate.inspect_group(JOB/"generated"/sub/mode,expected)
            summary=dict(fingerprints=expected,group_tests=group_tests(expected,v,mode),libraries={})
            result["variants"][v][mode]=summary
            for lib,s in z.items():
                assert mod.transform(a[lib],"off")==a[lib]
                assert mod.transform(a[lib])==(s if mode=="on" else mod.transform(a[lib],"on"))
                assert boundary.gate_samples(s)==result["coverage"]
                for other,_,_ in BUILDS.values():
                    rejects(other.transform,s,"split")
                    rejects(other.transform,s,"on")
                for bad in (a[lib]+"\n",raster,(base/"A1/post.metal").read_text()):
                    rejects(mod.transform,bad,mode)
                rejects(mod.transform,a[lib],"invalid")
                summary["libraries"][lib]=dict(delta_bytes=len(s.encode())-len(a[lib].encode()),
                    equal_source_counts=check(a[lib],s,mode,v),mutants_rejected=mutants(a[lib],s,mode,v))
        diff=""
        for lib in LIBS:
            left,right=(modes[m][lib] for m in ("split","on"))
            diff+="".join(difflib.unified_diff(left.splitlines(True),right.splitlines(True),"a/"+lib+".metal","b/"+lib+".metal"))
            if v=="power":
                assert left.replace("f2_sky_core(discPowers, false,", "f2_sky_core(discPowers, true,")==right
            else:
                key="    F2Hit hit = " if v=="probe" else "    F2Terms t = "
                moved=section(fn(left,"f2_curtain"),key,"\n")+"\n"
                before="    F2Environment sky =" if v=="probe" else "    metal::float3 _e166 = city_reflection("
                curtain=fn(left,"f2_curtain")
                assert curtain.count(moved)==1
                i=left.index("metal::float3 f2_curtain(")
                assert left[:i]+left[i:].replace(moved,"",1).replace(before,moved+before,1)==right
        assert diff==(JOB/filename).read_text()
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path)
    main(patch.baseline(parser.parse_args().baseline))
