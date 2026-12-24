"""Run one or more isolated jobs, serialized using an advisory lock."""
import os, sys, subprocess, fcntl, json, hashlib, time, re
from pathlib import Path
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
ROOT=D
if os.environ.get('SKYARC_STOCK') == '1':
    D=ROOT/'stock'
T=Path('/Volumes/SkyArcStorage/Temp/Sprint217')
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def run(spec):
    name,mode,quality,ids,*suffix=spec.split(':')
    assert re.fullmatch('[a-zA-Z0-9_]+',name) and all(re.fullmatch('[a-zA-Z0-9_]+',s) for s in suffix)
    assert quality in ['1','2'] and mode in ('photo','time','stages','weather','motion','stream','landing')
    assert all(1<=int(i)<=56 for i in ids.split(','))
    left,right=(name.split('XvsX') if 'XvsX' in name else ('AA',name))
    def arm(k):
        shader={'AA':'AA','BB':'M03stable','Checked':'M03stable','SEA':'AA'}.get(k,k)
        return D/'proof'/shader, int(k in ('Checked','BB','SEA') or k.startswith('Mix'))
    base,left_sea=arm(left)
    src,right_sea=arm(right)
    assert (src/'hardware.metal').exists() and (base/'hardware.metal').exists()
    dst=D/'run'/'-'.join([name,mode,quality]+suffix)
    dst.mkdir(parents=True)
    env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','M211_'))}
    env.update(TMPDIR=str(T),SKYARC_MOBILE_BUDGET='1',M211_SRC=str(src),M211_DST=str(dst),M211_QUALITY=quality,M211_IDS=ids,M211_MODE=mode)
    if mode=='stream':env['SKYARC_STREAM211']=str(dst/'stream.csv')
    if mode=='stages':env['SKYARC_STAGE_TIMES']='1'
    exe=D/os.environ.get('EXE','replay')
    env['M211_SEA']=str(left_sea)+str(right_sea)
    if left!='AA':env['M211_BASE']=str(base)
    manifest=dict(aircraft=("Arc07" if D != ROOT else "Arc49"),spec=spec,base=left,left_sea=left_sea,right_sea=right_sea,started=time.time(),binary=digest(exe),
                  sources={p.name:digest(p) for p in src.glob('*.metal')},
                  control={p.name:digest(p) for p in base.glob('*.metal')})
    (dst/'inputs.json').write_text(json.dumps(manifest,indent=2))
    print('start',spec,flush=True)
    with (dst/'log').open('w') as log:
        r=subprocess.run([exe,'apple::review::flight_211','--exact','--ignored','--nocapture','--test-threads=1'],env=env,cwd=D/'lab/graphics',stdout=log,stderr=subprocess.STDOUT)
    assert r.returncode==0 and '1 passed' in (dst/'log').read_text(),str(dst)
    assert {int(l.split(',')[0]) for l in (dst/'raw.csv').read_text().splitlines()[1:]}==set(map(int,ids.split(',')))
    (dst/'ok').write_text(str(time.time()))
    print('done',spec,flush=True)
if __name__=='__main__':
    bad=[]
    with (ROOT/'serial.lock').open('a') as lock:
        for spec in sys.argv[1:]:
            fcntl.flock(lock,fcntl.LOCK_EX)
            try:run(spec)
            except Exception as e: bad.append(spec);print('FAIL',spec,repr(e),flush=True)
            finally:fcntl.flock(lock,fcntl.LOCK_UN)
    if bad:sys.exit(str(bad))
