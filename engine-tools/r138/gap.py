exec(open('.local/r138/obj.py').read().split('for batch')[0])
for batch,g in batches():
 if batch==3:
  for j in range(5840,6025):
   if ((batch<<20)|j) in skip:continue
   if j%3==0 or j==5840:print(j,g[j,9:12].round(1))
 if batch==38:
  dist,ii=k.query(g[:,9:12:2])
  print('min',dist.min()); print('tree IDs',np.nonzero((dist<35)&(ii<440))[0])
q=v[idx].mean(1)
dist,ii=k.query(q[:,:3:2])
gone=ids('STREET_CUT')|ids('CUT')
for j in [76,174,270,368,418,443]:
 rr=np.nonzero((abs(ii-j)<6)&(dist<56)&(q[:,6]>=24)&(q[:,5]!=9.5))[0]
 print(j,[(i,round(q[i,2]),'x' if i in gone else 'o') for i in rr if q[i,6]!=27][::2])
print('folds',np.nonzero(np.linalg.norm(np.diff(n,axis=0),axis=1)>.09))
