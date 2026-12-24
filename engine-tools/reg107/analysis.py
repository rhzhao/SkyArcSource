exec(open('.local/reg107/survey.py').read().split('def render')[0])
m=[]
for r in plan['regions']:
 im=Image.new('L',h.shape)
 d=ImageDraw.Draw(im)
 p=[(round(x/16+1536),round(z/16+1536)) for x,z in np.array(r['polygonXZ']).reshape(-1,2)]
 d.polygon(p,1)
 m.append(np.array(im)>0)
for mask in m:print('heights',np.percentile(a[mask],[0,25,50,90,100]))
for i in range(3360,11000,240):
 k=i//16+1536
 for roi in [1]:
  rr=m[roi][:,k];inds=np.where(rr)[0]
  if not len(inds):continue
  y=a[inds,k]
  print(i,inds[0]*16-24576,inds[-1]*16-24576,np.round(np.percentile(y,[0,50,100])).astype(int),int(np.mean(w[inds,k])), 'protected',m[2][inds,k].sum())
print('r1')
for x in range(2352,5900,224):
 i=x//16+1536
 mask=m[0][:,i];ij=np.where(mask)[0]
 if not len(ij):continue
 print(x,ij[0]*16-24576,ij[-1]*16-24576, 'heights',*[round(a[j,i]) for j in range(1536-6208//16,1536-2100//16,22)])
