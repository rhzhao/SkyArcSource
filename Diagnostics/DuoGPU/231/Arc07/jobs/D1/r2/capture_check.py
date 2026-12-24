"""Read-only validation of direct r2b command traces against local D1 entries."""
from replay import *
from register import nums
assert Path.cwd().resolve()==K
assert verify()==(K/'data/inputs.sha256').read_text()
files={}
for line in (D3/'host_inputs.sha256').read_text().splitlines():
    h,p=line.split('  ',1)
    files[Path(p)]=h
views={int(r['serial']):r for r in read(D2/'views.csv')}
cmds=read(K/'data/stream.csv')
orig=[]
s='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
for name in ('r2b-f','r2b-f2','r2b-tile','r2b-f3'):
    p=D/'maclab'/name
    split=name=='r2b-tile'
    mode='TILE'if split else 'F'
    for f in ('observed.csv','routes.csv','draws.csv','platform.txt'):
        assert sha(p/f)==files[p/f]
    for sn in FIX:assert sha(p/f'{sn}-0001.bgra')==files[p/f'{sn}-0001.bgra']
    obs=read(p/'observed.csv');route=read(p/'routes.csv')
    assert len(obs)==len(route)==10
    assert [nums(r,'serial rep')for r in obs]==[(sn,rep)for sn in FIX for rep in (0,1)]
    evidence=[]
    for r,t in zip(obs,route):
        sn,rep=nums(r,'serial rep')
        assert r['role']==t['role']==('read'if rep else'warm')
        assert nums(t,'serial rep')==(sn,rep)and t['mode']==mode
        assert (r['origin'],r['rt'],r['planar'])==('F','true','true')
        assert r['library']==t['library']=='2'and r['sha']==t['shader']==s
        assert nums(t,'pages active_draws switches')==(22,0,0)
        assert all(np.float32(r[k])==np.float32(views[sn][k])for k in 't px py pz eye_x eye_y eye_z'.split())
        if rep:assert nums(r,'uploads charged')==(0,0)
        evidence.append([r[k]for k in 't px py pz eye_x eye_y eye_z rt planar library origin sha uploads charged'.split()])
    if not orig:orig=evidence
    assert orig==evidence
    actual=[nums(r,'serial rep page first_index end_index index_bytes alternate')for r in read(p/'draws.csv')]
    desired=[(int(r['serial']),1,*nums(r,'page first_index end_index index_bytes'),0)for r in cmds
             if int(r['serial'])in FIX and int(r['arm'])==(3 if split else 0)]
    assert actual==desired
    print('PASS',name,mode,len(actual),'ordered facade draws; identical camera inputs, F hash, RT, planar and upload fields on 5x2 rows')
