exec(open('.local/r138/check.py').read().split('for i in [')[0])
import re
def ids(name):
 s=open('graphics/src/world/district/'+('infill' if name in ['RETIRED','CUT'] else 'studio06')+'.rs').read()
 return set(map(int,re.findall(r'\d+',s.split('const '+name+':')[1].split('= &[')[1].split(']')[0])))
skip=ids('RETIRED')|ids('EXTRAS')|ids('PARTS')
for batch,g in batches():
 dist,ii=k.query(g[:,9:12:2])
 ar=np.nonzero(dist<38)[0]
 if batch==3:
  ar=[m for m in ar if not(4469<=m<=4602 or 4938<=m<=5839) and ((batch<<20)|m) not in skip]
  for m in ar:
   if g[m,10]<24.6 or ii[m]>405:print(m,ii[m],round(dist[m]),g[m,9:12].round(1),np.linalg.norm(g[m,:9].reshape(3,3),axis=1).round(1),g[m].view('u1')[-1])
 if batch==38: print('trees',[(m,ii[m],round(dist[m])) for m in ar][:50])
q=v[idx].mean(1)
dist,ii=k.query(q[:,:3:2])
gone=ids('STREET_CUT')|ids('CUT')
for j in range(0,452,10):
 rr=np.nonzero((ii//10==j//10)&(dist<36)&(q[:,6]>=24)&(q[:,5]!=9.5))[0]
 if len(rr):
  print('cross',j,len(rr),len(set(rr)&gone),q[rr,1].min(),q[rr,1].max())
print('last water and walks',np.where((q[:,6]==10)|(q[:,5]==9.5))[0][-10:])
