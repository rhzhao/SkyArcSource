"""G3 static checks and small CPU replay of selected MSL functions. No Metal."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import patch
import probe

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


def host_source(a, gs, g):
    # Reuse the actual generated functions. Supply mock triangle returns and
    # deterministic environment/terrain colors instead of Metal and textures.
    names = ("rotate", "sat", "vehicleBox", "airHit", "vehiclePaint", "surface_hit",
             "air_intersection", "flying", "nativeAny", "nativeHit", "reflectedHit",
             "material", "city_query", "city_ray", "building_light", "reliefHit", "scene_ray")
    bodies = [fn(a, n) for n in names]
    for mode, src in (("a", a), ("gs", gs), ("g", g)):
        entry = fn(src, "city_reflection").replace("city_reflection(", mode + "_entry(")
        bodies.append(entry)
    text = "\n\n".join(bodies)
    # CPU-only trace, never written to a candidate. Capture IDs separately
    # from RGB to detect identical paint on distinct surfaces.
    for old, new, count in (
        ("metal::float4 _e6 = vehicleColors[", "trace.airReads++; trace.airId=int(index_1); metal::float4 _e6 = vehicleColors[", 1),
        ("metal::float4 _e4 = surfaceColors[", "trace.cityReads++; trace.cityId=int(index_2); metal::float4 _e4 = surfaceColors[", 1),
        ("uint packed = static_cast<uint>(tint_2.w);", "trace.decodes++; uint packed = static_cast<uint>(tint_2.w);", 1),
        ("return Bounce {d_9, {}, _e228, 1.0};", "note(id_1,trace.airId,d_9,_e98,_e99.face); return Bounce {d_9, {}, _e228, 1.0};", 1),
        ("metal::float3 q_14 = o_1", "note(3,trace.cityId,hit_2.d,hit_2.color,hit_2.face); metal::float3 q_14 = o_1", 1),
        ("return metal::mix(background, _e41.rgb,", "trace.bounce = _e41; return metal::mix(background, _e41.rgb,", 3),
    ):
        assert text.count(old) == count, old
        text = text.replace(old, new)
    return convert(text)

def convert(text):
    text = text.replace("constant ", "const ").replace("device ", "").replace("thread ", "")
    text = re.sub(r"metal::float([234])\(", r"metal::v\1(", text)
    text = re.sub(r"(?<![\w.])(\d+\.\d+)(?![\w.])", r"\1f", text)
    for old,new in (("static_cast<metal::float2>", "metal::v2"),
                    ("static_cast<metal::int2>", "metal::i2"),
                    ("metal::int2(", "metal::i2("),("metal::uint2(", "metal::u2(")):
        text=text.replace(old,new)
    return text


def compile_run(content, flags):
    tmp = JOB / "tmp"
    env = dict(os.environ, TMPDIR=str(tmp), CLANG_MODULE_CACHE_PATH=str(tmp / "modules"))
    binary = Path(tempfile.mkdtemp(prefix="replay-", dir=tmp)) / ("cpu-" + HASH(content)[:16])
    subprocess.run(["clang++", "-std=c++17", "-fno-modules", *flags, "-x", "c++", "-", "-o", str(binary)], input=content.encode(),
                   cwd=JOB, env=env, check=True)
    subprocess.run([str(binary)], cwd=JOB, env=env, check=True)



def build(a):
    gs, g = patch.transform(a,"split"), patch.transform(a)
    da, dg = probe.diagnostic(a,"A"), probe.diagnostic(a,"G")
    dc = probe.diagnostic(a,"A","G3-MAT")
    template = (JOB/"fixture.cpp").read_text()
    template = patch._one(template, "template<class T,access A> struct texture2d {};",
                          (JOB/"texture.cpp").read_text())
    helpers = [line for line in a.splitlines() if line.startswith(
        ("constant float SNOW_","constant uint PERIOD_SUNSET_RIDGES"))]
    helpers.extend(fn(a,n) for n in ("period_has","no_direct_sun","noise","bed",
                                     "snow_coverage","slope_albedo"))
    helpers.append(fn(a,"terrainReturn").replace("Bounce terrainReturn(","Bounce rawTerrainReturn("))
    # No alternative winner logic: lift A's observer, GC3's local path, and the
    # two encoders from the actual diagnostic output. audit.py verifies the
    # two planes differ only at the encoding site for each arm.
    helpers.extend((da[da.index("struct G3Observation {"):da.index("metal::float3 city_reflection(")],
        dc[dc.index("inline metal::float4 g3_encode"):dc.index("Bounce g3obs_terrainReturn(")].replace("g3_encode(","g3_encodeC("),
        fn(da,"city_reflection").replace("city_reflection(","da_entry("),
        fn(dg,"city_reflection").replace("city_reflection(","dg_entry(")))
    template = patch._one(template,"/* SELECTED MSL */",host_source(a,gs,g)+"\n"+convert("\n".join(helpers)))
    return patch._one(template,"/* DIAGNOSTIC CHECKS */",(JOB/"diag_fixture.cpp").read_text())


def main():
    if not __debug__:
        raise SystemExit("assertions required")
    cases = {}
    for name in patch._RT:
        cases.setdefault(build((A1/name).read_text()),[]).append(name)
    print("distinct CPU bodies",len(cases),flush=True)
    for content,libs in cases.items():
        for flags in (["-O0","-ffp-contract=off"],["-O1","-ffp-contract=fast"],
                      ["-O1","-ffast-math","-ffp-contract=fast"],
                      ["-O2","-ffast-math","-ffp-contract=fast"]):
            print(*libs, *flags,HASH(content),flush=True)
            compile_run(content,flags)


if __name__=="__main__":
    main()
