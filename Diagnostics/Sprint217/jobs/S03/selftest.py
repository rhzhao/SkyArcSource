import sys, shutil, pathlib, importlib.util, struct, math, random
J = pathlib.Path(__file__).resolve().parent
D = J.parent.parent
spec = importlib.util.spec_from_file_location("s03", "/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S03/patch.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
out = []
def tree(src, name):
    dst = J / "trees" / name
    if dst.exists(): shutil.rmtree(dst)
    (dst/"graphics").mkdir(parents=True)
    shutil.copytree(src/"graphics"/"shaders", dst/"graphics"/"shaders")
    return dst
for label, src in [("B_M03stable", D/"proof/M03stable/src"), ("A_frozen", D/"frozen")]:
    for parts in (("metal",), ("tile60",), ("patina45",), tuple(m.PARTS)):
        t = tree(src, label + "_" + "+".join(parts))
        orig = {f: (t/"graphics/shaders"/f).read_text() for f in ("scene.wgsl","district.wgsl")}
        try:
            m.apply(t, parts)
        except Exception as e:
            out.append(f"{label} {parts} APPLY_FAIL {e}"); continue
        new = {f: (t/"graphics/shaders"/f).read_text() for f in orig}
        for f in orig:
            o, n = orig[f], new[f]
            assert o.count("{") - o.count("}") == n.count("{") - n.count("}")
            assert m._counts(o) == m._counts(n)
        try:
            m.apply(t, parts); out.append(f"{label} {parts} DUP_NOT_REFUSED")
        except RuntimeError as e:
            out.append(f"{label} {parts} ok; clear={[m._counts(new[f]) for f in new]}; dup refused: {str(e)[:40]}")
        others = set(pathlib.Path(p).name for p in (t/"graphics/shaders").iterdir()) - set(orig)
        for f in others:
            assert (t/"graphics/shaders"/f).read_bytes() == (src/"graphics/shaders"/f).read_bytes()
try:
    m.apply(D/"proof/M03stable/src", ("metal",)); out.append("PROOF NOT REFUSED")
except RuntimeError as e: out.append("proof refused: " + str(e))
# FP32 algebra: mix(1,X,0)==1 and x+(y)*0==x for finite operands, both Metal forms
f = lambda v: struct.unpack("f", struct.pack("f", v))[0]
random.seed(217); bad = 0
for _ in range(200000):
    X = f(random.uniform(.5, 1.4)); s = f(random.uniform(-2, 2))
    a = f(1.0 + f(f(X - 1.0) * 0.0)); b = f(f(1.0 * f(1.0 - 0.0)) + f(X * 0.0))
    c = f(s + f(f(random.uniform(-.6, .3)) * 0.0))
    bad += (a != 1.0) + (b != 1.0) + (c != s)
out.append(f"fp32 zero-weight identity mismatches: {bad}/600000")
# smoothstep exactly 1 at/after edge -> weight exactly 0
def ss(e0, e1, x):
    t = min(max(f((x - e0) / (e1 - e0)), 0.0), 1.0); return f(f(t*t) * f(3.0 - 2.0*t))
for e0, e1, x in [(.07, .38, .38), (.07, .38, .3799999), (.04, .275, .275), (.04, .275, .2749999)]:
    out.append(f"1-smoothstep({e0},{e1},{x}) = {f(1.0 - ss(f(e0), f(e1), f(x)))!r}")
out.append("NaN fp: detail!=0 is True -> original branch retained (NaN path unchanged)")
out.append("counterexample: NaN/inf normal with fp>=.38 on k=60 -> old tile NaN, new tile 1 (old pixel already non-finite via land_radiance; flag only)")
(J/"selftest.txt").write_text("\n".join(out) + "\n"); print("\n".join(out))
