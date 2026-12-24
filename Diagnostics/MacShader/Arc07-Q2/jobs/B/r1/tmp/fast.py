"""Compile the real F and FB f1_landscape to CPU C++ and compare output bits.
python3 -B cpu_check.py [cases per tag]. Stand-ins (shim.h, port, sampling) come
from 228 A2, pinned by hash. Contraction is off, so this proves the arithmetic
as written. It does not predict Metal fast-math rounding or real ray hits."""
import sys, re, json, hashlib, subprocess, types
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode = True
H = Path("/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/B/r1"); T = H / "tmp/fast"; T.mkdir(parents=True, exist_ok=True)
A2 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/A2")
F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F")
src = (A2 / "cpu_check.py").read_text()
assert (A2 / "shim.h").read_bytes() == (H / "shim.h").read_bytes()
src = src.replace("import candidate as C", "").replace("HERE=Path(__file__).resolve().parent; TMP=HERE/'tmp'; TMP.mkdir(exist_ok=True)", "")
m = types.ModuleType("a2"); m.HERE, m.TMP = H, T; m.__name__ = "a2"
def one(s, a, b):
    assert s.count(a) == 1, (s.count(a), a); return s.replace(a, b)
# All integer tags, off-integer tags next to every comparison, and real occlusion.
tags = [float(k) for k in range(69)] + [k + d for k in range(23, 68) for d in (-.5, -.2, .2, .4999)] + [1.35, 2.4, 5.49, .51]
src = re.sub(r"float tags\[\]=\{[^}]*\}", "float tags[]={" + ",".join(f"{t:.4f}f" for t in tags) + "}", src, count=1)
src = one(src, "float part,climate", "metal::float2 occ;float part,climate")
src = one(src, "f.part=q.part;", "f.part=q.part;f.occlusion=q.occ;")
src = one(src, "q.part=3.5f;", "q.part=3.5f;q.occ=metal::float2{U(0,1),U(0,1)};")
src = src.replace('\\"%g\\":{', '\\"%.4f\\":{')
src=src.replace("-ffp-contract=off","-ffast-math").replace("-O1","-O2")
exec(compile(src, "a2_cpu_check", "exec"), m.__dict__)
MUT = [("raw >= 38.0", "raw > 38.0"), ("(raw == 47.0)", "(material_1 == 47.0)"), ("(raw == 31.0)", "(material_1 == 31.0)"),
       ("footprint_1, curtain || (material_1 == 37.0)", "footprint_1, material_1 == 37.0"),
       ("(material_1 == 64.0) ? 39.0 : raw", "raw"), ("} else if (!(kovik)) {", "} else {"),
       ("land_radiance(albedo, p_72, n_27, dist_16, sun_b2", "land_radiance(albedo, p_72, n_27, dist_16, light_5"),
       ("finish = finish * (1.0 - (0.18 * s_22.occlusion.y));", ""), ("return tonemap(b2_air);", "return tonemap(valueF1.color.xyz);"),
       ("(material_1 != 60.0)", "(material_1 != 58.0)"), ("finish = finish * 0.78;", "finish = c_23 * 0.78;")]
def lib(name, n):
    f, b = (F / f"{name}.metal").read_text(), (H / f"{name}.metal").read_text()
    r = m.run(name, f, b, name + "_FB", n); t = r["tags"]
    pairs = {k: [sum(x[k][i] for x in t.values()) for i in (0, 1)] for k in ("shadow_rays", "reflect_rays", "samples", "compares", "window_sky")}
    out = dict(cases=r["cases"], tags=len(t), diff=r["diff"], nonfinite=r["nonfinite"], executed_F_FB=pairs,
               F_vs_F=m.run(name, f, f, name + "_FF", 60)["diff"])
    out["mutants"] = {a: m.run(name, f, one(b, a, c), f"{name}_m{i}", 60)["diff"] for i, (a, c) in enumerate(MUT)}
    assert out["diff"] == out["nonfinite"] == out["F_vs_F"] == 0, out
    assert all(x == y for x, y in pairs.values()), out
    assert min(out["mutants"].values()) > 0, out
    return out
n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
def q(l):
    f,b=(F/f"{l}.metal").read_text(),(H/f"{l}.metal").read_text()
    r=m.run(l,f,b,l+"_FB",400); return l,r["cases"],r["diff"],m.run(l,f,f,l+"_FF",400)["diff"],{k:v["diff"] for k,v in r["tags"].items() if v["diff"]}
with ThreadPoolExecutor(2) as p:
    for x in p.map(q,("daylight","clear_dusk")): print(x)
