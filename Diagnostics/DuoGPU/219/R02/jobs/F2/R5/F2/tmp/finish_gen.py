from pathlib import Path
p=Path("patch.py")
s=p.read_text().replace("The two complete reviewed bodies","The reviewed bodies").replace('        "a15b4440','        "b3300a8f0614dba463daf955b247e7c93c931691a42acd7fbc404ac640f36ad4",  # M1 in-memory chain\n        "a15b4440')
s=s.replace('def _build(src, mode, variant):','def _build(src, mode, variant, *, m1_chain=False):')
s=s.replace('    if variant in ("entry","fog") and sha','    if not m1_chain and variant in ("entry","fog") and sha')
p.write_text(s)
for v in ("entry","fog"):
 s=Path(v+"_patch.py").read_text().split("def apply(")[0]
 s='"""M1 apply219 --night-a1 input only. Never install this intermediate chain."""\n'+s[s.index("import importlib"):].replace(f'mode, "{v}")',f'mode, "{v}", m1_chain=True)')
 Path("m1_"+v+".py").write_text(s.rstrip()+"\n")
p=Path("verify.py")
s=p.read_text().replace("import entry_patch","import entry_patch\nimport fog_patch\nimport m1_entry\nimport m1_fog")
s=s.replace('"entry.patch")}','"entry.patch"),\n          "fog": (fog_patch, "fog", "fog.patch")}')
p.write_text(s)
