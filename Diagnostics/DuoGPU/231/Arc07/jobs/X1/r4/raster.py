"""CPU raster and source diagnostics, non-RT. No renderer or GPU calls."""
from inputs import *
MODES=('raw64','snap64','screen32','ndc_once','ndc_steps')
SHIFTS={'left':(-1/512,0),'right':(1/512,0),'up':(0,-1/512),'down':(0,1/512)}
def zword(z):return int(F(z).view('<u4'))
def determinant(a,b,p):
    return (b[...,0]-a[...,0])*(p[...,1]-a[...,1])-(b[...,1]-a[...,1])*(p[...,0]-a[...,0])
def edges(v,p):
    return np.stack([determinant(v[...,i,:],v[...,j,:],p) for i,j in ((1,2),(2,0),(0,1))],axis=-1)
def signed_area(v):
    return determinant(v[...,0,:],v[...,1,:],v[...,2,:])
def trim(clip):
    # Sutherland-Hodgman at all six clip planes, distances positive inside.
    poly=list(clip.astype('f8'))
    for i in range(6):
        def dist(a):return (a[3]-a[2],a[2],a[3]+a[0],a[3]-a[0],a[3]+a[1],a[3]-a[1])[i]
        if not poly:break
        cut=[];a=poly[-1];da=dist(a)
        for b in poly:
            db=dist(b)
            if da*db<0:
                u=(da*b-db*a)/(da-db)
                if i==0:u[3]=u[2]
                elif i==1:u[2]=0.
                elif i<4:u[0]=u[3]*([-1,1][i-2])
                else:u[1]=u[3]*([-1,1][i-4])
                cut.append(u)
            if db>=0:cut.append(b)
            a=b;da=db
        poly=cut
    return np.asarray([(poly[0],poly[j-1],poly[j]) for j in range(2,len(poly))],dtype='f8').reshape(-1,3,4)

def clip_candidates(q):
    x,y,z,w=q.transpose(2,0,1)
    cross=((np.abs(x)>w)|(np.abs(y)>w)|(z>w)|(z<0)).any(1)
    plain=np.flatnonzero(~cross)
    indices=[plain]
    result=[q[plain].astype('f8')]
    for j in np.flatnonzero(cross):
        fan=trim(q[j])
        if len(fan):indices.append(np.full(len(fan),j));result.append(fan)
    back=np.concatenate(indices)
    order=np.argsort(back,kind='stable')
    out=np.concatenate(result)[order]
    assert (out[:,:,3]>0).all()
    return out,back[order],cross

def coordinates(clip,model):
    ndc=clip[:,:,:2]/clip[:,:,3,None]
    direct=(1+ndc*[1.,-1.])*[768.,540.5]
    if model=='raw64':return direct
    if model=='snap64':xy=direct
    elif model=='screen32':xy=direct.astype('<f4')
    elif model=='ndc_once':
        xy=(ndc.astype('<f4').astype('f8')*[768.,-540.5]+[768.,540.5]).astype('<f4')
    elif model=='ndc_steps':
        xy=(F(1)+ndc.astype('<f4')*np.array([1,-1],'<f4'))*np.array([768.,540.5],'<f4')
    else:raise ValueError(model)
    return np.rint(xy.astype('f8')*256.)/256.

def prep(t):
    c,back,clipped=clip_candidates(t['clip'])
    ar=np.abs(signed_area(coordinates(c,'raw64')))*.5
    model={}
    for mode in MODES:
        v=coordinates(c,mode)
        a=signed_area(v)
        side=(v[:,[2,0,1]]-v[:,[1,2,0]])*np.sign(a)[:,None,None]
        top=(side[:,:,1]<0)|((side[:,:,1]==0)&(side[:,:,0]>0))
        length=np.linalg.norm(side,axis=2)
        model[mode]=dict(v=v,a=a,top=top,length=length)
    return dict(models=model,q=c,rz=c[:,:,2]/c[:,:,3],back=back,clipped=clipped,
                area=np.bincount(back,weights=ar,minlength=len(t)),t=t)

