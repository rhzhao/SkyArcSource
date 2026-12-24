"""Mac R6 N probe, offline-only. Reconstruct facade path counts, never GPU time.
Run python3 -B coverage.py [--check]. All writes stay next to this file.
"""
from pathlib import Path
import hashlib, csv, io, sys
import numpy as np
assert __debug__
here=Path(__file__).resolve().parent
root=Path('/Volumes/SkyArcStorage/Diagnostics')
q=root/'DuoGPU/231/Arc07'
b=here.parents[1]/'B/r1'
hashes={}
def check(file,h):
    buf=file.read_bytes()
    assert hashlib.sha256(buf).hexdigest()==h,str(file)
    hashes[str(file)]=h
    return buf
def save(name,data):
    dest=here/name
    if '--check' in sys.argv: assert dest.read_bytes()==data.encode(),name
    else: dest.write_text(data)
def table(name,items):
    buf=io.StringIO()
    writer=csv.DictWriter(buf,items[0].keys(),lineterminator='\n')
    writer.writeheader();writer.writerows(items)
    save(name,buf.getvalue())
def rows(buf):
    return list(csv.DictReader(io.StringIO(buf.decode())))
manifest=check(q/'analysis/n6final-formal/inputs.sha256','e89e3d4d12113a48bc6f939d4487436cecc47db47471112ea603643682fca9c6')
lock={p:h for h,p in (row.split('  ',1) for row in manifest.decode().splitlines())}
def archive(rel):
    return check(q/rel,lock[rel])
probe=archive('tools/norm6/witness.metal')
archive('tools/norm6/shader.py')
base=q/'work/lab5-fc/graphics/src/apple/bench219/F'
old=root/'DuoGPU/228/F406/work/f228/graphics/src/apple/bench219'
pins={'daylight':('d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378','9edd7c7c78e0c52658c0f7388ca72210ef221c12751e10476f34bb298b3ac021'),
      'clear_dusk':('01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc','63b57bff7701cc32c91e5f03b68bb4c1ad8deda8a4e4c33282bb493dee4fd24b')}
for kind,(fp,fbp) in pins.items():
    name=kind+'.metal'
    src=check(base/name,fp)
    assert check(old/'F'/name,fp)==src
    assert check(old/'FB'/name,fbp)==check(b/name,fbp)
    if kind=='daylight':assert probe.startswith(src)
    assert src.count(b'f1_forward(')==2
    assert src.count(b'f1_landscape(')==2
    assert b'f_2.part = 3.5;' in src
    assert b'float jet_1 = 1.0;' in src and b'float contact_1 = 1.0;' in src
    assert b'land_radiance(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex)' in src
    assert b'ground_radiance(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex)' in src
    assert b'ground_radiance(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0, 1.0, g, height_tex)' in src
    assert src.count(b'if (valueF1.complete) { return valueF1.color; }')==1
distribution=rows(check(q/'jobs/A1/page_disposition.csv','e8a82938d8ce1d2fefece2a426b6a45ad85fb8b5b4b8d31d7ed5a3f952d98cc9'))
sources=rows(check(q/'jobs/A1/sources.csv','0cd21cae775422fa617a1b318d6243c4077031c57c3db3d2e0aa5c46da56399f'))
# Recompute the winning continuous O run on the source page order.
pages=[int(r['page']) for r in distribution]
assert pages==list(range(1,23))
runs=[]; active=False
for row in distribution:
    p=int(row['page'])
    tri=[x for x in sources if x['page']==row['page']]
    assert sum(int(x['triangles']) for x in tri)==int(row['triangles'])
    for st in ('O','M','S','F','U'):
        assert sum(int(x['triangles']) for x in tri if x['style']==st)==int(row[st])
    if int(row['O'])==int(row['triangles']):
        if not active:runs.append([])
        runs[-1].append(p);active=True
    else:active=False
ordinary=max(runs,key=lambda run:sum(int(distribution[p-1]['triangles']) for p in run))
assert ordinary==[int(r['page']) for r in distribution if r['budgeted']=='O']
selector=rows(check(here/'selector.csv','8cac86c83df833c1a1effa164cfef331d5df875a5089f9f6c89f855109a9f0bd'))
assert [line.rsplit(',',1)[0] for line in (b/'route.csv').read_text().splitlines()]==(here/'selector.csv').read_text().splitlines()
check(b/'route.rs','e23f2a431f2c0e522d3386d0127e67491d80d3c4139aac4245a3a65c8de47a00')
mixed=[]
for p in pages:
    tests=[r for r in selector if int(r['page'])==p]
    assert {float(r['spacing_m'])for r in tests}=={.5,1,2}
    accept=all(int(r['clean'])>int(r['held'])and 20*int(r['clean'])>=int(r['f_calls']) for r in tests)
    assert all(bool(int(r['fb']))==accept for r in tests)
    if accept:mixed.append(p)
