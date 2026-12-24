"""Supplemental F230 wall probe for original level-0 noise and source coordinates.
This checks only inputs to lighting, not the renderer, sampler precision, RT or output."""
from hashlib import sha256
import numpy as np
from build_msl import A,F,PIN,digest
import fixture as f

T=np.float32
def table():
    v=A/'work/f230/graphics/src/vapour.rs'
    inputs=A/'work/f230/graphics/src/apple/inputs.rs'
    assert digest(v)=='58fd874f17346ec2aaa6ece3fa31a9ec9134f6c372f547a8f85451b3b2b6e870'
    assert digest(inputs)=='57068d89a10be32afa9868172d95a6e134e149905881d44e6fc7378c6d19c13b'
    assert digest(F)==PIN
    seed=723899
    data=bytearray(65536)
    for j in range(len(data)):
        seed=(seed*1664525+1013904223)&0xffffffff
        data[j]=seed>>24
    return np.frombuffer(data,np.uint8).reshape(256,256)

def texture(tex,p):
    # F noise() uses a smooth pre-warp, explicit level zero, normalized UV,
    # repeat addressing and the first component of the RG8Unorm seed texture.
    i=np.floor(p)
    frac=p-i
    uv=(i+frac*frac*(3.-2.*frac)+.5)/256.
    texel=uv*256.-.5
    floor=np.floor(texel)
    ix,iy=(floor.astype(np.int32)[...,j] for j in (0,1))
    fx,fy=((texel-floor)[...,j] for j in (0,1))
    def at(ax,ay):
        return tex[(iy+ay)&255,(ix+ax)&255].astype(T)/255.
    a=at(0,0)*(1.-fx)+at(1,0)*fx
    b=at(0,1)*(1.-fx)+at(1,1)*fx
    return uv,a*(1.-fy)+b*fy

def wall(a,lut):
    # Frozen crop contains only tagged 40 and 43 for wall_finish. Preserve
    # near-integer raw values that route through its default unstaggered grid.
    active=np.isin(a['tag'],[40,43])
    k=a['raw'][active]
    p=a['p'][active]
    n=a['n'][active]
    footprint=a['fp'][active]
    base=a['base'][active]
    assert ((k>=38.)&(k<=45.)).all()
    wood=k==43.
    brick=k==40.
    branch=np.where(wood,43,np.where(brick,40,100)).astype(np.int32)
    np.testing.assert_array_equal(branch,a['branch'][active])
    flat=abs(n[:,1])>.71
    horizontal=np.where(abs(n[:,0])>abs(n[:,2]),p[:,2],p[:,0])
    q=np.stack([np.where(flat,p[:,0],horizontal),np.where(flat,p[:,2],p[:,1])],axis=1)
    span=np.stack([np.where(brick,T(.356),T(1.44)),np.where(brick,T(.132),T(.68))],axis=1)
    y=q[:,1]/span[:,1]
    stagger=np.where(brick,(.5*f._fract(np.floor(y)*.5))*2.,T(0.))
    cell=np.stack([q[:,0]/span[:,0]+stagger,y],axis=1)
    local=abs(f._fract(cell)-.5)
    seam=((.5-local)*span).min(1)
    hw=np.where(brick,T(.008),T(.019))
    radius=np.maximum(T(.012),footprint*.5)
    clarity=1.-f._smooth(.23,.98,footprint/span[:,1])
    joint=(1.-f._smooth(hw-radius,hw+radius,abs(seam)))*np.clip(hw/radius,0.,1.)*clarity
    coords=np.empty((len(k),3,2),T)
    coords[:,0]=np.floor(cell)+.23
    coords[:,1,0]=horizontal*1.31
    coords[:,1,1]=q[:,1]*.078
    coords[:,2]=q*11.
    row=q[wood,0]/.169
    coords[wood,0]=q[wood]*np.array([45.,1.73],T)
    coords[wood,1,0]=np.floor(row)*7.1
    coords[wood,1,1]=q[wood,1]*.2
    coords[wood,2]=q[wood]*np.array([.94,.27],T)
    uv,values=texture(lut,coords)
    variation=(1.+(.31*(values[:,0]-.5)+.084*(values[:,2]-.5))*clarity)+.12*(values[:,1]-.5)
    factor=variation+np.where(brick,T(.44),T(-.39))*joint
    offset=abs(f._fract(row)-.5)
    fade=1.-f._smooth(.17,.87,footprint[wood]/.169)
    gap=f._smooth(.405,.495,offset)
    bevel=1.-f._smooth(.013,.061,abs(offset-.376))
    fibre,board,wear=(values[wood,j]-.5 for j in range(3))
    factor[wood]=(1.+.094*wear)+fade*((.15*board-.36*gap+.124*bevel)+.13*fibre)
    return dict(branch=branch,coord=coords,uv=uv,texture=values,albedo=base*factor[:,None],
                footprint=footprint,raw=k)
def compare(a,b):
    stats={'wall_pixels':len(a['branch'])}
    for key in a:
        assert a[key].shape==b[key].shape and a[key].dtype==b[key].dtype
        raw=(a[key].view(np.uint32)!=b[key].view(np.uint32)).reshape(len(a[key]),-1)
        stats[key+'_changed']=int(raw.any(1).sum())
    return stats

if __name__=='__main__':
    import x1
    lut=table()
    print('seed[65536]',sha256(lut.tobytes()).hexdigest())
    s=f.load()
    v=f.vis(s)
    ref=wall(f.attrs(s,v[v>=0]),lut)
    for kind in x1.FORMATS:
        b=wall(x1.resolve(s,x1.capture(s,strict=kind=='strict'),kind)[1],lut)
        print(kind,compare(ref,b))
