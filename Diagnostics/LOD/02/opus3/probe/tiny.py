# Error of the stored half-float step against step/2048 + TINY, all pages.
import numpy as np,struct,sys
D='/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data/lod/'
def half(x):
    b=x.astype('<f4').view('<u4'); sign=(b>>16)&0x8000; e=((b>>23)&255).astype(np.int64)-112
    m=(b&0x7fffff)+0x1000; v=(np.maximum(e,0).astype(np.int64)<<10)+(m>>13)
    return (sign|np.where(e<=0,0,np.minimum(v,0x7bff)).astype(np.uint32)).astype('<u2').view('<f2').astype('f8')
# every exponent, dense mantissas
x=np.concatenate([np.ldexp(np.linspace(1,2,200001,dtype='f8')[:-1],k) for k in range(-40,15)]).astype('f4')
err=np.abs(half(x)-x.astype('f8')); a=x.astype('f8')
print('scalar: max err/|x| above 2^-14: %.6f of 1/2048, max err below: %.4e, times sqrt3 = %.4e'%((err/a)[a>=2.**-14].max()*2048,err[a<2.**-14].max(),err[a<2.**-14].max()*3**.5))
worst=0;n=0;over=0;ot=0;rel=0
for i in range(23):
    b=np.memmap(D+'page%02d.lod'%i,dtype='u1',mode='r'); h=struct.unpack('<9I',bytes(b[8:44])); nc,nt,npos,nf,nl,_,ntint,ng,ns=h
    o=44+nc*76; t=np.frombuffer(b[o:o+nt*16],'<u4').reshape(-1,4); o+=nt*16; q=np.frombuffer(b[o:o+nt*16],'<u4').reshape(-1,4); o+=nt*16+ng*24
    size=12 if len(b)==o+ns*12+npos*12+nf*4+ntint*16 else 24
    assert len(b)==o+ns*size+npos*12+nf*4+ntint*16,(i,len(b)-o,ns,npos,nf,ntint)
    sp=np.frombuffer(b[o:o+ns*size],'<f4' if size==12 else '<f8').reshape(-1,3); o+=ns*size; p=np.frombuffer(b[o:o+npos*12],'<f4').reshape(-1,3)
    c=np.frombuffer(b[44:44+nc*76],'<u4').reshape(-1,19); g=np.full(nt,-1,np.int64)
    for f,k,u in c[:,[14,15,17]]: g[f:f+k]=-1 if u==0xffffffff else u
    free=(t[:,3]!=0xffffffff)&(g>=0); T=t[free,:3]; Q=q[free,:3]; G=np.repeat(g[free],3)
    T=T.ravel();Q=Q.ravel(); mv=Q>=2**31; end=np.empty((len(Q),3),'f4'); end[~mv]=p[Q[~mv]]
    if mv.any(): end[mv]=sp[(Q[mv]-2**31)]
    st=(end-p[T]); e=np.linalg.norm(half(st)-(end.astype('f8')-p[T].astype('f8')),axis=1); L=np.linalg.norm(end.astype('f8')-p[T],axis=1)
    # after the shader's own rounding of p + step to f32, against the replacement
    fin=np.linalg.norm((p[T]+half(st).astype('f4')).astype('f8')-end.astype('f8'),axis=1)
    big=np.zeros(ng);np.maximum.at(big,G,L); room=big[G]/2048+1.1e-4
    n+=len(e); over+=int((e>L/2048+1.1e-4).sum()); ot+=int((fin>room).sum()); worst=max(worst,e.max()); rel=max(rel,(e/room).max())
print('pages: %d corners, over own bound %d, worst error %.3e m, largest share of the group bound %.3f, over it after rounding in the shader %d'%(n,over,worst,rel,ot))
