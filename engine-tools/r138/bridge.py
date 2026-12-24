exec(open('.local/r138/obj.py').read().split('for batch')[0])
gone=ids('STREET_CUT')|ids('CUT')
q=v[idx].mean(1)
dist,ii=k.query(q[:,:3:2])
for a0 in [76,174,270,368]:
 print('bridge',a0,c[a0],n[a0],d[a0])
 j=np.where((abs(ii-a0)<6)&(dist<90)&(q[:,6]!=10)&(q[:,5]!=9.5)&(q[:,1]>22.69))[0]
 for block in np.split(j,np.nonzero(np.diff(j)!=1)[0]+1):
  if not len(block): continue
  avail=sorted(set(block)-gone)
  if not avail:continue
  vv=v[idx[avail].ravel()]
  print(block[0],block[-1],min(avail),max(avail),len(avail),vv[0,6],(vv[:,:3:2]@n[a0]-c[a0]@n[a0]).min().round(1),(vv[:,:3:2]@n[a0]-c[a0]@n[a0]).max().round(1), vv[:,1].min().round(1))
for batch,g in batches():
 if batch not in (3,4):continue
 for j in (range(5840,6040) if batch==3 else range(50,70)):
  if (batch<<20|j) in skip: continue
  if j<5878 or (5916<=j<=5937) or (5979<=j<=5999) or j>6024: print(j,g[j,9:12].round(1),np.linalg.norm(g[j,:9].reshape(3,3),axis=1).round(2))
