from observe import *
def runs(a):
 return [(int(l),int(r-1)) for l,r in np.diff(np.r_[0,a,0]).nonzero()[0].reshape(-1,2)]
for g in ['RoofaK','RoofaL','RoofuK','RoofuL']:
 for n in range(538,547):
  a=np.asarray(im(g,n).crop((1375,1160,1425,2007))).astype(int)
  red=a[:,:,0]-np.maximum(a[:,:,1],a[:,:,2])
  print(g,n,[(l+1160,r+1160,1375+int(np.argmax(red[l:r+1].max(axis=0))),int(red[l:r+1].max())) for l,r in runs(red.max(axis=1)>45) if r-l>=3])
