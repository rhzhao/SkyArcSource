import patch,os,json,re
from pathlib import Path
p=Path(os.environ["S"])/"graphics/src/apple"
a=json.loads(Path("fingerprints.json").read_text())
records={}
for arm in ["A","G","GS","F","FS","F2","M3"]:
 root={"A":patch.D/"baseline/A1","M3":patch.D/"jobs/02/R1/M3/out/on"}.get(arm,p/"bench219"/arm)
 for n,lib in enumerate(patch.LIBS,1):
  src=(root/(lib+".metal")).read_text()
  split=patch._split(src,arm)
  out=patch._id(split,arm)
  row={"library":n,"arm":arm,"split":patch.sha(split),"M5-ID":patch.sha(out)}
  if arm=="A":
   assert [patch.sha(src),row["split"],row["M5-ID"]]==[a[str(n)][k] for k in ["A","split","M5-ID"]],row
   assert patch.sha((p/"bench219/GP"/(lib+".metal")).read_text())==a[str(n)]["G1"]
  if arm=="M3": assert patch.sha(src)+"  on/"+lib+".metal" in (root.parent/"SHA256").read_text()
  records[patch.sha(src)]=row
  if n==1:
   print(arm,row)
   for name in (*patch.CHAIN,"airHit","air_intersection","flying","reliefHit","g3_glass_ray","g3_air_test","g3_flying","f1_forward","f1_landscape","f2_curtain","f2_window","m3_scene_hit","m3_scene_ray"):
    for x in re.finditer(r'\b'+name+r'\((?!gp, |gpUnused, |m5Depth, |\n    thread GP219& gp,)',out): print(out[x.start():x.start()+70])
assert len(records)==35
Path("sources.json").write_text(json.dumps(dict(variants=records,host={name:patch.sha((p/name).read_text()) for name in ["gp219.rs","mod.rs","lab218.rs","trial.rs","pipeline.rs","scene.rs","render.rs"]}),indent=2)+"\n")
