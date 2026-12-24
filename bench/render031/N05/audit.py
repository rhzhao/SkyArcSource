"""Independent N05 recount, static and CPU only. No build, renderer or patch application."""
import csv, json, hashlib, runpy, sys, io, contextlib
from pathlib import Path
from collections import defaultdict, Counter
from unittest.mock import patch

K=Path(__file__).resolve().parents[1]
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
OUT=D/'jobs/N05'
assert __debug__ and OUT.resolve()==OUT
O,D5=[D/'nora'/('A-1-1-time-'+s) for s in ('occobs1','d05obs')]
hashes={}
def check(p):
    hashes[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes[str(p)]
def rows(directory,glob):
    f,=directory.glob(glob)
    check(f)
    with f.open(newline='') as fp:return list(csv.DictReader(fp))
def save(name,rs):
    with (OUT/name).open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rs[0]),lineterminator='\n')
        w.writeheader();w.writerows(rs)
def numbers(r):
    return {k:int(v) if v.lstrip('-').isdigit() else v for k,v in r.items()}
def group(rs,col):
    g=defaultdict(list)
    for r in rs:g[r[col]].append(r)
    return g
for label,sources in [('OCC05',['occ','occView']),('DEPTH05',['occd05'])]:
    src=K/label
    check(src/'patch.py')
    m=runpy.run_path(str(src/'patch.py'))
    if '--msl' in sys.argv: print(label,'library checks',m['check_msl'](D/'proof/AA'))
    changes=m.get('FILES') or {'graphics/src/apple/'+k+'.rs':m[k.upper()+'_EDITS'] for k in ('mod','scene','geometry')}
    for tree in sources:
        base=D/tree
        f=label.lower()+'.rs'
        assert check(src/f)==check(base/'graphics/src/apple'/f)
        for rel,edits in changes.items():
            check(base/rel)
            actual=(base/rel).read_text()
            for old,new in edits:
                assert actual.count(new)==1,(tree,rel,new[:100])
                actual=actual.replace(new,old)
            expected=(D/'template'/rel).read_text()
            if actual!=expected:
                import difflib
                diff=list(difflib.unified_diff(expected.splitlines(),actual.splitlines(),n=0))
                print(tree,rel,'residual',diff[:24])
            else: print(tree,rel,'ok')
        check(base/'bench/render025/nora.rs')
        check(base/'graphics/src/apple/frame.rs')
        check(base/'graphics/src/world/survey.rs')
libs={p.name:check(p) for p in (D/'proof/AA').glob('*.metal')}
for path,exe,tree in [(O,'occ1','occ'),(D5,'depth1','occd05')]:
    for p in [path/'run.json',path/'log',next(path.glob('*summary*.txt')),D/'logs'/('build-'+exe+'.log')]:check(p)
    meta=json.loads((path/'run.json').read_text())
    assert meta['libs']==libs and meta['aircraft']=='Arc07' and meta['sea']=='0'
    assert meta['route']==check(D/tree/'graphics/src/apple/route/nora.rs')
    assert meta['exe_name']==exe and meta['exe']+'  '+str(D/'bin'/exe) in (D/'bin/INDEX').read_text().splitlines()
    assert str(D/tree/'graphics') in (D/'logs'/('build-'+exe+'.log')).read_text()
    assert (path/'ok').exists() and '1536x1081' in (path/'log').read_text()
a,b=rows(O,'raw.csv'),rows(D5,'raw.csv')
o,d,p,h=[[numbers(i) for i in rows(x,g)] for x,g in [(O,'occ05-frames-*'),(D5,'depth05-frames-*'),(O,'occ05-probes-*'),(D5,'depth05-batches-*')]]
assert len(a)==len(b)==len(o)==690 and len(d)==692
assert [r['seq'] for r in d]==list(range(1,693))
assert [r['frame'] for r in d]==[-1,-1]+list(range(690))
assert [r['measured'] for r in d]==[0,0]+[1]*690
assert all(0<=r['frame']<690 for r in p)
assert all(1<=r['seq']<=692 and r['frame']==d[r['seq']-1]['frame'] for r in h)
ps=group(p,'frame');hs=group(h,'seq')
for x in d:
    j=x['seq']
    assert x['mode']=='observe' and (x['width'],x['height'])==(1536,1081)
    assert not x['fallback'] and all(x[k]==0 for k in ('misjudged','unverified','check_bad','check_drift','poisoned','indirect_draws'))
    assert 0<x['check_terrain_px']<=1536*1081 and x['probes']==x['entries']<=8192
    assert x['entries']==sum(x[k] for k in ('unknown','near','offscreen','tested','cand'))
    assert x['cand']==len(hs[j])==len({(r['page'],r['tile']) for r in hs[j]})==len({r['entry'] for r in hs[j]})
    assert x['tris_cand']==sum(r['tris'] for r in hs[j])<=x['tris_hidden_probed']<=x['tris']
    assert x['cand']<=x['hidden_probed']<=x['entries']
    for r in hs[j]:
        assert r['verdict']==4 and r['misjudge']==r['probe_samples']==0 and 0<=r['entry']<x['entries']
        assert 0<=r['level']<11 and 1<=r['samples']<=16
        hz=float(r['hizmin'])
        assert float(r['zmax'])<hz-max(1e-9,hz/65536)
