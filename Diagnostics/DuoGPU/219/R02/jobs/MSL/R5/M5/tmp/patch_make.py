from pathlib import Path
import os,difflib,shutil
base=Path(os.environ["V"])/"input/M5"
rebuilt=Path("tmp/rebuilt")
rebuilt.mkdir()
(rebuilt/"sync").mkdir()
sources=[p for p in Path('.').iterdir() if p.is_file() and p.name!='report.md' and p.suffix in ('.py','.sh','.md','.csv','.in','.json')]+list(Path('sync').glob('*.md'))
with Path('r4-to-r5.patch').open("x",newline="") as f:
 for p in sorted(sources):
    r=base/p
    a=[]
    if r.is_file():
        shutil.copyfile(r,rebuilt/p)
        a=r.read_bytes().decode().splitlines(True)
    b=p.read_bytes().decode().splitlines(True)
    for line in difflib.unified_diff(a,b,fromfile='a/'+str(p) if r.is_file() else '/dev/null',tofile='b/'+str(p),n=2):
        f.write(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n')
Path('tmp/selected.txt').write_text(''.join(str(p)+'\n' for p in sorted(sources)))
