exec(open('.local/r138/bridge.py').read().split("for a0")[0])
for start,end in [(13542,13590),(3407,3443),(13610,13634),(90400,90770),(39940,40220),(90744,90955)]:
 print('range',start,end)
 last=None
 for i in range(start,end):
  a0=min([76,174,270],key=lambda j:abs(j-ii[i]))
  t=v[idx[i]]
  r=(t[:,:3:2]-c[a0])@n[a0]
  if last!=(i in gone) or i==end-1 or np.min(t[:,3])<6 and t[0,6] in [24,25,27] or (q[i,6]!=0 and q[i-1,6]==0 and r.mean()>0):
   print(i,'x' if i in gone else 'o',ii[i],t[0,6],np.round(r).astype(int), np.round(t[:,1],2), tuple(t[:,3].round().astype(int).tolist()))
  last=i in gone
for b,g in batches():
 if b!=3:continue
 for j in range(5840,6030):
  if j%3:continue
  a0=min([76,174,270],key=lambda i:np.linalg.norm(c[i]-g[j,9:12:2]))
  r=(g[j,9:12:2]-c[a0])@n[a0]
  if r>0:print(j,'x' if (b<<20|j) in skip else 'o',a0,round(r),g[j,10].round(2))
