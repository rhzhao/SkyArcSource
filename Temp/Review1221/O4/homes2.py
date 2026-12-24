import numpy as np, collections
from homes import *
def feat(x,y):
    P=world(x,y); e,t=tri(P)
    if t is None or e>.03: return None
    xx,yy=x^1,y^1
    if yy>=H: return None
    Px,Py=world(xx,y),world(x,yy); ex,tx=tri(Px); ey,ty=tri(Py)
    i,j=t; n=cache[i][6][j]; view=eye+org-P; n=n if n@view>=0 else -n
    dx=(Px-P)*(1 if x%2==0 else -1); dy=(Py-P)*(1 if y%2==0 else -1)
    m=np.cross(dy,dx); m/=np.linalg.norm(m)+1e-30; m=m if m@view>=0 else -m
    same=(tx==t and ex<.03, ty==t and ey<.03)
    # connected to the same welded component edge?
    def link(u,q):
        if u is None or q>.03 or u[0]!=i: return 0
        return len(set(cache[i][1][j])&set(cache[i][1][u[1]]))
    return n@sun,m@sun,same,link(tx,ex),link(ty,ey),abs(n@m)
rng=np.random.default_rng(1)
hy,hx=np.nonzero(~has&(Z>0)); s0=C  # sample pixels near kit homes
ys,xs=np.nonzero(d&~has); amp=np.abs(a0-a1)[...,:3].mean(2)
D=[(x,y,feat(x,y)) for y,x in zip(ys,xs)]; D=[r for r in D if r[2]]
n=0; Cn=[]; order=rng.permutation(len(hy))
for q in order:
    x,y=int(hx[q]),int(hy[q])
    if d[y,x]: continue
    f=feat(x,y)
    if f is None: continue
    n+=1
    if not (f[2][0] and f[2][1]): Cn.append((x,y,f))
    if n>=2500: break
print('random kit px',n,'cross-triangle',len(Cn))
fl=lambda f: (f[0]>.02)!=(f[1]>.02)
sm=lambda f: f[5]>.999
for nm,S in (('all diff',D),('diff>=20',[r for r in D if amp[r[1],r[0]]>=20]),('diff<5',[r for r in D if amp[r[1],r[0]]<5]),('control cross',Cn)):
    print(nm,len(S),'sign(face.sun)!=sign(mixed.sun): %.3f'%np.mean([fl(r[2]) for r in S]),' face~=mixed(<2.6deg): %.3f'%np.mean([sm(r[2]) for r in S]),'cross-tri %.3f'%np.mean([not(r[2][2][0] and r[2][2][1]) for r in S]))
B=[r for r in D if amp[r[1],r[0]]>=20 and fl(r[2])]
c=collections.Counter()
for x,y,f in B:
    l0,l1=a0[y,x,:3].mean(),a1[y,x,:3].mean(); lit='face' if f[0]>f[1] else 'mixed'
    c[('bright state should be '+lit, 'rep0 bright' if l0>l1 else 'rep1-3 bright')]+=1
print(c)
al=a0[...,:3].mean(2)-a1[...,:3].mean(2)
for th in (0,2,8,20,64):
    m=d&(np.abs(al)>th); print('|lum diff|>',th,'rep0 brighter',(al[m]>0).sum(),'darker',(al[m]<0).sum(), 'facade part',(al[m&has]>0).sum(),(al[m&has]<0).sum())
