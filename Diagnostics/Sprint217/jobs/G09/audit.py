from pathlib import Path
import csv,statistics as st
D=Path(__file__).resolve().parents[2]
P=D/'phone216'
Q=D/'run/Checked-stages-2-base'
def read(f):return list(csv.DictReader(f.open()))
def save(f,rows):
 with open(f+'.csv','w') as out:
  w=csv.DictWriter(out,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def sel(rows,i):return [r for r in rows if r['id']==i]
def vals(rows,k):return [float(r[k]) for r in rows]
def med(v):return round(st.median(v),4) if v else None
def levels(rows,k):return '/'.join(sorted({r[k] for r in rows}))
def gpu(r):return 1000*(float(r['gpu_end_s'])-float(r['gpu_start_s']))
def phone(f):
 rows=read(f)
 for r in rows:
  assert [r[k] for k in 'quality rt fx w h out_w out_h weather low_power interrupted status'.split()]=='1 1 1 1536 1081 2853 2007 0 0 0 4'.split()
 return rows
ids='27 20 21 28 13 06 07 14 09 10 23 24'.split()
raw=read(Q/'raw.csv')
ps=sum([read(f) for f in sorted(P.glob('stages-*/data/stages.csv'))],[])
pf=sum([phone(f) for f in sorted(P.glob('stages-*/data/flight.csv'))],[])
qs=read(Q/'stages.csv')
stages=[]
for i in ids:
 a=sel(raw,i)
 assert len(a)==16 and levels(a,'lib')=='hardware' and levels(a,'quality')=='2'
 p=sel(pf,i)[1:]
 assert len(p)==8 and all(float(r['t'])*1000==float(a[0]['ms']) for r in p)
 for kind,flight,stg,h in [('phone',p,sel(ps,i),'thermal')]+[(arm,[r for r in a if r['arm']==arm],[r for r in sel(qs,i) if a[int(r['repeat'])-int(a[0]['serial'])]['arm']==arm],'heat') for arm in 'AB']:
  def stage(label,k='f_ms'):return vals([r for r in stg if r['stage']==label],k)
  mf=stage('Survey and flight')
  assert len(mf)==8
  g=[gpu(r) for r in flight] if kind=='phone' else vals(flight,'gpu_ms')
  stages.append(dict(id=i,t=p[0]['t'],arm=kind,heat=levels(flight,h),gpu=med(g),mainV=med(stage('Survey and flight','v_ms')),mainF=med(mf),mirrorF=med(stage('Planar reflection')),condF=med(stage('Condensation')),minF=min(mf),maxF=max(mf),first4F=med(mf[:4]),last4F=med(mf[4:]),driftPct=round((st.median(mf[4:])/st.median(mf[:4])-1)*100,2)))
save('fixed',stages)
save('thresholds',[{k:r[k] for k in 'id job n heat ABBA BAAB aa_max threshold paired_ms timing review'.split()} for r in read(D/'cal2/timing.csv') if r['id'] in ids])
routes=[]
for f in sorted(P.glob('timing-*/data/results.csv')):
 ff=phone(f.parent/'flight.csv')
 for r in read(f):
  i=r['id']
  if i not in ids:continue
  a=[u for u in sel(ff,i) if float(u['t'])>=0]
  assert len(a)==int(r['frames'])
  o=[1000*(float(u['gpu_end_s'])-float(v['gpu_start_s'])) for u,v in zip(a,a[1:])]
  seg=[u for u in a if 7.8<=float(u['t'])<9.1]
  routes.append(dict(run=f.parents[1].name.split('-')[3],id=i,heat=levels(a,'thermal'),n=len(a),overlaps=sum(x>0 for x in o),medOverlap=med(o),gpuWall=med([gpu(u) for u in a]),fps=r['fps'],worst=r['worst_1s'],p95=r['p95'],p99=r['p99'],nearMachN=len(seg),nearMachGpu=med([gpu(u) for u in seg]),nearMachStreaming=sum(int(u['streaming']) for u in seg)))
save('flight',routes)
