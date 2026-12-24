"""Run the real F and R2 f1_landscape as CPU C++ and compare output bits.
python3 -B cpu_check.py [cases per tag] [--fast]
Port, shim and driver come from 228 A2, pinned by hash and only read. Default is
strict arithmetic and must give 0 differences. --fast uses clang -ffast-math and
only reports. Neither predicts Metal rounding, real textures or real ray hits."""
import sys, re, json, math, struct, hashlib, subprocess, types
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode = True
import build as B
fast = "--fast" in sys.argv
n = int(next((a for a in sys.argv[1:] if a.isdigit()), 600))
H = Path(__file__).resolve().parent; T = H / ("tmp/fast" if fast else "tmp/cpu"); T.mkdir(parents=True, exist_ok=True)
A2 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/A2")
for f, want in (("cpu_check.py", "d899171bff7af0cd0c7e56d0ce4218e929121db4ba5879386581ba4caed6f9f3"),
                ("shim.h", "af8dd04ded302bb1258a08b5a3c09465cef296e32c9aea263bbf54bfa4b3776b")):
    assert hashlib.sha256((A2 / f).read_bytes()).hexdigest() == want, f
def one(s, a, b):
    assert s.count(a) == 1, (s.count(a), a); return s.replace(a, b)
def ulp(x):
    k = struct.unpack("<i", struct.pack("<f", x))[0]
    return [struct.unpack("<f", struct.pack("<i", k + d))[0] for d in (-1, 0, 1)] if x else [-1e-45, 0.0, 1e-45]
# Every uploadable i8, then one float32 step around every integer, half and literal test value.
tags = {float(k) for k in range(-128, 128)}
for x in [k / 2 for k in range(0, 139)] + [53.9, 60.1]: tags |= set(ulp(x))
tags = sorted(tags)
wall = lambda t: 38.0 <= t <= 45.0 or 63.5 < t < 64.5
lit = ",".join(float.hex(t) + "f" for t in tags) + ("" if fast else ",NAN")
s = (A2 / "cpu_check.py").read_text()
s = one(s, "import candidate as C\n", "")
s = one(s, "HERE=Path(__file__).resolve().parent; TMP=HERE/'tmp'; TMP.mkdir(exist_ok=True)", "")
s, k = re.subn(r"float tags\[\]=\{[^}]*\}", lambda _: "float tags[]={" + lit + "}", s, count=1); assert k == 1
s = one(s, "float part,climate", "metal::float2 occ;float rt,mobile,flap,ctl,pw;float part,climate")
s = one(s, "f.part=q.part;", "f.part=q.part;f.occlusion=q.occ;")
s = one(s, "g.optics=metal::float4{1,1,0,0};", "g.optics=metal::float4{q.rt,q.mobile,0,0};g.controls.w=q.ctl;g.power.w=q.pw;")
s = one(s, "g.flap.w=1;", "g.flap.w=q.flap;")
s = one(s, "q.origin=metal::float4{0,0,0,0};", "q.origin=metal::float4{0,0,0,i%11==7?1.f:0.f};")
# Mac is desktop (optics.y 0). RT off, landing gear values and the other profile are mixed in.
s = one(s, "q.part=3.5f;", "q.part=3.5f;q.occ=metal::float2{U(0,1),U(0,1)};q.rt=i%5!=3;q.mobile=i%7==5;q.flap=i%3==0;q.ctl=i%2?1.f:U(0,1);q.pw=U(0,14);")
s = one(s, "nonfinite+=!fin;", "nonfinite+=!fin&&tags[k]==tags[k];")
# Two NaNs count as equal. Only the NaN tag may produce one, see nonfinite.
s = one(s, "eq&=!memcmp((float*)&x.c+j,(float*)&y.c+j,4);", "eq&=(std::isnan(x.c[j])&&std::isnan(y.c[j]))||!memcmp((float*)&x.c+j,(float*)&y.c+j,4);")
s = one(s, '\\"%g\\":{', '\\"%.9g\\":{')
m = types.ModuleType("a2"); m.HERE, m.TMP = A2, T; m.__name__ = "a2"
exec(compile(s, "a2_cpu_check", "exec"), m.__dict__)
FLAGS = [x for x in m.CC if x not in ("-O1", "-ffp-contract=off")] + ["-O2", "-ffast-math"] if fast else m.CC

