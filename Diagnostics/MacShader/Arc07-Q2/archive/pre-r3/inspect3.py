"""Mac trial replay. Full manifest and independently derived page decisions."""
from audit import *
from pathlib import Path
import io,runpy,contextlib
host=runpy.run_path(str(M/'jobs/E1/r2/check.py'))
def evidence(ds,key):
 s=ds['env'];r=ds['root'];nm=ds['name'];compat=ds['binary']
 if 'MAC_MULTI' in s:
  mf=Path(s['MAC_MULTI'])
  assert sha(mf)==ds['manifest'] and mf.read_bytes()==(r/'multi-plan.tsv').read_bytes()
  for slot in host['load'](mf.read_text()):
   assert slot[3]==sha(slot[4])
 if 'MAC_LINEAGE' in s:
  mf=Path(s['MAC_LINEAGE'])
  assert sha(mf)==ds['lineage'] and sha(mf) in ds['log']
  for row in mf.read_text().splitlines()[1:]:
   p,base,dig,dusk,file=row.split('\t')
   assert int(p)==ds['period'] and sha(file)==dig
   assert dig in ds['log']
   assert base==ds['o'][0]['sha']
 assert sha(M/'archive'/compat)==ds['exe_sha']
 defer=s.get('MAC_DEFER','0')=='1'
 with contextlib.redirect_stdout(io.StringIO()) as c:host['run'](r)
 mm=rows(r/'multi.csv')
 census=collections.defaultdict(collections.Counter)
 compared={}
 hits=collections.Counter()
 alts={}; slotmix=collections.Counter()
 for x in mm:
  pg=int(x['page']);n=int(x['slot']);maskx=int(x['mask'],16);b=x['bound']=='1';uniform=x['uniform']=='1'
  assert uniform and maskx==key[pg]
  assert b==(not defer or int(x['draws'])>0)
  if 'MAC_MULTI' not in s:
   want=False
   if 'MAC_SOURCE' in s:
    a,t=int(s['MAC_ALLOW'],16),int(s['MAC_ANY'],16)
    if s['MAC_RULE']=='set':want=uniform and maskx>0 and maskx&~a==0 and (t==0 or bool(t&maskx))
    else:
     assert x['clean'] in ['1','0']
     want=x['clean']=='1'
     if pg not in compared:compared[pg]=int(want)
     assert int(want)==compared[pg]
   assert n==int(want)
   if want:assert x['digest']==s['MAC_DIGEST']
  if not n:assert x['name']=='F'
  assert n==alts.setdefault(pg,n)
  if x['role']=='warm':continue
  which=x['name'];hits[which]+=int(x['indices'])//3;slotmix[which]+=int(x['draws'])
  c=census[x['serial']]
  for h in ['bind_switch','draw_switch','bound']:c[h]+=int(x[h])
  c['draws']+=int(x['draws']);c['indices']+=int(x['indices'])
  if n:c['alt']+=int(x['indices'])
 if compared:
  assert len(compared)==22
  which='r1' if compat=='native03' else 'r2'
  rows0=rows(M/('jobs/B/'+which+'/route.csv'))
  assert set(compared)=={int(f['page']) for f in rows0}
  for f in rows0:assert compared[int(f['page'])]==int(f['fb' if which=='r1' else 'r2'])
 if ds['tag'] in ('a_R2C','a_R2N','a_R2W','a_R2P','a_R2K','a_R2E','a_R2D'):
  assert {p for p,n in alts.items() if n}=={5,7,8,9,13,14,15,16,17}
 frames=len(ds['formal'])
 avg=lambda n:round(sum(c[n] for c in census.values())/frames,4)
 return dict(run=nm,tag=ds['tag'],selected=' '.join(str(p) for p,n in alts.items() if n),slots=' '.join(f'{p}={v}' for p,v in alts.items() if v),binds=avg('bound'),switches=avg('bind_switch'),effective=avg('draw_switch'),draws=avg('draws'),triangles=round(avg('indices')/3,2),alt_percent=round(100*avg('alt')/avg('indices'),3),per_slot=json.dumps(hits,sort_keys=True),draws_slot=json.dumps(slotmix,sort_keys=True))
if __name__=='__main__':
 key={}
 for x in (M/'logs/q1b-01-F.log').read_text().splitlines():
  if x.startswith('MAC_PAGE,'):
   z=x.split(',');pg,k=int(z[1]),int(z[6],16)
   assert pg not in key or key[pg]==k
   key[pg]=k
 assert len(key)==22
 for name in sys.argv[1:]:
  data=batch(name,verify=1);assert data
  out=[]
  for d in data:out.append(evidence(d,key))
  outcsv(A/(name+'-pages.csv'),out)
  print(name,len(out),'ok')
