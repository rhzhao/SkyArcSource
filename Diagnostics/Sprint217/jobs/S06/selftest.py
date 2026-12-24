"""S06 self-test (CPU only). Run: cd D/jobs/S06 && TMPDIR="$PWD" python3 -B selftest.py"""
import hashlib, importlib.util, pathlib, shutil, random, sys
import numpy as np
D = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S06/patch.py")
SRC = D / "proof/M03stable/src/graphics"
J = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("s06patch", K); P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)
log = []
def say(s): print(s); log.append(s)

# 1 tree copy, apply, refusal, untouched files, clear-read counts, native anchors
tree = J / "tree"
if tree.exists(): shutil.rmtree(tree)
(tree / "graphics/src/apple").mkdir(parents=True)
shutil.copytree(SRC / "shaders", tree / "graphics/shaders")
for f in ("lighting.wgsl", "condensation.wgsl"):
    shutil.copy2(SRC / "src/apple" / f, tree / "graphics/src/apple" / f)
h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {p.relative_to(tree): h(p) for p in tree.rglob("*.wgsl")}
proof_before = {p: h(p) for p in (SRC / "shaders").glob("*.wgsl")}
P.apply(tree)
after = {p.relative_to(tree): h(p) for p in tree.rglob("*.wgsl")}
changed = [str(k) for k in before if before[k] != after[k]]
say(f"changed files: {changed}")
assert changed == ["graphics/shaders/scene.wgsl"]
try:
    P.apply(tree); say("FAIL second apply accepted"); sys.exit(1)
except RuntimeError as e:
    say(f"second apply refused: {e}")
assert {p: h(p) for p in (SRC / "shaders").glob("*.wgsl")} == proof_before
o = (SRC / "shaders/scene.wgsl").read_text(); n = (tree / "graphics/shaders/scene.wgsl").read_text()
allo = "".join((SRC / "shaders" / f).read_text() for f in sorted(x.name for x in (SRC / "shaders").glob("*.wgsl")))
alln = "".join((tree / "graphics/shaders" / f).read_text() for f in sorted(x.name for x in (SRC / "shaders").glob("*.wgsl")))
for k in P.CLEAR:
    say(f"{k}: scene {o.count(k)}->{n.count(k)}, tree {allo.count(k)}->{alln.count(k)}")
    assert o.count(k) == n.count(k) and allo.count(k) == alln.count(k)
nat = (D / "frozen/graphics/native_shaders.rs").read_text()
import re
froms = re.findall(r'\("((?:[^"\\]|\\.)*)",\s*"', nat)
hit_o = [f for f in froms if f in allo]; hit_n = [f for f in froms if f in alln]
say(f"native_shaders.rs replace anchors present in shader tree: before {len(hit_o)}, after {len(hit_n)}")
assert hit_o == hit_n
say(f"brace balance scene before {o.count('{')-o.count('}')} after {n.count('{')-n.count('}')}")
assert o.count('{') - o.count('}') == n.count('{') - n.count('}')
for w in ("fwidth", "dpdx", "dpdy", "textureSample(", "discard"):
    assert o.count(w) == n.count(w), w
say("derivative/implicit-sample/discard counts unchanged")
say(f"scene.wgsl sha256 B {hashlib.sha256(o.encode()).hexdigest()} -> S06 {hashlib.sha256(n.encode()).hexdigest()}")

# 2 FP32 step model of the old and new block (literal transcriptions), stub textures
f32 = np.float32
def ss(a, b, x):
    a, b, x = f32(a), f32(b), f32(x)
    t = min(max((x - a) / (b - a), f32(0)), f32(1)); return f32(t * t * (f32(3) - f32(2) * t))
def mix(x, y, t): return x * (f32(1) - f32(t)) + y * f32(t)
def V(*a): return np.array(a, dtype=np.float32)
def rot(v, a):
    c, s = f32(np.cos(f32(a))), f32(np.sin(f32(a))); return V(c * v[0] - s * v[1], s * v[0] + c * v[1])
class Noise:
    def __init__(s): s.calls = {}
    def __call__(s, tag, q):
        s.calls[tag] = s.calls.get(tag, 0) + 1
        b = hashlib.blake2b(np.asarray(q, np.float32).tobytes() + tag.encode(), digest_size=2).digest()
        return f32(b[0] / 255.)  # RG8Unorm-like values in [0,1]
