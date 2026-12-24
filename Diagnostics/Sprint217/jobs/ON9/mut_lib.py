"""ON9 mutation test for Nora check_bundle.py. Works on APFS clones under ON9/tmp only."""
import hashlib, os, py_compile, shutil, subprocess, sys
from pathlib import Path
SRC=WORK=None
def clone(tag):
    d=WORK/tag; subprocess.run(['cp','-cR',str(SRC),str(d)],check=True); return d
def resum(d):
    lines=[]
    for p in sorted(d.rglob('*')):
        if p.is_file() and p.name!='SHA256SUMS' and p.name!='.DS_Store' and '__pycache__' not in p.parts:
            lines.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(d).as_posix())
    (d/'SHA256SUMS').write_text('\n'.join(lines)+'\n')
def edit(p,a,b):
    t=p.read_text(); assert a in t,(p,a); p.write_text(t.replace(a,b,1))
def run(tag,d):
    r=subprocess.run([sys.executable,'-B','check_bundle.py'],cwd=d,capture_output=True,text=True,env=dict(os.environ,TMPDIR=str(WORK)))
    out=(r.stdout+r.stderr).strip().splitlines()
    print(f'{tag:44s} rc={r.returncode} {out[-1][:110] if out else ""}',flush=True)
    shutil.rmtree(d)
