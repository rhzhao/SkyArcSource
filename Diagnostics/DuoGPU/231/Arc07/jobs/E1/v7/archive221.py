"""Read-only overlap with historical 221 GP and 230 S07 evidence. No authentic 232 input."""
from collections import defaultdict
import csv, json, hashlib, runpy, sys, ast
from pathlib import Path
from cpu232 import HERE, O, both, digest
from traffic232 import binding

GP=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images')
B1=HERE.parents[1]/'B1'
MIRROR_SHA='4d9b47b52454effce7f8ef8d08192b439fd75de610af4483745a89dc8f1063ae'

def mirror_draws(v):
    paths=[B1/sub/'mirror.csv' for sub in ('mirror','mirror_checked','replay_mirror')]
    assert all(digest(p)==MIRROR_SHA for p in paths)
    data=defaultdict(list)
    for row in csv.DictReader(paths[1].open()):
        s,p,a,b,w,off,dry=(int(row[k]) for k in 'serial page lo hi width offset_bytes dry'.split())
        assert off==a*w and w==v['WIDTHS232'][p] and dry in (0,1)
        label='facade_vs + facade_fs' if dry else 'facade_vs + facade_clip_fs'
        data[s].append([p,label,w,a,b,v['LENGTHS232'][p]])
    assert sorted(data)==list(range(1,627))
    return data

def ref(out):
    v=runpy.run_path(str(out/'duo-nora.py'))
    camera=[json.loads(x) for x in (out/'camera_cpu.jsonl').read_text().splitlines()]
    vehicles=[json.loads(x) for x in (out/'traffic_cpu.jsonl').read_text().splitlines()]
    assert len(camera)==len(vehicles)==690
    gp={}
    sums={}
    seen=defaultdict(set)
    counts=defaultdict(list)
    bodyerr=0.
    paths=sorted(GP.glob('ep*/0*-GP-*/data/**/*.gp219.json'))
    assert len(paths)==272
    for path in paths:
        root=next(x for x in path.parents if x.name.startswith(('01-GP-','02-GP-')))
        record=root/'complete.json'
        expected=json.loads(record.read_text())
        sums[str(record.relative_to(GP))]=digest(record)
        assert digest(path)==expected['hashes'][str(path.relative_to(root))]
        a=json.loads(path.read_text())
        b=a['inputs']
        k=a['serial']-61
        p=b['period']
        assert p==(1 if root.name.startswith('01-GP-') else 0)
        assert a['run']==expected['run'] and a['lab']['content']=='9000037dfb342b05'
        assert a['lab']['resources']=='b7223c8befd5f07a' and b['quality']==1 and b['camera']==0 and b['planar']
        assert binding(vehicles[k+60])==b['traffic'],k
        assert b['sources']['packed']['city'][0][0]==140194460
        views=both(camera[k+60],p)
        for x,y,name in zip(views,(b['globals'],b['mirror']['globals']),('main','mirror')):
            assert y==b['sources']['bindings'][name]['globals']
            assert b['sources']['bindings'][name]['ray']['sizes20']==[10609696,59522528,331376]
            assert all(x[l:r]==y[l:r] for l,r in [(48,80),(88,92),(112,120),(144,148),(168,184),(188,192)]),(k,p)
            uf=v['floats232'](y,192)
            err=max(abs(i-j) for i,j in zip(v['floats232'](x,192)[32:48],uf[32:48]))
            assert err<1e-6
            bodyerr=max(bodyerr,err)
            if 'lighting232' in v and name=='main':
                v['lighting232'](uf,p,k)
        active=sorted(t[0] for t in b['active'])
        fine=[t[0] for t in b['sources']['bindings']['draws'][0]['fine']]
        assert fine and set(fine)<=set(active) and active[-1]<2304
        seen[k].add((tuple(active),tuple(fine)))
        counts[k].append([len(active),len(fine),len(vehicles[k+60])])
        gp.setdefault(k,dict(active=active,fine=fine))
    assert len(sums)==8 and len(gp)==34
    shot=v['SHOTS']
    old=O/'runs/r6-day-F'
    assert digest(old/'launch.log')==json.loads((old/'record.json').read_text())['hashes']['launch.log']
    active=[ast.literal_eval(x.split('active=')[1]) for x in (old/'launch.log').read_text().splitlines() if x.startswith('S07Tiles')]
    assert len(active)==5 and all(gp[k]['active']==ids for k,ids in zip(shot,active))
    assert [k for k in shot if len(seen[k])!=1]==[549]
    for k in shot:gp[k]['valid']=sorted(v['digest232']([x,y]) for x,y in seen[k])
    stats=dict(source=str(GP),records=len(paths),verified_receipts=sums,frames=sorted(gp),
               direct_vehicle_count_crc_matches=len(paths),direct_light_district_sun_leaf_matches=len(paths),
               max_body_error=bodyerr,active_or_fine_set_varies=[k for k in gp if len(seen[k])!=1],
               tile_counts=dict(counts),fixed_active_match_230=True,synthetic_232=False,identity_verified=False,
               grant_timing=False,scope='221 GP binding metadata only, never a 232 capture')
    return v,camera,vehicles,gp,stats

def run(out,create=False):
    v,camera,vehicles,gp,stats=ref(out)
    mirror=mirror_draws(v)
    sha=v['digest232']
    ix=[i for i,*_ in v['expected232'](0)]
    traffic={i:[len(vehicles[i+60]),sha(vehicles[i+60])] for i in ix}
    lighting={}
    for p in (0,1):
        for i,s,*_ in v['expected232'](p):
            m=both(camera[s-1],p)[0]
            lighting[i,p]=sha(m[48:80]+m[88:92]+m[188:192])
    ftiles={k:gp[k]['valid'] for k in v['SHOTS']}
    mirrored={i:sha(mirror[i+61]) for i in ix}
    stats.update(mirror_3copies=MIRROR_SHA,mirror_rows=sum(map(len,mirror.values())),
                 zero_vehicle_sampled=[i for i,row in traffic.items() if row[0]==0],
                 minimum_mirror_facade_draws=min(len(mirror[i+61]) for i in ix))
    assert stats['zero_vehicle_sampled']==list(range(272,288))
    assert stats['minimum_mirror_facade_draws']>0
    text='# CPU f230 traffic, light and mirror facade schedule. 221 GP fixed tile references.\n'
    for key,m in [('TRAFFIC232',traffic),('LIGHT232',lighting),('FIXED_TILES232',ftiles),('MIRROR232',mirrored)]:
        text+=key+' = {\n'+''.join(f'    {i!r}: {d!r},\n' for i,d in m.items())+'}\n'
    target=HERE/'references232.inc'
    if create:
        with target.open('x') as stream:stream.write(text)
    assert target.read_text()==text
    (out/'archive221-observations.json').write_text(json.dumps(stats,indent=2))
    (out/'tile-fixture-source.json').write_text(json.dumps(gp,sort_keys=True))
    print('Historical GP',stats['records'],'records',len(gp),'frames, 230 five fixed, CPU traffic, light, mirror facade verified',flush=True)
if __name__=='__main__':
    name=sys.argv[1]
    assert name.isalnum()
    run(HERE/'samples'/name,'--create' in sys.argv[2:])
