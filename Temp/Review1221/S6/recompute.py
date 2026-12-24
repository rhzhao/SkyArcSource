import csv,glob,json,statistics as st,sys,collections
V='/Volumes/SkyArcStorage'
def rd(p): return list(csv.DictReader(open(p)))
def sprint():
    base=V+'/Deliveries/Sprint217/Duo/Holdout'
    runs=rd(base+'/runs.csv'); out={}
    for r in runs:
        f=rd(f"{base}/Raw/{r['name']}/data/flight.csv")
        pts=[(float(x['t']),float(x['present_s'])) for x in f]
        iv=[(t,(p-pp)*1000) for (tp,pp),(t,p) in zip(pts,pts[1:]) if float(t)>=0 and pp>0 and p>0]
        def mean(a,b): v=[d for t,d in iv if a<=t<b]; return st.mean(v)
        out[(int(r['block']),int(r['slot']))]=dict(all=mean(0,21.0001),W1=mean(6.18,7.18),dome=mean(8.6,9.6),lake=mean(14.3,15.3),heat=''.join(sorted({x['thermal'] for x in f if float(x['t'])>=0})),n=len(iv))
    print('[217] runs',len(out),'dome slower than lake',sum(v['dome']>v['lake'] for v in out.values()),'min reverse gap',min(v['dome']-v['lake'] for v in out.values()))
    for k in ('all','W1','dome','lake'):
        d=[out[(b,2)][k]-out[(b,0)][k] for b in range(4)]
        print(f'[217] {k}: first {st.mean(out[(b,0)][k] for b in range(4)):.2f} third {st.mean(out[(b,2)][k] for b in range(4)):.2f} diff {st.mean(d):+.2f} per block',[round(x,2) for x in d])
    print('[217] heat first/third',[(out[(b,0)]['heat'],out[(b,2)]['heat']) for b in range(4)])
def dusk210():
    root=V+'/Diagnostics/Dusk201/phone206'
    res={}
    for d in sorted(glob.glob(root+'/*/city-*/run.json')):
        lab=d.split('/')[-3]; m=json.load(open(d))
        if not (len(lab)==3 and lab[1:].isdigit()) or lab[0]=='c': continue
        rows=rd(d[:-8]+'data/flight.csv')
        tot=collections.defaultdict(lambda:[0,0.0,0,0])
        for i in ('20','21'):
            fr=[r for r in rows if r['id']==i and float(r['t'])>=0]
            p=[float(r['present_s']) for r in fr]
            for key in (i,'core'):
                t=tot[key]; t[0]+=len(p)-1; t[1]+=p[-1]-p[0]; t[2]+=sum(int(r['streaming']) for r in fr); t[3]+=len(fr)
        res[lab]=(m['arm'],{k:(1000*v[1]/v[0],100*v[2]/v[3]) for k,v in tot.items()},''.join(sorted({r['thermal'] for r in rows})))
    groups=collections.defaultdict(list)
    for lab in sorted(res): groups[lab[0]].append(lab)
    for i in ('20','21','core'):
        g_=[];aa=[]
        for g,labs in groups.items():
            if len(labs)!=4: continue
            q=[res[l] for l in labs]; seq=''.join(str(x[0]) for x in q)
            A=[x[1][i] for x in q if x[0]==0]; B=[x[1][i] for x in q if x[0]==3]
            if seq=='0000': A=[q[0][1][i],q[3][1][i]];B=[q[1][1][i],q[2][1][i]]
            if not B: continue
            drift=max(abs(a[0]-b[0])/((a[0]+b[0])/2) for a,b in (A,B))
            heat={x[2] for x in q}
            sd=abs(st.mean(a[1] for a in A)-st.mean(b[1] for b in B))
            a=st.mean(x[0] for x in A);b=st.mean(x[0] for x in B)
            ok= heat=={'2'} and drift<.1 and sd<=10
            if ok: (aa if seq=='0000' else g_).append((g,a-b,100*(a-b)/b,a,b))
        print(f'[210] leg {i}: valid {len(g_)} median ms saved {st.median(x[1] for x in g_):.3f} fps gain% {st.median(x[2] for x in g_):.2f} fpsA {st.median(1000/x[3] for x in g_):.3f} fpsB {st.median(1000/x[4] for x in g_):.3f} AAmax {max((abs(x[1]) for x in aa),default=0):.2f}')
    f=[1000/v[1]['core'][0] for v in res.values() if v[0]==0]
    print('[210] baseline core fps across launches min/med/max %.1f %.1f %.1f (n=%d); streaming%% median %.1f'%(min(f),st.median(f),max(f),len(f),st.median(v[1]['core'][1] for v in res.values() if v[0]==0)))