routes={'all':pages,'ordinary':ordinary,'B_model':mixed}
print('routes',routes)
sets=('n62-N','n64-N')
draws={}; details={}; manifests={}
for run in sets:
    folder='maclab/'+run+'/'
    assert archive(folder+'platform.txt').decode().splitlines()[:2]==['Apple M5 Pro','Arc07']
    obs=rows(archive(folder+'observed.csv'))
    witness=rows(archive(folder+'witness.csv'))
    assert all(r['fragment']=='w_facade_N' and r['kind']=='N' and r['source']==lock['tools/norm6/witness.metal'] for r in witness)
    assert len(obs)==len(witness)==76
    assert all(r['rt']=='true' and r['sha']==pins['daylight'][0] and r['origin']=='F' for r in obs)
    assert [(r['serial'],r['rep'])for r in obs]==[(r['serial'],r['rep'])for r in witness]
    details[run]={(int(r['serial']),int(r['rep'])):float(r['t']) for r in obs}
    for r in rows(archive(folder+'draws.csv')):
        assert not int(r['alternate'])
        draws.setdefault((run,int(r['serial']),int(r['rep'])),[]).append(tuple(int(r[k]) for k in ('page','first_index','end_index')))
    for r in rows(archive(folder+'inputs.csv')):
        if r['tag'] in ('a','e'):
            assert int(r['rows'])==1081 and int(r['rowbytes'])==1536*(16 if r['tag']=='a' else 4)
            manifests[run,int(r['serial']),int(r['rep']),r['tag']]=r['sha']
