from pathlib import Path
import numpy as np, zlib,struct
from scipy.ndimage import label,gaussian_filter1d,distance_transform_edt
out=Path(__file__).resolve().parent
a,b=[np.fromfile('.local/r138/'+t,'<f4').reshape(3073,3073) for t in ['base','water']]
m,n=label(a>b)
# Continue the mainland's northern and southern coasts to the west boundary.
main=m[1400,550]
assert main and (m==main).sum()>5e6
x,y=np.meshgrid(np.arange(510),np.arange(3073))
w=a[:,:510]
t=np.clip((440-x)/190,0,1);t=t*t*(3-2*t)
j=440+np.round((440-x)*.42).astype(int)
r=np.clip(np.rint(y+t*(33*np.sin(x*.014)+12*np.sin(.034*x)+8*np.cos(.05*y))).astype(int),0,3072)
p=a[r,j]
p=np.where((y>=450)&(y<2740),np.maximum(p,10),p)
w[:]=w*(1-t)+p*t
a.tofile(out/'modern')
airport=m[1923,1599]
assert 15000<(m==airport).sum()<16000
mask=m==airport
weight=np.clip(1-distance_transform_edt(~mask)/24,0,1)
a[:]=a*(1-weight)-weight*24
a.tofile(out/'base');b.tofile(out/'water')
f=zlib.decompress(Path('graphics/assets/district-runtime.bin').read_bytes())
v=np.frombuffer(f,'<f4',count=904*7,offset=24).reshape(452,2,7)
c=v.mean(1)[:,:3:2];t=np.clip((c[:,0]-1366)/75,0,1);c[:,1]=-2478+(c[:,1]+2478)*t*t*(3-2*t)
np.savetxt(out/'river.csv',c,delimiter=',',header='x,z',comments='',fmt='%.4f')
print(c[[0,-1]],np.where(a[:,0]>0)[0][[0,-1]],(a[450:2740,:300]<=0).sum())
