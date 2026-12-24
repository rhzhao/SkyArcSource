import sys;sys.path.insert(0,'graphics/tools/kovik');sys.argv=['x','../base']
import registry237 as R, numpy as np, io, contextlib
with contextlib.redirect_stdout(io.StringIO()): old,live,keys,ids,shapes,out,cells,blob=R.measure()
import pickle
P={n:R.Pack(n,f) for n,f in R.PACKS if n in('02','06','07')}
for k in ['06-07bb72e1fb','06-61bf372d6a','06-d3e69abf1b','06-7de5d26106','02-d5f7e15050','02-2cf75baa99','07-6299537098']:
    b=out[k];p=P[k[:2]].p[b['faces']];h=float(live[k]['height'])+b['base']+3
    hi=p[:,:,1].max(1)>h; f=b['faces'][hi]
    c=p[hi].mean(1)
    runs=np.split(f,np.flatnonzero(np.diff(f)>40)+1)
    print(k,live[k]['use'],'faces',len(p),'high',hi.sum(),'seq',b['faces'].min(),b['faces'].max(),[(int(q[0]),int(q[-1])) for q in runs[:6]])
    print('   high x/z',c[:,0].min().round(1),c[:,0].max().round(1),c[:,2].min().round(1),c[:,2].max().round(1),'centre',b['center'].round(1),'cells high',int((b['grid']>float(live[k]['height'])+3).sum()),'/',b['grid'].size)
k='06-9fe796fc69';print(k,out[k]['faces'].min(),out[k]['faces'].max(),out[k]['center'],out[k]['half'])
# unowned faces that would be left hanging
for n,fo in R.PACKS[:7]:
    q=P.get(n) or R.Pack(n,fo); own=np.zeros(len(q.n),int)
    for k in live:
        if k[:2]==n: own[out[k]['faces']]=ids[k]
    m=q.p.mean(1).astype(float); g=R.terrain(m[:,[0,2]]); un=(own==0)&(q.p[:,:,1].min(1)>g+2.5)
    best=np.full(len(m),9e9);who=np.zeros(len(m),int)
    for k in live:
        if k[:2]!=n: continue
        v=np.vstack(shapes[k]);j=np.flatnonzero(un&(m[:,0]>v[:,0].min()-4)&(m[:,0]<v[:,0].max()+4)&(m[:,2]>v[:,1].min()-4)&(m[:,2]<v[:,1].max()+4))
        if len(j):
            d=R.signed(shapes[k],m[j][:,[0,2]]);w=d<best[j];best[j[w]]=d[w];who[j[w]]=ids[k]
    s=best<4; u,c=np.unique(who[s],return_counts=True);o=np.argsort(-c)[:6]
    print(n,'hanging faces within 4 m',s.sum(),[(keys[u[i]-1],live[keys[u[i]-1]]['use'][:12],int(c[i])) for i in o])
