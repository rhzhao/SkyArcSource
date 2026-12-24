"""Descriptive paired evidence from the two orderings. No IID model, no re-ranking by subset."""
import collections as co,csv,statistics as st,math
from pathlib import Path
P=Path(__file__).resolve().parents[1]/'analysis'
def read(n):
 with (P/n).open()as f:return list(csv.DictReader(f))
def write(n,rows):
 with (P/n).open('w',newline='')as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
zones=dict(all=(211,610),old=(211,348),lake=(349,523),east=(524,600),tail=(601,610))
def one(name,roles):
 # Read the per-timestamp table once. Never group by runtime, FPS or drawn/not drawn.
 rr=co.defaultdict(dict)
 for l in read(name+'-continuous.csv'):
  v=int(l['serial']);assert v not in rr[l['run']] and int(l['heat'])==int(l['heat_before'])==0
  rr[l['run']][v]=float(l['gpu_ms'])
 assert all(list(g)==list(range(211,611)) for g in rr.values())
 pp=co.defaultdict(dict)
 for l in read(name+'-paired.csv'):
  if l['tag'] not in ('FF','drift') and l['zone']=='all':
   pp[l['tag']][l['direction']]=tuple(rr[l[k]] for k in ('left','run','right'))
 results=[];windows=[]
 summaries=read(name+'-rollup.csv')
 for tag,p in pp.items():
  assert list(p)==['up','down']
  for area,(i,j) in zones.items():
   rows=[a for a in summaries if (a['tag'],a['zone'])==(tag,area)]
   assert len(rows)==1
   q=rows[0]
   gain=[];worst=[];best=[]
   for v in range(i,j+1):
    tests=[(a[v],x[v],b[v])for a,x,b in p.values()]
    gain.append(st.mean((a+b)/2-x for a,x,b in tests))
    worst.append(min(min(a,b)-x for a,x,b in tests))
    best.append(max(max(a,b)-x for a,x,b in tests))
   assert abs(st.mean(gain)-float(q['gain']))<.00001
   detail=[]
   for start in range(i,j-28):
    # Anchor all four brackets to the same window; never align on relative hot spots.
    values=[st.mean(a[u]-x[u] for u in range(start,start+30)) for l,x,r in p.values()for a in [l,r]]
    detail.append(dict(first=start,last=start+29,avg_gain_ms=round(st.mean(values),6),smallest_vs_F=round(min(values),6),largest_vs_F=round(max(values),6),all_faster=int(min(values)>0),all_slower=int(max(values)<0)))
   base=dict(batch=name,period=int(name[-1]),tag=tag,role=roles[tag],area=area)
   windows.extend({**base,**t}for t in detail)
   results.append(dict(**base,n=len(gain),faster_vs_four=sum(x>0 for x in worst),slower_vs_four=sum(x<0 for x in best),median=round(st.median(gain),5),gain=q['gain'],mean_pass=q['screen'],abs_pass=q['abs_screen'],stable=q['stable'],rolling_n=len(detail),win_rolling=sum(r['all_faster']for r in detail),loss_rolling=sum(r['all_slower']for r in detail),worst_rolling=min((r['avg_gain_ms'] for r in detail),default=''),best_rolling=max((r['avg_gain_ms'] for r in detail),default=''),worst_first=min(detail,key=lambda v:v['avg_gain_ms'])['first']if detail else '',best_first=max(detail,key=lambda v:v['avg_gain_ms'])['first']if detail else ''))
 return results,windows
if __name__=='__main__':
 roles={r['tag']:r['role'] for r in read('fixed-roles.csv')}
 both=[one(f'seq{label}{day}',roles) for label in ['x','a','xi','b','c','d','wide','help'] for day in '01']+[one('rep'+k+t,roles)for k in ('a','x')for t in '01']
 for index,key in enumerate(['persistence.csv','rolling-same-window.csv']):
  out=[item for s in both for item in s[index]]
  assert out
  write(key,out);print(key,len(out))