def hit(ctx,point,mode,depth32_first=False):
    m=ctx['models'][mode]
    a=m['a']
    e=edges(m['v'],point)
    d=e*np.sign(a)[:,None]
    ok=(a!=0)&np.all((d>0)|((d==0)&m['top']),axis=1)
    ix=np.flatnonzero(ok)
    if not len(ix):return []
    nz=ctx['rz'][ix]
    if depth32_first:nz=nz.astype('<f4').astype('f8')
    weighted=e[ix]*nz
    depth=((weighted[:,0]+weighted[:,1])+weighted[:,2])/a[ix]
    z32=depth.astype('<f4')
    orig=ctx['back'][ix]
    assert len(np.unique(orig))==len(orig)
    winners=np.lexsort((-orig,-z32))
    out=[]
    for i in winners:
        index=ix[i]
        j=orig[i]
        p,first,tag,face,draw,layer,i0,i1,i2=ctx['t']['m'][j].tolist()
        out.append(dict(j=int(j),i=int(index),key=hx(source(p,first)),page=p,first_index=first,
                        tag=tag,face1=face,draw0=draw,layer=layer,i0=i0,i1=i1,i2=i2,
                        z32=z32[i],zword=zword(z32[i]),z=float(depth[i]),
                        area=float(ctx['area'][j]),clipped=int(ctx['clipped'][j]),
                        bary=e[index]/a[index],edge=float(np.min(d[index]/m['length'][index]))))
    return out

def outside(ctx,point,stack):
    # Minimum distance to a finite line segment of any non-covering source.
    # Distances greater than NEAR are lower-bounded only.
    model=ctx['models']['raw64']
    v=model['v']
    u=v[:,[1,2,0]]-v
    norm2=(u*u).sum(2)
    t=np.clip(((point-v)*u).sum(2)/np.where(norm2>0,norm2,1.),0.,1.)
    dist=np.linalg.norm((v+u*t[:,:,None])-point,axis=2)
    dist[np.isin(ctx['back'],[r['j'] for r in stack])]=np.inf
    dist[model['a']==0]=np.inf
    if not len(v) or not np.isfinite(dist.min()) or dist.min()>NEAR:return ('',float(NEAR),True)
    row=int(dist.argmin()//3)
    p,f=ctx['t']['m'][ctx['back'][row],:2]
    return hx(source(p,f)),float(dist.min()),False

def route(raw):
    # Exact gates in the frozen day shader for the encountered front and runner tags.
    r=F(raw)
    k=int(np.rint(r))
    if k in (32,37,63):return 'glass-framed' if k==37 else 'glass-plain'
    if r in (33.,34.,35.):return 'metal-exact-'+str(k)
    if r>=38. and r<=45.:
        return 'wall-exact-'+str(k) if r==k else 'wall-other'
    if 54<=k<=60:return 'kovik-'+str(k)
    if k==64:return 'wall-39'
    if k==48:return 'paving-48-contact' if r==48 else 'paving-48'
    if k==0:return 'paving-0'
    if k in (33,34,35):return 'paving-other'
    return 'unclassified-'+str(k)

def raw_attribute(ctx,r):
    q=ctx['q'][r['i']]
    w=q[:,3].astype('<f4')
    weight=r['bary'].astype('<f4')/w
    den=(weight[0]+weight[1])+weight[2]
    assert den>0 and not r['clipped']
    a=weight*F(r['tag'])
    return ((a[0]+a[1])+a[2])/den

def magnitude(v):
    return np.sqrt(np.sum(v*v))
def glass_inputs(ctx,r,cam,pt,x,y,mode,foreign=None):
    # Evaluate only geometric predicates. No light, shadow, texture or RT queries.
    i=r['i'];j=r['j']
    origin,eye,vp=cam
    assert not r['clipped'] and r['tag'] in (0,32,33)
    world=ctx['t']['world'][j]
    vv=(world-origin)-eye
    w=ctx['q'][i,:,3].astype('<f4')
    xy=ctx['models'][mode]['v'][i]
    area=signed_area(xy)
    def interp(p):
        b=(edges(xy,p)/area).astype('<f4')
        t=b/w
        den=(t[0]+t[1])+t[2]
        assert den>0
        local=t[:,None]*vv
        return ((local[0]+local[1])+local[2])/den
    local=interp(pt)
    sgx=F(-1 if x%2 else 1);sgy=F(-1 if y%2 else 1)
    if foreign is None:
        across=interp(pt+[sgx,0])
        down=interp(pt+[0,sgy])
    else:across,down=foreign
    dx=(across-local)*sgx
    dy=(down-local)*sgy
    n=np.cross(dy,dx)
    n/=np.sqrt(np.maximum(F(1.e-18),np.sum(n*n)))
    if np.sum(n*local)>0.:n=-n
    fp=np.maximum(F(.01),magnitude(np.abs(dx)+np.abs(dy)))
    pos=local+(eye+origin)
    e=(pos-origin)-eye
    d=magnitude(e)
    ray=e/d
    refl=ray-F(2)*np.sum(ray*n)*n
    return dict(local=local,n=n,fp=fp,dist=d,ray_y=refl[1],select_z=abs(n[0])>abs(n[2]),height_gate=refl[1]>F(.025),
                below_horizon=refl[1]<F(0),positive_normal_side=np.sum(n*refl)>F(0),distance_gate=d>=F(3200.),mark_fade=fp>=F(.56))
