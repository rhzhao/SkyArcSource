import struct,os,collections
import numpy as np
L=os.environ['L']
b=open(L+'/data/pages/page00.bin','rb').read(); nv,ni,nt=struct.unpack_from('<3I',b,8); v=np.frombuffer(b,'<f4',nv*11,20).reshape(nv,11)
t=np.frombuffer(b,'<u4',ni,20+nv*44).reshape(-1,3)
l=open(L+'/data/lod/page00.lod','rb').read(); h=struct.unpack_from('<9I',l,8); o=44
C=np.frombuffer(l,np.dtype([('b','<f4',4),('o','<f4',4),('p','<f4',4),('e','<f4',2),('i','<u4',5)]),h[0],o); o+=h[0]*76
T=np.frombuffer(l,'<u4',h[1]*4,o).reshape(-1,4); o+=h[1]*32+h[7]*24+h[8]*12
pos=np.frombuffer(l,'<f4',h[2]*3,o).reshape(-1,3); o+=h[2]*12
sam=np.frombuffer(l,'<u4',h[3],o); o+=h[3]*4
ext=np.frombuffer(l,np.dtype([('s','<u4'),('c','<f4',3)]),h[6],o)
A,B=np.array([2185.81,-3868.04]),np.array([2193.74,-3855.97]); u=(B-A)/np.linalg.norm(B-A); n=np.array([-u[1],u[0]]); ln=np.linalg.norm(B-A)
def show(name,P,k,lev,err):
    q=P[...,[0,2]]-A; s=q@u; d=q@n; y=P[...,1]
    m=((s>-.3)&(s<ln+.3)).all(1)&(abs(d)<1.2).all(1)&((y>30)&(y<40)).all(1)
    m|=((s>-.3)&(s<ln+.3)).all(1)&(abs(d)<1.2).all(1)&(k==4.25)
    c=collections.Counter()
    for i in np.nonzero(m)[0]:
        ar=np.linalg.norm(np.cross(P[i,1]-P[i,0],P[i,2]-P[i,0]))/2
        if ar<.02: continue
        c[(int(lev[i]),round(float(err[i]),2),float(k[i]),tuple(sorted(set(d[i].round(2).tolist()))))]+=ar
    print(name); 
    for a,b_ in sorted(c.items(),key=lambda x:-x[1])[:14]: print('   %.1f m2'%b_,a)
P=v[t,:3].astype(float); show('original (level,error,material,distance from the backing plane)',P,v[t[:,0],9],np.zeros(len(t)),np.zeros(len(t)))
for lev in (1,2):
    ids=np.nonzero(C['i'][:,2]==lev)[0]; mid=C['b'][ids,:3]; ids=ids[(np.linalg.norm(mid[:,[0,2]]-(A+B)/2,axis=1)<40)]
    sel=np.concatenate([np.arange(C['i'][k,0],C['i'][k,0]+C['i'][k,1]) for k in ids]); err=np.repeat(C['e'][ids,0],C['i'][ids,1]); tt=T[sel]; fx=tt[:,3]==0xffffffff; tt=tt[~fx]; err=err[~fx]
    fc=tt[:,3].astype(int); tin=fc>=len(sam); src=np.where(tin,ext['s'][np.maximum(fc-len(sam),0)],sam[np.minimum(fc,len(sam)-1)])
    show(f'level {lev}',pos[tt[:,:3]].astype(float),v[src,9],np.full(len(tt),lev),err)
