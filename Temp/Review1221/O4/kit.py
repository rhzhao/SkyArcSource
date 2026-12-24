import numpy as np, zlib, struct
D=open('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/graphics/assets/studio-kit.bin','rb').read()
assert D[:8]==b'SKYKIT02'
homes,towers,count=struct.unpack('<3I',D[8:20]); S=zlib.decompress(D[20:]); o=0
def tk(fmt):
    global o
    v=struct.unpack_from('<'+fmt,S,o); o+=struct.calcsize('<'+fmt); return v
models=[]
for _ in range(homes+towers):
    nv,ni=tk('II'); w,d,h=tk('fff')
    a=np.frombuffer(S,np.uint8,nv*10,o).reshape(nv,10); o+=nv*10
    p=a[:,:6].copy().view('<i2').astype(np.float32)/100.; k=a[:,9].copy(); col=(a[:,6:9]/255.)**2.2
    ix=np.frombuffer(S,'<u2',ni,o).astype(int).reshape(-1,3); o+=ni*2
    models.append(dict(w=w,d=d,h=h,p=p,k=k,ix=ix,col=col))
sites=[]
for _ in range(count):
    x,y,z,w,d,yaw=tk('6f'); m,=tk('I'); pal=tk('8B'); sites.append((np.array([x,y,z]),w,d,yaw,m,pal))
assert o==len(S)
def inst(s):
    xyz,w,d,yaw,m,_=s; M=models[m]; c,sn=np.cos(yaw),np.sin(yaw); X=np.array([c,0,sn]); Z=np.array([-sn,0,c]); p=M['p']
    return xyz+np.outer(p[:,0]*w/M['w'],X)+np.outer(p[:,2]*d/M['d'],Z)+np.outer(p[:,1],[0,1,0]),M['ix'],M['k']
if __name__=='__main__':
    print(homes,towers,count)
    shared=bent=0;tot=0
    for M in models[:homes]:
        p,ix=M['p'],M['ix']; n=np.cross(p[ix[:,1]]-p[ix[:,0]],p[ix[:,2]]-p[ix[:,0]]); n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-9)
        e={}
        for t,(a,b,c) in enumerate(ix):
            for u,v in ((a,b),(b,c),(c,a)): e.setdefault((min(u,v),max(u,v)),[]).append(t)
        for l in e.values():
            tot+=1
            if len(l)>=2:
                shared+=1; bent+=abs(n[l[0]]@n[l[1]])<.99
    print('home models: index edges',tot,'shared by >=2 tris',shared,'of which bent',bent)
