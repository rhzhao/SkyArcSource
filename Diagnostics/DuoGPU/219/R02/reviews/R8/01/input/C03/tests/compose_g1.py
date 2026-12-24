"""CPU-only: 218 -> I2/I1 (round R6) -> C03 (this or another round) -> G1 R5 host_sources (in memory),
with and without V3 joint hook text check. Exit 1 if G1 refuses. Env: D (fake D), C03 (dir), TREE."""
import os, pathlib, shutil, subprocess, sys, importlib.util
sys.dont_write_bytecode = True
C03 = pathlib.Path(os.environ["C03"]); FD = pathlib.Path(os.environ["D"]); REAL = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
W = FD / "work" / os.environ.get("TREE", "g1")
shutil.rmtree(W, ignore_errors=True); (W / "platform").mkdir(parents=True)
subprocess.run(["rsync", "-a", "--exclude", "assets", str(REAL / "baseline/src218/graphics"), str(W)], check=True)
subprocess.run(["rsync", "-a", str(REAL / "baseline/src218/platform/Apple"), str(W / "platform")], check=True)
subprocess.run(["rsync", "-a", "--exclude", "target", str(REAL / "baseline/src218/crates"), str(W)], check=True)
def load(p, name):
    spec = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    if hasattr(m, "D"): m.D = FD
    return m
sys.path.insert(0, str(C03)); patch = load(C03 / "patch.py", "c03"); patch.D = FD
orig = patch._load
patch._load = lambda p, n: (lambda m: (setattr(m, "D", FD), m)[1])(orig(p, n))
J = REAL / "jobs/01/R6"
load(J / "I2/patch.py", "i2").apply(W); load(J / "I1/patch.py", "i1").apply(W)
# V1 R6 read-only plan, written into this private CPU clone (order I2 -> I1 -> V1 -> C03 -> G1)
v1p = load(REAL / "jobs/05/R6/V1/patch.py", "v1plan")
for rel in v1p.INPUTS:  # frozen 218 inputs V1 hashes (e.g. an asset) copied byte for byte
    q = W / rel
    if not q.exists():
        q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(REAL / "baseline/src218" / rel, q)
for rel, text in v1p.plan(W).items():
    q = W / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_text(text)
print("V1 plan applied:", len(v1p.MODULES), "modules")
patch.apply(W, "R6")
A = W / "graphics/src/apple"
g1 = load(REAL / "jobs/02/R5/G1/patch.py", "g1")
names = sorted({e[0] for e in g1.host_edits()} | {"scene.rs", "trace.rs", "mod.rs", "trial.rs", "pipeline.rs", "render.rs", "lab218.rs"})
files = {n: (A / n).read_text() for n in names if (A / n).exists()}
ok = True
for g3 in (False, True):
    try:
        out = g1.host_sources(files, g3=g3, gc3=g3)
        p = out["pipeline.rs"]
        outdir = W.parent / f"{W.name}-g1-{int(g3)}"; outdir.mkdir(exist_ok=True)
        for n, body in out.items(): (outdir / n).write_text(body)
        print(f"G1 host_sources g3={g3}: accepted; seq219 kept={p.count('seq219: 0,')==1}, post tail kept={p.count('post: make(d, &post')==1}")
    except Exception as e:
        ok = False
        print(f"G1 host_sources g3={g3}: REFUSED {type(e).__name__}: {str(e)[:160]}")
v3 = load(REAL / "jobs/05/R6/V3/patch.py", "v3"); v1 = load(REAL / "jobs/05/R6/V1/patch.py", "v1")
for name, fn in (("V1.finish_hook (no V3)", lambda: v1.finish_hook(files["mod.rs"], files["trial.rs"])), ("V3.joint_hook", lambda: v3.joint_hook(files["mod.rs"], files["render.rs"]))):
    try:
        fn(); print(name, "accepted")
    except Exception as e:
        ok = False; print(name, "REFUSED", str(e)[:150])
sys.exit(0 if ok else 1)
