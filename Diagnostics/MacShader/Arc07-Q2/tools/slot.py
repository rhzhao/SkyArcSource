"""Take the local exclusive Mac slot before building or running CPU-only checks.
Never wrap run.py here. It takes its own lock and guards the entire Metal process."""
import fcntl,sys,json,subprocess,os,shutil
from quiescent import M,preclear,now
tag=sys.argv[1]
assert tag.isalnum()
with open(M/'tmp/gpu.lock','a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 path=M/'logs'/('building-'+tag+'.json')
 assert not path.exists()
 r=dict(command=sys.argv[2:],preflight=preclear(16),start=now())
 env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','MAC_'))}
 env['TMPDIR']=str(M/'tmp')
 path.write_text(json.dumps(r,indent=1))
 result=subprocess.run(r['command'],cwd=M,env=env)
 r.update(end=now(),code=result.returncode)
 path.write_text(json.dumps(r,indent=1))
 raise SystemExit(result.returncode)
