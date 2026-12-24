"""S02 lightweight CPU self-test. Run: cd D/jobs/S02 && TMPDIR=$PWD/tmp python3 -B selftest.py"""
import importlib.util, pathlib, shutil, re, struct, random, sys
J = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable/src/graphics")
NATIVE = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/frozen/graphics/native_shaders.rs")
spec = importlib.util.spec_from_file_location("s02", "/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S02/patch.py")
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)

def fresh(name):
    t = J / "tree" / name
    if t.exists(): shutil.rmtree(t)
    (t / "graphics/src/apple").mkdir(parents=True)
    shutil.copytree(SRC / "shaders", t / "graphics/shaders")
    for f in ("lighting.wgsl", "condensation.wgsl"):
        shutil.copy2(SRC / "src/apple" / f, t / "graphics/src/apple" / f)
    return t

native = NATIVE.read_text()
anchors = re.findall(r'\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*"', native)
orig_all = {p.name: p.read_text() for p in (SRC / "shaders").glob("*.wgsl")}
for key in P.KEYS:
    t = fresh(key)
    res = P.apply(t, key)
    print(key, "applied", res)
    try:
        P.apply(t, key); print(key, "FAIL repeat accepted"); sys.exit(1)
    except RuntimeError as e:
        print(key, "repeat rejected:", e)
    rel = list(res)[0]
    new = (t / rel).read_text(); old = (SRC.parent / rel).read_text()
    assert new.count("{") - new.count("}") == old.count("{") - old.count("}")
    for r in P.CLEAR_READS: assert new.count(r) == old.count(r), r
    # other files untouched
    changed = [p.name for p in (t / "graphics/shaders").glob("*.wgsl") if p.read_text() != orig_all[p.name]]
    assert changed == [pathlib.Path(rel).name], changed
    lost = [a for a in anchors if a in old and a not in new]
    print(key, "native anchors lost:", len(lost), "clear reads kept, braces balanced, only", changed)
# Off switch = untouched B
try: P.apply(fresh("bad"), "nope"); sys.exit(1)
except ValueError as e: print("unknown key rejected:", e)
try: P.apply(SRC.parent, "glazing"); sys.exit(1)
except RuntimeError as e: print("proof refused:", e)

f32 = lambda x: struct.unpack("f", struct.pack("f", x))[0]
def mix_wgsl(a, b, t): return f32(f32(a * f32(1 - t)) + f32(b * t))
def mix_metal(a, b, t): return f32(a + f32(f32(b - a) * t))
random.seed(217); bad = 0
for _ in range(200000):
    a = f32(random.uniform(0, 4)); b = f32(random.uniform(0, 40))
    for t in (0.0, -0.0):
        if mix_wgsl(a, b, t) != a or mix_metal(a, b, t) != a: bad += 1
print("mix(a,b,0)==a over 400000 finite FP32 cases, mismatches:", bad)
def smooth(e0, e1, x):
    t = min(max(f32(f32(x - e0) / f32(e1 - e0)), 0.0), 1.0)
    return f32(f32(t * t) * f32(3 - f32(2 * t)))
# filtered threshold: smoothstep(.48,2.7,x)==0 exactly iff x<=.48 (f32 neighbours)
x0 = f32(.48); up = struct.unpack("f", struct.pack("I", struct.unpack("I", struct.pack("f", x0))[0] + 1))[0]
print("smoothstep(.48,2.7,.48)=", smooth(f32(.48), f32(2.7), x0), " next ulp=", smooth(f32(.48), f32(2.7), up))
y0 = f32(.56); dn = struct.unpack("f", struct.pack("I", struct.unpack("I", struct.pack("f", y0))[0] - 1))[0]
print("mullion fade at .56:", f32(1 - smooth(f32(.15), f32(.56), y0)), " prev ulp:", f32(1 - smooth(f32(.15), f32(.56), dn)))
# synthetic pane-band zero fraction (uniform uv, NOT scene coverage)
n = 0; N = 200000
for _ in range(N):
    w = (abs(random.random() - .5), abs(random.random() - .5))
    bx = 1 - smooth(f32(.245), f32(.351), w[0]); by = 1 - smooth(f32(.232), f32(.37), w[1])
    n += (f32(bx * by) == 0)
print("synthetic uniform-uv fraction band.x*band.y==0: %.4f (model only)" % (n / N))
