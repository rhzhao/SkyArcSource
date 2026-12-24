"""Which original or reduced faces make up a crop? pick.py views.log frame x0 y0 size [full]"""
import struct,sys,re,os,collections,glob
import numpy as np
L=os.environ['L']; log,frame,X,Y,S=sys.argv[1],int(sys.argv[2]),*map(int,sys.argv[3:6]); full='full' in sys.argv
line=[l for l in open(log) if re.match(rf'VIEW {frame} ',l)][0]
n=[float(x) for x in re.findall(r'-?\d+\.?\d*(?:e-?\d+)?',line)][1:]
pose,eye,vp=np.array(n[:3]),np.array(n[3:6]),np.array(n[6:22]).reshape(4,4).T
cam=pose+eye; W,H=1536,1081
gain=np.linalg.norm(vp[1,:3])*H/2; print('gain',gain)
Z=3; N=S*Z; depth=np.full((N,N),np.inf); who=np.full((N,N),-1); info=[]
def project(p):
    q=np.c_[p-pose,np.ones(len(p))]@vp.T
    w=q[:,3]; return np.c_[(q[:,0]/w*.5+.5)*W,(.5-q[:,1]/w*.5)*H,w]
dirs=os.environ.get('LOD_DATA',L+'/data')
for f in sorted(glob.glob(f'{L}/data/pages/page*.bin')):
    b=open(f,'rb').read(); id=int(f[-6:-4])
    if id==99: continue
    nv,ni,nt=struct.unpack_from('<3I',b,8); v=np.frombuffer(b,'<f4',nv*11,20).reshape(nv,11)
    if full:
        t=np.frombuffer(b,'<u4',ni,20+nv*44).reshape(-1,3); P=v[t,:3].astype(float); A=v[t[:,0]]
        lev=np.zeros(len(t),int); err=np.zeros(len(t))
    else:
        l=open(f'{dirs}/lod/page{id:02}.lod','rb').read(); h=struct.unpack_from('<9I',l,8); o=44
        C=np.frombuffer(l,np.dtype([('b','<f4',4),('o','<f4',4),('p','<f4',4),('e','<f4',2),('i','<u4',5)]),h[0],o); o+=h[0]*76
        T=np.frombuffer(l,'<u4',h[1]*4,o).reshape(-1,4); o+=h[1]*32+h[7]*24+h[8]*12
        pos=np.frombuffer(l,'<f4',h[2]*3,o).reshape(-1,3); o+=h[2]*12
        sam=np.frombuffer(l,'<u4',h[3],o); o+=h[3]*4
        ext=np.frombuffer(l,np.dtype([('s','<u4'),('c','<f4',3)]),h[6],o)
        d=lambda s:np.maximum(np.linalg.norm(s[:,:3]-cam,axis=1)-s[:,3],.05)
        with np.errstate(all='ignore'): take=(C['e'][:,0]*gain/d(C['o'])<=1)&~(C['e'][:,1]*gain/d(C['p'])<=1)
        q=project(C['b'][:,:3].astype(float)); r=C['b'][:,3]*gain*1.5/np.maximum(q[:,2],.1)
        take&=(q[:,2]>1)&(q[:,0]+r>X)&(q[:,0]-r<X+S)&(q[:,1]+r>Y)&(q[:,1]-r<Y+S)
        ids=np.nonzero(take)[0]
        if not len(ids): continue
        sel=np.concatenate([np.arange(C['i'][k,0],C['i'][k,0]+C['i'][k,1]) for k in ids]); lev=np.repeat(C['i'][ids,2],C['i'][ids,1]); err=np.repeat(C['e'][ids,0],C['i'][ids,1])
        t=T[sel]; fx=t[:,3]==0xffffffff
        P=np.where(fx[:,None,None],v[np.minimum(t[:,:3],nv-1),:3],pos[np.minimum(t[:,:3],len(pos)-1)]).astype(float)
        fc=np.where(fx,0,t[:,3]).astype(int); tin=fc>=len(sam); src=np.where(tin,ext['s'][np.maximum(fc-len(sam),0)] if h[6] else 0,sam[np.minimum(fc,len(sam)-1)])
        A=np.where(fx[:,None],v[np.minimum(t[:,0],nv-1)],v[np.minimum(src,nv-1)]).copy(); A[tin,6:9]=ext['c'][fc[tin]-len(sam)]
    q=project(P.reshape(-1,3)).reshape(-1,3,3); q[...,0]=(q[...,0]-X)*Z; q[...,1]=(q[...,1]-Y)*Z
    ok=(q[...,2]>1).all(1)&(q[...,0].max(1)>0)&(q[...,0].min(1)<N)&(q[...,1].max(1)>0)&(q[...,1].min(1)<N)
    for k in np.nonzero(ok)[0]:
        a,bb,c=q[k]; x0,x1=max(int(q[k,:,0].min()),0),min(int(q[k,:,0].max())+1,N); y0,y1=max(int(q[k,:,1].min()),0),min(int(q[k,:,1].max())+1,N)
        x,y=np.meshgrid(np.arange(x0,x1)+.5,np.arange(y0,y1)+.5); D=(bb[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(bb[1]-a[1])
        if D==0 or not x.size: continue
        u=((x-a[0])*(c[1]-a[1])-(c[0]-a[0])*(y-a[1]))/D; w=((bb[0]-a[0])*(y-a[1])-(x-a[0])*(bb[1]-a[1]))/D
        z=1/((1-u-w)/a[2]+u/bb[2]+w/c[2]); m=(u>=0)&(w>=0)&(u+w<=1)&(z<depth[y0:y1,x0:x1])
        if m.any(): depth[y0:y1,x0:x1][m]=z[m]; who[y0:y1,x0:x1][m]=len(info); info.append((id,int(lev[k]),float(err[k]),A[k],P[k]))
g=collections.Counter()
for i,n in zip(*np.unique(who[who>=0],return_counts=True)):
    id,l,e,a,p=info[i]; g[(id,l,round(e,2),float(a[10]),float(a[9]),tuple(np.round(a[6:9],3).tolist()),tuple(np.round(a[3:6],2).tolist()))]+=int(n)
for k,n in g.most_common(24): print(f'{n/N/N:.3f}',k)
import pickle; pickle.dump((who,depth,info),open(f"{L}/tmp/pick{'-full' if full else ''}.pkl",'wb'))
