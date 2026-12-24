import sys, pathlib, importlib.util, shutil, hashlib, json, subprocess
J=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("p","/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S11/patch.py")
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
tree=J/"tree"; orig=J/"orig"
def counts(r):
    t="".join(p.read_text() for p in sorted((r/"graphics").rglob("*.wgsl")))
    return {f:t.count(f) for f in m.GUARDED+("fog(","tonemap(","volume(","sky_lookup(","twilight_veil(","plunge_mist(","fwidth(","dpdx","dpdy","textureSample")}
c0=counts(orig)
res=m.apply(tree); print("apply", json.dumps(res))
c1=counts(tree); print("counts orig", c0); print("counts new ", c1)
for f in m.GUARDED: assert c0[f]==c1[f], f
for f in ("fwidth(","dpdx","dpdy","textureSample"): assert c0[f]==c1[f], f
# exactly one extra plunge_mist/volume/sky_lookup call site? moved, so same
for f in ("volume(","sky_lookup(","plunge_mist(","twilight_veil("): assert c0[f]==c1[f], (f,c0[f],c1[f])
try: m.apply(tree); raise SystemExit("FAIL: reapply accepted")
except RuntimeError as e: print("reapply rejected:", e)
bad=J/"tmp"/"bad"; shutil.rmtree(bad,ignore_errors=True); shutil.copytree(orig,bad)
p=bad/"graphics/shaders/scene.wgsl"; p.write_text(p.read_text()+"\n")
try: m.apply(bad); raise SystemExit("FAIL: sha mismatch accepted")
except RuntimeError as e: print("sha mismatch rejected:", e)
try: m.apply(orig, keys=("x",)); raise SystemExit("FAIL")
except ValueError as e: print("bad key rejected")
# untouched files byte-identical
for q in sorted((orig/"graphics").rglob("*.wgsl")):
    r=q.relative_to(orig)
    same=q.read_bytes()==(tree/r).read_bytes()
    if not same: print("changed:", r)
print("PASS")
