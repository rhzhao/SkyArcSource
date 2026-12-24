"""Locked orders. The classification and query-replay programs are diagnostic only.
They leave the original render intact and do not affect measured FPS."""
from pathlib import Path
import sys,os,json,math,time,csv,subprocess,re
K=Path(os.environ['K']);sys.path.insert(0,str(K))
if __name__=='__main__':
 from DUO218.priority import preflight
 preflight()
from data31 import *
from nora import trial
def check(p,kind,w,h,desktop):
 meta=json.loads((p/'run.json').read_text());log=(p/'log').read_text()
 assert (p/'ok').is_file()
 assert ('8772752 triangles' if desktop else '5038538 triangles')in log
 assert not ('bypass' in log or 'MISJUDGE' in log)
 s=meta['options']
 assert (s.get('MAC_FULL')=='1')==desktop and s['G02_BOUNDS']=='1'
 m=re.search(r'G02 bounds (\d+) bytes (\S+) n=(\d+)',log);assert m and int(m[1])>10000
 obs=kind.startswith(('phase','audit','survey','repeat'))
 if not obs:
  if kind!='mrt':assert len(read(p/'cost02.csv'))==690
  return
 rows=read(p/'class.csv')
 assert all(int(r['false_empty'])==0 for r in rows)
 t=[r for r in rows if r['group']=='0'];assert len(t)==690 and [int(r['frame']) for r in t]==list(range(-60,630))
 for x in t:
  y={k:int(v)for k,v in x.items()if k not in ('group','mode')}
  if kind.startswith('phase'):
   assert y['eligible']==2*math.ceil(w/8)*math.ceil(h/8)
   assert y['city']<=32*y['opaque'] and y['city']>=y['weight']
  else:
   assert y['invalid']==y['id_error']==y['d_error']==y['distinct']==0
   if kind.startswith('auditclass'):
    assert y['eligible']==y['compared']==sum(y[k]for k in ('building','miss','aircraft','hill'))
    assert y['proved']*int(kind[-1])**2==y['city']<=y['examples']
    assert y['with_target']+y['proved']==y['complete']
 if kind.startswith('auditclass'):assert sum(int(r['compared'])for r in t)>500000
def go():
 assert os.environ.get('EXCLUSIVE217')=='1'
 p,q,fam,pref=sys.argv[1:5];desktop=fam=='mac';assert fam in ('mac','restricted')
 os.environ.update(EXE=os.environ.get('G02_APP','glassDesk1'),G02_BOUNDS='1',G02_SRC=str(D/'kernels/desk1/all.metal'))
 if desktop:os.environ['MAC_FULL']='1'
 if q=='1':os.environ['DIAG_SPATIAL']='1'
 for j,kind in enumerate(sys.argv[5:]):
  assert re.fullmatch('(auditclass|audit|repeat|organize|prove|empty|direct|phase|survey)[48]|mrt',kind)
  assert 'Hybrid'not in kind and not (D/'STOP_G02_AUDIT').exists()
  os.environ.update(G02_MODE=kind)
  if kind.startswith(('phase','audit','survey','repeat')):os.environ.pop('G02_TIMER',None)
  else:os.environ['G02_TIMER']='1'
  tag=f'{fam}{pref}_{j+1}_{kind}'; spec=f'Capture02:{p}:{q}:time:{tag}';dest=D/'nora'/spec.replace(':','-')
  if not (dest/'ok').is_file():
   try:trial(spec)
   except BaseException:
    if dest.is_dir() and (dest/'log').exists() and 'unexpected rejected hit'in (dest/'log').read_text():(D/'STOP_G02_AUDIT').touch()
    raise
  check(dest,kind,*((1536,1081)if q=='1'else(2853,2007)),desktop)
  (dest/'audited31.json').write_text(json.dumps(dict(source=digest(Path(os.environ['G02_SRC'])),mode=kind,app=digest(ROOT/os.environ['EXE']),csv=digest(dest/'class.csv'))))
if __name__=='__main__':go()
