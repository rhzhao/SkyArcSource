exec(open('.local/r138/obj.py').read().split('for batch')[0])
gone=ids('STREET_CUT')|ids('CUT')
q=v[idx].mean(1)
dist,ii=k.query(q[:,:3:2])
for a0 in [76,174,270,368]:
 print(a0)
 j=np.where((abs(ii-a0)<5)&(dist<100)&(q[:,6]>=24)&(q[:,6]<=26)&(q[:,5]!=9.5))[0]
 for i in j:
  if i in gone or i%2:continue
  print(i, q[i,:].round(1))
for batch,g in batches():
 if batch in (3,4):
  for j in (range(5840,6040) if batch==3 else range(50,70)):
   if (batch<<20|j) in skip: continue
   if j%3==0 or batch==4:print(j,g[j,9:12].round(1),np.linalg.norm(g[j,:9].reshape(3,3),axis=1).round(2))
 if batch==38:
  dist,ii=k.query(g[:,9:12:2])
  print('closest to trees')
  for m in np.nonzero((dist<32)&(ii>=395))[0]:print(m,ii[m],dist[m].round(1),g[m,9:12].round(1))
