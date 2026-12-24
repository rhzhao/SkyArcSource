"""Offline, target-only clock alignment and shader attribution. Uses only files named below."""
from extract import *
import bisect,math
from decimal import Decimal
from statistics import median
from typing import NamedTuple
V,F='Vertex','Fragment'
MAIN,MIRROR='Survey and flight','Planar reflection'
SCALE,SHARP,FINAL='MFX_SCALE_SHADER_V1_FRAG','MFX_SHARPEN_SHADER_V1_FRAG','compose_fs'
P=D/'work/f231/graphics/src/apple'
def ns(s):
    q=Decimal(s)*10**9
    need(q==int(q),'sub-ns input')
    return int(q)
def qtile(xs,p):
    return sorted(xs)[max(0,math.ceil(len(xs)*p)-1)]
def union(span):
    last=total=0
    for a,b in sorted(span):
        need(0<=a<b,'nonpositive span')
        total+=max(0,b-max(last,a))
        last=max(last,b)
    return total
def ix(rows):
    return {int(r['serial']):r for r in rows}
class Sample(NamedTuple):
    line:int
    a:int
    b:int
    name:str
    ch:str
    percent:str
    lo:int
    hi:int
    @property
    def fn(self):return self.name.split(' (')[0]
    @property
    def d(self):return self.b-self.a
class Part(NamedTuple):
    a:int
    b:int
    serial:int
    cmd:str
    enc:str
    stage:str
    ch:str
    eligible:bool
    @property
    def d(self):return self.b-self.a
    def contains(self,r):return self.a<=r.a and r.b<=self.b
def fresh(args,default):
    out=(ROOT/(args[0] if args else default)).resolve()
    need(out.parent==ROOT and not out.exists(),'fresh local output')
    out.mkdir()
    return out
def load_data(where):
    identity_data=identity()
    app=js(R/'data/nora219.json')
    need(app['diag231']==dict(error='',selected=1,sha256='') and app['selectors']==1 and app['lab']['libs']['daylight']['id']==2 and
         (app['run'],app['model'],app['os'],app['gpu'])==('ArcF231-F-1221025525-9724','iPhone19,4','27.3','Apple A20 Pro GPU'),'app identity')
    need(app['lab']['resources']=='b7223c8befd5f07a' and app['lab']['content']=='9000037dfb342b05','scene identity')
    stamp=js(where/'checks.json')
    need(stamp['target']==identity_data,'run mismatch')
    for s,desc in stamp['tables'].items():
        digest(where/(s+'.csv'),desc['output'])
        need(Path(desc['path'])==M/('metal-shader-profiler-'+s+'.xml'),'path mismatch')
        digest(Path(desc['path']),desc['sha256'])
    for source in ('scene.rs','pipeline.rs','render.rs','trial.rs'):
        digest(P/source)
    flight,nora,route=[rows(R/'data'/(x+'.csv')) for x in ('flight','nora','route218')]
    frames={}
    for i,(f,n,w) in enumerate(zip(flight,nora,route),1):
        s,a,b=ns(n['submit_s']),ns(f['gpu_start_s']),ns(f['gpu_end_s'])
        need(s<=a<b and (i==1 or (frames[i-1]['submit']<s and frames[i-1]['a']<a and frames[i-1]['b']<b)),'nonmonotone completion')
        need(w['resources']==app['lab']['resources'] and n['planar']==w['planar'] and n['uploads']==w['uploads'] and n['charged_bytes']==w['charged'],'scene mismatch')
        frames[i]=dict(serial=i,t=f['t'],scene=f['scene'],submit=s,a=a,b=b,planar=int(n['planar']),uploads=int(n['uploads']),charged_bytes=int(n['charged_bytes']),
                       thermal=int(f['thermal']),power=n['battery_state'],base_tris=int(w['base_tris']),base_draws=int(w['base_draws']),
                       face_tris=int(w['face_tris']),face_draws=int(w['face_draws']))
    reg=defaultdict(list)
    for row in rows(where/'shader-list.csv'):
        need(row['gpu']=='A20 Pro' and not row['label'] and row['name']==row['pso-name'],'registry schema')
        reg[(row['shader-type'],row['name'])].append(row)
    samples=[]
    with (where/'intervals.csv').open(newline='') as f:
        for i,r in enumerate(csv.DictReader(f),2):
            n,c=r['name'],r['shader-type']
            need(r['gpu']=='A20 Pro' and r['event-name']=='Shader Timeline' and not r['label'] and not r['total-kick-percent'] and
                 r['channel-name']==c and r['pso-label']==n and (c,n) in reg,'shader metadata')
            a,d=int(r['start']),int(r['duration'])
            p=ns(r['percent-of-kick'])
            need(p>0 and d>0,'missing duration or percent')
            # For observed p=floor(1e11*d/D), solve exactly over positive integer nanoseconds.
            lo,hi=d*10**11//(p+1)+1,d*10**11//p
            need(lo<=hi,'inconsistent samples')
            samples.append(Sample(i,a,a+d,n,c,r['percent-of-kick'],lo,hi))
    samples.sort(key=lambda x:(x.a,x.b,x.line))
    return identity_data,frames,reg,samples
