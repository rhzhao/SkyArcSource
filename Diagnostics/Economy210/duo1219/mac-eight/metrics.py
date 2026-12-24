import csv,pathlib,os,statistics as st,collections as co
D=pathlib.Path(os.environ['D']);R=pathlib.Path(os.environ['R'])
med=st.median
def load(p):
 with p.open() as f:return list(csv.DictReader(f))
def save(p,r):
 with (R/p).open('w') as f:
  w=csv.DictWriter(f,fieldnames=r[0]);w.writeheader();w.writerows(r)
cam={}; nums=range(1,29); city=[2, 3, 4, 5, 6, 7, 12, 13]; focus=[3,6,7,13]
def summarize(mode):
 rows=load(D/mode/'raw.csv')
 data=co.defaultdict(list); names={};masks=co.defaultdict(list)
 for r in rows:
  n=int(r['id']);arm=r['arm'];names[n]=r['name']
  mask=int(r['mask'])
  assert (mask&24)==((8 if n<15 else 24) if arm in 'BP' else 0)
  assert arm!='E' or mask<2
  assert int(r['stream'])==0
  data[n,arm,int(r['rep'])].append(float(r['gpu_ms']))
  masks[n,arm].append(mask)
 moving=mode=='move';arms='ERB' if moving else 'ERBMP'
 rounds=range(4 if moving else 6)
 assert len(data)==len(arms)*28*len(rounds)
 assert all(len(v)==(48 if moving else 6)for v in data.values())
 vals={k:med(x)for k,x in data.items()}
 s=[];p=[]
 for n in nums:
  d=dict(id=f'{n:02}',name=names[n],city=int((n-1)%14+1 in city))
  for a in arms:
   ms=[vals[n,a,k]for k in rounds]
   d[a]=round(med(ms),4)
   d[a+'_p95']=round(st.quantiles([t for k in rounds for t in data[n,a,k]],n=100,method='inclusive')[94],4)
   d[a+'_range']=round(max(ms)-min(ms),4)
   for j,e in enumerate(['district','leaf','mirror']):d[a+'_'+e]=sum((m>>j)&1 for m in masks[n,a])
  for aa in (['BE','BR','RE'] if moving else ['BE','BR','RE','BP','RM','ME']):
   a,b=aa
   diff=[vals[n,a,k]-vals[n,b,k] for k in rounds]
   d[aa]=round(med(diff),4);d[aa+'_pos']=sum(v>0 for v in diff)
  s.append(d)
 save(mode+'.csv',s)
 for period in [0,1]:
  for group,ids in [('all',list(range(1,15))),('city',city),('focus',focus)]:
   sub=[s[i+period*14-1] for i in ids]
   q=dict(period=period,group=group,n=len(ids))
   for a in arms:q[a]=round(med(t[a]for t in sub),3)
   for k in ['BE','RE','BR']+([] if moving else ['BP','RM','ME']):
    q[k]=round(med(t[k]for t in sub),3)
    q[k+'_pct']=round(med((1-t[k[1]]/t[k[0]])*100 for t in sub),1)
   print(mode,period,group,*(q[k] for k in [*arms,'BE_pct','BR','RE']+([] if moving else ['BP','RM','ME'])))
   p.append(q)
 save(mode+'-groups.csv',p)
 if moving:
  for a in arms:
   for j,m in enumerate(['district','leaf','mirror']):
    print(a,m,[sum((t[a+'_'+m] for t in s[k*14:k*14+14]))for k in [0,1]],'of',14*48*4)
 return s
s=summarize('still')
for r in s:print(r['id'],*(r[k] for k in ['E','R','B','BP','BP_pos','RM','RM_pos','ME','ME_pos']))
stages=load(D/'stage/stages.csv')
v=co.defaultdict(list)
for r in stages:
 q=int(r['repeat']);arm=chr(q//1000)
 assert arm in 'ERB'
 for t in ['v_ms','f_ms']:
  v[r['id'],arm,r['stage'],t].append(float(r[t]))
g=[dict(id=k[0],arm=k[1],stage=k[2],part=k[3],samples=len(x),median_ms=round(med(x),5)) for k,x in sorted(v.items())]
save('stages.csv',g)
for n in ('06','20','21','22','24'):
 print(n,[(r['arm'],r['stage'].split()[0],r['samples'],round(r['median_ms'],2))for r in g if r['id']==n and r['stage'].split()[0] in ('Survey','Planar','District','Foliage') and r['part']=='f_ms'])
if 'test result: ok' in (D/'move.log').read_text():summarize('move')
