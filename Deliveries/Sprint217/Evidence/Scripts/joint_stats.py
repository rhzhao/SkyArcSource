"""Same-pose factorial diagnostic. Keep overlap, directions and fixed windows separate."""
from run import ROOT,D,digest
import json, csv, os, sys, statistics as st
from collections import defaultdict
from pathlib import Path
assert D==ROOT/'stock'
specs={'dup':['B','MixG1split','MixG1reuse','MixG1reuse','MixG1split','B'],
       'joint':['B','MixCutG','MixCutGL','MixCutL','MixCutL','MixCutGL','MixCutG','B'],
       't12':['B','MixT12','MixT12','B'],
       'g3':['B','MixFGLlazy','MixMAsky','B','B','MixMAsky','MixFGLlazy','B']}
specs['fact']=specs['joint']
ranges=[('whole',0,630),('01',0,207),('02',207,347),('03',347,467),('04',467,630),
        ('port',185,215),('dome',258,288),('oldPeak',260,290),('shore',348,378),('center',394,424),
        ('lake',429,459),('bank',459,489),('E085',489,519),('exit',534,564),('end',585,615)]
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def save(f,rows):
 with f.open('x',newline='') as out:
  writer=csv.DictWriter(out,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
def run(tag):
 canonical=None
 root=D/'coupling'/tag
 values=[]
 rows=[]
 for slot,key in enumerate(specs[tag]):
  path=D/'nora'/f'{key}-1-1-stages-{tag}{slot}'
  assert (path/'ok').exists(),path
  info=json.loads((path/'run.json').read_text())
  base=D/'proof'/('M03stable' if key=='B' else key)
  assert info['aircraft']=='Arc07' and len(info['libs'])==7 and all(digest(base/n)==h for n,h in info['libs'].items())
  raw,stages,stream=[read(path/(name+'.csv')) for name in ('raw','stages','stream')]
  assert [int(x['frame']) for x in raw]==list(range(-60,630))
  assert len(stream)==690 and all(r['period']=='1' and r['lib']=='clear_dusk' and r['quality']=='1' for r in raw)
  seq=(info['route'],info['exe'],[tuple(r[k] for k in 'frame id x y z cx cy cz agl speed gear proof quality lib'.split()) for r in raw])
  if canonical is None:canonical=seq
  assert canonical==seq
  sv={int(r['repeat']):r for r in stages if r['stage']=='Survey and flight'}
  assert len(sv)==690
  vals=[]
  for rawrow,tile in zip(raw,stream):
   serial=int(rawrow['serial'])
   assert serial==int(tile['seq'])+1==int(rawrow['frame'])+61
   if serial<=60:continue
   fs=sv[serial]
   assert fs['id']==rawrow['id']
   row=dict(slot=slot,key=key,frame=serial-61,heat=int(rawrow['heat']),skip=int(rawrow['skip']),mirror=int(rawrow['planar']),gpu_ms=float(rawrow['gpu_ms']),fv_ms=float(fs['v_ms']),main_ms=float(fs['f_ms']),uploads=int(tile['uploads']),pending=int(tile['pending']),resident=int(tile['active']),charged=int(tile['charged_bytes']),upload_bytes=int(tile['upload_charged_bytes']),proof=int(rawrow['proof']))
   vals.append(row);rows.append(row)
  values.append(vals)
 def matched(j):
  pack=[v[j] for v in values]
  return all(not p['pending'] and not p['uploads'] and p['heat'] in [0,1] for p in pack) and len(set((p['heat'],p['skip'],p['mirror'],p['resident'],p['charged']) for p in pack))==1
 out=[]
 valid=[matched(i) for i in range(630)]
 for name,start,stop in ranges:
  for filt in ('all','matched'):
   ids=[j for j in range(start,stop) if filt=='all' or valid[j]]
   if not ids:continue
   for metric in ['main_ms','gpu_ms','fv_ms']:
    for agg in ['median','mean']:
     avg=st.median if agg=='median' else st.mean
     sets=[[v[j][metric] for j in ids] for v in values]
     d=dict(tag=tag,window=name,filter=filt,start=start,end=stop-1,n=len(ids),metric=metric,agg=agg,
      thermal='/'.join(''.join(map(str,sorted({v[j]['heat'] for j in ids}))) for v in values),
      **{f's{s}':round(avg(v),6) for s,v in enumerate(sets)})
     def x(a,b,c=None,e=None):
      return avg(sets[a][i]-sets[b][i]+(0 if c is None else sets[c][i]-sets[e][i]) for i in range(len(ids)))
     d['repeat']=round(x(0,len(sets)-1),6)
     if tag in ('joint','fact'):
      for direct,(a,g,z,l) in zip(['forward','reverse'],[(0,1,2,3),(7,6,5,4)]):
       for k,v in [('glass',x(a,g)),('lake',x(a,l)),('glass_when_lake_off',x(l,z)),('lake_when_glass_off',x(g,z)),('both',x(a,z)),('interaction',x(a,g,z,l))]:
        d[direct+'_'+k]=round(v,6)
     elif tag=='dup':
      for direct,(a,g,b) in zip(('forward','reverse'),[(0,1,2),(5,4,3)]):
       for k,v in [('split',x(a,g)),('reuse',x(a,b)),('net',x(g,b))]:
        d[direct+'_'+k]=round(v,6)
     elif tag=='g3':
      for key,slots in [('lazy',[(0,1),(3,1),(4,6),(7,6)]),('sky',[(0,2),(3,2),(4,5),(7,5)])]:
       for a,b in slots:d[f'{key}_{a}_{b}']=round(x(a,b),6)
     else:
      d['forward']=round(x(0,1),6);d['reverse']=round(x(3,2),6);d['control']=round(x(1,2),6)
     out.append(d)
 root.mkdir(parents=True)
 save(root/'frames.csv',rows);save(root/'windows.csv',out)
 print(root,len(rows),'rows',sum(valid),'matched')
for tag in sys.argv[1:]:run(tag)
