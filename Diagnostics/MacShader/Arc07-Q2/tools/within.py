"""Matched direction controls: compare per-run savings not absolute times across binaries.
Identity within same batch and before/after F pair are verified by upstream tools."""
import csv, sys, statistics as st
from pathlib import Path
A=Path(__file__).resolve().parents[1]/'analysis'
def read(n):
 with (A/n).open() as f:return list(csv.DictReader(f))
def write(n,rr):
 assert rr
 with (A/n).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
def contrast(prefix,comparisons):
 seq=prefix.startswith(('seq','rep'))
 data=read(prefix+('-paired.csv' if seq else '-stats.csv'))
 key='gpu_saved' if seq else 'gain'; drift='gpu_drift' if seq else 'bracket_drift'
 zones=sorted({x['zone'] for x in data})
 def by(t,z):
  return [x for x in data if x['tag']==t and x['zone']==z]
 rr=[]
 for k in comparisons:
  pre,t=k.split(':')
  for z in zones:
   u,v,noise=by(pre,z),by(t,z),by('FF',z)
   if not v and not u:continue
   assert len(v)==len(u)==2 and noise,(prefix,t,z,len(u),len(v))
   assert [a['n'] for a in u]==[a['n'] for a in v]
   assert [a['series'] for a in u]==[a['series'] for a in v]
   assert [a['direction'] for a in u]==[a['direction'] for a in v]==['up','down'],(prefix,t,z)
   def col(tab,k):return [float(x[k]) for x in tab]
   def diff(k):return [round(float(b[k])-float(a[k]),6) for a,b in zip(u,v)]
   ff=max(abs(j) for j in col(noise,key))
   limit=max([0.1,ff]+col(u+v,drift))
   adj=diff(key); raw=[-x for x in diff('gpu' if seq else 'candidate')]
   item=dict(batch=prefix,zone=z,control=pre,candidate=t,n=int(u[0]['n']),control_runs=' '.join(a['run'] for a in u),candidate_runs=' '.join(a['run'] for a in v),net_gain=round(st.mean(adj),6),gain1=adj[0],gain2=adj[1],cut=limit,ff=ff,pass_positive=int(min(adj)>limit and int(u[0]['n'])>1),pass_negative=int(max(adj)<-limit and int(u[0]['n'])>1),raw_gain=round(st.mean(raw),6),cpu_gain=round(st.mean(diff('cpu_saved' if seq else 'cpu_gain')),6))
   if seq:
    for q in ['p95','p99','alloc']:item[q+'_saved']=round(st.mean(diff(q+'_saved')),6)
   item['abs_cut']=max([limit]+col(u+v+noise,'pair_abs'))
   item['above_abs']=int(item['pass_positive'] and min(adj)>item['abs_cut'])
   for metric in ('p95','p99'):
    keytail=metric+'_saved' if seq else 'rep_'+metric+'_gain'
    delta=diff(keytail)
    item[metric+'_net1'],item[metric+'_net2']=delta
    item[metric+'_avg']=round(st.mean(delta),6)
   rr.append(item)
   if z=='all':print(prefix,k,adj,'cut',limit,'+',item['pass_positive'],'-',item['pass_negative'])
 write(prefix+'-within.csv',rr)
if __name__=='__main__': contrast(sys.argv[1],sys.argv[2:])
