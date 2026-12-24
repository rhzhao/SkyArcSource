import numpy as np, collections
M='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/maclab/'
H,W=1081,1536
def img(run,s,r): return np.fromfile(f'{M}{run}/main/{s}-{r:04d}.bgra',np.uint8).reshape(H,W,4)[:,:,[2,1,0,3]].astype(int)
def aux(run,s,r):
    g=lambda t,n:np.fromfile(f'{M}{run}/data/{s}-{r:04d}-{t}.bin',np.uint32).reshape(H,W,n)
    a,b,c,d,e=g('a',4),g('b',4),g('c',4),g('d',2),g('e',1)
    f=lambda x:x.copy().view(np.float32)
    return dict(key=a[...,0],p=f(a[...,1:]),ddx=f(b[...,:3]),ddy=f(np.concatenate([b[...,3:],c[...,:2]],2)),n=f(np.concatenate([c[...,2:],d[...,:1]],2)),fp=f(d[...,1:]),w=f(e))
if __name__=='__main__':
    a0,a1=img('n61-F',575,0),img('n61-F',575,1); d=(a0!=a1).any(2)
    A=aux('n62-N',575,0); n=img('n62-N',575,0)
    print('N color vs F1:',(n!=a1).any(2).sum(),' vs F0',(n!=a0).any(2).sum())
    k=A['key']; has=k!=0; der=(k>>31)==1
    pg=(k>>19)&31; mat=(k>>24)&127; tri=k&0x7ffff
    print('bg facade',has.mean(),'deriv',der.mean(),'among 333: facade',has[d].sum(),'deriv',der[d].sum())
    print('mats',collections.Counter(mat[d&has]).most_common(20)); print('pages',collections.Counter(pg[d&has]).most_common())
    # quad composition: number of distinct (page,tri) in the 2x2
    q=k&0x00ffffff
    qh,qw=H//2*2,W//2*2
    Q=q[:qh,:qw].reshape(qh//2,2,qw//2,2).transpose(0,2,1,3).reshape(qh//2,qw//2,4)
    uni=(np.sort(Q,2)[...,1:]!=np.sort(Q,2)[...,:-1]).sum(2)+1
    U=np.repeat(np.repeat(uni,2,0),2,1)
    dd=d[:qh,:qw]; hh=has[:qh,:qw]
    print('distinct tris in quad: diff px',np.bincount(U[dd&hh],minlength=5),'all facade px',np.bincount(U[hh],minlength=5))
    # any quad partner in same primitive in x, y
    X=np.arange(W)^1; Y=np.minimum(np.arange(H)^1,H-1)
    sx=q[:,np.minimum(X,W-1)]==q; sy=q[Y,:]==q
    for name,m in (('diff',d&has),('all',has)): print(name,'same tri x',sx[m].mean(),'same tri y',sy[m].mean(),'both',(sx&sy)[m].mean())
