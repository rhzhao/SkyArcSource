import csv,math,collections
B='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/'
F={}
for r in csv.DictReader(open(B+'B1/mirror_checked/flags.csv')):
    F[(int(r['page']),int(r['tile']))]=(r['reach'],float(r['cx']),float(r['cy']),float(r['cz']),float(r['radius']))
V={v['serial']:v for v in csv.DictReader(open(B+'D1/data/views.csv'))}
A=collections.defaultdict(lambda:collections.Counter())
for r in csv.DictReader(open(B+'D1/data/raw.csv')):
    k=(r['serial'],int(r['page']),int(r['tile'])); c=A[k]
    n=int(r['triangles']); c['tri']+=n
    if r['face']=='outside': c['out']+=n
    elif r['bin'] in('zero','lt025','025to1'): c['sub1']+=n
    c['nocentre']+=int(r['zero_center_triangles'])
    c['px']+=int(r['facade_only_pixels']); c['win']+=int(r['facade_only_winning_triangles'])
for s in ('211','325','490','565'):
    v=V[s]; e=[float(v['eye_world_'+a]) for a in 'xyz']
    T=[(F[(p,t)],c) for (ss,p,t),c in A.items() if ss==s]
    tot=sum(c['tri'] for _,c in T)
    print('\n== frame',s,'tri',tot,'tiles',len(T),'px',sum(c['px'] for _,c in T),'win',sum(c['win'] for _,c in T))
    z=[c for _,c in T if c['px']==0]
    o=[c for _,c in T if c['tri']==c['out']]
    print(' tiles fully off-screen',len(o),sum(c['tri'] for c in o),f"{sum(c['tri'] for c in o)/tot:.1%}")
    print(' tiles with 0 winning px',len(z),sum(c['tri'] for c in z),f"{sum(c['tri'] for c in z)/tot:.1%}")
    for lim in (100,500):
        y=[c for _,c in T if c['px']<lim]; print(f' tiles <{lim}px',len(y),sum(c['tri'] for c in y),sum(c['px'] for c in y))
    H=collections.defaultdict(collections.Counter)
    for (re,cx,cy,cz,rad),c in T:
        d=math.dist(e,(cx,cy,cz)); near=max(0,d-rad)
        b=next((x for x in (250,500,1000,1500,2000,3000,5000) if near<x),99999)
        H[b].update(c); H[b]['tiles']+=1
    print(' near-dist<  tiles      tri   share  on-screen    sub1px   px     tri/px  win')
    for b in sorted(H):
        c=H[b]; on=c['tri']-c['out']
        print(f"  {b:6d} {c['tiles']:5d} {c['tri']:9d} {c['tri']/tot:6.1%} {on:9d} {c['sub1']:9d} {c['px']:7d} {on/max(1,c['px']):6.2f} {c['win']:7d}")
    R=collections.defaultdict(collections.Counter)
    for (re,*_),c in T: R[re].update(c)
    for re,c in R.items(): print('  reach',re,dict(c))
print('\n#### detail cutoffs (center distance, like range(): dist<=reach*ratio+radius)')
for s in ('211','325','490','565'):
    v=V[s]; e=[float(v['eye_world_'+a]) for a in 'xyz']
    T=[(F[(p,t)],c) for (ss,p,t),c in A.items() if ss==s]
    tot=sum(c['tri'] for _,c in T); pxt=sum(c['px'] for _,c in T)
    for q in (1500,1000,700,450):
        cut=collections.Counter()
        for (re,cx,cy,cz,rad),c in T:
            if re=='inf': continue
            lim={'2500':q,'5000':2*q,'10000':4*q}[re]
            if math.dist(e,(cx,cy,cz))>lim+rad: cut.update(c)
        print(s,q,'cut tri',cut['tri'],f"{cut['tri']/tot:.1%}",'px',cut['px'],f"{cut['px']/pxt:.2%}")