out=[];cross=Counter()
for i,(u,v,y,x) in enumerate(zip(a,b,o,d[2:])):
    f=i-60
    assert int(u['frame'])==f and int(u['serial'])==i+1 and abs(float(u['t'])-f/30)<2e-6
    assert all(u[k]==v[k] for k in u if k not in ('allocated','pending','encode_ms','gpu_ms'))
    assert u['lib']=='clear_dusk' and u['quality']==u['period']=='1'
    assert y['frame']==i and y['mode']==y['terrain']=='Observe' and y['skipped']==y['poisoned']==y['unverified_probes']==0
    assert y['tiles_orig']==x['entries'] and y['tris_orig']==y['tris_drawn']==x['tris'] and y['draws_orig']==x['runs_orig']
    fr=[r for r in ps[i] if r['reason'].startswith('plane')]
    tr=[r for r in ps[i] if r['reason']=='terrain']
    assert len(fr)+len(tr)==len(ps[i])==len({(r['page'],r['tile']) for r in ps[i]})
    assert y['probes']==y['cand_frustum']+y['cand_terrain']
    assert len(fr)==y['cand_frustum'] and sum(r['tris'] for r in fr)==y['tris_frustum']
    for idx,side in enumerate('left right bottom top near far'.split()):
        assert sum(r['reason']=='plane'+str(idx) for r in fr)==y['plane_'+side]
    assert all(r['samples']==0 for r in fr)
    if len(tr)!=y['cand_terrain']: print('incomplete terrain',f,len(tr),y['cand_terrain'])
    else: assert sum(r['tris'] for r in tr)==y['tris_terrain']
    def keys(rs):return {(r['page'],r['tile'],r['tris']) for r in rs}
    F,T,H=keys(fr),keys(tr),keys(hs[x['seq']])
    cross.update((r['page'],r['tile']) for r in fr)
    out.append(dict(frame=f,pending_diff=int(u['pending']!=v['pending']),entries=x['entries'],tris=x['tris'],runs=x['runs_orig'],
        F=len(fr),Ftris=y['tris_frustum'],Fpositive=sum(r['samples']>0 for r in fr),FnoControl=int(bool(fr) and not any(r['samples'] for r in tr)),
        T=y['cand_terrain'],Ttris=y['tris_terrain'],Tread=len(tr),Tpositive=sum(r['samples']>0 for r in tr),Tsamples=sum(r['samples'] for r in tr),
        H=x['cand'],Htris=x['tris_cand'],Hwrong=x['misjudged'],Hwhole=x['runs_cand_whole'],Hremerge=x['draws_remerge'],
        offscreen=x['offscreen'],near=x['near'],tested=x['tested'],Z=x['hidden_probed'],Ztris=x['tris_hidden_probed'],
        ZnotH=x['hidden_probed']-x['cand'],ZnotHtris=x['tris_hidden_probed']-x['tris_cand'],
        allZero=int(x['entries']==x['hidden_probed']),FH=len(F&H),TH=len(T&H),positive=x['entries']-x['hidden_probed'],
        FwithoutControl=len(fr) if not any(r['samples'] for r in tr) else 0,
        offscreen_excess=max(0,x['offscreen']-len(fr)),noF=int(not fr),noT=int(not y['cand_terrain']),noObs=int(not y['probes']),Hcheckpx=x['check_terrain_px']))
assert [(r['frame'],r['T']-r['Tread']) for r in out if r['Tread']!=r['T']]==[(629,18)]
assert [r['frame'] for r in out if r['allZero']]==list(range(563,630))
print('D05 offscreen exceeds F',[(r['frame'],r['offscreen_excess']) for r in out if r['offscreen_excess']])
print('D05 smallest margin above epsilon',min((float(r['hizmin'])-float(r['zmax'])-max(1e-9,float(r['hizmin'])/65536),r['frame']-60,r['page'],r['tile']) for r in h if r['frame']>=60))
save('frames.csv',out)
windows=dict(all=(-60,630),lead=(-60,0),flight=(0,630),start=(0,6),onset=(6,15),steady=(15,630),port=(186,216),dome=(258,288),lake=(429,459),east=(489,519),crest=(534,564),exit=(588,618),tail=(564,630),last=(629,630))
summary=[]
for name,(start,end) in windows.items():
    sel=out[start+60:end+60]
    r=dict(window=name,start=start,stop=end,n=len(sel),**{k:sum(q[k] for q in sel) for k in out[0] if k!='frame'})
    for k in ['F','T','H','ZnotH']:
        r[k+'pct']=round(100*r[k+'tris']/r['tris'],5)
    summary.append(r)
save('windows.csv',summary)
print('unique frustum page/tile',len(cross),'allzero frame range',min(r['frame'] for r in out if r['allZero']),max(r['frame'] for r in out if r['allZero']))
print('plane counts',Counter(r['reason'] for r in p))
print('unmeasured totals',{k:sum(r[k] for r in d[:2]) for k in ['entries','tris','cand','tris_cand']})
# Negative controls: feed altered rows to the checker only in memory. No changes to the original data.
checker=K/'DEPTH05/check31.py'
check(checker)
for case in ['original','all_counts_zero','no_candidates']:
    data=rows(D5,'depth05-frames-*')
    for r in data:
        if case=='all_counts_zero':r.update(hidden_probed=r['entries'],tris_hidden_probed=r['tris'])
        if case=='no_candidates':r.update(cand='0',tris_cand='0',runs_cand_whole='0',draws_remerge=r['runs_orig'],tested=str(int(r['tested'])+int(r['cand'])))
    with patch.object(sys,'argv',[str(checker),str(D5),'observe']),patch.object(csv,'DictReader',return_value=data),contextlib.redirect_stdout(io.StringIO()):
        try:runpy.run_path(str(checker));result='accepted'
        except AssertionError:result='rejected'
    print('checker',case,result)
(OUT/'inputs.json').write_text(json.dumps(hashes,indent=2,sort_keys=True)+'\n')
