"""Serialized same-binary tests, using time limits from the caller and team-wide device lock."""
import os, sys, fcntl, subprocess, time, datetime, json
from pathlib import Path
Y=Path(os.environ['Y'])
folder=Y/'phone'
ops=Path(os.environ['H'])/'ops'
def ts():return datetime.datetime.now().isoformat(timespec='seconds')
def log(s):
    with open(ops/'batches.log','a') as f: print(ts(),s,file=f,flush=True)
    print(ts(),s,flush=True)
def capture(spec,limit,retry=True):
    name,mode,shots,arms,*args=spec.split()
    dst=folder/name
    if dst.exists():
        if (dst/'valid').exists():return True
        raise RuntimeError('Would overwrite '+str(dst))
    if mode=='entry':
        est=len(shots.split(','))*(16 if 'B' in args else 12)+25
    elif mode=='flight' or mode=='timing':
        est=len(shots.split(','))*len(arms)*4*(float(args[args.index('--seconds')+1])+.15)+45
    elif mode=='photos':
        est=len(shots.split(','))*len(arms)*(int(args[args.index('--series')+1]) if '--series' in args else 1)*.8+50
    else:
        est=len(shots.split(','))*len(arms)*3+45
    if (ops/'stop').exists(): log('manual stop'); return False
    if time.time()+est>=limit:log('insufficient time for '+name);return False
    log('START '+spec)
    with (folder/(name+'.log')).open('x') as f:
        cmd=[sys.executable,'-B',str(Path(__file__).with_name('record.py')),mode,str(dst),'--authorized','--build','191','--shots',shots,'--arms',arms,*args]
        proc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
    log('END '+name+' '+str(proc.returncode))
    if proc.returncode:
        # A missing presentation inside a timed interval invalidates the entire
        # batch. Preserve the failed folder and repeat the *whole* ordering once.
        log_path = folder/(name+'.log')
        issue = log_path.read_text(errors='replace')
        if (retry and mode in ('flight','timing') and (dst/'data/flight.csv').is_file()
                and 'assert times[0]>0 and all(x<y' in issue
                and 'interrupted=false' in issue and 'thermal=3' not in issue):
            import re
            match=re.fullmatch(r'(.*?)([0-9]+)', name)
            if match:
                new_name=match[1]+str(int(match[2])+1000)
                log('excluded missing timestamp '+name+' replacement '+new_name)
                return capture(new_name+' '+' '.join(spec.split()[1:]),limit,False)
        raise RuntimeError(name)
    (dst/'valid').write_text(ts())
    return True
if __name__=='__main__':
    with (ops/'device.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        limit=min(int(sys.argv[2]),int(os.getenv('STOP_AT','0'))-2000,1797608380)
        for spec in Path(sys.argv[1]).read_text().splitlines():
            if spec.strip() and not spec.startswith('#') and not capture(spec,limit):break
