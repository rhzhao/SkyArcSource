import csv,math,collections
B='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/'
F={}
for r in csv.DictReader(open(B+'B1/mirror_checked/flags.csv')):
    F[(int(r['page']),int(r['tile']))]=(r['reach'],float(r['cx']),float(r['cy']),float(r['cz']),float(r['radius']))
print('tiles by reach',collections.Counter(v[0] for v in F.values()))
import statistics as S
for k in ('2500','5000','10000'):
    R=[v[4] for v in F.values() if v[0]==k]; print(k,'radius median',round(S.median(R)),'min',round(min(R)),'max',round(max(R)))
V={v['serial']:v for v in csv.DictReader(open(B+'D1/data/views.csv'))}
A=collections.defaultdict(collections.Counter)
for r in csv.DictReader(open(B+'D1/data/raw.csv')):
    c=A[(r['serial'],int(r['page']),int(r['tile']))]; c['tri']+=int(r['triangles']); c['px']+=int(r['facade_only_pixels'])
    if r['face']=='outside': c['out']+=int(r['triangles'])
for s in ('211','325','490','565'):
    v=V[s]; e=[float(v['eye_world_'+a]) for a in 'xyz']
    T=[(F[(p,t)],c) for (ss,p,t),c in A.items() if ss==s]
    tot=sum(c['tri'] for _,c in T); pxt=sum(c['px'] for _,c in T)
    print(s,'eye',[round(x) for x in e],'max tile dist',round(max(math.dist(e,f[1:4]) for f,_ in T)))
    for k,m in (('2500',1000),('5000',2000),('10000',4000)):
        cut=collections.Counter()
        for (re,cx,cy,cz,rad),c in T:
            if re==k and math.dist(e,(cx,cy,cz))>m+rad: cut.update(c)
        print('  layer',k,'->',m,'cut tri',cut['tri'],f"{cut['tri']/tot:.1%} (off-screen part {cut['out']})",'px',cut['px'],f"{cut['px']/pxt:.2%}")
