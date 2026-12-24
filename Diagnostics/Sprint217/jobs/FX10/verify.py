"""Independent checks on the eight flight1..3 traces included in dusk1.
No GPU, benchmark edits or scratch copies. Negative cases only use memory."""
from collections import defaultdict, Counter
from decimal import Decimal
from unittest.mock import patch
import csv
import hashlib
import io
import json
import nora_windows as w


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def verify_snapshot():
    snap = w.HERE/'dusk1'
    runs = json.loads((snap/'manifest.json').read_text())
    assert hashlib.sha256((w.HERE/'nora_windows.py').read_bytes()).hexdigest()==runs['script_sha256']
    assert not runs['warnings'] and not runs['excluded'] and len(runs['accepted'])==8
    assert len({i['pose_sha256'] for i in runs['accepted']})==1
    windows = {(r['path'], r['window']):r for r in rows(snap/'windows.csv')}
    frames = {(r['path'],int(r['frame'])):r for r in rows(snap/'frames.csv')}
    rolling = {(r['path'],int(r['first'])):r for r in rows(snap/'rolling30.csv')}
    strata = Counter()
    for r in rows(snap/'strata.csv'):
        strata[r['path'],r['window']]+=int(r['n'])
    assert all(n==int(windows[k]['n']) for k,n in strata.items())
    for run in runs['accepted']:
        name = run['path']
        source = w.NORA/name
        assert (source/'ok').is_file()
        for file, digest in run['csv_sha256'].items():
            assert hashlib.sha256((source/file).read_bytes()).hexdigest()==digest
        raw = rows(source/'raw.csv')
        stream = rows(source/'stream.csv')
        stage = rows(source/'stages.csv')
        main = {int(r['repeat']):r for r in stage if r['stage']=='Survey and flight'}
        mirror = {int(r['repeat']):r for r in stage if r['stage']=='Planar reflection'}
        assert len(raw)==len(stream)==len(main)==690
        assert len(mirror)==(617 if run['proof'] else 690)
        for i, line in enumerate(raw):
            r = frames[name,i-60]
            assert int(line['serial'])==i+1 and int(line['frame'])==i-60
            assert int(r['skip'])==int(run['proof'] and i>=617)
            assert Decimal(r['main_f_ms'])==Decimal(main[i+1]['f_ms'])
            assert Decimal(r['upload_us'])==Decimal(stream[i]['upload_us'])
            if i+1 not in mirror:
                assert not r['mirror_f_ms']
            else:
                v,m=main[i+1],mirror[i+1]
                s,t=Decimal(v['v_start_ms']),Decimal(m['f_start_ms'])
                intersection=max(0,min(s+Decimal(v['v_ms']),t+Decimal(m['f_ms']))-max(s,t))
                assert intersection==Decimal(r['overlap_main_v_mirror_f_ms'])
        # Decimal prefix sums cross-check all 601 starts and cross-marker maxima.
        total=[Decimal(0)]
        for r in raw[60:]:
            total.append(total[-1]+Decimal(r['gpu_ms']))
        sums=[total[j+30]-total[j] for j in range(601)]
        for i,v in enumerate(sums):
            assert Decimal(rolling[name,i]['gpu_total_ms'])==v
        for label,subset in [('slow30',range(601)),('slow30_cross_any',[
                i for i in range(601) if raw[60+i]['id']!=raw[89+i]['id']])]:
            winner=windows[name,label]
            assert Decimal(winner['gpu_total_ms'])==max(sums[i] for i in subset)
        print(name, 'ok', len(stage), 'stage samples')
    b = [r['path'] for r in runs['accepted'] if r['arm']=='B']
    assert len(b)==3
    spans=[]
    for start in range(601):
        vals=[rolling[n,start] for n in b]
        d=dict(first=start,last=start+29,segments=vals[0]['first_id']+'-'+vals[0]['last_id'])
        for key in ('gpu_ms','main_f_ms','main_v_ms','encode_ms'):
            vs = [float(r[key]) for r in vals]
            d[key+'_min'],d[key+'_max'] = min(vs),max(vs)
            d[key+'_span_pct'] = 100*(max(vs)/min(vs)-1)
        d['upload_max'] = max(int(r['uploads']) for r in vals)
        spans.append(d)
    for key in ['gpu_ms_span_pct','main_f_ms_span_pct']:
        print(key,'>=10%',sum(s[key]>=10 for s in spans),'of 601 overlapping windows')
        print('peak',max(spans,key=lambda s:s[key]))


def negatives():
    key=('A','1','1','flight1')
    folder = w.NORA/'A-1-1-stages-flight1'
    assert (folder/'ok').is_file()
    source={k:rows(folder/(k+'.csv')) for k in ('raw','stream','stages')}
    for group, index, k,v in [('raw',0,'id','02'), ('raw',0,'proof','1'),('raw',0,'t','0'),
                              ('stream',3,'seq','0'),('stream',3,'charged_bytes','0'),
                              ('stream',3,'t_ms','1'),('stages',3,'repeat','2'),
                              ('stages',3,'f_ms','nan')]:
        def load(p,_):
            rs=list(source[p.stem])
            if p.stem==group:
                rs[index]=dict(rs[index],**{k:v})
            return rs
        with patch.object(w,'load_csv',load):
            try:
                w.read_run(folder,key)
                raise AssertionError(k+' invalid row accepted')
            except ValueError as e:
                print('rejected',group,k,e)
    with patch.object(w,'load_csv',side_effect=AssertionError('read before ok')):
        try:
            w.read_run(w.HERE/'missing-sentinel',key)
            raise AssertionError('no ok accepted')
        except ValueError as e:
            print('rejected',e)


if __name__=='__main__':
    verify_snapshot()
    negatives()
    print('PASS')