def nb(c, fp): return c * f32(0.97) + f32(0.001) * f32(fp)  # neighbourhood stub (same both)
def cfloor(c): return c * f32(0.99)
def sblend(c, p, n, drift, r):
    shelf = (f32(1) - ss(3., 5.85, p[1] + f32(1.33) * (drift - f32(.5)) + f32(.64) * (r - f32(.5)))) * ss(.924, .991, n[1]) * ss(-.42, .36, p[1])
    sand = V(.74, .56, .33) * (f32(.77) + f32(.23) * drift + f32(.18) * r) * (f32(.52) + f32(.48) * ss(.26, 1.95, p[1]))
    return mix(c, sand, shelf)
def sreg(p): return not (p[0] < -805 or p[0] > 429 or p[2] < -2410 or p[2] > -1210 or p[1] > 6.8)

def old(c, p, n, dist, fp, yard, coarse, grove, gulley, N):
    ridgelet = N("ridgelet", p[[0, 2]] * f32(.121))
    lakeside = p[1] > 690 and p[1] < 1292
    salt = f32(0)
    if p[1] < 5.9 or lakeside: salt = N("salt", p[[0, 2]] * f32(.72))
    if lakeside:
        west = (p[0] + f32(6800)) ** 2 + (p[2] - f32(4340)) ** 2 < f32(8317440)
        east = (p[0] - f32(8920)) ** 2 + (p[2] + f32(7930)) ** 2 < f32(7182400)
        if west or east:
            h = p[1] - (f32(738) if west else f32(1264))
            rim = ss(-1, .3, h) * (f32(1) - ss(.75, 6.8, h + ridgelet * f32(2))) * f32(.88)
            gravel = mix(V(.14, .127, .095), V(.32, .285, .216), salt)
            c = mix(c, gravel * (f32(.55) + f32(.45) * ss(.2, 2.1, h)), rim)
    if p[1] < 5.9:
        wet = p[1] + f32(.54) * salt + f32(.71) * ridgelet
        tide = (f32(1) - ss(1, 2.48, wet)) * ss(-2.5, 0, p[1]); c = c * (f32(1) - tide * f32(.47))
        if dist < 740:
            beach = f32(1) - ss(1.9, 5.9, p[1]); du = rot(p[[0, 2]], .61) * V(.57, 2.29)
            dune = f32(np.sin(du[1] + f32(4.07) * ridgelet + N("dune", du * f32(.077)) * f32(6.42)))
            flecks = N("flecks", p[[0, 2]] * f32(7.25)); close = f32(1) - ss(.08, .41, fp)
            grain = (f32(.28) * (flecks - f32(.5)) - f32(.33) * ss(.83, .97, flecks)) * close
            line = f32(.16) * ss(.66, .81, salt)
            c = c * (f32(1) + beach * (f32(.064) * dune + grain + f32(.14) * (ridgelet - f32(.5)) - line) * (f32(1) - ss(430, 740, dist)))
            c = c + V(.004, .012, .02) * beach * tide
    flats = ss(.68, .95, n[1]) * ss(2, 8, p[1]) * (f32(1) - ss(670, 1010, p[1]))
    sw = rot(p[[0, 2]], .417); lot = ss(.87, .98, n[1]) * ss(1.3, 3.5, p[1]); lawn = yard[2] * lot * f32(.93)
    straw = f32(0)
    if flats != 0 or lawn != 0: straw = N("straw", sw * f32(.109) + ridgelet * f32(.24))
    mulch = f32(0)
    if flats != 0 or yard[1] > 0: mulch = N("mulch", sw * V(.61, 1.31))
    if flats != 0:
        rake = N("rake", sw * V(.064, .48) + gulley)
        fw = ss(.43, .8, f32(.41) * coarse + f32(.35) * straw + f32(.24) * ridgelet)
        turf = mix(V(.041, .088, .034), V(.252, .20, .091), fw); c = mix(c, turf, f32(.42) * flats * (f32(1) - f32(.72) * grove))
        c = c * (f32(1) + flats * (f32(.34) * (straw - f32(.5)) + f32(.23) * (rake - f32(.5)) * (f32(1) - ss(.6, 2.2, fp)) + f32(.24) * (mulch - f32(.5)) * (f32(1) - ss(.18, .8, fp))))
    c = nb(c, fp)
    if lawn != 0: c = mix(c, V(.029, .086, .024) * (f32(.66) + f32(.72) * straw), lawn)
    if yard[1] > 0:
        slab = p[[0, 2]] / f32(3.6); jt = np.abs((slab - np.floor(slab)) - f32(.5)) * f32(3.6)
        cut = (f32(1) - ss(.009, f32(.024) + fp * f32(.45), min(jt[0], jt[1]))) * (f32(1) - ss(.05, .47, fp))
        cem = V(.272, .264, .244) * (f32(.73) + f32(.18) * N("slab", np.floor(slab + f32(.5))) + f32(.32) * mulch - f32(.29) * cut)
        c = mix(c, cem, yard[1] * lot)
    c = cfloor(c) * yard[0]
    if sreg(p): c = sblend(c, p, n, N("drift", p[[0, 2]] * f32(.043)), ridgelet)
    return c

