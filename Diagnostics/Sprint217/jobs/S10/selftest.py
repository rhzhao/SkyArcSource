"""S10 自测：复制小尺寸着色器树到本目录 tree/，应用、二次拒绝、空键不变、等价模型。不触碰 D/proof。"""
import sys, shutil, pathlib, hashlib, random, struct, importlib.util, difflib
J = pathlib.Path(__file__).resolve().parent
src = pathlib.Path(sys.argv[1]); patch = pathlib.Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("s10", patch); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
res = {}
for tag, tree in (("B", J/"tree"), ("noop", J/"tree_noop")):
    if tree.exists(): shutil.rmtree(tree)
    g = tree/"graphics"; (g/"src/apple").mkdir(parents=True)
    shutil.copytree(src/"shaders", g/"shaders")
    for n in ("lighting.wgsl", "condensation.wgsl"): shutil.copy2(src/"src/apple"/n, g/"src/apple"/n)
snap = lambda t: {str(p.relative_to(t)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(t.rglob("*")) if p.is_file()}
pre = snap(J/"tree")
r = m.apply(J/"tree"); print("apply", r)
post = snap(J/"tree")
changed = [k for k in pre if pre[k] != post[k]]; print("changed", changed); assert changed == ["graphics/src/apple/lighting.wgsl"]
try: m.apply(J/"tree"); raise SystemExit("FAIL: reapply accepted")
except RuntimeError as e: print("reapply rejected:", e)
assert m.apply(J/"tree_noop", keys=()) == {} and snap(J/"tree_noop") == pre; print("empty keys: unchanged")
a = (src/"src/apple/lighting.wgsl").read_text().splitlines(); b = (J/"tree/graphics/src/apple/lighting.wgsl").read_text().splitlines()
(J/"lighting.diff").write_text("\n".join(difflib.unified_diff(a, b, "B/lighting.wgsl", "S10/lighting.wgsl", lineterm="")) + "\n")
# 只移动行：除注释外，多出/缺少的语句集合相同
strip = lambda L: sorted(x for x in L if not x.strip().startswith("//"))
assert strip(a) == strip(b), "statement multiset changed"; print("statement multiset identical (comments aside)")
# FP32 控制流等价模型（顺序重排后的返回值）
f = lambda x: struct.unpack("f", struct.pack("f", x))[0]
def dot(u, v): return f(f(f(u[0]*v[0]) + f(u[1]*v[1])) + f(u[2]*v[2]))
def run(order, flap, i, o, r, bd, boxw):
    if flap > .5 and i > 0: return ("best",)
    def span():
        c = f(-dot(o, r) / max(dot(r, r), f(1e-5))); s = max(0., f(c - 15.)); return f(min(f(c + 15.), bd) - s), s
    if order == 0:
        sp, s = span()
        if sp <= f(.035): return ("best",)
        if boxw < .5: return ("best",)
    else:
        if boxw < .5: return ("best",)
        sp, s = span()
        if sp <= f(.035): return ("best",)
    return ("query", s, sp)
rnd = random.Random(217); n = 0
for _ in range(200000):
    o = [f(rnd.uniform(-60, 60)) for _ in range(3)]; r = [f(rnd.uniform(-1, 1)) for _ in range(3)]
    args = (rnd.choice([0., 1.]), rnd.choice([0, 1, 2, 8, 13]), o, r, f(rnd.choice([2250., rnd.uniform(0, 40)])), rnd.choice([0., 1.]))
    assert run(0, *args) == run(1, *args); n += 1
print("fp32 order model equal:", n)
