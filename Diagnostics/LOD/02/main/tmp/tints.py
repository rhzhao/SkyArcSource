import struct,glob,collections
import numpy as np
cnt=collections.Counter(); hist=collections.defaultdict(list)
for f in sorted(glob.glob('data/pages/page*.bin')):
    b=open(f,'rb').read()
    if b[:8]!=b'SKYPAGE1' or 'page99' in f: continue
    nv,ni,nt=struct.unpack_from('<3I',b,8)
    v=np.frombuffer(b,'<f4',nv*11,20).reshape(nv,11); i=np.frombuffer(b,'<u4',ni,20+nv*44).reshape(-1,3)
    t=v[i[:,0]]
    k=t[:,9]; part=t[:,10]
    s=part==3.5
    ks,c=np.unique(k[s],return_counts=True)
    for a,n in zip(ks,c): cnt[float(a)]+=int(n)
    for m in (32,37,59,47,53,49): 
        r=t[s&(k==m)][:,6:9]
        if len(r): hist[m].append(r)
print(sorted(((k,n) for k,n in cnt.items() if n>2000),key=lambda x:-x[1])[:60])
print('frac k tris',sum(n for k,n in cnt.items() if k%1))
for m,h in hist.items():
    r=np.concatenate(h); print(m,len(r),'r quantiles',np.round(np.quantile(r[:,0],[0,.1,.25,.5,.75,.9,1]),3),'lit >.117: %.3f'%(r[:,0]>.117).mean(),'mid .103-.131: %.4f'%((r[:,0]>.103)&(r[:,0]<.131)).mean())
    u,c=np.unique(np.round(r,3),axis=0,return_counts=True); print('  ',[(x.tolist(),int(n)) for x,n in sorted(zip(u,c),key=lambda x:-x[1])[:6]])
