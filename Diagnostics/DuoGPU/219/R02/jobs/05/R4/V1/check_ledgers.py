"""CPU-only negative cases. No simulated device receipt is ever accepted as a run."""
from copy import deepcopy
from pathlib import Path

import costs
import frames


def reject(reason,call):
    try:
        call()
    except ValueError as exc:
        print("rejected",reason,"->",exc)
        return
    raise AssertionError(reason)


def main():
    base=Path(__file__).resolve().parent/'evidence'
    trace=frames.rows(base/'cpu-690.csv')
    table=frames.rows(base/'cpu-v1.csv',frames.HEADER)
    signed=frames.rows(base/'cpu-v3.csv')
    assert all(a[k]==b[k] for a,b in zip(table,signed) for k in b)
    route=[dict(serial=t['serial'],arm='VO',batches=t['logical'],tris=t['tris'],
                candidates=t['edge_runs'],candidate_tris=t['edge_tris']) for t in trace]
    vo=frames.check(table,route,'VO')
    assert vo['empty_frames']==39
    print("independent CPU VO route + V3 summary",vo)
    full=[dict(t,arm='VS',candidates='0',candidate_tris='0') for t in table]
    vs=frames.check(full,[dict(t,arm='VS',candidates='0',candidate_tris='0') for t in route],'VS')
    common=dict(build=220,quality=1,period=0,model="fixture",weather=0,lock="fixture",resources="fixture",library_sha256="fixture")
    a=(vs,full,dict(common,arm='VS'))
    b=(vo,table,dict(common,arm='VO'))
    frames.compare(a,b)
    print("CPU VS/VO pair digest PASS")
    for field,bad in [('pages','22'),('compact','21'),('valid','0'),('serial','0'),('arm','VS'),
                      ('uploads','0'*16),('merged_hash','f'*16),('parent_hash',''),('candidates','900000000')]:
        tmp=deepcopy(table)
        tmp[210][field]=bad
        reject(field,lambda:frames.check(tmp,route,'VO'))
    reject("truncated",lambda:frames.check(table[:-1],route[:-1],'VO'))
    missing=deepcopy(table)
    for r in missing:
        if 6.18<=(int(r['serial'])-61)/30<7.18:
            r['candidates']=r['candidate_tris']='0'
    reject("no port candidates",lambda:frames.check(missing,missing,'VO'))
    absent=deepcopy(table)
    for r in absent:
        for k in frames.STATS:
            r[k]='0'
    reject("empty route",lambda:frames.check(absent,absent,'VO'))
    changed=deepcopy(full)
    changed[209]['parent_hash']='0'*16
    reject("wrong parent",lambda:frames.compare((vs,changed,a[2]),b))
    pages=[[],[(0,12,4,bytes([3,3,3,3]))],[(0,3,2,bytes([3]))],[(0,6,4,bytes([3,1]))]]
    counter=costs.counter(pages)
    def sections(planes):
        return [(1,0,0,12,i*3,3,p) for i,p in enumerate(planes)]
    assert costs.totals(sections([1,0,0,2]),counter)==(1,4,1,48,24,12,6)
    assert costs.totals(sections([1,1,2,2]),counter)==(1,4,0,48,48,12,12)
    assert costs.totals([],counter)==(0,0,0,0,0,0,0)
    reject("interior skip",lambda: costs.totals(sections([0,1,0,0]),counter))
    reject("bad plane",lambda: costs.totals(sections([6,0,0,0]),counter))
    reject("short page skip",lambda:costs.totals([(2,0,0,3,0,3,1)],counter))
    reject("torn quad",lambda:costs.totals([(3,0,0,6,0,3,0)],counter))
    reject("reorder",lambda:costs.totals(reversed(sections([0,0])),counter))
    reject("wrong validator",lambda:frames.load_v3(base/'unavailable.py'))
    print("offline controls PASS")


if __name__=='__main__':
    main()
    import edge_counts
    trace=frames.rows(Path(__file__).resolve().parent/'evidence/cpu-690.csv')
    # Only a pure checker input. No fake receipts or on-disk runs.
    rows=[dict(serial=r['serial'],arm='V',actual='V',requested='V',library_origin='A',
               **{a:r[b] for a,b in edge_counts.COUNTS}) for r in trace]
    edge_counts.check_rows(rows,trace)
    for field,val in [('batches','0'),('candidates',str(2**32-1)),('tris','1'),('candidate_tris','0'),('actual','A')]:
        bad=deepcopy(rows)
        bad[260][field]=val
        reject("edge "+field,lambda:edge_counts.check_rows(bad,trace))
    group=[dict(run=str(i),model='Arc07',build=1,period=0,quality=1,library_sha256='fixture',resources='fixture',
                weather=0,lock='fixture',mode='nora-photos',args=[],arm='V') for i in range(3)]
    edge_counts.check_group(group)
    for field,val in [('period',1),('run','1'),('model','Arc49'),('args',['--v3-proof']),('args',['--v3-merge']),('args',['--map-cut219']),('motion219','0-1'),('recovery',True),('arm','VO')]:
        bad=deepcopy(group)
        bad[0][field]=val
        reject("edge "+field,lambda:edge_counts.check_group(bad))
    print('V count comparison unit checks PASS. No V device result.')
    import live
    sample=[dict(serial=str(i+1),present_seen='1',displayed='1',t=str(t),present_s=str(5*i+4),
                 gpu_start_s=str(5*i+1),gpu_end_s=str(5*i+2),interrupted='0',status='4',
                 batches='7',candidates='2',tris='84',candidate_tris='8',
                 actual='V',arm='V',requested='V',library_origin='A') for i,t in enumerate((-2.,6.2,6.5,15.))]
    assert live.check(sample,sample,sample)==2
    for key,bad in [('serial','4'),('candidates','4294967295'),('candidate_tris','0'),
                    ('present_seen','0'),('gpu_end_s','nan'),('status','5'),('interrupted','1'),
                    ('actual','A'),('library_origin','V'),('displayed','0')]:
        changed=deepcopy(sample)
        changed[1][key]=bad
        reject('live '+key,lambda:live.check(changed,changed,changed))
    off=[dict(x,candidates='0',candidate_tris='0') if 6.18<=float(x['t'])<7.18 else x for x in sample]
    reject('live inactive port',lambda:live.check(off,off,off))
    reject('missing last callback',lambda:frames.callbacks(sample,sample[:-1]))
    zero=deepcopy(sample)
    zero[0].update(displayed='0',present_s='0')
    frames.callbacks(zero,zero)
    print('Synthetic callback and variable-length V activity validation PASS. Live V disabled.')