def align_clocks(samples,frames,out):
    """Stage A uses no command or encoder data. Composites are grouped between consecutive sharpen passes."""
    fs=[r for r in samples if r.ch==F]
    passes={n:[r for r in fs if r.fn==n] for n in ('fs',SCALE,SHARP,FINAL)}
    m=len(passes[SHARP])
    need(len(passes[SCALE])==len(passes['fs'])==m and m>0,'pass counts')
    groups=[[] for _ in range(m)]
    anchors=[r.a for r in passes[SHARP]]
    for r in passes[FINAL]:
        g=bisect.bisect_right(anchors,r.a)-1
        need(g>=0 and passes[SHARP][g].b<=r.a,'compose before sharpen')
        groups[g].append(r)
    for i,(post,scale,sharp,comp) in enumerate(zip(passes['fs'],passes[SCALE],passes[SHARP],groups)):
        need(comp and post.a<scale.a<sharp.a<comp[0].a and (i==m-1 or comp[-1].b<=passes['fs'][i+1].a),'nonsequential final stages')
    ends=[f['b'] for f in frames.values()]
    scans=[]
    best={}
    for n,seq in [('post',passes['fs']),('scale',passes[SCALE]),('sharp',passes[SHARP]),('last_compose',[c[-1] for c in groups])]:
        scores=[]
        for k in range(len(ends)-m+1):
            offsets=[end-r.b for end,r in zip(ends[k:k+m],seq)]
            center=median(offsets)
            res=[abs(a-center) for a in offsets]
            scores.append(dict(seq=n,lag=k,first_serial=k+1,last_serial=k+m,offset_ns=center,mad_ns=median(res),
                               p95_abs_ns=qtile(res,.95),p99_abs_ns=qtile(res,.99),max_abs_ns=max(res)))
        scores.sort(key=lambda t:t['mad_ns'])
        need(scores[0]['mad_ns']<scores[1]['mad_ns'],'clock lag ambiguous')
        scans.extend(scores)
        best[n]=scores[:2]
    write(out/'lags.csv',scans)
    lag=best['last_compose'][0]['lag']
    need(all(v[0]['lag']==lag for v in best.values()),'anchor disagreement')
    offsets=[ends[lag+i]-c[-1].b for i,c in enumerate(groups)]
    origin=median(offsets)
    # Use first half only to estimate the translation, test every end against all GPU completion stamps.
    fit=median(offsets[:m//2])
    aligned=[]
    assigned={}
    stage={r.line:lag+i+1 for n in ('fs',SCALE,SHARP) for i,r in enumerate(passes[n])}
    stage.update({r.line:lag+i+1 for i,rs in enumerate(groups) for r in rs})
    for i,g in enumerate(groups):
        serial=lag+i+1
        row=frames[serial]
        pred=fit+g[-1].b
        distances=sorted((abs(e-pred),j+1) for j,e in enumerate(ends))
        need(distances[0][1]==serial and distances[0][0]<distances[1][0],'holdout nearest completion mismatch')
        aligned.append(dict(serial=serial,t=row['t'],compose_n=len(g),compose_last_end=g[-1].b,submit_ns=row['submit'],
                            gpu_start_ns=row['a'],gpu_end_ns=row['b'],end_minus_last_ns=offsets[i],end_minus_first_ns=row['b']-g[0].b,
                            fit_split='fit' if i<m//2 else 'test',translation_error_ns=row['b']-pred,
                            runner_up_abs_ns=distances[1][0]))
    write(out/'anchors.csv',aligned)
    scale_starts=[r.a for r in passes[SCALE]]
    post_ends=[r.b for r in passes['fs']]
    for r in fs:
        s=stage.get(r.line)
        if s is None:
            i=bisect.bisect_left(scale_starts,r.b)
            j=bisect.bisect_left(post_ends,r.b)
            need(i==j<m,'post and scale grouping disagreement')
            s=lag+i+1
        assigned[r.line]=s
    # Independent grouping, using no part/encoder data. Match only scene fragments.
    sub=defaultdict(list)
    for r in fs:
        if r.fn not in {'fs',SCALE,SHARP,FINAL,'cloud_fs','solar_depth','leaf_fs'}:sub[assigned[r.line]].append(r)
    view={}
    groups_out=[]
    for s,vals in sorted(sub.items()):
        seed={MAIN:[x for x in vals if x.fn=='terrain_fs'],MIRROR:[x for x in vals if x.fn=='mirror_land_fs']}
        need(len(seed[MAIN])==1 and len(seed[MIRROR])<=1,'view seed mismatch')
        for x in vals:
            matches=[key for key,rs in seed.items() if rs and x.lo<=rs[0].hi and x.hi>=rs[0].lo]
            need(len(matches)==1,'view seed ambiguity')
            view[x.line]=matches[0]
        for key,rs in seed.items():
            if not rs:continue
            same=[x for x in vals if view[x.line]==key]
            lo,hi=max(x.lo for x in same),min(x.hi for x in same)
            need(lo==hi,'common integer denominator not unique')
            other='tree_fs' if key==MAIN else 'mirror_ridge_fs'
            need(sum(r.fn==other for r in same)==1,'secondary seed mismatch')
            groups_out.append(dict(serial=s,t=frames[s]['t'],seed=rs[0].fn,stage=key,other=other,D_ns=lo,
                                   rows=len(same),first_ns=min(x.a for x in same),last_ns=max(x.b for x in same)))
    write(out/'independent_views.csv',groups_out)
    return assigned,view,dict(lag=lag,origin_median_ns=origin,fit_ns=fit,test_n=m-m//2,
           max_holdout_abs_ns=max(abs(r['translation_error_ns']) for r in aligned[m//2:]),nearest_separation_ns=min(r['runner_up_abs_ns'] for r in aligned),
           compose_split_serials=[r['serial'] for r in aligned if r['compose_n']!=1],
           top_two=best,view_seeds=dict(Counter(r['stage'] for r in groups_out)),independent_scene_rows=len(view))
