from align import *
import sys,statistics as st
from itertools import groupby
a=list(proc('metal-application-command-buffer-submissions'))
enc=list(proc('metal-application-encoders-list'));m={x['encoder-id']:x for x in enc}
groups=defaultdict(list)
for r in enc:groups[r['cmdbuffer-id']].append(r['encoder-id'])
g=list(proc('metal-gpu-intervals'))
assert len(m)==len(enc)==7116 and len(a)==831 and len(g)==14235
gpu=defaultdict(list)
pieces=defaultdict(list)
for r in g:
 if r['encoder-id'] not in m:continue
 y=m[r['encoder-id']]
 assert r['state']=='Active' and all(y[k]==r[k]for k in ['frame-number','cmdbuffer-id','process','gpu'])
 u=int(r['start']);v=u+int(r['duration'])
 gpu[y['cmdbuffer-id']].append((u,v))
 pieces[r['encoder-id'],r['channel-name']].append((u,v))
def union(ps):
 end=-1;t=0
 for u,v in sorted(ps):
  t+=max(0,v-max(u,end));end=max(v,end)
 return t
d={x['cmdbuffer-id']:int(x['timestamp']) for x in xml('metal-command-buffer-completed')}
f=read(S/'data/flight.csv')
def clk(key,select):
 x=np.array([ns(r[key])for r in f])
 y=np.array([select(gpu[r['cmdbuffer-id']])for r in a])
 z=np.array([np.median(np.abs(np.diff(x[i:i+len(a)]-y)))for i in range(len(f)-len(a)+1)])
 i,j=np.argsort(z)[:2]
 print(key,int(i),int(z[i]),int(j),int(z[j]))
 assert i==22 and z[i]<100 and z[j]>1000000
 return x[i:i+len(a)]-y
ss=clk('gpu_start_s',lambda p:min(x[0] for x in p))
ee=clk('gpu_end_s',lambda p:max(x[1] for x in p))
off=int(np.median(np.r_[ss,ee]))
print('origin ns',off,'resid start',max(abs(ss-off)),'end',np.percentile(abs(ee-off),[0,95,99,100]))
out=M/sys.argv[1];out.mkdir()
rr=[];pp=[];parts=[];pairs=[];seen=set()
for i,x in enumerate(a):
 cb=x['cmdbuffer-id'];assert cb not in seen;seen.add(cb)
 h=int(x['frame-number'])
 assert h==i+1 and int(x['num-encoders'])==len(groups[cb])
 serial=i+23;row=f[serial-1];t=float(row['t'])
 errors=[]
 if cb not in d:errors.append('trace-boundary')
 if max(abs(ss[i]-off),abs(ee[i]-off))>1000:errors.append('clock-skew')
 if len({m[y]['encoder-label']for y in groups[cb]})!=len(groups[cb]):errors.append('duplicate')
 if any(not pieces[j,k]for j in groups[cb]for k in ('Vertex','Fragment')):errors.append('incomplete')
 key=dict(frame=h,serial=serial,t=t,cmd=cb,eligible=not errors)
 per=dict(key,excluded='|'.join(errors),origin_ns=off,start_diff_ns=int(ss[i])-off,end_diff_ns=int(ee[i])-off,encoders=len(groups[cb]),gpu_ms=(ns(row['gpu_end_s'])-ns(row['gpu_start_s']))/1e6,union_ms=union(gpu[cb])/1e6)
 labels={}
 for j in groups[cb]:
  y=m[j];label=y['encoder-label']
  if label in ['Render Command 7','Render Command 8']:label='unlabeled'
  q=dict(key,enc=j,stage=label)
  z=[]
  for chan in ['Vertex','Fragment']:
   w=pieces[j,chan];total=union(w)
   q[chan.lower()+'_ms']=total/1e6
   q[chan.lower()+'_n']=len(w)
   labels[label+'.'+chan]=w
   for u,v in w:parts.append(dict(key,enc=j,stage=label,channel=chan,lo=u,hi=v))
   z.extend(w)
  q['union_ms']=union(z)/1e6
  q['cpu_encode_ms']=int(y['duration'])/1e6
  pp.append(q)
 for p,q in [('Survey and flight.Vertex','Planar reflection.Fragment'),('Survey and flight.Vertex','Survey and flight.Fragment'),('Planar reflection.Vertex','Planar reflection.Fragment')]:
  l=labels[p];r=labels[q];du=union(l)+union(r)-union(l+r)
  pairs.append(dict(key,left=p,right=q,overlap_ms=du/1e6))
 rr.append(per)
print(Counter(r['excluded'] for r in rr))
for path,v in [('commands',rr),('encoders',pp),('parts',parts),('concurrency',pairs)]:write(out/(path+'.csv'),v)
summary=[]
for label,lo,hi in [('town',7.37,9.6),('dome',8.6,9.6),('zero',7.37,8.60),('east',16.3,17.3),('port',6.18,7.18),('lake',14.30,15.30),('roof',17.80,18.80),('low_partial',18.5,19.5)]:
 ok=lambda y:y['eligible'] and lo<=y['t']<hi
 rows=[r for r in rr if ok(r)]
 print(label,len(rows),round(st.median(r['gpu_ms']for r in rows),3),round(st.median(r['union_ms']for r in rows),3))
 for k in sorted(set(x['stage']for x in pp)):
  rs=[x for x in pp if ok(x) and x['stage']==k]
  if not rs:continue
  s=dict(window=label,lo=lo,hi=hi,frames=len(rows),stage=k,observed=len(rs))
  for item in ['vertex_ms','fragment_ms','union_ms','cpu_encode_ms']:
   s[item]=st.median(y[item] for y in rs)
  summary.append(s)
  if k in ('Survey and flight','Planar reflection') and label in ('town','east'):print(k,round(s['vertex_ms'],3),round(s['fragment_ms'],3))
write(out/'summary.csv',summary)
