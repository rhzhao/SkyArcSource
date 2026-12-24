"""LGL lightweight static self-check + FP32 witness. Copies the wgsl tree here; never writes D/proof."""
import hashlib, importlib.util, itertools, pathlib, re, shutil, subprocess, sys
import numpy as np
J = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable/src/graphics")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/LGL/patch.py")
spec = importlib.util.spec_from_file_location("lglpatch", K); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
proof_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(SRC.rglob("*.wgsl"))}
def fresh(name):
    root = J / name; shutil.rmtree(root, ignore_errors=True)
    for sub in ("shaders", "src/apple"):
        d = root / "graphics" / sub; d.mkdir(parents=True)
        for f in (SRC / sub).glob("*.wgsl"): shutil.copy2(f, d / f.name)
    return root
def files(root): return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*.wgsl"))}
TOK = ("g.sun.w", "g.climate.x", "g.atmosphere.x", "fwidth", "dpdx", "dpdy", "town_sun(", "city_query(", "land_radiance(", "textureSample")
def count(root, tok): return sum(p.read_text().count(tok) for p in root.rglob("*.wgsl"))
def body(t, n): s = t.index("\nfn " + n + "("); return t[s:t.index("\n}\n", s)]
orig = (SRC / "shaders/scene.wgsl").read_text()
fns = re.findall(r"^fn (\w+)\(", orig, re.M)

# 1. source facts the predicates rely on (fail closed on drift)
land = body(orig, "landscape")
arm = land[land.index(" }else if s.part==3.5{"):land.index(" }else if s.part<1.5&&n.y<.7{")]
for tag in ("51", "52", "49"):
    seg = arm[arm.index("if s.paint.w==%s. {" % tag):]; seg = seg[:seg.index("return tonemap") + seg[seg.index("return tonemap"):].index("\n")]
    assert "vis" not in seg, tag
line = [l for l in arm.splitlines() if "s.paint.w==47. || s.paint.w==53." in l]; assert len(line) == 1 and "vis" not in line[0] and "return tonemap" in line[0]
order = [arm.index(x) for x in ("s.paint.w==51.", "s.paint.w==52.", "s.paint.w==47.", "s.paint.w==49.", "let material=round(s.paint.w);", "kovik_surface(material", "facade_glass(p,n,c,light*vis,footprint,material==37.)", "wall_finish(")]
assert order == sorted(order)
assert "if material==32. || material==37. || material==63.{\n       return tonemap(fog(facade_glass(p,n,c,light*vis,footprint,material==37.),s.p));" in arm
assert arm[:arm.index("let material=round")].count("vis") == 0
p8 = land[land.index(" }else if s.part==8.{"):land.index(" }else if s.part==9.{")]
assert p8.count("vis") == 1 and "facade_glass(p,n,c,light*vis,footprint,false)" in p8 and "return tonemap(fog(c,s.p));" in p8
p4 = land[land.index(" }else if s.part==4.{"):land.index(" var contact=1.;")]; assert "vis" not in p4 and "return" in p4
p90 = land[land.index(" }else if s.part>=90.{"):]; p90 = p90[:p90.index("if s.paint.w==3.")]
assert "vis" not in p90 and "if s.paint.w==4.{return tonemap(fog(c*2.5,s.p));}" in p90
pre = land[land.index("vis*=1.-.97*ridge_eclipse(p);"):land.index(" }else if s.part==3.5{")]
heads = re.findall(r"^ (?:if|\}else if) (.+?)\{", pre, re.M); print("arms before 3.5:", heads)
assert heads == ["s.part==7.", "s.part<.5 ", "s.part>=90.", "s.part==88.", "s.part==87.", "s.part==86.", "s.part==85."]
assert len(re.findall(r"(?<![\w.])n=", land)) == 3  # var n=, the 54-60 flip, rock_face in the part<.5 arm
dist = (SRC / "shaders/district.wgsl").read_text(); fg = body(dist, "facade_glass")
assert len(re.findall(r"\blight\b", fg)) == 3  # parameter, exposure, gloss term
assert "let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,nosun);" in fg and "sunColor()*gloss*light*smoothstep(0.,.07,dot(n,g.sun.xyz))" in fg
kv = body(dist, "kovik_surface"); k59 = kv[kv.index("if k==59. {"):kv.index("let pane=kovik_pane(k);")]
assert len(re.findall(r"\bsun\b", k59)) == 1 and "facade_glass(p,n,albedo,sun,fp,true)" in k59
print("source facts OK")

