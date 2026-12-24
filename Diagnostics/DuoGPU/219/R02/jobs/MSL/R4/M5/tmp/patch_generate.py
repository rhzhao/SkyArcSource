from pathlib import Path
import os,shutil,difflib
r=Path(os.environ["V"])/"input/M5"
o=Path("tmp/patch-proof")
o.mkdir()
with Path("r3-to-r4.patch").open("x",newline="") as out:
 for p in sorted(Path(".").iterdir()):
    if not p.is_file() or p.suffix not in (".py",".json",".sh",".in",".md",".csv") or p.name=="report.md": continue
    orig=r/p.name
    if orig.exists():shutil.copyfile(orig,o/p.name)
    a=orig.read_bytes().decode().splitlines(True) if orig.exists() else []
    b=p.read_bytes().decode().splitlines(True)
    for line in difflib.unified_diff(a,b,fromfile="a/"+p.name if orig.exists() else "/dev/null",tofile="b/"+p.name,n=2):
        out.write(line if line.endswith("\n") else line+"\n\\ No newline at end of file\n")
