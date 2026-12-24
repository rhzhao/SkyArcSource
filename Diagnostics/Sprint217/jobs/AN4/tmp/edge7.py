from geometry import *
a,ids,c,n=load(4,0,67000)
ext=load(3,0,68273)
ext[1][:,0]+=2000000
a,ids,c,n=[np.concatenate([x,y]) for x,y in zip((a,ids,c,n),ext)]
trace=tracer(a)
leg=7
eye,uv=setup(leg)
found=[]
for b in [[1/3]*3,[.7,.15,.15],[.1,.8,.1],[.1,.1,.8],[.45,.45,.1],[.45,.1,.45],[.1,.45,.45]]:
 p=np.einsum('ijk,j->ik',a,b)
 d=np.linalg.norm(p-eye,axis=1)
 s=uv(p)
 v=unit(p-eye); r=v-2*np.sum(v*n,axis=1)[:,None]*n
 q=p+np.where(r[:,1,None]<-.0001,np.clip((20-p[:,1,None])/np.minimum(-.0001,r[:,1,None]),0,600),600)*r
 end=uv(q)
 jj=np.flatnonzero(np.isin(ids[:,2],[32,37,63])&(s[:,0]>-1)&(s[:,0]<1)&(s[:,2]>.55)&(np.abs(s[:,1])<1)&(end[:,0]<-0.99))
 for j in jj:
    normal=n[j] if n[j]@v[j]<0 else -n[j]
    o=p[j]+normal*.11
    h=trace(o,r[j],.11,1000)
    if not h:continue
    t,k=h[0]
    s1=uv(o+r[j]*t)
    if s1[0]>=-1:continue
    occ=trace(eye,v[j],.55,d[j]-.002)
    found.append((len(occ),float(s1[0]),len(h),ids[j].tolist(),ids[k].tolist(),t,b,uv(a[k])[:,0].tolist()))
print(len(found),sorted(found)[:6])