def new(c, p, n, dist, fp, yard, coarse, grove, gulley, N):
    flats = ss(.68, .95, n[1]) * ss(2, 8, p[1]) * (f32(1) - ss(670, 1010, p[1]))
    sw = rot(p[[0, 2]], .417); lot = ss(.87, .98, n[1]) * ss(1.3, 3.5, p[1]); lawn = yard[2] * lot * f32(.93)
    lakeside = p[1] > 690 and p[1] < 1292; west = east = False
    if lakeside:
        west = (p[0] + f32(6800)) ** 2 + (p[2] - f32(4340)) ** 2 < f32(8317440)
        east = (p[0] - f32(8920)) ** 2 + (p[2] + f32(7930)) ** 2 < f32(7182400)
    ridgelet = f32(0)
    if p[1] < 5.9 or west or east or flats != 0 or lawn != 0 or sreg(p): ridgelet = N("ridgelet", p[[0, 2]] * f32(.121))
    salt = f32(0)
    if p[1] < 5.9: salt = N("salt", p[[0, 2]] * f32(.72))
    if west or east:
        h = p[1] - (f32(738) if west else f32(1264))
        rim = ss(-1, .3, h) * (f32(1) - ss(.75, 6.8, h + ridgelet * f32(2))) * f32(.88)
        if rim != 0:
            salt = N("salt", p[[0, 2]] * f32(.72))
            gravel = mix(V(.14, .127, .095), V(.32, .285, .216), salt)
            c = mix(c, gravel * (f32(.55) + f32(.45) * ss(.2, 2.1, h)), rim)
    if p[1] < 5.9:
        wet = p[1] + f32(.54) * salt + f32(.71) * ridgelet
        tide = (f32(1) - ss(1, 2.48, wet)) * ss(-2.5, 0, p[1]); c = c * (f32(1) - tide * f32(.47))
        if dist < 740:
            beach = f32(1) - ss(1.9, 5.9, p[1]); du = rot(p[[0, 2]], .61) * V(.57, 2.29)
            dune = f32(np.sin(du[1] + f32(4.07) * ridgelet + N("dune", du * f32(.077)) * f32(6.42)))
            close = f32(1) - ss(.08, .41, fp); flecks = f32(.5)
            if close != 0: flecks = N("flecks", p[[0, 2]] * f32(7.25))
            grain = (f32(.28) * (flecks - f32(.5)) - f32(.33) * ss(.83, .97, flecks)) * close
            line = f32(.16) * ss(.66, .81, salt)
            c = c * (f32(1) + beach * (f32(.064) * dune + grain + f32(.14) * (ridgelet - f32(.5)) - line) * (f32(1) - ss(430, 740, dist)))
            c = c + V(.004, .012, .02) * beach * tide
    rW = f32(1) - ss(.6, 2.2, fp); mW = f32(1) - ss(.18, .8, fp); cemOK = yard[1] > 0 and yard[1] * lot != 0
    straw = f32(0)
    if flats != 0 or lawn != 0: straw = N("straw", sw * f32(.109) + ridgelet * f32(.24))
    mulch = f32(.5)
    if (flats != 0 and mW != 0) or cemOK: mulch = N("mulch", sw * V(.61, 1.31))
    if flats != 0:
        rake = f32(.5)
        if rW != 0: rake = N("rake", sw * V(.064, .48) + gulley)
        fw = ss(.43, .8, f32(.41) * coarse + f32(.35) * straw + f32(.24) * ridgelet)
        turf = mix(V(.041, .088, .034), V(.252, .20, .091), fw); c = mix(c, turf, f32(.42) * flats * (f32(1) - f32(.72) * grove))
        c = c * (f32(1) + flats * (f32(.34) * (straw - f32(.5)) + f32(.23) * (rake - f32(.5)) * (f32(1) - ss(.6, 2.2, fp)) + f32(.24) * (mulch - f32(.5)) * (f32(1) - ss(.18, .8, fp))))
    c = nb(c, fp)
    if lawn != 0: c = mix(c, V(.029, .086, .024) * (f32(.66) + f32(.72) * straw), lawn)
    if cemOK:
        slab = p[[0, 2]] / f32(3.6); jt = np.abs((slab - np.floor(slab)) - f32(.5)) * f32(3.6)
        cut = (f32(1) - ss(.009, f32(.024) + fp * f32(.45), min(jt[0], jt[1]))) * (f32(1) - ss(.05, .47, fp))
        cem = V(.272, .264, .244) * (f32(.73) + f32(.18) * N("slab", np.floor(slab + f32(.5))) + f32(.32) * mulch - f32(.29) * cut)
        c = mix(c, cem, yard[1] * lot)
    c = cfloor(c) * yard[0]
    if sreg(p): c = sblend(c, p, n, N("drift", p[[0, 2]] * f32(.043)), ridgelet)
    return c

