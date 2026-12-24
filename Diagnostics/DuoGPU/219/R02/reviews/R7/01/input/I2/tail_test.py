"""CPU arithmetic controls and descriptive annotations of fixed, already sealed 221 archives."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import tail_diag as T
from patch import D,HERE
from r5_test import reject,MAN
from transfer_test import run_case

PARTS=('before_submit','submit_to_gpu','gpu_covered','display_tail')


def controls():
    early=T.split('.100','.090','.092','.096','.116')
    assert early['gpu_end_minus_L']==-4 and early['interval']==early['display_tail']==16
    assert early['callback_after_P'] is None
    cross=T.split('.100','.092','.096','.109','.116','.119')
    assert [cross[k] for k in PARTS]==[0,0,9,7]
    later=T.split('.100','.092','.096','.109','.116','.195')
    assert later['callback_after_P']==79 and cross['callback_after_P']==3
    assert all(later[k]==cross[k] for k in (*PARTS,'interval','gpu_end_minus_L'))
    exact=T.split('0.1000000000000001','0.102','0.103','0.104','0.1050000000000002')
    assert exact['interval']==50000000000001 and sum(exact[k] for k in PARTS)==exact['interval']
    for args in [(100,101,102,103,99),(100,102,101,103,104),(100,101,103,102,104),
                 (100,101,102,103,102),(100,101,102,103,104,103),(100,101,102,103,'nan'),
                 (100,101,102,103,0),(100,101,102,103,105.0)]:
        reject(T.split,*args)
    def row(i):
        return dict(serial=i,phase='nora',S=i*10,B=i*10+1,E=i*10+2,P=i*10+3)
    for reason in ['missing','zero_not_displayed','wrong_generation']:
        out=list(T.annotate([row(1),dict(row(2),failure=reason),row(3),row(4)]))
        assert all('interval' not in x for x in out[:3]) and out[-1]['previous_serial']==3
    out=list(T.annotate([row(1),row(3),row(4)]))
    assert out[1]['reason']=='discontinuity' and out[2]['previous_serial']==3
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as p:
        tmp=Path(p)
        (tmp/'manifest').write_bytes(MAN)
        d=tmp/'archive'
        d.mkdir()
        run_case(d,True,0)
        rows=T.analyze(d)['rows']
        assert [r.get('kind') for r in rows]==[None,'cut','map'] and rows[-1]['callback_after_P']>0
        bad=tmp/'failure'
        bad.mkdir()
        run_case(bad,False,19)
        reject(T.analyze,bad)
    print('Integer split: early E, overlapping execution, callback-only delay, missing, zero, serial gap, generation, wrong clocks and transfer controls OK')


def archives():
    src=D/'frames/b221'
    out=HERE/'evidence/tails'
    out.mkdir(exist_ok=True)
    selected=[src/'timed'/f'{tier}{light}1'/f'01-A-d{p}q{q}'
              for tier,q in [('bal',1),('nat',2)] for light,p in [('B',0),('D',1)]]
    maps=list(T.history.scan(src/'map'))
    assert len(maps)==8 and len(selected)==4
    for path in selected+maps:
        name=path.parent.name
        stamp=T.B.plain(path/'complete.json')
        try:
            result=T.analyze(path)
        except ValueError as err:
            assert name=='cmpMap3' and T.history.replay(path)['export']['console']['status']=='delimiter_anomaly'
            result=dict(acceptance=False,flight_eligible=False,reason='delimiter_anomaly',
                        receipt_sha256=T.B.sha(stamp),error=str(err),rows=[])
        assert T.B.plain(path/'complete.json')==stamp
        assert not result['acceptance'] and not result['flight_eligible']
        intervals=[r for r in result['rows'] if 'interval' in r]
        for x in intervals:
            assert all(type(x[k]) is int and x[k]>=0 for k in PARTS)
            assert sum(x[k] for k in PARTS)==x['interval']==x['endpoints']['P']-x['endpoints']['L']
            assert x['gpu_end_minus_L']==x['endpoints']['E']-x['endpoints']['L']
        if path in selected:
            assert intervals and all(r['callback_after_P'] is None for r in intervals)
            assert result['original_exclude']==json.loads((path/'metrics.json').read_bytes())['exclude']
            assert [x['serial'] for x in intervals if x['worst_second']]==result['original_worst_second']['serials']
        elif name!='cmpMap3':
            assert result['original']['status']=='incomplete' and result['final_settled_display']=='unproven'
            assert all(x['kind']=='cut' and x['callback_after_P'] is not None for x in intervals)
        print(name,'rows',len(result['rows']),'exact intervals',len(intervals),
              'issues',result.get('original_exclude',result.get('reason',result.get('original',{}).get('status'))))
        (out/(name+'.json')).write_text(json.dumps(result,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n')


if __name__=='__main__':
    controls()
    archives()
