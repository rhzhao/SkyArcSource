"""Cross-check reconstructed bytes, real unmodified Metal draws and archived source ownership.
Nothing here predicts visibility, GPU speed or the hardware interpolation error.
"""
import csv, hashlib, re
from collections import Counter, defaultdict
from pathlib import Path
from unpack import W, packs
if not __debug__: raise RuntimeError("enable assertions")
D=W.parents[2]
J=Path(__file__).resolve().parent
assert Path.cwd()==J
KEEP={0,24,25,26,32,33,37,38,39,40,41,42,43,44,45,46,47,48,50,57,59,60,61,62,63,65,66,67}
H={0,32,33,37,40,43,48}
O={0,32,33,37,48,60}
G={0,32,33,37,46,48}
def family(keys):
    if {37,40,43}<=keys<=H: return "History"
    if {32,37,60}<=keys<=O: return "Ordinary"
    if {32,37,46}<=keys<=G: return "GlassMix"
    return "F"
inputs={}
def bind(path):
    inputs[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    return path
def read(path):
    with bind(path).open() as f: return list(csv.DictReader(f))
def emit(name,result):
    with (J/name).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]),lineterminator="\n")
        w.writeheader();w.writerows(result)
def line(keys): return "|".join(map(str,sorted(keys)))
def tohist(s): return Counter({int(k):int(n)for k,n in (b.split(":") for b in s.split("|"))})
def histline(h): return "|".join(f"{i}:{h[i]}" for i in sorted(h))
def direct(h):return sum(h[i] for i in (32,37,63))
def changes(seq):return sum(a!=b for a,b in zip(seq,seq[1:]))
def pct(a,b):return round(100*a/b,5) if b else ""
def add(ds):return sum(ds,Counter())
for file in [(J/"../../A/r1/admit.rs").resolve(),*packs(),*[W/'src'/x for x in ('world.rs','world/kovik.rs','world/survey.rs','apple/pipeline.rs','apple/geometry.rs','apple/scene.rs')]]:bind(file)
sha="d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"
for lib,expected in [('daylight',sha),('clear_dusk','01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc')]:
    assert inputs[str(bind(W/f'src/apple/bench219/F/{lib}.metal'))]==expected
geo=read(D/'analysis/fc1b/geo.csv')
raw=[s.split('LAB_ROUTE,')[1].split(',') for s in bind(D/'logs/r3a-f.log').read_text().splitlines()if "LAB_ROUTE,"in s]
assert len(geo)==22 and len(raw)==110
assert all(r[:-1]==list(geo[i%22].values()) and r[-1]=='0' for i,r in enumerate(raw))
with open('replay.csv') as f: replay=list(csv.reader(f))
u=[r for r in replay if r[0]=='page']
assert [r[1:8]for r in u]==[list(g.values())for g in geo]
R=range(1,23)
refs=read(D/'jobs/A1/tiles.csv')
tiles=[r for r in replay if r[0]=='tile']
assert len(tiles)==len(refs)==455
P=defaultdict(Counter);A=defaultdict(Counter);labels=defaultdict(Counter);T={};L=defaultdict(Counter);ends={}
registry={r['id']:r for r in read(D/'jobs/A1/registry.csv')}
for row,ref in zip(tiles,refs):
    p,t,d,x,z,s,e=map(int,row[1:8]);hist=tohist(row[8])
    assert (p,t,d,x,z,s,e)==tuple(int(ref[c]) for c in ('page','tile','detail','bx','bz','first_index','end_index'))
    assert hist==tohist(ref['materials']) and sum(hist.values())*3==e-s
    assert ends.get(p,0)==s
    ends[p]=e
    P[p]+=hist
    areas=Counter(dict(zip((32,37,63),map(float,row[9:]))))
    A[p]+=areas
    T[p,s]=(e,hist,areas)
last={}
for r in read(D/'jobs/A1/sources.csv'):
    p,t,s,e,n=map(int,[r[x] for x in ('page','tile','first_index','end_index','triangles')])
    assert last.get(p,0)==s and (e-s)==3*n;last[p]=e
    lab=r['style']
    if lab!='U':
        ob=registry[r['id']];assert ob['style']==lab
        if ob['reason'].startswith('old_punched_'):lab='H'
    labels[p][lab]+=n
    L[p,t][lab]+=n
assert last==ends
for ref in refs:
    p,t,s=map(int,[ref[k]for k in ('page','tile','first_index')])
    e,h,ar=T[p,s]
    assert sum(L[p,t].values())==sum(h.values()) and L[p,t]['O']+L[p,t]['H']==int(ref['O'])
    T[p,s]=(e,h,ar,L[p,t])
def stats(hist,ar,lab):
    n=direct(hist)
    return dict(tri=sum(hist.values()),direct=n,direct_pct=pct(n,sum(hist.values())),direct37_pct=pct(hist[37],n),mean_glass_tri_m2=round(sum(ar.values())/n,4)if n else "",**{f"owner_{k}":lab[k] for k in "HOMSFU"},hist=histline(hist))