def cmp192():
    rows=rd(V+'/Deliveries/Compare159-188-192/data/legs.csv')
    print('[192] legs.csv cols',list(rows[0])[:12], len(rows))
def mat():
    base=V+'/Diagnostics/Materials211/checked_flight'
    arms=collections.defaultdict(list)
    for d in sorted(glob.glob(base+'/*/*/raw.csv')):
        seq,slot=d.split('/')[-3:-1]; arm=slot[-1]
        rows=rd(d)
        fr=[r for r in rows if int(r['ms'])>=0]
        v=sorted(float(r['gpu_ms']) for r in fr)
        ids=collections.defaultdict(list)
        for r in fr: ids[r['id']].append(float(r['gpu_ms']))
        arms[arm].append((seq,st.mean(v),{k:st.mean(x) for k,x in ids.items()},len(fr),{r['heat'] for r in fr}))
    for a,l in arms.items(): print('[211]',a,'runs',len(l),'frames',[x[3] for x in l],'means',[round(x[1],3) for x in l],'median',round(st.median(x[1] for x in l),3),'heat',set().union(*[x[4] for x in l]))
    A=st.median(x[1] for x in arms['A']);B=st.median(x[1] for x in arms['B'])
    print('[211] median-of-runs A %.3f B %.3f drop %.2f%%'%(A,B,100*(A-B)/A))
    for i in sorted(arms['A'][0][2]):
        a=st.median(x[2][i] for x in arms['A']);b=st.median(x[2][i] for x in arms['B']); print('[211]  id',i,round(a,2),'->',round(b,2),'%.2f%%'%(100*(a-b)/a))
def d189():
    base=V+'/Diagnostics/0.10.19/metal/phone'
    pairs=collections.defaultdict(list)
    for d in sorted(glob.glob(base+'/flight*/data/flight.csv')):
        batch=d.split('/')[-3]
        g=collections.defaultdict(lambda:collections.defaultdict(list))
        for r in rd(d):
            if r['block'] in ('A','D'): g[(r['id'],r['block'])][int(r['slot'])].append(r)
        for (i,arm),s in g.items():
            if len(s)!=4: continue
            q=[]
            for k in sorted(s):
                fr=s[k]; ms=[r for r in fr if float(r['segment_s'])>=1.0]
                p=[float(r['present_s']) for r in ms]
                if len(p)<2 or min(p)<=0: break
                q.append((fr[0]['variant'],(len(p)-1)/(p[-1]-p[0]),{r['thermal'] for r in fr},100*sum(int(r['streaming']) for r in ms)/len(ms)))
            if len(q)!=4: continue
            seq=''.join(x[0] for x in q)
            if seq=='AAAA': A=[q[0],q[3]];D=[q[1],q[2]]
            else: A=[x for x in q if x[0]=='A']; D=[x for x in q if x[0]=='D']
            if len(A)!=2 or len(D)!=2: continue
            drift=max(abs(a[1]-c[1])/((a[1]+c[1])/2) for a,c in (A,D))
            if drift>=.1 or set().union(*[x[2] for x in q])!={'2'} or abs(st.mean(x[3] for x in A)-st.mean(x[3] for x in D))>10: continue
            pairs[(i,'AA' if seq=='AAAA' else 'D')].append(st.mean(x[1] for x in D)-st.mean(x[1] for x in A))
    for i in ('03','06','07','11','17','20','21','25'):
        d=pairs[(i,'D')];a=pairs[(i,'AA')]
        print(f'[189] {i}: D n={len(d)} median {st.median(d):+.3f} range {min(d):+.2f}..{max(d):+.2f}  AA n={len(a)} absmax {max(map(abs,a),default=0):.2f}')
