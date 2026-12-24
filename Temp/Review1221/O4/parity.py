import numpy as np, collections, csv
from n575 import M
from pairlib import load, nd, X, Y
rows=list(csv.DictReader(open(f'{M}n62-N/draws.csv')))
def starts(s,r):
    d=collections.defaultdict(list)
    for x in rows:
        if x['serial']==s and int(x['rep'])==r: d[int(x['page'])].append((int(x['first_index'])//3,int(x['end_index'])//3))
    return d
def pairs(s,r=0,minpx=6):
    A=load('n62-N',s,r); k=A['key']; q=k&0xffffff; h=k!=0; nx,ny=nd(A); d=starts(s,r)
    # per-triangle reference normal & point from same-tri quads
    out=collections.defaultdict(lambda:[0,0,0.])
    for dd,n,ix in ((A['ddx'],nx,(slice(None),X)),(A['ddy'],ny,(Y,slice(None)))):
        qq=q[ix]; hh=h[ix]; N=A['n']; N2=N[ix]
        c=h&hh&(q<qq)&(qq-q==1)
        cop=((N*N2).sum(-1)>0.99999)
        c&=cop
        e=(dd==n).all(-1)
        ys,xs=np.nonzero(c)
        for a,m in zip(q[ys,xs],e[ys,xs]): v=out[int(a)]; v[0]+=1; v[1]+=int(m)
    rec=[]
    for a,(c,m,_) in out.items():
        if c<minpx: continue
        pg=a>>19; t=a&0x7ffff
        st=[u for u in d[pg] if u[0]<=t<u[1]]
        if not st: continue
        rec.append((pg,t,t-st[0][0],c,m/c))
    return np.array(rec)
if __name__=='__main__':
    allr=[]
    for s in ['211','325','490','534','565','575']:
        R=pairs(s); 
        if len(R)==0: continue
        f=R[:,4]; hi=f>=.9; lo=f<=.1
        allr.append(R); print(s,len(R),'merged',hi.sum(),'unmerged',lo.sum(),'mid',(~hi&~lo).sum())
    R=np.concatenate(allr); f=R[:,4]
    for name,col in (('draw-local',2),('page',1)):
        t=R[:,col].astype(int)
        for k in (2,3,4,8,16,32):
            print(name,'mod',k,[f'{(f[t%k==j]>=.9).mean():.2f}/{(t%k==j).sum()}' for j in range(k)])
