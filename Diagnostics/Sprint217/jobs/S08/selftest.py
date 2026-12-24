"""S08 static self-test. Writes only under its own directory (tree/, selftest.txt)."""
import hashlib, math, pathlib, re, shutil, struct, sys, importlib.util
J = pathlib.Path(__file__).resolve().parent
D = J.parent.parent
PROOF = D / "proof/M03stable/src"
FROZEN = D / "frozen/graphics"
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S08/patch.py")
out = []
def log(*a): out.append(" ".join(str(x) for x in a))
spec = importlib.util.spec_from_file_location("s08patch", K); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
# 1. small shader tree copy (read-only source, writes only J/tree)
tree = J / "tree"
if tree.exists(): shutil.rmtree(tree)
shutil.copytree(PROOF / "graphics/shaders", tree / "graphics/shaders")
(tree / "graphics/src/apple").mkdir(parents=True)
for n in ("lighting.wgsl", "condensation.wgsl"):
    shutil.copy2(PROOF / "graphics/src/apple" / n, tree / "graphics/src/apple" / n)
before = {p.relative_to(tree).as_posix(): sha(p) for p in tree.rglob("*") if p.is_file()}
proof_before = {p.relative_to(PROOF).as_posix(): sha(p) for p in (PROOF / "graphics/shaders").rglob("*") if p.is_file()}
res = m.apply(tree)
log("apply:", res)
after = {p.relative_to(tree).as_posix(): sha(p) for p in tree.rglob("*") if p.is_file()}
changed = sorted(k for k in after if after[k] != before[k])
log("changed files:", changed); assert changed == [m.REL]
# 2. repeat rejected
try: m.apply(tree); log("repeat: NOT REJECTED"); sys.exit(1)
except ValueError as e: log("repeat rejected:", e)
# 3. sha drift rejected
bad = J / "tmp/bad"; shutil.rmtree(bad, ignore_errors=True)
(bad / "graphics/shaders").mkdir(parents=True)
(bad / m.REL).write_text((PROOF / m.REL).read_text() + "\n")
try: m.apply(bad); log("drift: NOT REJECTED"); sys.exit(1)
except ValueError as e: log("drift rejected:", str(e)[:40])
# 4. A (frozen) also accepted on an independent copy
a = J / "tmp/a"; shutil.rmtree(a, ignore_errors=True); (a / "graphics/shaders").mkdir(parents=True)
shutil.copy2(FROZEN / "shaders/scene.wgsl", a / m.REL); log("A apply:", m.apply(a))
# 5. native_shaders.rs replacement anchors still present exactly as before, over concatenated sources
ns = (FROZEN / "native_shaders.rs").read_text()
block = ns[ns.index("    for (from,to) in ["):ns.index("]{assert!(source.contains(from)")]
froms = [bytes(s, "utf-8").decode("unicode_escape") for s in re.findall(r'\(\s*"((?:[^"\\]|\\.)*)"\s*,', block)]
def cat(root):
    return "".join(p.read_text() for p in sorted((root / "graphics/shaders").glob("*.wgsl"))) + \
           "".join((root / "graphics/src/apple" / n).read_text() for n in ("lighting.wgsl", "condensation.wgsl"))
orig = J / "tmp/orig"; shutil.rmtree(orig, ignore_errors=True)
shutil.copytree(PROOF / "graphics/shaders", orig / "graphics/shaders"); (orig / "graphics/src/apple").mkdir(parents=True)
for n in ("lighting.wgsl", "condensation.wgsl"): shutil.copy2(PROOF / "graphics/src/apple" / n, orig / "graphics/src/apple" / n)
co, cp = cat(orig), cat(tree)
log("native anchors:", len(froms))
for f in froms:
    assert co.count(f) == cp.count(f), f
for f in ("fn water_shadow(", "// Short crests", "fn at_night()->bool {return g.sun.w==0.&&!sunset();}",
          "@fragment fn mist_fs(input:Quad)->MistPixel{", "g.sun.w", "g.climate.x", "g.atmosphere.x"):
    assert co.count(f) == cp.count(f), f
log("native/clear tokens: counts equal (WGSL level; MSL clear counts 35/40/7 need main-thread build)")
# 6. FP32 smoothstep model at the boundary (unfused per-op rounding)
f32 = lambda x: struct.unpack("f", struct.pack("f", x))[0]
def ss(e0, e1, x):
    t = f32(f32(x - e0) / f32(e1 - e0)); t = min(max(t, 0.0), 1.0)
    return f32(f32(t * t) * f32(3.0 - f32(2.0 * t)))
def nxt(x, d): 
    i = struct.unpack("I", struct.pack("f", x))[0]; return struct.unpack("f", struct.pack("I", i + d))[0]
for x in (nxt(675.0, -1), 675.0, nxt(675.0, 1), 700.0, 3900.0, 1e30, math.inf):
    fac = f32(1.0 - ss(95.0, 675.0, x)); take = not (x >= 675.0)
    log(f"dist={x!r} factor={fac!r} full_path={take}")
    assert take or fac == 0.0  # early-out only where original factor is exactly 0
nan = float("nan"); log("dist=nan full_path=", not (nan >= 675.0))
pb = {p.relative_to(PROOF).as_posix(): sha(p) for p in (PROOF / "graphics/shaders").rglob("*") if p.is_file()}
assert pb == proof_before; log("D/proof untouched")
log("PASS")
(J / "selftest.txt").write_text("\n".join(out) + "\n"); print("\n".join(out))
