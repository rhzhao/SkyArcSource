import sys, shutil, pathlib, hashlib, difflib, importlib.util
J=pathlib.Path(__file__).resolve().parent
SRC=pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable/src/graphics")
K=pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/S04/patch.py")
spec=importlib.util.spec_from_file_location("s04",K); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
copy=J/"copy"; shutil.rmtree(copy,ignore_errors=True)
shutil.copytree(SRC/"shaders",copy/"graphics/shaders")
(copy/"graphics/src/apple").mkdir(parents=True)
for f in ("lighting.wgsl","condensation.wgsl"): shutil.copy(SRC/"src/apple"/f,copy/"graphics/src/apple"/f)
def h(p): return hashlib.sha256(p.read_bytes()).hexdigest()
files=sorted(p for p in copy.rglob("*.wgsl"))
pre={p:p.read_text() for p in files}; proof_pre={p:h(p) for p in SRC.rglob("*.wgsl")}
CL=("g.sun.w","g.climate.x","g.atmosphere.x")
cnt=lambda d:[sum(t.count(k) for t in d.values()) for k in CL]
c0=cnt(pre)
m.apply(copy)
post={p:p.read_text() for p in files}
changed=[str(p.relative_to(copy)) for p in files if pre[p]!=post[p]]
print("changed",changed); print("clear counts",c0,cnt(post))
assert c0==cnt(post)
for p in files:
  if pre[p]!=post[p]:
    assert post[p].count("{")-post[p].count("}")==pre[p].count("{")-pre[p].count("}")
snap={p:h(p) for p in files}
try: m.apply(copy); print("REPEAT NOT REJECTED"); sys.exit(1)
except RuntimeError as e: print("repeat rejected:",e)
assert snap=={p:h(p) for p in files}, "repeat modified files"
try: m.apply(SRC.parent); print("proof not refused"); sys.exit(1)
except RuntimeError as e: print("proof refused:",e)
assert proof_pre=={p:h(p) for p in SRC.rglob("*.wgsl")}
with open(J/"patch.diff","w") as f:
  for p in files:
    if pre[p]!=post[p]:
      f.writelines(difflib.unified_diff(pre[p].splitlines(1),post[p].splitlines(1),"a/"+str(p.relative_to(copy)),"b/"+str(p.relative_to(copy))))
print("OK")
