from pathlib import Path
import struct, zlib, numpy as np, hashlib
root=Path(__file__).resolve().parents[2]/'frozen'
manifest=dict((p.removeprefix('./'),h) for h,p in [line.rstrip().split('  ',1) for line in (root.parent/'frozen.sha256').read_text().splitlines()])
packets=['graphics/assets/atlas152/fused.z']+[f'graphics/assets/atlas{a}/{i:02}.z' for i,a in enumerate([150,150,152,152,150,152,150,154],1)]
def read(rel):
    b=(root/rel).read_bytes()
    assert hashlib.sha256(b).hexdigest()==manifest[rel]
    return b
def decode(i):
    b=zlib.decompress(read(packets[i]))
    def num(p):return struct.unpack_from('<I',b,p)[0]
    if i:
        magic,n,nv,ni=struct.unpack_from('<8sIII',b)
        assert magic==b'KOVIK005'
        p=20
        offs=[]
        for _ in range(n):
            offs.append(p+6)
            p+=6+12*b[p]+12*(24<=b[p+2]<=27)
        off=np.array(offs,dtype='i4')
        raw=np.frombuffer(b,'u1')
        count=raw[off-6]
        assert (count.min()>=3 and count.max()<=4 and count.sum()==nv and (int(count.sum())-2*n)*3==ni)
        xyz=np.ndarray(((len(b)-12)//2+1,3),'<f4',b,strides=(2,4))
        ids=(off[:,None]//2+np.arange(4,dtype='i4')*6)
        ids[count==3,3]=ids[count==3,2]
        points=xyz[ids]
    else:
        n=num(0)
        v=np.frombuffer(b,'<f4',n*11,4).reshape(-1,11)
        p=4+44*n
        ni=num(p)
        ind=np.frombuffer(b,'<u4',ni,p+4).reshape(-1,3)
        p+=4+ni*4
        points=v[ind,:3]
    ns=num(p)
    shells=np.frombuffer(b,'<f4',ns*12,p+4).reshape(-1,12)
    return points,shells
if __name__=='__main__':
    for i in range(9):
        pts,s=decode(i)
        v=pts.reshape(-1,3)
        u=v[(v[:,0]>2500)&(v[:,0]<3800)&(v[:,2]>-4200)&(v[:,2]<-2700)]
        print(i,pts.shape,s.shape,v.min(0),v.max(0),u[u[:,1].argmax()] if len(u) else '-',flush=True)
        if len(s):
            e=s[(s[:,0]>2500)&(s[:,0]<3800)&(s[:,2]>-4200)&(s[:,2]<-2700)]
            print(e.shape,e[np.argsort(-e[:,1]-e[:,4])][:3,:6])
        del pts,s,v,u
