"""Independent look at 1-9 parts.rs: which mesh triangles each cut takes, per material part."""
import numpy as np, struct, collections
A='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/base/graphics/assets/'
def load(n):
    b=open(A+n,'rb').read();c=12;g=struct.unpack_from('<I',b,8)[0];out=[]
    for _ in range(g):
        gid,nv,ni=struct.unpack_from('<3I',b,c);v=np.frombuffer(b,'<f4',nv*11,c+12).reshape(nv,11);i=np.frombuffer(b,'<u4',ni,c+12+nv*44);c+=12+nv*44+ni*4
        out.append((gid,v[i.reshape(-1,3)]))
    print(n,'parsed',c==len(b),'groups',g);return out
def classify(p):
    s=np.abs(p[:,0]);o=s>=2.4;fin=(p[:,1]>=.23)&(p[:,2]>=.49)&(np.abs(s-(1.415+.521*p[:,1]))<=.18)
    t=fin|(p[:,2]>=np.where(o,4.45,3.70));return np.where(t,3,np.where(o,np.where(p[:,0]<0,1,2),0))
for n in('arc09.mesh','arc09-lod1.mesh','arc09-lod2.mesh','outfit.mesh'):
    for gid,t in load(n):
        p=t[:,:,:3];c=p.mean(1);k=classify(c);a=np.linalg.norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1)/2
        part=int(t[0,0,10]);cnt=[round(float(a[k==j].sum()),2) for j in range(4)]
        if sum(x>.05 for x in cnt)>1 or part in(9,14,15):
            print(' group',gid,'part',part,'area body/port/stbd/tail',cnt)
        # upper fin area left behind
        f=(c[:,1]>.6)&(np.abs(c[:,0])>1.2)&(c[:,2]>-1)
        if f.any() and (k[f]!=3).any(): 
            m=f&(k!=3);print('   raised aft skin NOT tail area',round(float(a[m].sum()),2),'x',np.abs(c[m,0]).min().round(2),np.abs(c[m,0]).max().round(2),'y',c[m,1].min().round(2),c[m,1].max().round(2),'z',c[m,2].min().round(2),c[m,2].max().round(2),'of',round(float(a[f].sum()),2))
        w=(k==3)&(c[:,2]<3.7)&(c[:,1]<.6)
        if w.any():print('   low forward tail area',round(float(a[w].sum()),2),'x',np.abs(c[w,0]).min().round(2),np.abs(c[w,0]).max().round(2),'z',c[w,2].min().round(2))
        big=np.ptp(p[:,:,0],axis=1);j=(k==1)|(k==2)
        cut=((np.abs(p[:,:,0]).max(1)>2.4)&(np.abs(p[:,:,0]).min(1)<2.4)&(big>.5));print('   long triangles across the root',int(cut.sum())) if cut.any() else None
print('==== fin root band and pivots')
PIV={1:(-4.61,-.05,1.37),2:(4.61,-.05,1.37),3:(0,.61,4.97)}
for n in('arc09.mesh','arc09-lod1.mesh','arc09-lod2.mesh'):
    acc={1:[0,0],2:[0,0],3:[0,0]}
    for src in(n,'outfit.mesh'):
        for gid,t in load(src):
            p=t[:,:,:3].astype(float);c=p.mean(1);k=classify(c);x=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]);a=np.linalg.norm(x,axis=1)/2
            for j in acc: acc[j][0]=acc[j][0]+(a[k==j,None]*c[k==j]).sum(0);acc[j][1]+=a[k==j].sum()
            if gid==0 and src==n:
                up=np.abs(x[:,1])/np.maximum(2*a,1e-12)
                fin=(k==3)&(c[:,2]<3.7)
                for lo in np.arange(.4,3.7,.4):
                    z=fin&(c[:,2]>=lo)&(c[:,2]<lo+.4)
                    print('  z %.1f'%lo,'band area',round(a[z].sum(),2),'facing up',round(a[z&(up>.7)].sum(),2),'max y',c[z,1].max().round(2) if z.any() else None)
    for j,(s,w) in acc.items(): print(n,'part',j,'centroid',(s/w).round(2),'declared',PIV[j])
