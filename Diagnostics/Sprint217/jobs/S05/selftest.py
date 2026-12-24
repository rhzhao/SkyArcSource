"""S05 light CPU self-test. Run: cd D/jobs/S05 && TMPDIR=$PWD/tmp python3 -B selftest.py"""
import hashlib, importlib.util, pathlib, shutil, sys
import numpy as np

D = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S05/patch.py")
HERE = pathlib.Path(__file__).resolve().parent
SRC = D / "proof/M03stable/src"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

spec = importlib.util.spec_from_file_location("s05patch", K)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

proof_before = {p: sha(p) for p in (SRC / "graphics/shaders").glob("*.wgsl")}
tree = HERE / "tree"
if tree.exists():
    shutil.rmtree(tree)
(tree / "graphics/src/apple").mkdir(parents=True)
shutil.copytree(SRC / "graphics/shaders", tree / "graphics/shaders")
for f in ("lighting.wgsl", "condensation.wgsl"):
    shutil.copy2(SRC / "graphics/src/apple" / f, tree / "graphics/src/apple" / f)
files0 = {p.relative_to(tree): sha(p) for p in tree.rglob("*.wgsl")}

res = m.apply(tree)
print("apply:", res)
files1 = {p.relative_to(tree): sha(p) for p in tree.rglob("*.wgsl")}
changed = [str(k) for k in files0 if files0[k] != files1[k]]
assert changed == [m.REL], changed

for bad, label in ((lambda: m.apply(tree), "reapply"),
                   (lambda: m.apply(SRC), "proof"),
                   (lambda: m.transform("x", ["nope"]), "key")):
    try:
        bad(); raise SystemExit(f"FAIL {label} accepted")
    except (RuntimeError, KeyError) as e:
        print(f"rejected {label}: {e}")
# wrong input sha: copy with one byte changed
alt = HERE / "tmp/alt"; shutil.rmtree(alt, ignore_errors=True)
(alt / "graphics/shaders").mkdir(parents=True)
t = (SRC / m.REL).read_text().replace("SNOW_BASE=1600.", "SNOW_BASE=1601.")
(alt / m.REL).write_text(t)
try:
    m.apply(alt); raise SystemExit("FAIL sha accepted")
except RuntimeError as e:
    print("rejected sha:", str(e)[:60])

orig = (SRC / m.REL).read_text(); new = (tree / m.REL).read_text()
for f in m.CLEAR:
    print(f, orig.count(f), new.count(f)); assert orig.count(f) == new.count(f)
# empty key set is identity
assert m.transform(orig, []) == orig
# only crag_core / terra_ridge / near ledge lines differ
import difflib
diff = [l for l in difflib.unified_diff(orig.splitlines(), new.splitlines(), lineterm="", n=0)]
(HERE / "scene.diff").write_text("\n".join(diff) + "\n")
print("diff lines:", len(diff))
assert proof_before == {p: sha(p) for p in (SRC / "graphics/shaders").glob("*.wgsl")}, "proof touched"

# FP32 model of crag_finish weight: skipped core vs original, all footprints
f32 = np.float32
def smooth(a, b, x):
    t = np.clip((x - f32(a)) / (f32(b) - f32(a)), f32(0), f32(1)).astype(f32)
    return (t * t * (f32(3) - f32(2) * t)).astype(f32)
rng = np.random.default_rng(217)
foot = np.concatenate([np.linspace(0.01, 12, 20001, dtype=f32),
                       np.nextafter(f32(6), f32(0), dtype=f32)[None],
                       f32([6, 6.0000005, 4615.38 * 0.0013])]).astype(f32)
w = (f32(1) - smooth(.7, 6., foot)).astype(f32)
bands = rng.random(foot.size).astype(f32); grain = rng.random(foot.size).astype(f32)
orig_fine = (f32(1) + w * (f32(.59) * (bands - f32(.5)) + f32(.34) * (grain - f32(.5)))).astype(f32)
skip = (w == 0)
pb = np.where(skip, f32(.5), bands); pg = np.where(skip, f32(.5), grain)
new_fine = (f32(1) + w * (f32(.59) * (pb - f32(.5)) + f32(.34) * (pg - f32(.5)))).astype(f32)
assert np.array_equal(orig_fine.view(np.uint32), new_fine.view(np.uint32))
# neutral centre is exact even if finish saw a different (tiny) weight
assert np.all(f32(1) + f32(1e-3) * (f32(.59) * (f32(.5) - f32(.5)) + f32(.34) * (f32(.5) - f32(.5))) == f32(1))
print(f"fp32 fine bit-identical: {foot.size} footprints, skipped {int(skip.sum())}, first skip foot >= {foot[skip].min()}")
print("OK")
