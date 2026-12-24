import hashlib, importlib.util, pathlib, shutil, struct, sys, os
D = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
K = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S09/patch.py")
J = D / "jobs/S09"
spec = importlib.util.spec_from_file_location("s09", K); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
src = D / "proof/M03stable/src/graphics"
work = J / "copy"; shutil.rmtree(work, ignore_errors=True)
for sub in ("shaders", "src/apple"):
    shutil.copytree(src / sub, work / "graphics" / sub, ignore=shutil.ignore_patterns("*.rs", "*.metal"))
def tree(r):
    return {str(p.relative_to(r)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(r.rglob("*")) if p.is_file()}
t0 = tree(work); proof0 = tree(src / "shaders")
res = m.apply(work); print("apply", res)
t1 = tree(work)
changed = [k for k in t0 if t0[k] != t1[k]]
assert changed == ["graphics/shaders/grove.wgsl"], changed
try: m.apply(work); print("FAIL no reject"); sys.exit(1)
except RuntimeError as e: print("repeat rejected:", e)
assert tree(work) == t1
assert tree(src / "shaders") == proof0, "proof touched"
a = (src / "shaders/grove.wgsl").read_text().splitlines(); b = (work / "graphics/shaders/grove.wgsl").read_text().splitlines()
import difflib; print("\n".join(difflib.unified_diff(a, b, "orig", "S09", lineterm="", n=0)))
for f in m.CLEAR: print(f, "count", "\n".join(a).count(f), "->", "\n".join(b).count(f))
# FP32 identity of the two skips over synthetic inputs (scalar, per-op rounding).
f32 = lambda x: struct.unpack("f", struct.pack("f", x))[0]
sat = lambda x: min(max(x, 0.0), 1.0)
bad = n = zk = zm = 0
for sw in (0.0, 0.24, 1.0):
  for dusk in (0.0, 0.6, 1.0):
    for i in range(-1024, 1025, 4):
      inc = f32(i / 1024)
      key = f32(f32(f32(sat(f32((inc + .28) / 1.28)) ** 2) * .52) + f32(.69 * sat(inc)))
      for nz in (0.0, 0.25, 0.5, 1.0):
        for mask in (0.0, 0.04, 1.0):
          for cv in (0.18, 0.6, 1.0):
            dap = f32(.76 + f32(.46 * nz))
            fac = f32(f32(1. + f32(.46 * f32(1. - sw))) + f32(.42 * dusk))
            back = f32(f32(sat(-inc) * .095) * f32(1. - f32(.82 * dusk)))
            o_light = f32(f32(f32(key * fac) * dap) + back); o_mask = f32(mask * cv)
            n_dap = dap if key != 0.0 else 1.0
            n_light = f32(f32(f32(key * fac) * n_dap) + back); n_mask = f32(mask * cv) if mask != 0.0 else mask
            zk += key == 0.0; zm += mask == 0.0; n += 1
            if struct.pack("f", o_light) != struct.pack("f", n_light) or struct.pack("f", o_mask) != struct.pack("f", n_mask): bad += 1
print(f"fp32 cases {n} key0 {zk} mask0 {zm} bitdiff {bad}")
assert bad == 0
print("OK")
