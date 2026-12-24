"""Records exact control equality separately from observing an edit.
A missing antagonist image never counts as a clean result."""
from data31 import *
from itertools import groupby
def parse(p):
 root=p.parent.parent; log=root/(p.name+'.log')
 if not log.exists():return [],[],[]
 text=log.read_text()
 if 'test result:'not in text or not (p/'failures.txt').exists() or not(p/'pairs.csv').is_file():return [],[],[]
 dims={a['kind']:(int(a['w']),int(a['h']))for a in read(p/'dims.csv')}
 b=read(p/'scenes.csv');frames=read(p/'frames.csv')
 scenes={a['scene']:a for a in b if a['stamp']!='-'}
 assert all(x['stamp']==scenes[x['scene']]['stamp'] for x in frames)
 runs=read(p/'pairs.csv')
 q=2 if dims['color'][0]==2853 else 1
 meta=dict(run=p.name,quality=q,raster=int('raster'in p.name),scenes=len(scenes),images=len(frames),test_pass=int('1 passed' in text),path=str(p))
 for x in ['A','B','C','D','E','A2','B2','S0']:
  if x in scenes:meta['sig_'+x]=scenes[x]['stamp']
 if 'A'in scenes:
  assert all(scenes[a]['stamp']==scenes[b]['stamp'] for a,b in [('A','S0'),('A','A2'),('B','B2')]if a in scenes and b in scenes and (b=='S0' or scenes[a]['case']==scenes[b]['case']))
  assert len({scenes[x]['stamp']for x in 'ABCDE'if x in scenes})==sum(x in scenes for x in 'ABCDE')
 def val(s):return 0 if s in ['','-']else int(s)
 y=[];z=[];ctrl=[r for r in runs if r['expect']=='equal']; changes=[r for r in runs if r['expect']=='differ'];i=0
 for r in ctrl:
  counts=[val(r[k]) for k in ('diff_px','mirror_px','district_px')]
  assert any(counts)==(r['pass']!='true'),(p,r)
  if r['pass']=='true':continue
  f=p/f'mismatch-{i:03}-A.bgra'
  y.append(dict(run=p.name,quality=q,index=i,**r,captured=int(f.is_file()),first_img=str(f)if f.is_file()else''))
  i+=1
 for r in changes:
  z.append(dict(run=p.name,quality=q,**r))
 edits=read(p/'ledger.csv')if(p/'ledger.csv').exists()else[]
 mem=[float(c['mib'])for c in scenes.values()if c.get('mib','-')!='-']
 meta.update(eq=len(ctrl),mismatch=len(y),captures=sum(r['captured'] for r in y),color_px=sum(val(r['diff_px'])for r in ctrl),mirror_px=sum(val(r['mirror_px'])for r in ctrl),district_px=sum(val(r['district_px'])for r in ctrl),different_checks=len(changes),different_seen=sum(r['pass']=='true'for r in changes),peak_allocation_mib=max(mem,default=None),entries=len(edits))
 return [meta],y,z
if __name__=='__main__':
 out=[[],[],[]]
 for f in sorted((D/'jobs/DYN/out').glob('*')):
  if f.is_dir():
   for d,x in zip(out,parse(f)):d.extend(x)
 for name,ls in zip(['instances','control','changed'],out):
  if ls:save('world-'+name+'.csv',ls)
 for x in out[0]:print(x['run'],x['scenes'],x['eq'],x['mismatch'],x['color_px'],x['mirror_px'],x['captures'])
