"""One-time local v9 test receipt. Caller must retain module.sha256 independently."""
from pathlib import Path
from datetime import datetime
from time import monotonic
import hashlib,json,os,platform,subprocess,sys

HERE=Path(__file__).resolve().parent
def sha(p):
    if p.is_symlink() or not p.is_file() or p.stat().st_nlink!=1:raise ValueError('Non-regular '+str(p))
    return hashlib.sha256(p.read_bytes()).hexdigest()
def files(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if not p.is_dir()}
def date():return datetime.now().astimezone().isoformat(timespec='milliseconds')
def run(destination):
    args=[sys.executable,'-B','regression232.py',destination]
    start=date();t=monotonic()
    proc=subprocess.run(args,cwd=HERE,capture_output=True,text=True,env=dict(os.environ,
                  TMPDIR=str(HERE/'tmp'),OPENBLAS_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1',OMP_NUM_THREADS='1',
                  PYTHONDONTWRITEBYTECODE='1'))
    record=dict(started_at=start,finished_at=date(),seconds=round(monotonic()-t,4),argv=args,
                returncode=proc.returncode,stdout=proc.stdout,stderr=proc.stderr)
    if proc.returncode:
        print(json.dumps(record,indent=2),file=sys.stderr)
        raise RuntimeError('Offline regression failed')
    summary=json.loads(proc.stdout)
    if summary!=json.loads((HERE/destination/'summary.json').read_text()):raise ValueError('Summary differs from output')
    print(destination,summary['tests'],record['seconds'],'s',flush=True)
    return record
def main():
    if any((HERE/k).exists() for k in ('samples','tmp/second','receipt.json','samples.sha256')):
        raise ValueError('One-time run only. Use regression232.py tmp/fresh for subsequent replays.')
    if not (HERE/'tmp').is_dir() or (HERE/'tmp').is_symlink():raise ValueError('Local temporary directory required')
    module_sha=sha(HERE/'module.sha256')
    roots=[('v7','0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065'),
           ('v8','b63816be34209b85245ce4a66977aa79e499f832cb4900835804c0ca0545f21b')]
    def confirm():
        for name,pin in roots:
            if sha(HERE.parent/name/'handoff.sha256')!=pin:raise ValueError('Old root changed')
        if sha(HERE/'module.sha256')!=module_sha:raise ValueError('Module list changed')
        for line in (HERE/'module.sha256').read_text().splitlines():
            digest,name=line.split('  ',1)
            if sha(HERE/name)!=digest:raise ValueError('Module changed '+name)
    confirm()
    first=run('samples')
    confirm()
    second=run('tmp/second')
    confirm()
    a,b=files(HERE/'samples'),files(HERE/'tmp/second')
    if a!=b or first['stdout']!=second['stdout']:raise ValueError('Results differ')
    with (HERE/'samples.sha256').open('x') as f:
        for name,digest in a.items():f.write(digest+'  samples/'+name+'\n')
    import numpy,PIL
    receipt=dict(offline_cpu_only=True,device_operations=0,engine_builds=0,measured_frames=0,
                 python=platform.python_version(),numpy=numpy.__version__,pillow=PIL.__version__,
                 first=first,second=second,output_files=len(a),byte_identical=True,old_roots=dict(roots),
                 module_sha256=module_sha,samples_sha256=sha(HERE/'samples.sha256'),working_directory=str(HERE),
                 assessment='indeterminate',grant_timing=False,install_permitted=False,source_authenticated=False)
    with (HERE/'receipt.json').open('x') as f:json.dump(receipt,f,indent=2,sort_keys=True);f.write('\n')
    print('Replayed',len(a),'files',sha(HERE/'receipt.json'))
if __name__=='__main__':main()