# Each mutant is one wrong version of the new wall exit.
SRC = B.NEW
MUT = {"finish_lost": one(SRC, "float4(_e2389, 0.0)", "float4(_e2387, 0.0)"),
       "unlit": one(SRC, "false }", "true }"),
       "occlusion_twice": one(SRC, "float4(_e2389, 0.0)", "float4(_e2389 * (1.0 - (0.18 * s_22.occlusion.y)), 0.0)"),
       "lit_twice": one(SRC, "float4(_e2389, 0.0)", "float4(land_radiance(_e2389, p_72, _e2388, dist_16, light_5 * vis_3, s_22.part, _e2387, g, height_tex), 0.0)"),
       "through_paving": one(SRC, B.RET, "            c_23 = _e2389;\n"),
       "alias_64_lost": one(SRC, "(material_1 == 64.0) ? 39.0 : s_22.paint.w", "s_22.paint.w"),
       "tag_rounded": one(SRC, "39.0 : s_22.paint.w", "39.0 : material_1"),
       "gate_38_open": one(SRC, "paint.w >= 38.0", "paint.w > 38.0"),
       "gate_45_wide": one(SRC, "paint.w <= 45.0", "paint.w < 45.5")}
def sh(cmd):
    p = subprocess.run(list(map(str, cmd)), capture_output=True, text=True)
    if p.returncode: raise RuntimeError(p.stderr[:3000])
    return p.stdout
def obj(job):
    name, role, text = job; c = m.obj(text, name); o = T / f"{name}.o"
    sh(FLAGS + [f"-DROLE={role}", "-c", c, "-o", o]); return name, o
def main():
    jobs, arms = [], {}
    for lib in B.PIN:
        f, g = (B.F / f"{lib}.metal").read_text(), (H / f"{lib}.metal").read_text()
        assert g == B.transform(f, lib), "library is not the generated R2"
        alt = {"R2": g, "F": f} | ({} if fast else {k: one(g, B.NEW, v) for k, v in MUT.items()})
        jobs.append((f"ref_{lib}", "ref", f))
        for k, v in alt.items(): jobs.append((f"{lib}_{k}", "alt", v)); arms[lib, k] = f"{lib}_{k}"
    (T / "driver.cpp").write_text(m.DRIVER)
    with ThreadPoolExecutor(10) as pool:
        drv = pool.submit(sh, m.CC + ["-c", T / "driver.cpp", "-o", T / "driver.o"])
        o = dict(pool.map(obj, jobs)); drv.result()
        def go(a):
            (lib, k), name = a; exe = T / f"t_{name}"
            sh(["clang++", T / "driver.o", o[f"ref_{lib}"], o[name], "-o", exe])
            return (lib, k), json.loads(sh([exe, int(lib == "clear_dusk"), n if k == "R2" else min(n, 60)]))
        got = dict(pool.map(go, arms.items()))
    rep = {}
    for lib in B.PIN:
        r = got[lib, "R2"]; t = r["tags"]; hit = {k: v["diff"] for k, v in t.items() if v["diff"]}
        pairs = {k: [sum(x[k][i] for x in t.values()) for i in (0, 1)] for k in ("shadow_rays", "reflect_rays", "samples", "compares", "window_sky")}
        rep[lib] = dict(cases=r["cases"], tags=len(t), wall_tags=sum(wall(float(k)) for k in t), diff=r["diff"], nonfinite=r["nonfinite"],
                        F_vs_F=got[lib, "F"]["diff"], executed_F_R2=pairs,
                        diff_wall=sum(v for k, v in hit.items() if wall(float(k))), diff_other=sum(v for k, v in hit.items() if not wall(float(k))))
        if fast: continue
        rep[lib]["mutants"] = {k: got[lib, k]["diff"] for k in MUT}
        rep[lib]["mutant_tags"] = {k: [x for x, v in got[lib, k]["tags"].items() if v["diff"]][:12] for k in MUT}
    out = H / ("cpu_fast.json" if fast else "cpu_check.json"); out.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps(rep, indent=1))
    for lib, r in rep.items():
        assert r["F_vs_F"] == 0 and len(tags) + (not fast) == r["tags"], lib
        if fast: continue
        assert r["diff"] == r["nonfinite"] == 0 and all(a == b for a, b in r["executed_F_R2"].values()), lib
        assert min(r["mutants"].values()) > 0, r["mutants"]
    print("FAST-MATH REPORT ONLY" if fast else "PASS")
if __name__ == "__main__": main()
