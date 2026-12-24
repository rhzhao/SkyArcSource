from sample import *
def load(q,tag,source):
 a=list(csv.DictReader((folder(q,tag)/source).open()))
 assert len(a)==224 and all(r['weather']==r['vis']=='0' and int(r['quality'])==q for r in a)
 return a
def nums(r):
 return tuple(int(r[k]) for k in ['n','gt8','gt32','peak','x','y','alpha'])
with open(root/'summary.csv','w') as f,open(root/'vis.csv','w') as g:
 w=csv.writer(f)
 w.writerow(['q','tag','pair','nonzero','n','gt8','gt32','peak','alpha','heat','pending','skipIDs'])
 c=csv.writer(g)
 c.writerow(['q','id','ms','vis0_AB','vis0_AB2','vis1_AB','vis1_AB2','self_vis0_A_B','self_vis1_A_B','clean_4x_equal_stats','clean_peak'])
 for q in (1,2):
  vis=[]
  for tag in ('hilloff','hillon','hill64','vis0','vis1'):
   if not (folder(q,tag)/'ok').exists(): continue
   raw=load(q,tag,'raw.csv')
   assert all(r['arm']=='ABBA'[i%4] and int(r['id'])==i//4+1 for i,r in enumerate(raw))
   a=load(q,tag,'diff.csv')
   assert all(r['pair']==('AA','BB','AB','AB2')[i%4] and int(r['id'])==i//4+1 for i,r in enumerate(a))
   for p in ('AA','BB','AB','AB2'):
    z=[nums(r) for r in a if r['pair']==p]
    w.writerow([q,tag,p,sum(x[0]>0 for x in z)]+[sum(x[k] for x in z) for k in range(3)]+[max(x[3] for x in z),sum(x[6] for x in z),sorted({r['heat'] for r in raw}),sorted({r['pending'] for r in raw}),sorted({r['id'] for r in raw if r['skip']=='1'})])
   if tag.startswith('vis'):vis.append(a)
  for i in range(0,224,4):
   r=vis[0][i]
   s=[nums(x) for v in vis for x in v[i:i+2]]
   x=[nums(x) for v in vis for x in v[i+2:i+4]]
   good=not any(y[0] for y in s) and len(set(x))==1
   c.writerow([q,r['id'],r['ms']]+[y[0] for y in x]+[str([s[k][0],s[k+1][0]]) for k in (0,2)]+[int(good),x[0][3] if good else ''])
   if not good:print(q,r['id'],s,x)
for q in (1,2):
 a=[r for r in csv.DictReader(open(root/'vis.csv')) if int(r['q'])==q and int(r['clean_4x_equal_stats'])]
 print(q,len(a),sum(int(r['vis0_AB'])>0 for r in a),sum(int(r['vis0_AB']) for r in a),max(int(r['clean_peak']) for r in a))
