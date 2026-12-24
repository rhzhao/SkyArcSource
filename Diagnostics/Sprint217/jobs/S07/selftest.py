"""S07 lightweight CPU self-test. TMPDIR=$J/tmp python3 -B selftest.py > selftest.txt"""
import hashlib, importlib.util, pathlib, shutil, sys, difflib
import numpy as np
D = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S07/patch.py")
J = D / "jobs/S07"
spec = importlib.util.spec_from_file_location("s07", K); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
proof = D / "proof/M03stable/src/graphics"
before_proof = {p.relative_to(proof).as_posix(): sha(p) for p in proof.rglob("*") if p.is_file() and p.suffix in (".wgsl", ".metal", ".rs")}
tree = J / "tree"
if tree.exists(): shutil.rmtree(tree)
for sub in ("shaders",):
    shutil.copytree(proof / sub, tree / "graphics" / sub)
(tree / "graphics/src/apple").mkdir(parents=True)
for p in (proof / "src/apple").iterdir():
    if p.suffix in (".wgsl", ".metal", ".rs"): shutil.copy2(p, tree / "graphics/src/apple" / p.name)
orig = (tree / m.REL).read_text()
print("B scene.wgsl", sha(tree / m.REL))
print("off (not applied) == B:", sha(tree / m.REL) == sha(proof / "shaders/scene.wgsl"))
res = m.apply(tree); print("apply:", res)
for case, fn in (("reapply", lambda: m.apply(tree)), ("bad key", lambda: m.transform(orig, "x"))):
    try: fn(); print(case, "NOT rejected  FAIL")
    except ValueError as e: print(case, "rejected:", e)
bad = J / "tmp/bad"; (bad / "graphics/shaders").mkdir(parents=True, exist_ok=True)
(bad / m.REL).write_text(orig + "\n")
try: m.apply(bad); print("bad sha NOT rejected FAIL")
except ValueError as e: print("bad sha rejected:", e)
shutil.rmtree(J / "tmp/bad")
a = D / "frozen/graphics/shaders/scene.wgsl"
print("A anchor transform ok:", m.TAG in m.transform(a.read_text()))
new = (tree / m.REL).read_text()
print("other files unchanged:", all(sha(p) == before_proof[p.relative_to(tree / 'graphics').as_posix()] for p in (tree / 'graphics').rglob('*') if p.is_file() and p.name != 'scene.wgsl'))
for f in m.PROTECTED + ("textureSampleLevel(reflected,",):
    print(f"count {f!r}: {orig.count(f)} -> {new.count(f)}")
print("".join(difflib.unified_diff(orig.splitlines(1), new.splitlines(1), "B/scene.wgsl", "S07/scene.wgsl", n=1)))
# FP32 exactness of glint==0 region and mix(.,.,0)
f32 = np.float32
def smooth(e0, e1, x):
    t = np.clip((x - f32(e0)) / (f32(e1) - f32(e0)), f32(0), f32(1)).astype(np.float32)
    return (t * t * (f32(3) - f32(2) * t)).astype(np.float32)
def glint(d): return (smooth(160, 563, d) * (f32(1) - smooth(2100, 8400, d))).astype(np.float32)
probe = np.array([0, 1, 159.99998, 160, np.nextafter(f32(160), f32(1e9)), 563, 2100, np.nextafter(f32(8400), f32(0)), 8400, 8400.001, 35916, 50000], np.float32)
for d, gl in zip(probe, glint(probe)):
    print(f"dist={float(d)!r:>14} glint={float(gl)!r} zero={gl == 0} signbit={np.signbit(gl)}")
rng = np.random.default_rng(217)
mir = rng.random((200000, 4), np.float32) * f32(8); blur = rng.random((200000, 4), np.float32) * f32(8)
t = (f32(.61) * f32(0)).astype(np.float32) if hasattr(f32(0), 'astype') else f32(0)
wg = (mir * (f32(1) - t) + blur * t).astype(np.float32)           # WGSL spec form
ms = (mir + t * (blur - mir)).astype(np.float32)                  # metal::mix form
print("mix(m,b,0) == m bitwise (spec form):", bool(np.all(wg.view(np.uint32) == mir.view(np.uint32))))
print("mix(m,b,0) == m bitwise (metal form):", bool(np.all(ms.view(np.uint32) == mir.view(np.uint32))))
print("counterexample (non-finite blur): mix(1,inf,0) =", f32(1) * f32(1) + f32(np.inf) * f32(0), "-> S07 returns 1; assumes finite mirror texture")
after_proof = {k: sha(proof / k) for k in before_proof}
print("D/proof untouched:", after_proof == before_proof)