rng = random.Random(217)
ys = [-3, -2.5, 0, 1.2, 1.3, 1.9, 2, 2.48, 3.5, 5.89, 5.9, 6.1, 6.8, 6.801, 8, 50, 400, 669, 691, 737, 738.5, 744.8, 760, 1010, 1263, 1265, 1270.8, 1291, 1400]
fps = [.01, .08, .18, .41, .6, .8, .79, 2.2, 3, 16]
dists = [100, 429, 739.99, 740, 1000, 1480, 2400, 2500]
xz = [(-6800, 4340), (8920, -7930), (0, -1800), (-805, -2410), (429, -1210), (2390, -3220), (-4000, 4000), (1552, -3770.66675), (-6800 + 2884, 4340), (8920, -7930 + 2679)]
tot = diff = 0; skipped = {}; used_old = {}
for i in range(60000):
    x, z = rng.choice(xz); x += rng.uniform(-30, 30) if rng.random() < .7 else 0; z += rng.uniform(-30, 30) if rng.random() < .7 else 0
    y = rng.choice(ys) + (rng.uniform(-.05, .05) if rng.random() < .3 else 0)
    p = V(x, y, z); ny = rng.choice([1, .99, .98, .95, .924, .9, .87, .8, .68, .5, rng.uniform(.4, 1)])
    n = V(np.sqrt(max(0, 1 - ny * ny)), ny, 0)
    yd = V(rng.choice([1, .8, rng.random()]), rng.choice([0, 0, 1, rng.random(), 1e-30]), rng.choice([0, 0, 1, rng.random()]))
    args = (V(rng.random(), rng.random(), rng.random()) * f32(.4), p, n, f32(rng.choice(dists)), f32(rng.choice(fps)), yd,
            f32(rng.random()), f32(rng.choice([0, 1, rng.random()])), f32(rng.random()))
    No, Nn = Noise(), Noise()
    a = old(*args, No); b = new(*args, Nn)
    tot += 1
    if a.tobytes() != b.tobytes():
        diff += 1
        if diff < 5: say(f"MISMATCH {args} {a} {b}")
    for k, v in No.calls.items():
        used_old[k] = used_old.get(k, 0) + v; skipped[k] = skipped.get(k, 0) + v - Nn.calls.get(k, 0)
    for k, v in Nn.calls.items():
        assert v <= No.calls.get(k, 0), f"new samples more {k}"
say(f"FP32 step model: {tot} cases, bit mismatches {diff}")
say("samples old / skipped by S06 (synthetic boundary mix, not coverage): " + ", ".join(f"{k} {used_old[k]}/{skipped[k]}" for k in sorted(used_old)))
(J / "selftest.txt").write_text("\n".join(log) + "\n")
sys.exit(1 if diff else 0)