assert details[sets[0]]==details[sets[1]]
serials=sorted({s for s,r in details[sets[0]]})
assert len(serials)==19
samples=[];by_page=[];by_route=[];by_tag=[];blocks=[]
for s in serials:
    t=details[sets[0]][s,0]
    d=draws[sets[0],s,0]
    assert all(draws[run,s,r]==d and details[run][s,r]==t for run in sets for r in range(4))
    def data(tag):
        files=[(run,r,f'maclab/{run}/data/{s}-{r:04}-{tag}.bin') for run in sets for r in range(4)]
        assert all(lock[f]==manifests[run,s,r,tag] for run,r,f in files)
        assert len({lock[f] for _,_,f in files})==1
        return archive(files[0][2])
    key=np.frombuffer(data('a'),'<u4')[::4]&0x7fffffff
    loc=np.flatnonzero(key)
    code=key[loc]
    raw=np.frombuffer(data('e'),'<f4')[loc]
    page=(code>>19)&31; tri=code&0x7ffff
    mat=(code>>24).astype('i2')
    assert np.isfinite(raw).all() and np.array_equal(np.rint(raw),mat)
    assert not len(page) or (page.min()>0 and page.max()<=22)
    group=np.zeros(len(page),dtype='u2')
    for i,(p,lo,hi) in enumerate(d,1):
        assert lo%3==hi%3==0
        hit=(page==p)&(tri>=lo//3)&(tri<hi//3)
        assert not group[hit].any()
        group[hit]=i
    assert not len(group) or group.min()>0
    # Material 1..5 could depend on post-flip normal. Do not infer it here.
    assert not ((mat>=1)&(mat<=5)).any()
    em=np.isin(raw,[47,49,51,52,53]);fit=np.isin(raw,[33,34,35])
    wall=((raw>=38)&(raw<=45))|(mat==64)
    glass=np.isin(mat,[32,37,63]); curtain=mat==59
    pane=(mat>=54)&(mat<=58); tile=mat==60
    early=raw==31
    other=~(em|fit|wall|glass|curtain|pane|tile|early)
    paths={'tail':other,'wall':wall,'fitting':fit,'glass':glass,'curtain59':curtain,'panes54_58':pane,'tile60':tile,'emissive':em,'early31':early}
    assert np.all(sum(x.astype('i2') for x in paths.values())==1)
    contact=other&(((raw>=24)&(raw<=28))|(raw==46)|(raw==48))
    extra={'raw_not_rint':raw!=mat,'m0':mat==0,'raw40':raw==40,'contact':contact,'glass32':mat==32,'glass37':mat==37,'hold33_or_pane':(raw==33)|pane}
    def count(scope):
        return {k:int(np.count_nonzero(v&scope))for k,v in {**paths,**extra}.items()}
    prefix=dict(serial=s,t=f'{t:.6f}')
    frame={**prefix,'stamped':len(page),**count(True)}
    samples.append(frame)
    for p in pages:
        keep=page==p
        by_page.append({**prefix,'page':p,'draws':sum(a==p for a,_,_ in d),'ordinary':int(p in ordinary),'B_model':int(p in mixed),'stamped':int(keep.sum()),**count(keep)})
    for m in np.unique(mat):
        keep=mat==m
        by_tag.append({**prefix,'tag':int(m),'stamped':int(keep.sum()),'raw_eq_tag':int(((raw==m)&keep).sum())})
    for route,chosen in routes.items():
        decisions=[p in chosen for p,_,_ in d]
        switches=sum(u!=v for u,v in zip(decisions,decisions[1:]))
        keep=np.isin(page,chosen)
        by_route.append({**prefix,'route':route,'draws':len(d),'routed_draws':sum(decisions),'transitions':switches,'all_stamped':len(page),'routed':int(keep.sum()),**count(keep)})
    # Spatial proxies. Never combine pixels from distinct draw calls.
    bits=other.astype('u1')+2*wall.astype('u1')+4*fit.astype('u1')+8*glass.astype('u1')+16*(em|curtain|pane|tile|early).astype('u1')
    for width,height in ((8,4),(4,8)):
        cell=((loc//1536)//height)*(1536//width)+(loc%1536)//width
        code=cell*(len(d)+1)+group
        bins=np.zeros(int(code.max(initial=0))+1,dtype='u1')
        np.bitwise_or.at(bins,code,bits)
        ix=np.flatnonzero(bins)
        perdraw=np.array([0]+[p for p,_,_ in d])[ix%(len(d)+1)]
        for route,chosen in routes.items():
            bitmap=bins[ix[np.isin(perdraw,chosen)]]
            walltail=(bitmap&3)==3
            blocks.append({**prefix,'route':route,'width':width,'height':height,'nonempty_draw_cells':len(bitmap),'wall_tail':int(walltail.sum()),'wall_tail_alone':int((bitmap==3).sum()),'glass_with_other':int((((bitmap&8)!=0)&(bitmap!=8)).sum()),'fitting_with_other':int((((bitmap&4)!=0)&(bitmap!=4)).sum())})
    print(frame,flush=True)
assert sum(x['stamped'] for x in samples)*4==46036384
# Cross-check R5 W and C tag histograms. No same-pixel attribution across instruments.
r5=rows(check(q/'jobs/D1/r5/stage/formal_materials.csv','78bb13175feff13fca7bb86f0ac6bb7eb0b0987eb0337a702b7feb81ca93fb15'))
n_counts={(int(v['serial']),int(v['tag'])):int(v['stamped']) for v in by_tag}
for run in ('obs2-W','obs3-C'):
    assert {int(r['rep'])for r in r5 if r['run']==run}=={0}
    for rep in (0,):
        compare={(int(x['serial']),int(x['tag'])):int(x['written']) for x in r5 if x['run']==run and int(x['rep'])==rep and int(x['written'])}
        for r in r5:
            if r['run']==run and int(r['rep'])==rep:
                assert int(r['high'])==(int(r['written']) if run=='obs2-W' and int(r['tag']) in (32,37,63) else 0)
        assert n_counts==compare
w5=rows(check(q/'analysis/w5final-repeat/counts.csv','37d9ce60c4074d671cbf2ba295e0e7b023e7bac8084669acdc7a7e116802a68a'))
assert len(w5)==len(samples)*4*3
for row in samples:
    records=[x for x in w5 if int(x['serial'])==row['serial']]
    assert {(x['run'],int(x['rep'])) for x in records}=={(run,rep) for run in ('obs2-W','obs3-C','obs4-W') for rep in range(4)}
    for x in records:
        assert row['stamped']==int(x['facades'])
        assert row['glass32']==int(x['tag32'])
        if x['run']!='obs3-C': assert row['glass']==int(x['glass']) and int(x['glass'])>=int(x['rays'])
summary=[]
for window,choose in [('all',lambda t:True),('town',lambda t:7.37<=t<9.60),('dome',lambda t:8.60<=t<9.60),('east',lambda t:16.30<=t<17.30),('from_lake',lambda t:t>=14.3)]:
    for route in routes:
        z=[r for r in by_route if r['route']==route and choose(float(r['t']))]
        batch=dict(window=window,route=route,samples=len(z))
        for k in list(z[0])[3:]:
            batch[k]=sum(r[k] for r in z)
        for width in (8,4):
            ok=[x for x in blocks if x['route']==route and x['width']==width and choose(float(x['t']))]
            for k in list(ok[0])[5:]:
                batch[k+'_'+str(width)+'x'+str(32//width)]=sum(v[k] for v in ok)
        summary.append(batch)
table('summary.csv',summary)
table('frames.csv',samples);table('pages.csv',by_page);table('routes.csv',by_route);table('raw.csv',by_tag);table('cells.csv',blocks)
save('inputs.sha256',''.join(f'{h}  {f}\n' for f,h in sorted(hashes.items())))
