"""Paired Mac GPU times, with F baselines bracketing each treatment. No readback data here."""
from audit import *
def window(s):
 if s==610:return 'empty'
 if s<=348:return 'old'
 if s<=523:return 'lake'
 if s<=600:return 'east'
 return 'rest'
def pct(vals,p):
 v=sorted(vals)
 return v[math.ceil(len(v)*p)-1]
def prim(d):
 assert not d['read'] and not list(d['root'].rglob('*.bgra'))
 dt=collections.defaultdict(list)
 for x in d['formal']:
  assert x['role']=='time' and int(x['heat'])==int(x.get('heat_before',0))==0
  if not d['seq']:assert int(x['uploads'])==int(x['charged'])==0
  assert abs((float(x['gpu_end'])-float(x['gpu_start']))*1000-float(x['gpu_ms']))<0.00005
  dt[int(x['serial'])].append(x)
 d['time']={p:st.median(float(x['gpu_ms']) for x in q) for p,q in dt.items()}
 d['cpu']={p:st.median(float(x['cpu_ms']) for x in q) for p,q in dt.items()}
 d['starts']={p:sum(int(x['uploads']) for x in q) for p,q in dt.items()}
 d['durs']={p:st.mean(float(x['gpu_ms']) for x in q) for p,q in dt.items()}
def pair(name,b):
 for d in b:prim(d)
 refs=[d for d in b if d['tag'] in ('F','XF')]
 assert refs[0]==b[0] and refs[-1]==b[-1] and len(refs)>=2
 se=b[0]['seq']
 packs=[]
 for before,after in zip(refs,refs[1:]):
  for cand in b[b.index(before)+1:b.index(after)+1]:
   noise=cand==after
   if noise and len(refs)>2 and b.index(after)-b.index(before)>1:continue
   packs.append((before,after,cand,noise))
 if not any(p[-1] for p in packs):
  packs.extend((x,y,y,True) for x,y in zip(refs,refs[1:]))
 rr=[]
 for u,v,t,noise in packs:
  for s in u['poses']:
   a=u['time'][s];b1=v['time'][s];m=t['time'][s]
   cpu= (u['cpu'][s] if noise else (u['cpu'][s]+v['cpu'][s])/2)-t['cpu'][s]
   base=a if noise else (a+b1)/2
   rr.append(dict(series=name,tag='FF' if noise else t['tag'],run=t['name'],serial=s,zone=window(s),before=u['name'],after=v['name'],a=a,b=b1,ref=base,alt=m,gain=base-m,spread=abs(a-b1),cpu_gain=cpu,uploads=t['starts'][s],seq=se,heat=max(x['peak_heat'] for x in [u,v,t])))
 return rr
def summary(name,rr,blocks):
 out=[]
 for run in dict.fromkeys(x['run'] for x in rr):
  pp=[r for r in rr if r['run']==run];t=pp[0]
  for key in ['all','old','lake','east','empty','rest']:
   row=[p for p in pp if key=='all' or p['zone']==key]
   if not row:continue
   vals=lambda k:[r[k] for r in row]
   avg=lambda k:st.mean(vals(k))
   fix=lambda x:round(x,5)
   out.append(dict(series=t['series'],run=run,tag=t['tag'],zone=key,n=len(row),F=fix(avg('ref')),candidate=fix(avg('alt')),gain=fix(avg('gain')),med_gain=fix(st.median(vals('gain'))),faster=sum(x>0 for x in vals('gain')),gain_pct=fix(100*avg('gain')/avg('ref')),maxF=fix(max(vals('ref'))),max=fix(max(vals('alt'))),bracket_drift=fix(abs(avg('a')-avg('b'))),pair_abs=fix(avg('spread')),cpu_gain=fix(avg('cpu_gain')),peak_heat=max(vals('heat')),upload=sum(vals('uploads'))))
 import fixed_recap
 fixed_recap.augment(out,rr,blocks)
 outcsv(A/(name+'-details.csv'),rr);outcsv(A/(name+'-stats.csv'),out)
 compact=[]
 for tag in dict.fromkeys(r['tag'] for r in out):
  for key in ['all','old','lake','east','empty','rest']:
   t=[r for r in out if r['zone']==key and r['tag']==tag]
   if not t:continue
   vals=lambda k:[r[k] for r in t]
   avg=lambda k:round(st.mean(vals(k)),5)
   ff=max([abs(r['gain']) for r in out if r['tag']=='FF' and r['zone']==key] or [0])
   cut=max(.1,ff,max(vals('bracket_drift')))
   passed=len(t)>=2 and min(vals('gain'))>cut and tag!='FF'
   compact.append(dict(tag=tag,zone=key,n_runs=len(t),poses=t[0]['n'],F=avg('F'),cand=avg('candidate'),gain=avg('gain'),percent=avg('gain_pct'),min_gain=min(vals('gain')),max_gain=max(vals('gain')),FF=ff,cut=cut,screen=int(passed),cpu_gain=avg('cpu_gain'),mean_abs_FF=avg('pair_abs')))
 fixed_recap.append(compact,out)
 outcsv(A/(name+'-summary.csv'),compact)
 for t in dict.fromkeys(r['tag'] for r in compact):
  ls=[r for r in compact if r['tag']==t];v=ls[0]
  print(t,*(str(round(x['gain'],3)) for x in ls), 'vs',v['cut'], ('+' if v['screen'] else '-'),v['min_gain'],v['max_gain'])
 return out
if __name__=='__main__':
 import fixed_recap
 blocks=[batch(n,1) for n in sys.argv[2:]]
 assert all(blocks)
 summary(sys.argv[1],[p for n,b in zip(sys.argv[2:],blocks) for p in pair(n,b)],blocks)
