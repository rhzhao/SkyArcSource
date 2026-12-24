import csv,math
R=[r for r in csv.DictReader(open('/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-3/crates/sky-world/src/battle/registry/registry.csv')) if r['state']!='retired']
B=[(int(r['id']),*[float(r[k]) for k in('x','base','z','hx','height','hz','ax','az')]) for r in R]
def slab(a,d,h,lo,hi):
    t,e=0,1
    for o,v,l,u in((a[0],d[0],-h[0],h[0]),(a[1],d[1],lo,hi),(a[2],d[2],-h[1],h[1])):
        if abs(v)<1e-9:
            if o<l or o>u:return
            continue
        p,q=(l-o)/v,(u-o)/v; t=max(t,min(p,q)); e=min(e,max(p,q))
    return t if t<=e else None
for tid in(29,74):
    b=next(b for b in B if b[0]==tid); c=(b[1],b[2]+b[5]/2,b[3])
    for h in(150,250,400,600,850):
        bad=0
        for k in range(24):
            w=k*math.tau/24; r=math.sqrt(4500**2-h*h); a=(c[0]+r*math.sin(w),c[1]+h,c[2]-r*math.cos(w)); d=[c[i]-a[i] for i in range(3)]
            best=(9,0)
            for i,x,y,z,hx,H,hz,ax,az in B:
                L=lambda X,Z:(X*ax+Z*az,-X*az+Z*ax)
                o=L(a[0]-x,a[2]-z); q=L(d[0],d[2])
                t=slab((o[0],a[1],o[1]),(q[0],d[1],q[1]),(hx,hz),y,y+H)
                if t is not None:best=min(best,(t,i))
            bad+=best[1]!=tid
        print(tid,h,f'{bad}/24 blocked by another building box')
