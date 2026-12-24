from pathlib import Path
import difflib,os,shutil
r=Path(os.environ['R'])
folder=Path("tmp/patch-test")
folder.mkdir()
with open("r5-to-r6.patch","w") as f:
    for name in ["patch.py","group_gate.py","groups.json"]:
        shutil.copyfile(r/name,folder/name)
        f.writelines(difflib.unified_diff((r/name).read_text().splitlines(True),Path(name).read_text().splitlines(True),"a/"+name,"b/"+name))
with open("evidence/changed.txt","w") as f:
    for new in sorted(Path("generated").rglob("*.metal")):
        prior=Path("tmp/parent-rebuilt")/new
        if prior.read_bytes()!=new.read_bytes(): print(new,file=f)
