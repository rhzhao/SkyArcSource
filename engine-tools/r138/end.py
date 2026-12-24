exec(open('.local/r138/bridge.py').read().split('for a0')[0])
for i in [13547,13549,13551,13553,13555,13557,13559,3412,3414,3416,3418,3420,13611,13613,13614,13616,13618]:
 print(i,v[idx[i],:4].round(2).tolist())
for b,g in batches():
 if b!=3:continue
 for j in range(5840,6030):
  if j%3:continue
  a0=min([76,174,270],key=lambda i:np.linalg.norm(c[i]-g[j,9:12:2]))
  r=(g[j,9:12:2]-c[a0])@n[a0]
  if r>0:print(j,'x' if (b<<20|j) in skip else 'o',a0,round(r),g[j,10].round(2),g[j,9:12:2].round(2))
