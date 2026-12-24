"""On-screen false-shadow risk faces at 1 px, main view. Filter copied from ../astra/count.py. risk.py csv loddir ..."""
from pick import *
a=sys.argv[1:]
for f,d in zip(a[::2],a[1::2]):
    r=np.loadtxt(f,delimiter=',',skiprows=1,ndmin=2);out=[];P={i:load(R+'data/'+d,i) for i in range(23)}
    for s in (211,325,490,565):
        V=view(s);n=0
        for i,p in P.items():
            z=r[r[:,0]==i]
            if not len(z): continue
            x=z[:,7:10];e=V[1];vis=(np.linalg.norm(x-e,axis=1)<3250)&(((e-x)[:,[0,2]]*z[:,10:]).sum(1)>0);w=proj(x,V)
            n+=int((vis&(w[:,2]>0)&(w[:,0]>0)&(w[:,0]<W)&(w[:,1]>0)&(w[:,1]<H)&cut(p,e,1.)[z[:,1].astype(int)]).sum())
        out.append(n)
    print(d,'all levels',len(r),'on screen at 1 px, frames 211 325 490 565:',out)
