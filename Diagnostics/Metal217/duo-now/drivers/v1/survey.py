if __name__=='__main__':
    from DUO218.priority import preflight
    preflight()
"""217 fixed shots, full re-draw and reuse. Controls launch an independent process each time."""
from run import D,ROOT,T,digest
import os,sys,json,time,subprocess,csv,re
def library(k):
 return D/'proof'/dict(A='AA',B='M03stable',SEA='AA').get(k,k)
def trial(spec):
 x,y,q,mode,ids,tag=spec.split(':')
 assert all(re.fullmatch(r'\w+',i) for i in (x,y,q,mode,tag))
 ids=list(range(1,57)) if ids=='all' else [int(i) for i in ids.split(',')]
 assert q in ('1','2') and 1<=min(ids)<=max(ids)<=56 and mode in ('photo','weather','motion','time','stages','landing','stream')
 out=D/'survey'/f'{x}-{y}-{q}-{mode}-{tag}'
 out.mkdir(parents=True)
 exe=ROOT/os.environ.get('EXE','repro')
 assert exe.is_file()
 env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','M211_','NORA_'))}
 env.update(SKYARC_MOBILE_BUDGET='1',M211_BASE=str(library(x)),M211_SRC=str(library(y)),M211_DST=str(out),M211_MODE=mode,M211_IDS=','.join(map(str,ids)),M211_QUALITY=q,M211_SEA=''.join('1' if k in ('SEA','B') else '0' for k in (x,y)),TMPDIR=str(T))
 if mode=='stages':env['SKYARC_STAGE_TIMES']='1'
 if mode=='motion':env['M217_HALF']='1'

 import options
 options.options(env,out)
 meta=dict(start=time.time(),spec=spec,ids=ids,exe=exe.name,sha256=digest(exe),profiles=['offscreen','Arc07','hardware-rt','desktop' if 'MAC_FULL' in env else 'mobile_budget'],libs={k:{p.name:digest(p) for p in sorted(library(k).glob('*.metal'))} for k in (x,y)},env={k:v for k,v in env.items() if k.startswith(('DYN_', 'MAC_FULL','OCC','DEPTH05','HILL08','SKYARC_','M211_','DIAG_', 'M217_', 'G02_','SS07'))})
 assert all(len(m)==7 for m in meta['libs'].values())
 (out/'run.json').write_text(json.dumps(meta,indent=2))
 print('survey',out,flush=True)
 with (out/'log').open('w') as f:
  subprocess.run([exe,'apple::review::flight_211','--ignored','--nocapture','--exact','--test-threads=1'],env=env,cwd=D/'template/graphics',stdout=f,stderr=subprocess.STDOUT,check=True)
 rows=list(csv.DictReader((out/'raw.csv').open()))
 assert set(int(r['id']) for r in rows)==set(ids) and set(r['quality'] for r in rows)=={q}
 assert 'MISJUDGE' not in (out/'log').read_text()
 options.require(env,out)
 (out/'ok').write_text(str(time.time()))
if __name__=='__main__':
 for s in sys.argv[1:]:trial(s)
