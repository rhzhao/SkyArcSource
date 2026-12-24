import sys,zlib,struct,numpy as np
from concurrent.futures import ProcessPoolExecutor
def one(p):
    b=open(f'data/far2/page{p:02}.far','rb').read(); n=struct.unpack('<12I',b[8:56]); body=np.frombuffer(zlib.decompress(b[56:],-15),np.uint8)
    pg,V,I,crc,sa,gr,ba,dry,cl,st,ex,ix=n
    at=sa*12+gr*20; B=body[at:at+ba*32].view(np.uint32).reshape(-1,8) if (at%4==0) else 0; at+=ba*32
    C=np.frombuffer(body[at:at+cl*20].tobytes(),np.uint32).reshape(-1,5)[:,4].astype(np.int64); at+=cl*20+st*ex
    z=body[at:]; end=np.nonzero(z<128)[0]; start=np.r_[0,end[:-1]+1]; L=end-start
    v=np.zeros(len(end),np.uint64)
    for k in range(L.max()+1):
        m=L>=k; v[m]|=(z[start[m]+k]&127).astype(np.uint64)<<np.uint64(7*k)
    v=v.astype(np.uint32); d=((v>>1)^(-(v&1).astype(np.int32)).astype(np.uint32)); i=np.cumsum(d.astype(np.uint32),dtype=np.uint32)
    assert len(i)==ix
    first=np.r_[0,C[:-1]]*3; keep=C*3>first; f=first[keep]
    lo=np.minimum.reduceat(i,f); hi=np.maximum.reduceat(i,f); cnt=(C*3-first)[keep]
    lev0=np.repeat(B[:,4]==0xffffffff,B[:,7])[keep]
    fb=first[B[:,6].astype(int)]; blo=np.minimum.reduceat(i,fb); bhi=np.maximum.reduceat(i,fb); bc=np.diff(np.r_[fb,ix])
    ok=(hi-lo)<65536; bok=(bhi-blo)<65536
    return p,V,ex,ix,cnt[ok].sum(),cnt[lev0].sum(),cnt[ok&lev0].sum(),bc[bok].sum()
if __name__=='__main__':
    T=0
    with ProcessPoolExecutor(8) as e: R=np.array(list(e.map(one,range(23))),float)
    s=R.sum(0); print("indices M",s[3]/1e6,"16 bit by cluster",s[4]/s[3],"level0 share",s[5]/s[3],"16bit in level0",s[6]/s[5],"rest",(s[4]-s[6])/(s[3]-s[5]),"by batch",s[7]/s[3])
