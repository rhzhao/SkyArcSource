"""Offline 217 module screening, rejects within-process pseudoreplication.
Gains are reference minus experiment. A first-pass signal never releases a shader.
"""
from package_217 import D,K,R,save_csv,digest
from stock_score import load
from statistics import mean,median
from collections import defaultdict
from pathlib import Path
import csv,json,sys
base=D/'stock'
def delta(path):
 with path.open() as f:return list(csv.DictReader(f))
def survey(out):
 procs=[]; images=[];blocks=[];summary=[]
 valid=defaultdict(lambda:defaultdict(list))
 for f in sorted((base/'run').glob('*/ok')):
  p=f.parent
  name=p.name.split('-')[0]
  if 'gate' in p.name or 'grid' in p.name:continue
  if (p/'diff.csv').is_file() and '-time-' not in p.name:
   rows=delta(p/'diff.csv')
   if rows:
    for pair in sorted(set(r['pair'] for r in rows)):
     same=[r for r in rows if r['pair']==pair];mx=max(same,key=lambda r:int(r['peak']))
     images.append(dict(run=p.name,pair=pair,n=len(same),changed=sum(int(r['n']) for r in same),gt8=sum(int(r['gt8']) for r in same),peak=int(mx['peak']),peak_id=mx['id'],peak_t_ms=mx['ms'],sha=digest(p/'diff.csv')))
  if '-time-' not in p.name or 'XvsX' not in name:continue
  l,r=name.split('XvsX')
  if l==r=='BB':order='control';test=l;sign=1
  elif l=='BB' and r.startswith('Mix'):order='F';test=r;sign=1
  elif r=='BB' and l.startswith('Mix'):order='R';test=l;sign=-1
  elif l=='MixG1split' and r=='MixG1reuse':order='F';test='reuse_minus_split';sign=1
  elif l=='MixG1reuse' and r=='MixG1split':order='R';test='reuse_minus_split';sign=-1
  else:continue
  spec=json.loads((p/'inputs.json').read_text())
  if spec['binary']!='10d0bdcc262f82c99ae29f86840a1d530f8e56be766ad0ed888a016a685d2fa8':continue
  for arm,libs in [(l,spec['control']),(r,spec['sources'])]:
   root=base/'proof'/('M03stable' if arm=='BB' else arm)
   assert len(libs)==7 and all(digest(root/k)==v for k,v in libs.items()),p
  assert spec['left_sea']==spec['right_sea']==1
  src,ids,cases=load(p/'raw.csv',l,r,False)
  assert len(ids)==len(cases)
  for head,parts,reps in cases:
   blocks.extend(parts)
   for h in sorted(set(b['heat'] for b in parts)):
    incl=[b for b in parts if b['valid'] and b['heat']==h]
    annual=[median(float(b['gain'])*sign for b in incl if b['order']==o) for o in ['ABBA','BAAB'] if any(b['order']==o for b in incl)]
    ordered=lambda key:mean([median(float(b[key]) for b in incl if b['order']==o) for o in ['ABBA','BAAB'] if any(b['order']==o for b in incl)])
    eligible=len(annual)==2 and len(incl)>=3 and h in ('0','1')
    entry=dict(process=p.name,role=order,candidate=test,id=head['id'],ms=head['ms'],lib=head['lib'],quality=head['quality'],heat=h,kept=len(incl),count=len(parts),both_orders=int(len(annual)==2),eligible=int(eligible),ref_ms=ordered('a' if sign==1 else 'b') if annual else '',gain_ms=mean(annual) if annual else '',worst_abs=max((abs(float(b['gain'])) for b in incl),default=''),digest=src['raw_sha'])
    procs.append(entry)
    key=tuple(entry[x] for x in ['id','ms','lib','quality','heat'])
    if eligible:valid[key][test].append(entry)
 for key,cases in sorted(valid.items()):
  null=cases.get('BB',[])
  for name,vals in sorted(cases.items()):
   if name=='BB':continue
   f,r=([v['gain_ms'] for v in vals if v['role']==d] for d in ('F','R'))
   threshold=max(.5,.03*median(x['ref_ms'] for x in vals),max((x['worst_abs'] for x in null),default=0))
   status='insufficient'
   if name=='reuse_minus_split':status='structural_only'
   elif f and r and null:
    status='below_or_mixed' if min(median(f),median(r))<=threshold else 'repeat' if min(len(f),len(r),len(null))<2 else 'timing_only'
   summary.append(dict(id=key[0],ms=key[1],lib=key[2],quality=key[3],heat=key[4],candidate=name,F=len(f),R=len(r),BB=len(null),forward=median(f) if f else '',reverse=median(r) if r else '',threshold=threshold,status=status))
 out.mkdir(parents=True,exist_ok=False)
 for name,rows in [('Photos',images),('Processes',procs),('Summary',summary)]:
  save_csv(out/(name+'.csv'),rows)
 print(len(images),'photo groups',len(blocks),'blocks',len(procs),'process cells',len(summary),'eligible cells')
 for v in summary:
  if v['status'] in ['repeat','timing_only']: print(v)
if __name__=='__main__':survey(D/'stock'/'modules'/sys.argv[1])
