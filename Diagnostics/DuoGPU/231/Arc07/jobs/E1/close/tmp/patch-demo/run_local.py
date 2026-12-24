"""Record an actual CPU-only invocation in a new local result directory."""
from pathlib import Path
from datetime import datetime
from time import monotonic
import hashlib,json,platform,os,re,subprocess,sys
here=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def now():return datetime.now().astimezone().isoformat(timespec='milliseconds')
def main(job,target):
    if job not in ('day','chain') or not (job==target or re.fullmatch('tmp/[a-z][a-z0-9_-]{0,45}',target)):
        raise ValueError('Select day or chain and a fresh local destination')
    out=here/target
    if out.exists() or out.resolve()!=out:raise ValueError('Will not overwrite an earlier run')
    names=['run_local.py','fixture_support.py','fixture-scope.json',job+'_check.py']
    if job=='chain':names.append('timechain.py')
    seals={n:sha(here/n) for n in names}
    cmd=[sys.executable,'-B',job+'_check.py',target]
    env=dict(os.environ,TMPDIR=str(here/'tmp'),PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',
             VECLIB_MAXIMUM_THREADS='1',OMP_NUM_THREADS='1')
    at=now();start=monotonic()
    process=subprocess.run(cmd,cwd=here,capture_output=True,text=True,env=env)
    result=dict(argv=cmd,started_at=at,finished_at=now(),elapsed_host_seconds=round(monotonic()-start,4),
                returncode=process.returncode,stdout=process.stdout,stderr=process.stderr,
                source_hashes=seals,python=platform.python_version(),assessment='indeterminate',
                cpu_only=True,device_operations=0,gate=False,grant_timing=False,install_permitted=False)
    print(process.stdout,flush=True);print(process.stderr,file=sys.stderr,flush=True)
    if not out.is_dir() or out.resolve()!=out:raise ValueError('Missing private test output')
    if any(sha(here/n)!=s for n,s in seals.items()):raise ValueError('Source changed during test')
    if process.returncode==0:result['summary_sha256']=sha(out/'summary.json')
    with (out/'execution.json').open('x') as stream:json.dump(result,stream,indent=2,sort_keys=True);stream.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k in ('started_at','finished_at','returncode','summary_sha256')}))
    raise SystemExit(process.returncode)
if __name__=='__main__':main(*sys.argv[1:])
