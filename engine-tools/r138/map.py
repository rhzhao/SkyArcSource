import numpy as np
from PIL import Image
h,w=[np.fromfile('.local/r138/'+f,'<f4').reshape(3073,3073) for f in ('base','water')]
t=[-350,-10,0,10,40,135,350,850,1270,1800,2600]
rgb=['163952','326682','5798ac','d6c795','a2ba88','789977','517465','797960','988f7d','d8d5c5','ffffff']
colors=np.array([list(bytes.fromhex(x)) for x in rgb])
u,v=np.gradient(h,16.)
c=np.stack([np.interp(np.where(h<w,np.minimum(h-w,-1),h+4),t,z) for z in colors.T],axis=2)
c*=(np.where(h<w,1.0,np.clip((1+.58*(v+u))/np.sqrt(1+u*u+v*v),.48,1.35)))[:,:,None]
im=Image.fromarray(c.clip(0,255).astype('uint8'))
im.save('.local/r138/relief.png')
im.resize((900,900)).save('.local/r138/overview.png')
im.crop((1536,1200,1840,1580)).resize((912,1140)).save('.local/r138/city.png')
