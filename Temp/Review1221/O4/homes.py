import numpy as np, collections
from n575 import *
from kit import sites, inst, models
a0,a1=img('n61-F',575,0),img('n61-F',575,1); d=(a0!=a1).any(2)
k=aux('n62-N',575,0)['key']; has=k!=0
Z=np.fromfile(f'{M}n61-F/data/575-0000-mainZ.bin',np.float32).reshape(H,W)
g=np.fromfile(f'{M}n61-F/data/575-0000-globals.bin',np.float32); inv=g[16:32].reshape(4,4).astype(np.float64); eye=g[80:83].astype(np.float64); org=g[84:87].astype(np.float64); sun=g[88:91].astype(np.float64)
def world(x,y):
    v=np.array([(x+.5)/W*2-1,1-(y+.5)/H*2,Z[y,x],1.])@inv; return v[:3]/v[3]+org
C=np.array([s[0] for s in sites]); R=np.array([np.hypot(s[1],s[2])*.75+2 for s in sites])
cache={}
def tri(P):
    best=(9,None)
    for i in np.nonzero(np.hypot(*(C[:,[0,2]]-P[[0,2]]).T)<R)[0]:
        if i not in cache:
            p,ix,mk=inst(sites[i]); a,b,c=p[ix[:,0]],p[ix[:,1]],p[ix[:,2]]; n=np.cross(b-a,c-a); L=np.linalg.norm(n,axis=1); ok=L>1e-9; cache[i]=(p,ix,mk,a,b,c,n/np.maximum(L,1e-9)[:,None],ok)
        p,ix,mk,a,b,c,n,ok=cache[i]
        dp=np.abs(((P-a)*n).sum(1)); 
        # barycentric with slack
        v0,v1,v2=b-a,c-a,P-a; d00=(v0*v0).sum(1);d01=(v0*v1).sum(1);d11=(v1*v1).sum(1);d20=(v2*v0).sum(1);d21=(v2*v1).sum(1); den=np.maximum(d00*d11-d01*d01,1e-12)
        v=(d11*d20-d01*d21)/den;w=(d00*d21-d01*d20)/den; s=np.minimum.reduce([v,w,1-v-w]); 
        out=np.maximum(-s,0)*np.sqrt(np.maximum(d00,d11))
        q=np.where(ok,dp+out,9); j=q.argmin()
        if q[j]<best[0]: best=(q[j],(i,j))
    return best
if __name__=='__main__':
    nf=np.argwhere(d&~has); got=0; st=collections.Counter(); rows=[]
    for y,x in nf:
        P=world(x,y); e,t=tri(P)
        if t is None or e>.03: st['not kit']+=1; continue
        got+=1
        xx,yy=x^1,y^1
        if yy>=H: continue
        Px,Py=world(xx,y),world(x,yy); ex,tx=tri(Px); ey,ty=tri(Py)
        i,j=t; n=cache[i][6][j]; view=eye+org-P; n=n if n@view>=0 else -n
        dx=(Px-P)*(1 if x%2==0 else -1); dy=(Py-P)*(1 if y%2==0 else -1)
        m=np.cross(dy,dx); m/=np.linalg.norm(m); m=m if m@view>=0 else -m
        def share(u,e2):
            if u is None or e2>.03: return 'offkit'
            if u==t: return 'same'
            if u[0]!=t[0]: return 'othersite'
            ix=cache[i][1]; c=len(set(ix[j])&set(ix[u[1]])); b=abs(cache[i][6][j]@cache[i][6][u[1]])<.99
            return ('bent' if b else 'flat')+f'-share{c}'
        r=(share(tx,ex),share(ty,ey)); lum0,lum1=a0[y,x,:3].mean(),a1[y,x,:3].mean()
        rows.append((x,y,n@sun,m@sun,lum0,lum1,r)); st[r]+=1
    print('nonfacade',len(nf),'on kit homes',got); 
    for a,b in st.most_common(25): print(b,a)
    big=[r for r in rows if abs(r[4]-r[5])>=20]
    print('big',len(big))
    for r in big: print(r[0],r[1],'face n.sun %.3f | mixed n.sun %.3f | lum rep0 %.0f rep1 %.0f'%r[2:6],r[6])