def sea218():
    base=V+'/Diagnostics/Metal217/duo-now/runs'
    res={}
    for n in ['dSE1%d'%i for i in range(1,5)]+['dSE2%d'%i for i in range(1,5)]+['refT1%d'%i for i in range(1,5)]:
        [f]=glob.glob(f'{base}/{n}/*/data/flight.csv') or glob.glob(f'{base}/{n}/data/flight.csv')
        rows=rd(f)
        pts=[(float(x['t']),float(x['present_s']),x['thermal']) for x in rows]
        def fps(a,b):
            p=[pp for t,pp,_ in pts if a<=t<b and pp>0]; return (len(p)-1)/(p[-1]-p[0])
        res[n]=(fps(0,22),fps(18.6,22),fps(0,18.5),''.join(sorted({h for t,_,h in pts if t>=0})))
    for blk,a,b in (('dSE1 ABBA',('dSE11','dSE14'),('dSE12','dSE13')),('dSE2 BAAB',('dSE22','dSE23'),('dSE21','dSE24'))):
        for k,nm in enumerate(('full','after18.6s','before18.5s')):
            x=st.mean(res[n][k] for n in a);y=st.mean(res[n][k] for n in b)
            print(f'[218] {blk} {nm}: A {x:.2f} SEA {y:.2f} diff {y-x:+.2f}')
    for k,nm in enumerate(('full','after18.6s','before18.5s')):
        v=[res['refT1%d'%i][k] for i in range(1,5)]
        print(f'[218] ref AAAA {nm}: ',[round(x,2) for x in v],'spread %.2f'%(max(v)-min(v)))
    print('[218] heat',{res[n][3] for n in res})

def c192():
    base=V+'/Deliveries/Compare159-188-192/telemetry'
    out={}
    for n,p in (('188','188/balanced/run1'),('192a','192/balanced/run1'),('192b','192/balanced/closing'),('188n','188/native/run1'),('192n','192/native/run1'),('192n2','192/native/closing2')):
        rows=rd(f'{base}/{p}/timing/flight.csv')
        legs=collections.defaultdict(list)
        for r in rows:
            if float(r['t'])>=0: legs[r['id']].append((float(r['present_s']),r['thermal']))
        def agg(ids):
            n_=0;s=0
            for i in ids:
                p_=[a for a,_ in legs[i] if a>0]; n_+=len(p_)-1; s+=p_[-1]-p_[0]
            return n_/s
        same=[f'{i:02d}' for i in list(range(1,29))+list(range(43,57))]
        out[n]=(agg(same),agg([f'{i:02d}' for i in range(1,57)]),''.join(sorted({h for v in legs.values() for _,h in v})))
        print(f'[192] {n}: same-light42 {out[n][0]:.2f} all56 {out[n][1]:.2f} heat {out[n][2]}')
    for a,b in (('192a','188'),('192b','188'),('192n','188n'),('192n2','188n')):
        print(f'[192] {a} vs {b}: {100*(out[a][0]/out[b][0]-1):+.1f}%')
def night():
    root=V+'/Diagnostics/7h-20261218/results'
    for tag in ('land-base','night-base','cache-base','final-base'):
        try: rows=rd(f'{root}/{tag}/timing/gate/screen.csv')
        except Exception as e: print(tag,e); continue
        for r in rows:
            if r['arm'] in ('D','N') and r['mode']=='flight' and r['id'] in ('11','25','48','49','54') :
                print('[gate]',tag,r['id'],r['arm'],'heat',r['heat'],'n',r['n'],'aa',r['aa'],'gain_ms',r['gain_ms'][:5],'aa_abs',r['aa_abs_ms'][:5],'gain_fps',r['gain_fps'][:5],r['result'])

for f in (sys.argv[1:] or ['sprint','dusk210','mat','d189','sea218','c192','night']):
    try: globals()[f]()
    except Exception as e: print(f,'ERR',repr(e))
