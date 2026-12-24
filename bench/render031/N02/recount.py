"""Offline only. python3 -B recount.py NEW_SUBDIR"""
import csv,sys,hashlib,json,math,statistics,datetime
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image
V=Path('/Volumes/SkyArcStorage'); D=V/'Diagnostics/Metal217'; K=Path(__file__).resolve().parents[1]
H=V/'SideChat/2026-12-19-GPU-Handout/Review-217'
S=V/'Diagnostics/Sprint217/stock'
assert len(sys.argv)==2 and sys.argv[1].isalnum()
out=D/'jobs/N02'/sys.argv[1]; out.mkdir()
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def write(name,a):
    with (out/(name+'.csv')).open('x') as f:
        w=csv.DictWriter(f,fieldnames=a[0]);w.writeheader();w.writerows(a)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(2**20),b''):h.update(b)
    return h.hexdigest()
R={};C={};M={};res={};audit=[];frames=list(range(-60,630))
now=datetime.datetime.now().astimezone().isoformat()
paths=sorted((D/'nora').glob('Capture02-1-1-time-g*'))
done={p for p in paths if (p/'ok').exists()}
print(now,len(paths),'runs',len(done),'complete')
exe={}
for p in paths:
    tag=p.name.split('-')[-1];m=json.loads((p/'run.json').read_text());mode=m['options']['G02_MODE']
    src=Path(m['options']['G02_SRC']);binary=D/'bin'/m['exe_name']
    if binary not in exe:exe[binary]=sha(binary)
    assert exe[binary]==m['exe'] and m['aircraft']=='Arc07' and m['sea']=='0'
    assert all(sha(D/'proof/Capture02'/k)==v for k,v in m['libs'].items())
    assert m['route']==sha(D/'glass3'/'graphics/src/apple/route/nora.rs')
    audit.append(dict(tag=tag,mode=mode,ok=int(p in done),exe=m['exe_name'],exe_hash=m['exe'],src=str(src),observed_sha=sha(src),raw_sha=sha(p/'raw.csv') if p in done else '',class_sha=sha(p/'class.csv') if p in done else ''))
    if p not in done:continue
    raw=read(p/'raw.csv');assert [int(r['frame']) for r in raw]==frames
    assert all(r['gear']=='0' and r['lib']=='clear_dusk' and r['quality']==r['period']=='1' and abs(float(r['t'])-int(r['frame'])/30)<1e-5 for r in raw)
    R[tag]={int(r['frame']):r for r in raw};M[tag]=mode
    res[tag]={int(r['frame']):r['keys'] for r in read(p/'resident.csv')}
    C[tag]={}
    for r in read(p/'class.csv'):
        k=(int(r['frame']),int(r['group']));assert k not in C[tag] and r['mode']==mode
        C[tag][k]=Counter({i:int(v) for i,v in r.items() if i not in ['mode','frame','group']})
write('inventory',audit)
aa=(D/'proof/AA/clear_dusk.metal').read_text()
msl=(D/'proof/Capture02/clear_dusk.metal').read_text()
rt=aa[aa.index('metal::float2 nativeAny('):aa.index('metal::float4 material(\n    float index_2,')]
assert rt in msl and rt in (D/'kernels/v1/bench.metal').read_text()
assert (D/'kernels/v3/bounds.metal').read_text().endswith(rt+''.join((K/i).read_text() for i in ('BOUND/bounds.metal','G02/bench.metal','G02/proof.metal')))
assert sha(K/'BOUND/bounds.rs')==sha(D/'glass3/graphics/src/apple/bounds.rs')
for name in ['bounds.rs','bounds.metal']:print(name,sha(K/'BOUND'/name))
def same(a,b):return all(a[k]==b[k] for k in list(a)[:18]+['skip','planar'])
for k in R:assert all(same(R[k][f],R['ginit'][f]) for f in frames)
def get(k,f,g=0):return C[k].get((f,g),Counter())
def survey(f):return get('ginit',f,1)+get('ginit',f,2)
def total(rows):
    c=Counter()
    for r in rows:c.update(r)
    return c
diffs=[]
for f in frames:
    assert +get('ginit',f)==+total(get('ginit',f,g) for g in range(1,15))
    s=survey(f);assert s['city']==s['eligible']==s['miss']+s['aircraft']+s['building']+s['hill']
    for n in [4,8]:
        a=get('gaudit'+str(n),f);c=get('gproof3'+str(n),f);r=get('grepeat'+str(n),f)
        if not (a['eligible']==c['eligible']==c['compared']==r['compared']==s['city'] and a['complete']==c['complete']):
            diffs.append(dict(frame=f,side=n,survey=s['city'],audit=a['eligible'],check=c['eligible'],repeat=r['compared'],full=a['complete'],checked_full=c['complete'],res_diff=' '.join(k for k in res if res[k][f]!=res['ginit'][f])))
        assert c['eligible']==c['compared']
        assert c['proved']<=c['complete'] and a['empty']<=a['complete'] and c['proved']*n*n<=c['examples']
        assert all((f,0) in C[k] for k in ['ginit','gaudit'+str(n),'gproof3'+str(n),'grepeat'+str(n)])
if diffs:write('mismatch',diffs)
for g in range(15):
    x=total(get('ginit',f,g) for f in range(630));print(g,*(x[k] for k in 'eligible city opaque changed accepted relief weight miss aircraft building hill invalid'.split()))
