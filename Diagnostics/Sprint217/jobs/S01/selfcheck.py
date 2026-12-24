"""S01 lightweight static self-check. Copies shader tree into this dir; never touches D/proof."""
import hashlib, importlib.util, pathlib, shutil, subprocess, sys
J = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable/src/graphics")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S01/patch.py")
spec = importlib.util.spec_from_file_location("s01patch", K); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
root = J / "tree"; shutil.rmtree(root, ignore_errors=True)
for sub in ("shaders", "src/apple"):
    d = root / "graphics" / sub; d.mkdir(parents=True)
    for f in (SRC / sub).glob("*.wgsl"): shutil.copy2(f, d / f.name)
def files(): return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*.wgsl"))}
def count(tok): return sum(p.read_text().count(tok) for p in root.rglob("*.wgsl"))
TOK = ("g.sun.w", "g.climate.x", "g.atmosphere.x", "fwidth", "land_radiance", "textureSample")
pre, pre_c = files(), {t: count(t) for t in TOK}
orig = (root / m.REL).read_text()
res = m.apply(root); print("apply", res)
post, post_c = files(), {t: count(t) for t in TOK}
changed = [k for k in pre if pre[k] != post[k]]; print("changed", changed); assert changed == [m.REL]
print("tokens", pre_c, post_c); assert pre_c == post_c
new = (root / m.REL).read_text()
def body(t, n): s = t.index("fn " + n + "("); return t[s:t.index("\n}\n", s)]
import re
fns = re.findall(r"^fn (\w+)\(", orig, re.M)
diff = [f for f in fns if body(orig, f) != body(new, f)]; print("functions changed", diff); assert diff == ["wall_finish"]
for k in ("42", "43", "44", "45"): pass
assert body(orig, "wall_finish").split("var span")[0] == body(new, "wall_finish").split("var span")[0], "42-45 branch changed"
try: m.apply(root); raise SystemExit("reapply not rejected")
except ValueError as e: print("reapply rejected:", e)
try: m.transform(new); raise SystemExit("transform reapply not rejected")
except ValueError as e: print("transform reapply rejected:", e)
bad = J / "bad"; shutil.rmtree(bad, ignore_errors=True); (bad / "graphics/shaders").mkdir(parents=True)
(bad / m.REL).write_text(orig + "\n")
try: m.apply(bad); raise SystemExit("sha drift not rejected")
except ValueError as e: print("sha drift rejected:", e)
try: m.transform(orig, "nope")
except ValueError as e: print("bad key rejected:", e)
shutil.rmtree(bad)
print("diff:"); sys.stdout.flush()
(J / "district.orig.wgsl").write_text(orig)
subprocess.run(["diff", "-u", str(J / "district.orig.wgsl"), str(root / m.REL)])
print("OK")