pages=[];tags={};allowed={}
for p in R:
    g=geo[p-1]
    assert int(g['indices'])==ends[p]
    keys=set(P[p]);tags[p]=family(keys);allowed[p]=keys<=KEEP
    assert int(u[p-1][8],16)==sum(1<<k for k in keys)
    assert u[p-1][9]==tags[p] and u[p-1][10]==str(allowed[p]).lower()
    pages.append(dict(**g,hint=tags[p],fits_A=int(allowed[p]),outside=line(keys-KEEP),**stats(P[p],A[p],labels[p])))
assert set().union(*(set(P[p]) for p in R if allowed[p]))==KEEP
assert sum(sum(h.values()) for h in P.values())==8366240
emit("pages.csv",pages)
groups=[]
for tag in ("History","Ordinary","GlassMix","F"):
    ids=[p for p in R if tags[p]==tag]
    groups.append(dict(hint=tag,pages=line(ids),**stats(*(add(d[p]for p in ids)for d in (P,A,labels)))))
emit("groups.csv",groups)
base=D/'maclab/ff123-a'
assert bind(base/'platform.txt').read_text().splitlines()[:2]==['Apple M5 Pro','Arc07']
obs=read(base/'observed.csv')
serials=[int(r['serial'])for r in obs]
assert len(serials)==len(set(serials))==123
assert all((r['sha'],r['origin'],r['rt'],r['planar'])==(sha,'F','true','true') for r in obs)
draws=read(base/'draws.csv')
assert len(draws)==3488
for name in ('ff123-b','ff123-c','i03','i04'):
    assert bind(D/f"maclab/{name}/draws.csv").read_bytes()==(base/'draws.csv').read_bytes()
expected=read(D/'jobs/D3/r2/expected_f.csv')
assert len(expected)==len(draws)
rows=[];fallback=[];frames=defaultdict(list);known={}
for r,ex in zip(draws,expected):
    attrs=('serial','page','first_index','end_index','index_bytes')
    assert all(r[k]==ex[k]for k in attrs)and r['alternate']=='0'
    sn,p,s,e,iw=map(int,[r[k] for k in attrs])
    assert s<e<=ends[p] and s%3==e%3==0 and iw==int(geo[p-1]['bytes'])
    if frames[sn]:
        prev=frames[sn][-1];assert p>prev['page']or(p==prev['page']and s>=prev['end_index'])
    if (p,s,e) not in known:
        cur=s;h=Counter();ar=Counter();lab=Counter()
        while cur<e:
            cur,h1,ar1,l1=T[p,cur]
            h+=h1;ar+=ar1;lab+=l1
        assert cur==e and sum(h.values())*3==e-s
        known[p,s,e]=(h,ar,lab)
    h,ar,lab=known[p,s,e]
    row=dict(serial=sn,page=p,first_index=s,end_index=e,index_bytes=iw,byte_offset_mod4=(s*iw)%4,page_hint=tags[p],parent_hint=family(set(h)),page_A=int(allowed[p]),parent_A=int(set(h)<=KEEP),parent_no31=int(31 not in h),outside=line(set(h)-KEEP),**stats(h,ar,lab))
    frames[sn].append(row);rows.append(row)
    if not allowed[p]:fallback.append(row)
assert list(frames)==serials
emit('draws.csv',rows);emit('fallback.csv',fallback)
# Every policy uses page order and original draw boundaries. "Parent" is a counterfactual.
policies={
    'A_page':lambda r:r['page_A'],
    'History_page':lambda r:r['page_hint']=='History',
    'Ordinary_page':lambda r:r['page_hint']=='Ordinary',
    'GlassMix_page':lambda r:r['page_hint']=='GlassMix',
    'HOG_page':lambda r:r['page_hint']!='F',
    'A_parent':lambda r:r['parent_A'],
    'unsafe_no31_parent':lambda r:r['parent_no31'],
    'History_parent':lambda r:r['parent_hint']=='History',
    'Ordinary_parent':lambda r:r['parent_hint']=='Ordinary',
    'GlassMix_parent':lambda r:r['parent_hint']=='GlassMix',
}
out=[];framewise=[]
for name,policy in policies.items():
    sw=changes([policy(dict(page_hint=tags[p],page_A=int(allowed[p])))for p in R])if name.endswith('_page')else ''
    agg={}
    for sn,batch in frames.items():
        picked=[r for r in batch if policy(r)]
        draws_sw=changes([policy(r)for r in batch])
        n=sum(r['tri']for r in batch);active=sum(r['tri']for r in picked)
        item=dict(mode=name,serial=sn,draws=len(batch),chosen=len(picked),tri=n,picked_tri=active,pct=pct(active,n),direct=sum(r['direct']for r in picked),page_switches=sw,drawn_switches=draws_sw,wrong_draws=sum(1 for r in picked if not r['parent_A']))
        agg[sn]=item;framewise.append(item)
    for window,fr in [('mac123',serials),('289-348',list(range(289,349))),('520-579',list(range(520,580))),('211/490/610',[211,490,610])]:
        data=[agg[i]for i in fr]
        def total(k):return sum(r[k] for r in data)
        out.append(dict(mode=name,window=window,n_frames=len(fr),active_frames=sum(r['chosen']>0 for r in data),draws=total('draws'),chosen=total('chosen'),tri=total('tri'),picked_tri=total('picked_tri'),pct=pct(total('picked_tri'),total('tri')),direct=total('direct'),page_switches=sw,drawn_switch_total=total('drawn_switches'),drawn_switch_max=max(r['drawn_switches'] for r in data),frames_above_2=sum(r['drawn_switches']>2 for r in data),wrong_draws=total('wrong_draws')))