nine=[494,495,496,503,504,505,513,514,515]
windows=dict(pre=range(-60,0),flight=range(630),start=range(6),onset=range(6,15),steady=range(15,630),rail=range(186,216),dome=range(258,288),lake=range(429,459),east=range(489,519),over=range(534,564),exit=range(564,630),nine=nine,E085=[504])
stats=[];times=[]
for name,fs in windows.items():
    s=total(survey(f) for f in fs)
    for n in [4,8]:
        a,c,r=[total(get(key+str(n),f) for f in fs) for key in ['gaudit','gproof3','grepeat']]
        t=dict(window=name,side=n,frames=len(fs),**{i:s[i] for i in 'city opaque changed accepted relief weight miss aircraft building hill'.split()},**{i:a[i] for i in 'with_target complete empty allmiss'.split()},**{i:c[i] for i in 'proved examples invalid false_empty compared id_error d_error distinct'.split()},**{'repeat_'+i:r[i] for i in 'compared id_error d_error distinct'.split()},skip_px=c['proved']*n*n,skip_pct=round(c['proved']*n*n*100/max(c['compared'],1),6))
        stats.append(t)
    for k,raw in R.items():
        ms=[float(raw[f]['gpu_ms']) for f in fs];ordered=sorted(ms)
        worst=max(((statistics.mean(ms[i:i+30]),fs[i]) for i in range(len(fs)-29) if fs[i+29]-fs[i]==29),default=('',''))
        times.append(dict(window=name,tag=k,mode=M[k],frames=len(fs),offscreen_gpu_mean=round(statistics.mean(ms),6),p95=ordered[math.ceil(.95*len(ms))-1],p99=ordered[math.ceil(.99*len(ms))-1],worst30_mean=worst[0],worst30_start=worst[1],peak_allocated=max(int(raw[f]['allocated']) for f in fs),heat=','.join(sorted({raw[f]['heat'] for f in fs})),resident_diff=sum(res[k][f]!=res['ginit'][f] for f in fs),pending_diff=sum(raw[f]['pending']!=R['ginit'][f]['pending'] for f in fs)))
write('windows',stats);write('timings',times)
old=[S/'nora'/f'MixCBD2{a}-1-1-strip-mask' for a in ('','R')]
pairs={int(r['frame']):r for r in read(H/'pairs.csv')}
blocks={(int(r['frame']),int(r['side_px'])):r for r in read(H/'blocks.csv')}
for p in old:
    u=read(p/'raw.csv')
    assert all(same(u[f+60],R['ginit'][f]) for f in nine)
    print('old',p.name,'sea proof',set(u[f+60]['proof'] for f in nine))
# Independent 8-bit lookup + non-overlapping 2-D block reductions, no archived decoder.
lut=np.full(256,-1,dtype=np.int16)
for i in range(16):lut[20+14*i:25+14*i]=i
comp=[]
for f in nine:
    imgs=[p/f'frame-{f:04d}.png' for p in old]
    assert [sha(p) for p in imgs]==[pairs[f][k] for k in ('positive','inverse')]
    a,b=[np.array(Image.open(p).convert('RGB'),dtype=np.int16) for p in imgs]
    g,k,flags=lut[a].transpose((2,0,1))
    good=(np.abs(a+b-255).max(2)<=3)&(g>0)&(g<=11)&(flags>=0)&np.isin(k,[0,1,2,3,4,7,8,9])
    unclear=int(((a!=b).any(2)&~good).sum())
    tag=np.where(good&(k!=0)&((g==3)|(g==4)),g,0)
    on=tag>0;s=survey(f)
    for n in [4,8]:
        def tile(m):
            h,w=m.shape
            return np.pad(m,((0,-h%n),(0,-w%n))).reshape(-1,n,w//n,n)
        rows=tile(tag)
        full=(rows.min((1,3))==rows.max((1,3)))&(rows.max((1,3))>0)
        nums=dict(samples=int(on.sum()),active_blocks=int((rows.max((1,3))>0).sum()),full_blocks=int(full.sum()),no_opaque_city_full_blocks=int((full&~tile(flags&1).any((1,3))).sum()),miss_full_blocks=int((full&tile(k==1).all((1,3))).sum()),screen_unclassified=unclear,city_win=int((on&(k%5==3)).sum()),terrain_win=int((on&(k%5==4)).sum()),aircraft_win=int((on&(k%5==2)).sum()),miss=int((on&(k==1)).sum()),no_opaque_city=int((on&(flags&1==0)).sum()),terrain_test=int((on&(flags&8!=0)).sum()))
        assert all(v==int(blocks[f,n][i]) for i,v in nums.items())
        cur=get('gaudit'+str(n),f)
        comp.append(dict(frame=f,side=n,**nums,old_changed=int((on&(flags&2!=0)).sum()),new_changed=s['changed'],new_samples=s['city'],delta=s['city']-nums['samples'],new_active=cur['with_target'],new_full=cur['complete'],new_empty=cur['empty'],new_miss=cur['allmiss'],new_city=s['building'],new_hill=s['hill'],new_no_opaque=s['city']-s['opaque'],new_terrain_test=s['relief']))
write('nine',comp)
for n in [4,8]:print(n,total(x for x in comp if x['side']==n))
