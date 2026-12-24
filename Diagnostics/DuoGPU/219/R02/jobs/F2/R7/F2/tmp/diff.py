from pathlib import Path
import difflib,os,shutil
r=Path(os.environ["R"])
dest=Path("tmp/patch-check")
dest.mkdir()
with open("r6-to-r7.patch","w") as stream:
    for name in ("group_gate.py","verify.py","registration_cases.py","replay.sh","receipts.py"):
        old=r/name
        if old.is_file():
            shutil.copyfile(old,dest/name)
        stream.writelines(difflib.unified_diff(old.read_text().splitlines(True) if old.is_file() else [],Path(name).read_text().splitlines(True),("a/"+name) if old.is_file() else "/dev/null","b/"+name))
for pattern in ['generated/**/*.metal','control220/**/*','*.patch','groups.json']:
    for file in sorted(Path('.').glob(pattern)):
        if file.is_file() and file.name!="r6-to-r7.patch":
            assert file.read_bytes()==(Path("tmp/parent")/file).read_bytes(),file
            print('identical',file)
