"""Approximate 32 m authoring-survey intersection, not a scene hit."""
from inspect_runs import *
R=H/'runs/223'
a,b=sorted(R.glob('1[12]-*'))
x,y=[np.array(Image.open(q/'data/Nora-05.png')) for q in (a,b)]
ys,xs=np.where((x!=y).any(axis=2))
f=rows(a/'data/flight.csv')[609]
n=rows(a/'data/nora.csv')[609]
eye=np.array([float(n[k]) for k in ('cx','cy','cz')])
pos=np.array([float(f[k]) for k in ('x','y','z')])
F=pos-eye
F/=np.linalg.norm(F)
right=np.cross(F,[0.,1.,0.])
right/=np.linalg.norm(right)
up=np.cross(right,F)
height=np.fromfile(H/'work/solar225/fixtures/world/heights.u16',dtype='<u2').reshape((1025,1025))/16-256
def ground(x,z):
    u,v=x/32+512,z/32+512
    i,j=np.floor(u).astype(int),np.floor(v).astype(int)
    a,b=u-i,v-j
    return np.where(a+b<1,height[j,i+1]*a+height[j+1,i]*b+height[j,i]*(1-a-b),height[j,i+1]*(1-b)+height[j+1,i]*(1-a)+height[j+1,i+1]*(a+b-1))
def locate(px,py):
    u=(2*(px+.5)/int(f['out_w'])-1)*int(f['w'])/int(f['h'])
    v=1-2*(py+.5)/int(f['out_h'])
    d=F+np.tan(np.deg2rad(19.5))*(right*u+up*v)
    d/=np.linalg.norm(d)
    pts=eye+np.arange(0,3251,.5)[:,None]*d
    h=ground(pts[:,0],pts[:,2])
    k=np.flatnonzero(h>=pts[:,1])[0]
    x,y,z=pts[k]
    return k*.5,x,y,z, int(np.floor((x+24576)/1024)+48*np.floor((z+24576)/1024))
loc=np.array([locate(i,j) for i,j in zip(xs,ys)])
print('pixels',len(loc),'approx (distance m, X, Y, Z, tile id)',loc.min(axis=0),loc.max(axis=0))
print('Do not use as object ID. Excludes relief, coast, buildings, vegetation, raster and upscaler footprints.')
