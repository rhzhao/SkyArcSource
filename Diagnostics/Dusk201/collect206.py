import os,csv,statistics as st,sys
from pathlib import Path
d=Path(os.environ['D'])/'phone206'
def rows(name):
 return list(csv.DictReader((d/name).open()))
def out(name,z):
 with (d/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=z[0].keys());w.writeheader();w.writerows(z)
s=rows('slots.csv')
a=rows('pairs.csv')
assert set(r['build'] for r in s)=={'206'}
assert set(r['group'] for r in a)==set((d/'valid.txt').read_text().strip())
z=[]
for i in ('20','21','core'):
 q=[p for p in a if p['id']==i and p['valid']=='1']
 c=[p for p in q if p['sequence']=='0000']
 noise=max(abs(float(p['gain'])) for p in c)
 m=[p for p in q if p['sequence'] in ('0330','3003')]
 print(i,'valid groups',''.join(p['group'] for p in m),'controls',''.join(p['group'] for p in c))
 if not m:continue
 def med(k):return st.median(float(p[k]) for p in m)
 def fps(k):return st.median(1000/float(p[k]) for p in m)
 def obs(p,arm,k):
  vals=[float(r[k]) for r in s if r['id']==i and r['label'][0]==p['group'] and r['arm']==arm]
  assert len(vals)==2
  return st.mean(vals)
 def per(arm,k):return st.median(obs(p,arm,k) for p in m)
 approved=len(c)>=3 and len(m)>=3 and len({r['sequence'] for r in m})==2 and med('gain')>noise and (med('gain')>=.5 or med('pct')>=3)
 row=dict(id=i,n=len(m),groups=''.join(p['group'] for p in m),aa=len(c),aa_peak=noise,passes=int(approved),fpsA=fps('base_ms'),fpsB=fps('alt_ms'),paired_fps_gain=st.median(100*(float(p['base_ms'])/float(p['alt_ms'])-1) for p in m),ms_gain=med('gain'),pct_time=med('pct'),p95_gain=med('p95_gain'),low_gain=med('worst_gain'),redrawA=per('0','redraw'),redrawB=per('3','redraw'),p95A=per('0','p95'),p95B=per('3','p95'))
 row={k:round(v,3) if isinstance(v,float) else v for k,v in row.items()}
 z.append(row);print(' '.join(str(v) for v in row.values()))
out('paired.csv',z)
print('blocks',len(a)//3,'launches',len(s)//3,'measured frames',sum(int(r['frames']) for r in s if r['id']=='core'),'maxMiB',max(float(r['peak_mib']) for r in s))
