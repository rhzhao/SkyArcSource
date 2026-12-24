"""S13 自测：应用/重复拒绝/范围 + FP32 原块与守卫块逐位比较（合成输入，不代表实拍）。
用法: cd D/jobs/S13 && TMPDIR="$PWD/tmp" python3 -B selftest.py K/S13/patch.py"""
import sys, pathlib, shutil, importlib.util, difflib, hashlib
import numpy as np
here = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("p", sys.argv[1]); p = importlib.util.module_from_spec(spec); spec.loader.exec_module(p)
src_tree = here / "tree"; work = here / "tmp" / "work"
if work.exists(): shutil.rmtree(work)
shutil.copytree(src_tree, work)
before = {f.relative_to(work): f.read_bytes() for f in work.rglob("*") if f.is_file()}
p.apply(work)
after = {f.relative_to(work): f.read_bytes() for f in work.rglob("*") if f.is_file()}
changed = [k for k in before if before[k] != after[k]]
assert [str(c) for c in changed] == ["graphics/shaders/vapour.wgsl"], changed
try: p.apply(work); raise SystemExit("duplicate NOT rejected")
except RuntimeError as e: print("duplicate rejected:", e)
o = before[changed[0]].decode(); n = after[changed[0]].decode()
for k in p.CLEAR_READS: print(k, o.count(k), n.count(k))
assert n.count("atan2(") == o.count("atan2(") and n.count("noise3(") == o.count("noise3(")
d = list(difflib.unified_diff(o.splitlines(), n.splitlines(), "a/vapour.wgsl", "b/vapour.wgsl", lineterm="", n=1))
(here / "vapour.diff").write_text("\n".join(d) + "\n"); print("diff lines", len(d))
# only condensate body touched
oi = o.index("struct MistPixel"); ni = n.index("struct MistPixel"); assert o[oi:] == n[ni:] and o[:o.index("fn condensate")] == n[:n.index("fn condensate")]

# ---- FP32 model of lines 22-63 (original vs gated) ----
f = np.float32
def ss(a, b, x):
    a, b = f(a), f(b); t = np.clip((x - a) / (b - a), f(0), f(1)); return t * t * (f(3) - f(2) * t)
def block(P, gated):
    px, py, z, pulse, aero, t, vapor = P
    with np.errstate(all="ignore"):
        x = np.abs(px)
        yy = py + (z - f(1)) * np.clip(aero[1], f(-.28), f(.28))
        slip = np.clip(aero[2], f(-.14), f(.14))
        r = np.sqrt((px - z * slip) ** 2 + (yy * f(1.18)) ** 2).astype(f)
        plume = z - f(4.5) - f(3) * pulse[2]
        shock = pulse[0] + pulse[1] > f(.005)
        wake = shock & (pulse[1] > 0) & (plume > f(-2.01)) & (plume < f(6.01)) & (np.abs(r - f(5.14) - f(.38) * plume - f(.83) * pulse[2]) < f(3.47))
        advance = f(1.55) * pulse[2] - f(.68) * pulse[0] + f(.38) * np.sin(t * f(9) + pulse[3]).astype(f)
        pad = f(.64) * (f(.48) + pulse[2]) + f(.555) * (f(1.58) + f(2.48) * pulse[2])
        dz = z + f(2.94) - advance
        cone = shock & (pulse[0] > 0) & (z < f(11.61)) & (r > f(.67)) & (r < f(10.40)) & (dz > f(.94) * r - pad - f(.22)) & (dz < f(1.32) * r + pad + f(2.42))
        if gated:
            cl = cone & (vapor + f(.132) - f(.4) * pulse[2] + f(.192) * np.abs(pulse[2]) > f(-.27)) & (r + vapor * f(2.5) < f(9.02))
            wl = wake & (vapor > f(-.045)) & (np.abs(r - f(5.14) - f(.38) * plume - f(.83) * pulse[2] - f(1.6) * vapor) < f(2.6))
        else: cl, wl = cone, wake
        theta = np.arctan2(yy, px + f(.00001)).astype(f)
        lobe = f(.41) * np.cos(theta * f(3) + pulse[3] + t * f(3)).astype(f) + f(.23) * np.sin(theta * f(7) - t * f(3.2)).astype(f)
        sweep = np.abs(np.cos(theta)).astype(f)
        front = f(-2.94) + advance + r * (f(1.32) - f(.38) * sweep * sweep) + lobe * (f(.48) + pulse[2])
        delta = z - front + vapor * (f(1.58) + f(2.48) * pulse[2])
        rim = f(1) - ss(5.6, 8.36, r + vapor * f(2.5) + lobe)
        hole = ss(.68, 1.68, r)
        inner = ss(-.21, .38, delta) * (f(1) - ss(.54, f(2.96) + vapor, delta))
        cut = ss(-.26, .085, vapor + f(.132) - pulse[2] * (f(.4) + f(.19) * np.sin(f(6) * theta + z).astype(f)))
        cap = f(1) - ss(7.4, 11.6, z)
        dc = pulse[0] * hole * rim * inner * cut * cap * (f(.48) + vapor * f(.93))
        shell = np.abs(r - f(5.14) - f(.38) * plume - f(.83) * pulse[2] - f(1.6) * vapor - lobe)
        dw = pulse[1] * ss(-2., 1., plume) * (f(1) - ss(1., 6., plume)) * (f(1) - ss(.14, 1.93, shell)) * ss(-.035, .29, vapor) * f(.35)
        d = np.zeros_like(z)
        d = np.where(cl, d + dc, d); d = np.where(wl, d + dw, d)
        return np.maximum(f(0), d), cone | wake, cl | wl, cone & ~cl, wake & ~wl
rng = np.random.default_rng(217); N = 400000; tot = mism = sup = live = 0; cut_only = wake_only = 0
for k in range(60):
    pulse = rng.uniform([0, 0, 0, 0], [1, 1, 1.4, 6.3]).astype(f)
    if k % 6 == 0: pulse[0] = f(0)
    if k % 6 == 1: pulse[1] = f(0)
    if k % 6 == 2: pulse[:2] = f(rng.uniform(0, .006, 2))
    aero = rng.uniform(-.4, .4, 3).astype(f); t = f(rng.uniform(0, 600))
    px = rng.uniform(-11, 11, N).astype(f); py = rng.uniform(-9, 9, N).astype(f); z = rng.uniform(-7, 16, N).astype(f)
    vapor = rng.uniform(-.555, .555, N).astype(f)
    if k % 2: vapor = (rng.choice(np.array([-.045,-.035,0.,.1],dtype=f),N)+rng.normal(0,.004,N)).astype(f)  # near-bound / near-zero noise
    a = block((px, py, z, pulse, aero, t, vapor), False); b = block((px, py, z, pulse, aero, t, vapor), True)
    bad = a[0].view(np.uint32) != b[0].view(np.uint32)
    # any mismatch must be at most -0/+0 (none expected)
    mism += int(bad.sum()); tot += N; sup += int(a[1].sum()); live += int(b[2].sum())
assert mism == 0, mism
print(f"fp32 synthetic: {tot} pts, support {sup}, gated-live {live}, skipped-all {sup-live}, mismatches {mism}")
# boundary cases: just inside / outside each bound
print("patch.py sha256", hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())