# 2. apply every atomic key, group and a mixed combination on fresh copies
shas = {}
for key in list(m.KEYS) + list(m.GROUPS) + ["glass32+dead49", ("glass8", "dead4")]:
    root = fresh("tree"); pre_f = files(root); pre_c = {t: count(root, t) for t in TOK}
    res = m.apply(root, key); post_f = files(root)
    changed = [k for k in pre_f if pre_f[k] != post_f[k]]; assert changed == [m.REL], changed
    assert pre_c == {t: count(root, t) for t in TOK}
    new = (root / m.REL).read_text()
    diff = [f for f in fns if body(orig, f) != body(new, f)]; assert diff == ["landscape"], diff
    a = orig.splitlines(); b = new.splitlines(); gone = [l for l in a if l not in b]
    assert gone in (["    }else if g.origin.w<.5 {"], ["    }else if g.origin.w<.5 {", "    if architectural_surface(s.part) && vis>.04 && dot(n,g.sun.xyz)>.0 {"]), gone
    assert ("ridge_eclipse(p);\n" in new) and (len(gone) == 2) == any(k in m.DEAD35 for k in m.resolve(key))
    for bad in (lambda: m.apply(root, key), lambda: m.transform(new, key)):
        try: bad(); raise SystemExit("reapply not rejected")
        except ValueError: pass
    shas[str(key)] = res[m.REL][1]; print("apply", key, res[m.REL][1][:16], "added", len(b) - len(a))
assert len(set(shas.values())) == len(shas)  # every key, group and combination yields a distinct text
bad = fresh("bad"); (bad / m.REL).write_text(orig + "\n")
for f, a in ((m.apply, (bad,)), (m.transform, (orig, "nope")), (m.transform, (orig, "glass32+glass")), (m.transform, (orig, ""))):
    try: f(*a); raise SystemExit("not rejected")
    except ValueError as e: print("rejected:", e)
shutil.rmtree(bad)
root = fresh("tree"); m.apply(root, "all"); (J / "scene.orig.wgsl").write_text(orig)
print("diff (key=all):"); sys.stdout.flush()
subprocess.run(["diff", "-u", str(J / "scene.orig.wgsl"), str(root / m.REL)])
root = fresh("tree_glass"); m.apply(root, "glass")
assert proof_before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(SRC.rglob("*.wgsl"))}

# 3. FP32 witness of the only vis-dependent terms (not the shader, not timing)
f = np.float32
def sat(x): return np.minimum(np.maximum(x, f(0)), f(1))
def sstep(a, b, x): t = sat((x - f(a)) / f(b - a)); return t * t * (f(3) - f(2) * t)
def glass_terms(light, ndl, gloss, fres, blend):
    exposure = light * sat(ndl)
    return (f(1) - sat(exposure), f(.5) + f(.71) * exposure, f(.43) - f(.52) * sstep(0, .46, exposure),
            gloss * light * sstep(0, .07, ndl) * (f(.69) + f(1.6) * fres) * blend)
def wall_fill(vis, ndl): return sat(vis) * (f(.26) + f(.74) * sat(ndl))
rng = np.random.default_rng(217); N = 200000
shade = rng.random(N, dtype=np.float32); a = rng.random(N, dtype=np.float32)          # light and non-town vis factors
town = f(1) - f(.94) * rng.random(N, dtype=np.float32) * rng.random(N, dtype=np.float32)
gloss, fres, blend = (rng.random(N, dtype=np.float32) for _ in range(3))
light = (f(.9) + f(.1) * shade)
def cmp(ndl):
    A = glass_terms(light * (a * town), ndl, gloss, fres, blend); B = glass_terms(light * a, ndl, gloss, fres, blend)
    return sum(int(np.count_nonzero(x.view(np.uint32) != y.view(np.uint32))) for x, y in zip(A, B))
back = -(f(.0001) + rng.random(N, dtype=np.float32)); back[:4] = [np.nextafter(f(-.0001), f(-1)), f(-1), f(-.5), f(-.001)]
n_back = cmp(back); print("glass back-facing (dot<-1e-4): bit mismatches", n_back, "of", 4 * N); assert n_back == 0
for d in (1e-6, 1e-3, .025, .07, .5):
    print("counter: glass dot=+%g mismatching terms" % d, cmp(np.full(N, d, np.float32)), "of", 4 * N)
    assert cmp(np.full(N, d, np.float32)) > 0
w = int(np.count_nonzero(wall_fill(a * town, back) != wall_fill(a, back)))
print("counter: ordinary back wall ground-bounce weight differs in", w, "of", N, "max", float(np.max(np.abs(wall_fill(a * town, back) - wall_fill(a, back))))); assert w > 0
# vis>.04 gate: skipping the town factor can open the ridge query for a dead tag unless it is closed explicitly
opened = int(np.count_nonzero((a > f(.04)) & ~(a * town > f(.04)))); print("ridge gate newly open without guard:", opened, "of", N); assert opened > 0
print("OK")
