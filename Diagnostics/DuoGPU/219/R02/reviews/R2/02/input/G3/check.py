"""G3 static checks and small CPU replay of selected MSL functions. No Metal."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import patch

JOB = Path(__file__).resolve().parent
D = JOB.parents[3]
A1 = D / "baseline/A1"
HASH = lambda s: hashlib.sha256(s.encode()).hexdigest()


def must_fail(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("drift/repeated transform accepted")


def fn(src, name):
    matches = re.findall(r"^[^\n]*?\b" + re.escape(name) + r"\(\n.*?^}", src, re.M | re.S)
    assert len(matches) == 1, name
    return matches[0]


def verify(src, arm):
    dst = patch.transform(src, arm)
    assert dst == patch.transform(src, arm)
    assert dst != src and dst.count(patch._MARK) == 1
    for repeat in ("split", "on"):
        must_fail(lambda: patch.transform(dst, repeat))
    must_fail(lambda: patch.transform(dst, "off"))
    # The only edit outside the inserted block is a single static callee change.
    entry = fn(dst, "city_reflection")
    assert entry.replace("g3_glass_ray(", "scene_ray(") == fn(src, "city_reflection")
    assert dst.count("g3_glass_ray(") == 2 and entry.count("g3_glass_ray(") == 1
    l, _, rhs = dst.partition(patch._MARK)
    block, _, r = rhs.partition(entry)
    assert l + fn(src, "city_reflection") + r == src
    assert "[[" not in block and "atomic" not in block
    for token in ("tracer.intersect(", "opaque.intersect(", "intersection_query<triangle_data>",
                  "force_opacity(", "accept_any_intersection(true)", "commit_triangle_intersection(",
                  "sample(", "dfdx(", "dfdy(", "fwidth(", "[[buffer(", "[[sampler(", "[[texture("):
        assert src.count(token) == dst.count(token), token
    assert fn(src, "reflectedHit") == fn(dst, "reflectedHit")
    assert fn(src, "scene_ray") == fn(dst, "scene_ray")
    assert fn(src, "water_radiance") == fn(dst, "water_radiance")
    scene, glass = fn(src, "scene_ray"), fn(dst, "g3_glass_ray")
    if arm == "split":
        assert glass.replace("g3_glass_ray(", "scene_ray(") == scene
    else:
        assert glass[glass.index("    float _e95 = "):] == scene[scene.index("    float _e95 = "):]
        assert fn(src, "air_intersection").split("    metal::float4 _e98 = ")[1].replace(
            "_e87.y", "primId") == fn(dst, "g3_air_shade").split("    metal::float4 _e98 = ")[1]
        sequence = ["g3_flying(", "reflectedHit(", "material(city.y,", "reliefHit(",
                    "terrainReturn(", "material(best.primId,", "surface_hit(", "building_light(",
                    "g3_air_shade(", "extinction_1 = "]
        assert "surfaceColors[" not in glass
        fl = fn(dst,"g3_flying")
        assert fl.count("g3_basis(") == 1 and fl.index("g3_basis(") < fl.index("for (uint id_2")
        assert "g3_part(base, id_2, false, g)" in fl
        positions = [glass.index(token) for token in sequence]
        assert positions == sorted(positions)
    return dst


def host_source(a, gs, g):
    # Reuse the actual generated functions. Supply mock triangle returns and
    # deterministic environment/terrain colors instead of Metal and textures.
    names = ("rotate", "sat", "vehicleBox", "airHit", "vehiclePaint", "surface_hit",
             "air_intersection", "flying", "nativeAny", "nativeHit", "reflectedHit",
             "material", "city_query", "city_ray", "building_light", "reliefHit", "scene_ray")
    bodies = [fn(a, n) for n in names]
    bodies.append(fn(gs, "g3_glass_ray").replace("g3_glass_ray(", "gs_glass_ray("))
    bodies.append(g[g.index(patch._MARK):g.index("metal::float3 city_reflection(")])
    for mode, src in (("a", a), ("gs", gs), ("g", g)):
        entry = fn(src, "city_reflection").replace("city_reflection(", mode + "_entry(")
        if mode == "gs":
            entry = entry.replace("g3_glass_ray(", "gs_glass_ray(")
        bodies.append(entry)
    text = "\n\n".join(bodies)
    # CPU-only trace, never written to a candidate. Capture IDs separately
    # from RGB to detect identical paint on distinct surfaces.
    for old, new, count in (
        ("metal::float4 _e6 = vehicleColors[", "trace.airReads++; trace.airId=int(index_1); metal::float4 _e6 = vehicleColors[", 1),
        ("metal::float4 _e4 = surfaceColors[", "trace.cityReads++; trace.cityId=int(index_2); metal::float4 _e4 = surfaceColors[", 1),
        ("uint packed = static_cast<uint>(tint_2.w);", "trace.decodes++; uint packed = static_cast<uint>(tint_2.w);", 1),
        ("return Bounce {d_9, {}, _e228, 1.0};", "note(id_1,trace.airId,d_9,_e98,_e99.face); return Bounce {d_9, {}, _e228, 1.0};", 2),
        ("metal::float3 q_14 = o_1", "note(3,trace.cityId,hit_2.d,hit_2.color,hit_2.face); metal::float3 q_14 = o_1", 1),
        ("if (best.kind == terrainKind)", "trace.pick={int(best.kind),int(best.primId),best.d}; if (best.kind == terrainKind)", 1),
        ("return metal::mix(background, _e41.rgb,", "trace.bounce = _e41; return metal::mix(background, _e41.rgb,", 3),
    ):
        assert text.count(old) == count, old
        text = text.replace(old, new)
    # Count the w-only eligibility accessor separately from a tint consumption.
    text = text.replace("material(city.y, surfaceColors, _buffer_sizes).w;",
                        "material(city.y, surfaceColors, _buffer_sizes).w; trace.tagReads++;")
    return convert(text)


def convert(text):
    text = text.replace("constant ", "const ").replace("device ", "").replace("thread ", "")
    text = re.sub(r"metal::float([234])\(", r"metal::v\1(", text)
    text = re.sub(r"(?<![\w.])(\d+\.\d+)(?![\w.])", r"\1f", text)
    return text


def main():
    if not __debug__:
        raise SystemExit("Do not use -O for validation")
    manifest = (A1.parent / "A1.sha256").read_text()
    assert HASH(manifest) == "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
    must_fail(lambda: patch.apply(JOB))
    must_fail(lambda: patch.apply(D / "baseline/src218"))
    hosts = {}
    for item in manifest.splitlines():
        sha, name = item.split()
        src = (A1 / name).read_bytes().decode()
        assert HASH(src) == sha and patch.transform(src, "off") == src
        must_fail(lambda: patch.transform(src + " ", "off"))
        if name in ("apple.metal", "post.metal"):
            assert patch.transform(src) == patch.transform(src, "split") == src
            print("PASS unchanged", name, sha)
            continue
        must_fail(lambda: patch.transform(src + "\n"))
        must_fail(lambda: patch.transform(src.replace("0.002f", "0.003f", 1)))
        must_fail(lambda: patch.transform(src, "bad"))
        gs = verify(src, "split")
        g = verify(src, "on")
        assert patch.transform(src) == g
        print("PASS", name, "GS", HASH(gs), "G", HASH(g))
        hosts.setdefault(host_source(src, gs, g), []).append(name)
    assert len(hosts) == 2
    tmp = JOB / "tmp"
    tmp.mkdir(exist_ok=True)
    for body, libs in hosts.items():
        print("CPU replay", ", ".join(libs), flush=True)
        content = (JOB / "fixture.cpp").read_text().replace("/* SELECTED MSL */", body)
        for flags in (["-ffp-contract=off", "-O0"], ["-ffp-contract=fast", "-O1"]):
            print("CPU flags", *flags, flush=True)
            compile_run(content, flags)


def compile_run(content, flags):
    tmp = JOB / "tmp"
    env = dict(os.environ, TMPDIR=str(tmp), CLANG_MODULE_CACHE_PATH=str(tmp / "modules"))
    binary = Path(tempfile.mkdtemp(prefix="replay-", dir=tmp)) / ("cpu-" + HASH(content)[:16])
    subprocess.run(["clang++", "-std=c++17", "-fno-modules", *flags, "-x", "c++", "-", "-o", str(binary)], input=content.encode(),
                   cwd=JOB, env=env, check=True)
    subprocess.run([str(binary)], cwd=JOB, env=env, check=True)


if __name__ == "__main__":
    main()
