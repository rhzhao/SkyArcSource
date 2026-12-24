from equal import *
from collections import Counter
import re
def by(n):return read(B/f'data/{n}.csv')
def audit():
    # Strict ordering for every published preview and its raw capture.
    canonical=[(f'{i:02}',str(v),m) for i in range(1,57) for m in ('native','balanced') for v in (188,159,192)]
    def pathcheck(a,field):
        for r in a:
            rel=r[field]
            assert (B/rel).is_file()
            assert Path(rel).stem==r['id']
            assert r['build'] in Path(rel).parts
            if 'mode' in r:assert r['mode'] in Path(rel).parts
    for n,key in [('originals','path'),('repeats-index','image')]:
        rs=by(n)
        assert [(r['id'],r['build'],r['mode']) for r in rs]==canonical
        pathcheck(rs,key)
    match=by('matched-originals');pathcheck(match,'path')
    assert [r['id'] for r in match]==ids
    pathcheck(by('cold'),'image')
    assert len(by('cold'))==28
    for r in by('photo-qc'):
        pre={'run1':'originals','repeat':'repeats','full':'matched'}[r['label']]
        file=B/pre/r['build']/r['mode']/(r['id']+'.png')
        assert hashlib.sha256(file.read_bytes()).hexdigest()==r['sha256']
    for f in ('telemetry-index','unscored'):
        for r in by(f):assert hashlib.sha256((B/r['path']).read_bytes()).hexdigest()==r['sha256']
    assert len(by('observations'))==176
    assert len(by('repeats-index'))==len(by('legs'))==len(by('poses'))==len(by('self'))==336
    assert len(by('closing-legs'))==len(by('closing-poses'))==112
    assert len(by('matched-poses'))==56
    assert len(by('switches'))==18
    assert len(by('tracks'))==336
    assert len(by('pixels'))==504
    assert len(by('matched-pixels'))==112
    assert all(float(r['p_gt_4m'])==0 for f in ('tracks','closing-tracks') for r in by(f))
    assert all(not r['diff'] and not int(r['pending']) for f in ('poses','closing-poses','matched-poses') for r in by(f))
    a=[r for r in by('timing-qc') if r['scope']=='measured']
    assert len(a)==8 and all(not int(r['missing_present']) and not int(r['bad_gpu']) for r in a)
    assert len(by('closing-check'))==14 and len(by('excluded'))==18
    assert len(by('reviews'))==10
    assert len(by('inputs-159'))==236 and len(by('assets'))==181
    assert all(r['slow_sec']=='8' for r in by('mach-summary'))
    assert [r['after'] for r in by('installs')]==['193','194','195']
    assert [r['source_build'] for r in by('installs')]==['188','159','192']
    assert by('installs')[-1]['sha256']=='eb4d2623974cd3e2b79deac8294bfb3c9a69830bcb7d4fe682f0fc3a0a954cc6'
    rb=json.loads((B/'data/readback.json').read_text())
    assert rb['installed_build']==195
    for r in by('closing-runs'):assert r['install']=='195' and r['end']<=rb['checked']
    print('readback',rb)
    print('captures',Counter(x['label'] for x in by('photo-qc')))
    print('file counts',Counter(x.suffix for x in B.rglob('*') if x.is_file()))
    print('primary timing frames',sum(int(i['rows']) for i in a if i['run']=='run1'))
    print('retest timing frames',sum(int(i['rows']) for i in a if i['run'].startswith('closing')))
    print('archive',len(by('telemetry-index')),'valid raw tables,',len(by('unscored')),'unscored controls')
    print('PASS')
if __name__=='__main__':audit()
