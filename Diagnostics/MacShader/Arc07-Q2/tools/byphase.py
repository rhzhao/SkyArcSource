"""Secondary views of uniform 30 Hz camera poses. Not displayed framerate, not a tail of the renderer.
Apply unchanged to every bracket, maintaining the original order, including poses 601–610."""
import collections, csv, math, statistics as st, sys
from pathlib import Path
B=Path(__file__).resolve().parents[1]/'analysis'
def read(s):
 with (B/s).open() as f:return list(csv.DictReader(f))
def emit(s,rr):
 assert rr
 with (B/s).open('w',newline='')as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
def average(x):return st.fmean(x)
def phase(s):
 raw=read(s+'-continuous.csv')
 ordered=collections.defaultdict(list)
 for t in raw:ordered[t['run']].append(t)
 k={}
 for name,q in ordered.items():
  assert [int(t['serial']) for t in q]==list(range(211,611))
  assert all(int(t['heat'])==int(t['heat_before'])==0 and abs(float(t['t'])-(int(t['serial'])-61)/30)<0.00001 for t in q)
  vals=[float(t['gpu_ms'])for t in q]
  assert all(math.isfinite(v) and v>0 for v in vals)
  sums=[sum(vals[i:i+30])/30 for i in range(371)]
  start=sums.index(max(sums))
  k[name]=(q,vals,dict(all=average(vals),first6=average(vals[:6]),next9=average(vals[6:15]),skip15=average(vals[15:]),skip30=average(vals[30:]),skip60=average(vals[60:]),slow30=max(sums)),start+211,sums)
 report=[];profiles=[]
 for item in read(s+'-paired.csv'):
  if item['zone']!='all' or item['tag']=='drift':continue
  a=k[item['left']];b=k[item['right']];c=k[item['run']]
  assert all([t['upload'] for t in a[0]]==[t['upload']for t in r[0]] and [t['charge']for t in a[0]]==[t['charge']for t in r[0]] for r in [b,c])
  def ref(i,j):return i if item['tag']=='FF' else (i+j)/2
  w={u:item[u]for u in ['series','tag','direction','period','run','left','right']}
  w.update(slow_start_L=a[3],slow_start_R=b[3],slow_start_run=c[3])
  for m in c[2]:
   base=ref(a[2][m],b[2][m])
   w[m+'_ref']=round(base,6);w[m+'_ms']=round(c[2][m],6)
   w[m+'_gain']=round(base-c[2][m],6);w[m+'_drift']=round(abs(a[2][m]-b[2][m]),6)
  assert abs(w['all_gain']-float(item['gpu_saved']))<0.000002,(s,item['run'])
  report.append(w)
  if item['tag']=='FF':continue
  for off,v in enumerate(c[1]):
   f=ref(a[1][off],b[1][off])
   profiles.append(dict(series=s,tag=item['tag'],direction=item['direction'],period=item['period'],run=item['run'],serial=off+211,time=a[0][off]['t'],ref=round(f,6),gpu_ms=v,gain=round(f-v,6),delta_FF=round(abs(a[1][off]-b[1][off]),6),roll30_ending=round(ref(a[4][off-29],b[4][off-29])-c[4][off-29],6) if off>=29 else ''))
 assert len(profiles)==400*(len(report)-2)
 return report,profiles
if __name__=='__main__':
 allrows=[];long=[]
 for s in sys.argv[1:]:
  a,b=phase(s);allrows+=a;long+=b
 emit('phase-checks.csv',allrows);emit('camera-trace.csv',long)
 print(len(allrows),'full arcs including adjacent F controls,',len(long),'individual matched camera poses')
