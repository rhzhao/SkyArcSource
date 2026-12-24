"""Fixture boundaries. Only copy files into unused temporary roots under this review."""
from pathlib import Path
import hashlib, json, os, shutil, sys, subprocess, tempfile
R=Path(__file__).resolve().parent; D=R.parents[1]; J=D/'jobs'
assert __debug__ and sys.dont_write_bytecode and Path(os.environ['TMPDIR']).resolve()==R/'tmp'
pins={Path(p):h for h,p in (line.split('  ',1) for line in (R/'input-lock.sha256').read_text().splitlines())}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fresh(prefix):return Path(tempfile.mkdtemp(prefix=prefix+'-',dir=R/'tmp'))
def trees(p):return {str(f.relative_to(p)):(f.stat().st_mtime_ns,sha(f)) for f in p.rglob('*') if f.is_file()}
def clone(dest,job):
    assert dest.is_relative_to(R/'tmp')
    src=J/job/'v4'
    out=dest/job/'v4'
    shutil.copytree(src,out)
    assert all(sha(out/f)==pins[src/f] for f in trees(src))
    return out
def run(root,cmd,env=None):
    assert root.is_relative_to(R/'tmp')
    extra={} if env is None else env
    p=subprocess.run(list(map(str,cmd)),cwd=root,capture_output=True,text=True,env=dict(os.environ,**extra),timeout=180)
    short=((p.stderr or p.stdout).strip().splitlines() or [''])[-1]
    return dict(rc=p.returncode,summary=short[:600].replace(str(root),'PRIVATE'))
def py(root,script,*args,**kwargs):
    assert script.is_relative_to(root)
    return run(root,[sys.executable,'-B',script,*args],**kwargs)
def shproxy(root,local):
    src=(local/'verify_readonly.sh').read_text()
    assert src.count(str(J/'A3'))==1
    p=root/'wrapper.sh'
    with p.open('x') as f:f.write(src.replace(str(J/'A3'),str(local.parent)))
    return p
