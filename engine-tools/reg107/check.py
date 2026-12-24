import sys
sys.argv.append('.local/reg107/original.f32')
exec(open("tools/terrain/regions.py").read().split('d = distance(protected)')[0])
p=np.fromfile(root/'foothills.bin','<u2')
tiles=np.vstack([np.full(1024,65535),p[9216:].reshape(-1,1024)])
h=src.copy()
k=tiles[p[:9216]].reshape(96,96,32,32).transpose(0,2,1,3).reshape(3072,3072)
h[:-1,:-1]=np.where(k==65535,h[:-1,:-1],k/8-512)
w=np.zeros_like(h)
w[848:1537,1664:2865]=np.fromfile(root/'catchment.bin','<u2').reshape(689,1201)/8
from scipy.ndimage import maximum_filter
for r in [outside,peaks,west,south]:
 mask=r&(h>960)
 a,b=np.where(mask)
 if len(a):print('bounds',len(a),coords[b].min(),coords[b].max(),coords[a].min(),coords[a].max())
high=outside&(h>1019)&(h>=maximum_filter(h,13))
print('mountaintops',high.sum())
print([(coords[b].item(),coords[a].item(),int(h[a,b]),int(w[a,b])) for a,b in list(zip(*np.where(high)))[:12]])
for i in (3392,4688,6256,8000,9680):
 c=np.fromfile(root/'reaches.bin','<f4').reshape(2,-1)[int(i>4000),(i-2048)//16]
 j=round(c/16)+1536
 print(i,c,[(int(h[j,k]),int(w[j,k])) for k in range(1536+i//16-5,1536+i//16+5)])
for mask in [outside&(h>790)&(z>-3750),outside&(h>900),outside&(h>1290)]:
 i,j=np.where(mask)
 print('high',len(i))
 if len(i):
  k=h[i,j].argmax()
  print('x/z',coords[j[k]],coords[i[k]],h[i[k],j[k]],w[i[k],j[k]],'bounds',coords[j].min(),coords[j].max(),coords[i].min(),coords[i].max())
for l in range(0,1480,100):
 i=round((-7968-.36*l)/16)+1536;j=round((5088+.933*l)/16)+1536
 print('lift',l,west[j,i],int(h[j,i]),int(src[j,i]))
from scipy.ndimage import distance_transform_edt as edt
s=outside&(h>=970)
print("shore dist",np.percentile(edt(~((h<w)&(w>0)))[s]*16,[25,50,99,100]))
print("peak > 1020 outside, >400m local prominence",np.count_nonzero(s&(h>1020)&(h>=maximum_filter(h,5))&(h-blur(h,12)>100)))
idx=np.where(s&(h>=maximum_filter(h,5))&(h-blur(h,12)>100))
print([(int(coords[b]),int(coords[a]),int(h[a,b])) for a,b in zip(*idx)][:20])
