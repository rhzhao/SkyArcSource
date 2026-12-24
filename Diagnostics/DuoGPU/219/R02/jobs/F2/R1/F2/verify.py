"""Read-only replay. Use python3 -B verify.py. No SDK, compiler or GPU required."""
import hashlib
import json
import re
import struct
from itertools import product
from pathlib import Path
import patch

JOB = Path(__file__).resolve().parent
BASE = JOB.parents[3] / "baseline"
LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
DIGESTS = {"218": "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6",
           "A1": "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def checksums():
    for kind, expected in DIGESTS.items():
        raw = (BASE / (kind + ".sha256")).read_bytes()
        assert digest(raw) == expected, kind
        selected = []
        for line in raw.decode().splitlines():
            sha, path = line.split("  ", 1)
            if kind == "218" and path.split("/")[-1] not in (
                    "district.wgsl", "scene.wgsl", "city_rays.wgsl", "lighting.wgsl"):
                continue
            file = BASE / ("src218" if kind == "218" else "A1") / path
            assert digest(file.read_bytes()) == sha, path
            selected.append(path)
        assert len(selected) == (4 if kind == "218" else 7)
        yield kind, selected


def body(s, name):
    a = s.index(" " + name + "(\n")
    p = s.index("\n) {\n", a) + 5
    return [x.strip() for x in s[p:s.index("\n}", p)].splitlines()
            if x.strip() and not x.strip().startswith("//")]


def check_curtain(a, z, mode):
    # Reconstruct the sequence of scalar, vector, texture and RT operations
    # across the explicit stage boundaries. No tolerance or commutation.
    ref = body(a, "facade_glass")
    env = body(z, "f2_environment")
    driver = body(z, "f2_curtain")
    finish = body(z, "f2_finish_glass")
    assert env.pop() == "return F2Environment{_e165, blend_1};"
    assert driver[8:11] == [
        "F2Environment horizon = f2_environment(p_41, ray_9, exposure_2, g,",
        "noise_tex, repeat_samp, height_tex, twilight_map);",
        "metal::float3 _e165 = horizon.sky;"]
    assert driver[-2] == "return f2_finish_glass(p_41, n_11, tint_3, light, fp_5, framed, g,"
    post = "_e169, _e183" if mode == "on" else "eyeRay, ray_9"
    assert driver[-1] == "_e18, exposure_2, horizon.blend, _e166, " + post + ");"
    before = driver[11:-3]
    if mode == "on":
        assert len(before) == 3 and finish[0].startswith("float fresnel =")
        finish = before[:1] + finish[:1] + before[1:] + finish[1:]
        assert "float _e169, float _e183\n) {" in z
    else:
        assert not before and "metal::float3 eyeRay, metal::float3 ray_9\n) {" in z
    actual = env[:3] + driver[:8] + env[3:] + [driver[-3]] + finish
    assert ref == actual, "curtain arithmetic, order or gate drift"
    return len(ref)


def check_wall(a, z):
    ref = body(a, "district_paving")
    side = next(i for i,x in enumerate(ref) if x.startswith("metal::float2 tangent ="))
    stop = next(i for i,x in enumerate(ref) if x.startswith("return (frontage *")) + 1
    cover = body(z, "f2_coverage")
    window = body(z, "f2_window")
    front = body(z, "f2_frontage")
    assert cover.pop() == "return F2Coverage{cells_1, pitch_2, panes, w.y, _e366, _e379, fade_1, mask_1, c_19};"
    assert re.findall(r"(?:metal::float[23]|float) (\w+);",
                      z.split("struct F2Coverage {")[1].split("};")[0]) == [
        "cells","pitch","panels","halfHeight","story","ribs","fade","mask","wall"]
    assert window[:6] == [
        "F2Coverage cover = f2_coverage(p_42, n_12, fp_6, k_6, baseColor, w);",
        "metal::float2 cells_1 = cover.cells;", "float fade_1 = cover.fade;",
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
    calc = cover + [x.replace("f2_curtain(", "facade_glass(") for x in window[6:-2]]
    calc += ["float _e649 = w.y;"] + front[8:]
    assert ref[side:stop] == calc, "wall arithmetic, order or gate drift"
    return len(calc)


def check_scope(a, z):
    # Reversing only the three known edits must yield the complete A bytes.
    wall = a[a.index("        metal::float2 tangent = metal::normalize(metal::float2(n_12.z,"):
             a.index("\n    } else {", a.index("return (frontage *")) + 1]
    start = z.index("// F2 R1.")
    end = z.index("metal::float3 district_paving(", start)
    mod = z[start:end]
    # Check all helper signatures / call sites for arity and the actual
    # launch resource sequence. Texture type arguments contain a comma.
    for fn, arity, calls in (("environment", 8, 1), ("finish_glass", 13, 1),
                             ("curtain", 18, 2), ("coverage", 6, 1),
                             ("frontage", 12, 1), ("window", 21, 1)):
        instances = re.findall(r"\bf2_" + fn + r"\(([^()]*)\)", z)
        assert len(instances) == calls + 1
        sig = instances[0].replace("<float, metal::access::sample>", "")
        assert len(sig.split(",")) == arity, (fn, sig)
        for call in instances[1:]:
            args = [x.strip() for x in call.split(",")]
            assert len(args) == arity, (fn, args)
            if fn in ("curtain", "window"):
                assert args[-12:] == ["g","noise_tex","repeat_samp","height_tex","twilight_map",
                                      "vehicleColors","nativeVehicle","nativeScene","surfaceColors",
                                      "nativeRelief","ridge_mask","_buffer_sizes"]
    assert mod.count("city_reflection(") == 1
    assert mod.count("window_sky(") == 2
    assert z.count("f2_curtain(") == 3 and z.count("f2_window(") == 2
    assert not re.search(r"dfdx|dfdy|fwidth|\[\[|\.sample\(|\bhalf[234]?\b|@", mod)
    assert mod.count("{") == mod.count("}") and mod.count("(") == mod.count(")")
    old = z[:start] + z[end:]
    old = old.replace("f2_curtain(p_72,", "facade_glass(p_72,", 1)
    old = old.replace("    float k_6 = metal::rint(a_8.w);",
                      "    metal::float3 glass = {};\n    float k_6 = metal::rint(a_8.w);", 1)
    assert old.replace(patch._WINDOW, wall, 1) == a, "change outside F2"
    for name, n in (("tracer.intersect(",5),("opaque.intersect(",1),
                    ("intersection_query<triangle_data>",1),("forced_opacity::non_opaque",1),
                    ("commit_triangle_intersection(",0),("accept_any_intersection(true)",2),
                    ("flight_hit(",0),("relief_hit(",0)):
        assert z.count(name) == a.count(name) == n, name
    for name in ("Scene","Relief","Vehicle"):
        assert "primitive_acceleration_structure native" + name in z


def neighbours(f):
    n = struct.unpack("=I", struct.pack("=f", f))[0]
    return tuple(struct.unpack("=f", struct.pack("=I", n+i))[0] for i in (-1,0,1))


def gate_samples(z):
    # Parse all three thresholds from the actual output. Exercise the f32 value
    # on either side of each strict gate, including the full tag before subtraction.
    def threshold(pattern):
        found = re.findall(pattern, z)
        assert len(found) == 1
        return neighbours(float(found[0]))[1]
    tag = threshold(r"\(a_8\.w - k_6\) > ([\d.]+)")
    rt = threshold(r"_e622 > ([\d.]+)")
    mask = threshold(r"mask_1 > ([\d.]+)")
    tests = launches = 0
    for k in range(1,6):
        for i, j, h in product(range(3),repeat=3):
            a = neighbours(k + .3125)[i]
            optics = neighbours(.5)[j]
            m = neighbours(.025)[h]
            fires = not (a-k > tag) and optics > rt and m > mask and k != 3
            assert fires == (i < 2 and j == 2 and h == 2 and k != 3)
            tests += 1
            launches += int(fires)
    return {"f32_cases": tests, "film_calls": launches}


def rejects(s, mode):
    try:
        patch.transform(s, mode)
    except ValueError:
        return
    raise AssertionError("accepted unexpected input")


def main():
    if not __debug__:
        raise RuntimeError("run without -O")
    result = {"manifests": dict(checksums()), "source_sha256": {
        n:digest((JOB/n).read_bytes()) for n in ("patch.py","f2.metal.in","verify.py","reproduce.py")},
        "libraries": {}}
    for name in LIBS:
        raw = (BASE/"A1"/(name+".metal")).read_bytes()
        assert patch._LIBS == LIBS and digest(raw) == patch._SHA[LIBS.index(name)]
        a = raw.decode()
        assert patch.transform(a,"off").encode() == raw
        rejects(a+" ", "split")
        rejects(a, "ON")
        entry = {"off":digest(raw)}
        split = patch.transform(a,"split")
        for mode in ("split","on"):
            z = patch.transform(a,mode)
            for again in ("split","on"):
                rejects(z,again)
            assert (z == split) == (mode == "split")
            assert patch.transform(a,mode) == z
            assert mode != "on" or z == patch.transform(a)
            check_scope(a,z)
            entry[mode] = dict(sha256=digest(z.encode()), added_bytes=len(z.encode())-len(raw),
                               curtain_statements=check_curtain(a,z,mode),
                               window_statements=check_wall(a,z), **gate_samples(z))
        result["libraries"][name] = entry
    for name in ("apple","post"):
        s = (BASE/"A1"/(name+".metal")).read_text()
        assert patch.transform(s,"off") == s
        for mode in ("on","split"):
            rejects(s,mode)
    result["result"] = "PASS source reconstruction and CPU gate only"
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
