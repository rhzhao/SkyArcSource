"""Check independent base intervals and residency against archived raw non-performance facts."""
from cpu232 import *
from collections import defaultdict

def intervals(row,v):
    main,mirror=row[:2]
    length=v['LENGTHS232'][0]
    town='settlement_vs + land_fs'
    clip='settlement_vs + mirror_land_fs'
    return ([[0,town,4,a,b,length] for a,b in main],
            [[0,town if dry else clip,4,a,b,length] for a,b,dry in mirror])

def track(folder):
    data=[]
    record=json.loads((folder/'record.json').read_text())
    for key in ('data/flight.csv','data/route218.csv','data/nora.csv'):
        assert digest(folder/key)==record['hashes'][key]
        with (folder/key).open() as f:data.append(list(csv.DictReader(f)))
    assert len(data[0])==len(data[1])==len(data[2])
    return list(zip(*data))

def pose(x,r,z):
    return tuple(x[a] for a in 'x y z speed bank yaw pitch'.split())+tuple(z[a] for a in 'cx cy cz'.split())

def run(out,create=False):
    path=out/'base_cpu.jsonl'
    assert digest(path)=='278dcc10a177f465dd30a403fccfe946a22323a1b6cace6ea1015236a45d9c22'
    rows=[json.loads(x) for x in path.read_text().splitlines()]
    packed=rows.pop(0)
    assert packed==[140194460,3664489262,51513336,2818784430] and len(rows)==690
    v=runpy.run_path(str(out/'duo-nora.py'))
    shots={i for i,*_ in v['expected232'](0)}
    sha=v['digest232']
    m0={};m1={};terrain={}
    for i in sorted(shots):
        x=rows[i+60]
        main,mirror=intervals(x,v)
        assert main and mirror and x[2] and x[3]
        m0[i]=sha(main);m1[i]=sha(mirror);terrain[i]=sha(x[2:4])
    history={}
    for label in ('r4-day-F','r5-day-F','r6-day-F','r5-dusk-F','r6-dusk-F'):
        folder=O/'runs'/label
        tr=track(folder)
        assert len(tr)==690
        assert all(x['streaming']=='0' and [int(z['uploads']),int(z['charged_bytes'])]==row[4:]
                   for (x,r,z),row in zip(tr,rows))
        history[label]=dict(rows=len(tr),receipt=digest(folder/'record.json'))
    poses=track(O/'runs/r6-day-F')
    selected={pose(*xyz):i for i,xyz in enumerate(poses,-60) if i in shots}
    assert len(selected)==123
    checked={}
    hit=set()
    for label in ('02-f','03-facade-color','05-wall-constant','06-facade-no-rt','07-no-planar','09-f'):
        folder=HERE.parents[2]/'runs'/label
        matches=[]
        for x,r,z in track(folder):
            index=selected.get(pose(x,r,z))
            if index is None:continue
            main=rows[index+60][0]
            assert int(r['base_draws'])==len(main) and int(r['base_tris'])==sum((b-a)//3 for a,b in main)
            matches.append(index)
        checked[label]=dict(same_pose=matches,receipt=digest(folder/'record.json'))
        hit.update(matches)
    assert len(hit)==114
    gp=json.loads((out/'tile-fixture-source.json').read_text())
    gp_exceptions=sorted(int(i) for i,item in gp.items() if rows[int(i)+60][2:4]!=[item['active'],item['fine']])
    assert gp_exceptions==[499,512,513]
    assert all(terrain[i] in v['FIXED_TILES232'][i] for i in v['SHOTS'])
    stats=dict(source='CPU f230 base page and settled terrain. No 232 app or GPU.',packed_page_zero=packed,
               input_sha=digest(path),source_sha=digest(out/'base_cpu.rs'),selected_count=len(shots),
               min_main=min(len(rows[i+60][0]) for i in shots),min_mirror=min(len(rows[i+60][1]) for i in shots),
               min_active=min(len(rows[i+60][2]) for i in shots),min_fine=min(len(rows[i+60][3]) for i in shots),
               fixed_221_async_observed_alternates_excluded=[549],source_221_async_tile_exceptions=gp_exceptions,
               historical_690_upload_pairs=history,base231_counts_only=checked,base231_matching_pose_coverage=len(hit),
               uncovered_by231=sorted(shots-hit),identity_verified=False,grant_timing=False)
    text='# CPU f230 base page and settled terrain. See basecheck232.py.\n'
    text+='UPLOADS232 = '+repr(sha([x[4:] for x in rows]))+'\n'
    for key,values in [('MAIN_BASE232',m0),('MIRROR_BASE232',m1),('TERRAIN232',terrain)]:
        text+=key+' = {\n'+''.join(f'    {i}: {d!r},\n' for i,d in values.items())+'}\n'
    target=HERE/'base232.inc'
    if create:
        with target.open('x') as stream:stream.write(text)
    assert target.read_text()==text
    (out/'basecheck.json').write_text(json.dumps(stats,indent=2))
    print('Base page CPU',len(shots),'points, 231 count crosschecks',len(hit),'poses, settled upload pairs',len(history)*690,flush=True)
if __name__=='__main__':
    name=sys.argv[1]
    assert name.isalnum()
    run(HERE/'samples'/name,'--create' in sys.argv[2:])
