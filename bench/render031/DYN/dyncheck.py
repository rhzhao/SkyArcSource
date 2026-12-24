"""Reconcile reference, proof, hardware, shader switch and RT image pairs for each revision."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,sys,json,os
D=Path(os.environ['D'])
for label in sys.argv[1:]:
 d=D/'jobs/DYN/out'/label
 read=lambda n:list(csv.DictReader((d/n).open()))
 f=(D/'jobs/DYN'/(label+'.log')).read_text()
 frames=read('frames.csv');shots=read('pairs.csv')
 scenes=read('scenes.csv')
 cert='audit'in label
 active={}
 got=Counter()
 audit=defaultdict(Counter)
 for x in f.splitlines():
  if 'SS07 snapshot 'in x:
   k,case,stamp,grid,ready=x.split('SS07 snapshot ')[1].split()
   assert k not in active
   ref=next(a for a in scenes if a['scene']==k)
   assert ref['stamp']==stamp and (ready=='true')==(grid!='-')
   active[k]=stamp,grid
  elif 'SS07 slot 'in x:
   n,slot,sel=x.split('SS07 slot ')[1].split()
   assert n==k
  elif 'SS07 extra 'in x:slot='extra'
  elif 'SS07 frame 'in x:
   idx,lib,*vals=x.split('SS07 frame ')[1].split()
   a,b,c,x1,y1,occ,out,fade=map(int,vals)
   assert x1+y1==0 and b+occ<=a and c<=occ
   if slot=='extra':continue
   assert int(idx)==got[k,slot]
   assert lib==('hardware' if label.startswith('q2') else ('daylight'if int(idx)in [1,6,8] else'clear_dusk')),(k,idx,lib)
   got[k,slot]+=1
   if sel=='true'and cert and grid!='-':audit[k].update(total=a,lit=b,dark=c,all_dark=occ,outside=out,fade=fade)
   else:assert sum(map(int,vals))==0
 assert set(active)==set('ABCDE')|{'S0','A2','B2'}
 for k,(stamp,grid) in active.items():
  assert all(got[k,str(s)]==12 for s in range(4))
  if cert and grid!='-':assert min(audit[k][x]for x in ['total','lit','dark'])>0
  assert sum(x['check']==k+':cross' for x in shots)==12
 for k,j in [('A','A2'),('A','S0'),('B','B2')]:
  if '-'not in [active[k][1],active[j][1]]:assert active[k]==active[j]
 for k in 'BCDE':
  assert active[k][0]!=active['A'][0]
  if active[k][1]!='-':assert active[k][1]!=active['A'][1],(k,'stale grid?')
 m=[v for v in shots if v['expect']=='equal'and v['pass']!='true']
 info=dict(label=label,snapshot=active,audit=audit,comparisons=sum(v['expect']=='equal' for v in shots),mismatches=m,passed='1 passed'in f)
 print(label,info['comparisons'],len(m),dict(Counter(v['check'].split(':')[-1]for v in m)),info['passed'])
 (d/'readiness.json').write_text(json.dumps(info,indent=2))