emit('coverage.csv',out);emit('frames.csv',framewise)
# Additional offline choices. No frame time, pose, page number or geographical area
# participates in selecting the PSO candidate.
dynamic=[]
for sn,batch in frames.items():
    for mode in ('one_run_by_index_count','one_run_by_direct_count','selected_page_keep','selected_page_keep_plus35'):
        if mode.startswith('one_run'):
            metric='tri' if mode.endswith('index_count') else 'direct'
            runs=[]
            for p in R:
                if tags[p]=='F':continue
                if not runs or runs[-1][-1]+1 != p or tags[runs[-1][-1]]!=tags[p]:
                    runs.append([])
                runs[-1].append(p)
            chosen=max(runs,key=lambda seq:sum(r[metric] for r in batch if r['page'] in seq))
            selected=set(chosen)
            tag=tags[chosen[0]]
        else:
            cap=KEEP | ({35} if mode.endswith('plus35') else set())
            bad={r['page'] for r in batch if set(tohist(r['hist']))-cap}
            selected=set(R)-bad
            tag='A+35' if mode.endswith('plus35') else 'A'
        p_sw=changes([p in selected for p in R])
        # If this dataset changes and creates additional islands, refuse to report
        # a policy with too many page transitions as eligible.
        assert p_sw<=2
        sw=changes([r['page'] in selected for r in batch])
        pick=[r for r in batch if r['page'] in selected]
        dynamic.append(dict(mode=mode,serial=sn,tag=tag,draws=len(batch),chosen=len(pick),
            tri=sum(r['tri']for r in batch),picked_tri=sum(r['tri']for r in pick),
            direct=sum(r['direct']for r in pick),page_switches=p_sw,drawn_switches=sw))
emit('options_frames.csv',dynamic)
opt=[]
for mode in sorted(set(r['mode']for r in dynamic)):
    for window,fr in [('mac123',serials),('289-348',range(289,349)),('520-579',range(520,580)),('211/490/610',[211,490,610])]:
        data=[r for r in dynamic if r['mode']==mode and r['serial']in fr]
        def total(k):return sum(r[k] for r in data)
        opt.append(dict(mode=mode,window=window,n_frames=len(data),history=sum(r['tag']=='History'for r in data),ordinary=sum(r['tag']=='Ordinary'for r in data),glassmix=sum(r['tag']=='GlassMix'for r in data),draws=total('draws'),chosen=total('chosen'),tri=total('tri'),picked_tri=total('picked_tri'),pct=pct(total('picked_tri'),total('tri')),direct=total('direct'),page_switches_total=total('page_switches'),drawn_switches_total=total('drawn_switches'),drawn_switches_max=max(r['drawn_switches']for r in data)))
emit('options.csv',opt)
purity=[]
for key in ('page_hint','parent_hint'):
    for tag in ('History','Ordinary','GlassMix','F'):
        batch=[r for r in rows if r[key]==tag]
        purity.append(dict(group=key,tag=tag,draws=len(batch),zero_direct=sum(r['direct']==0 for r in batch),tri=sum(r['tri']for r in batch),**{f'owner_{k}':sum(r[f'owner_{k}']for r in batch)for k in 'HOMSFU'}))
emit('ownership.csv',purity)
cases=[]
for p,s,e in known:
    h,ar,lab=known[p,s,e];keys=set(h)
    if not allowed[p] or family(keys)!='F':
        cases.append(dict(page=p,first_index=s,end_index=e,instances=sum((r['page'],r['first_index'],r['end_index'])==(p,s,e) for r in rows),page_hint=tags[p],range_hint=family(keys),outside=line(keys-KEEP),**stats(h,ar,lab)))
emit('distinct.csv',cases)
with open('inputs.sha256','w')as f:
    for path,digest in sorted(inputs.items()):print(digest,path,sep='  ',file=f)
print('Verified 44 upload CRCs against 110 LAB_ROUTE rows, 455 bins, 3488 Mac draws,',len(known),'distinct ranges')
print('Original byte offsets mod 4:',Counter(r['byte_offset_mod4'] for r in rows))
print('Static input total:',sum(int(r['vertices'])for r in geo),'vertices',sum(int(r['indices'])for r in geo),'indices')
print('Static bytes:',sum(int(r['vertices'])*24+int(r['indices'])*int(r['bytes'])for r in geo))
