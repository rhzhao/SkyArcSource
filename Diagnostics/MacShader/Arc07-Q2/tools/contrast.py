"""Within each independent same-build pass, compute contributions in the original time units.
The difference of two gains is relative to each arm's own flanking F pair.
Never compare unlike binaries as a causal effect. This is descriptive, not an interval."""
from stats import *
from collections import defaultdict
def run(name,series,comps):
 blocks=[batch(x) for x in series];assert all(blocks)
 assert len({x['exe_sha'] for b in blocks for x in b})==1
 assert len({x['period'] for b in blocks for x in b})==1
 assert all(not x['seq'] and not x['read'] for b in blocks for x in b)
 assert all(q['poses']==blocks[0][0]['poses'] for b in blocks for q in b)
 rr=[];refnoise=defaultdict(list)
 for sr,b in zip(series,blocks):
  raw=pair(sr,b);by=defaultdict(dict)
  for d in raw:
   if d['tag']=='FF':
    refnoise[sr,d['run']].append(d); continue
   if not any(d['tag'] in c for c in comps):continue
   assert d['serial'] not in by[d['tag']]
   by[d['tag']][d['serial']]=d
  for a,c in comps:
   assert c in by and a in by and by[a].keys()==by[c].keys(), (sr,a,c)
   for zone in ['all','old','lake','east','rest','empty']:
    ids=[i for i in by[a] if zone=='all' or zone==window(i)]
    if not ids:continue
    # u is comparison arm; v is experimental arm
    u=[by[a][i] for i in ids];v=[by[c][i] for i in ids]
    mag=lambda z,tag:st.mean(x[tag] for x in z)
    same=(u[0]['before'],u[0]['after'])==(v[0]['before'],v[0]['after'])
    gain=[m['gain']-k['gain'] for k,m in zip(u,v)]
    out=dict(series=sr,comparison=c+'-'+a,zone=zone,n=len(ids),reference=a,arm=c,
      same_F_bracket=int(same),ctrl=mag(u,'alt'),trial=mag(v,'alt'),ms_gain_raw=mag(u,'alt')-mag(v,'alt'),
      ms_gain_adjusted=st.mean(gain),ms_gain_median=st.median(gain),n_faster=sum(g>0 for g in gain),
      deltaF=mag(u,'ref')-mag(v,'ref'),ctrl_drift=abs(mag(u,'a')-mag(u,'b')),trial_drift=abs(mag(v,'a')-mag(v,'b')))
    rr.append(out)
 outcsv(A/(name+'-contrast.csv'),rr)
 for a,c in comps:
  for k in ['all','old','east']:
   t=[d for d in rr if d['zone']==k and d['comparison']==c+'-'+a]
   if not t:continue
   print(k,c+' vs '+a,*[round(d['ms_gain_adjusted'],3) for d in t])
if __name__=='__main__':
 name=sys.argv[1];run(name,sys.argv[2].split(','),[x.split(':') for x in sys.argv[3:]])
