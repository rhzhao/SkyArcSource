"""Static GPU intervals cannot be added, even for labels in one encoder."""
import csv
import statistics as st
import sys
from pathlib import Path
from pairs import table, write
import json

root = Path(sys.argv[1])
rows = []
for label, arm in [('s0',0),('s3',3),('s3r',3),('s0r',0)]:
    [run] = (root/label).glob('stages-*/run.json')
    conf = json.loads(run.read_text())
    assert conf['arm']==arm and not conf.get('landing', conf['build']!=206) and conf['weather']==0
    assert conf['ids']==[str(i) for i in range(15,29)] and conf['build'] in (202,206) and root.name==f"phone{conf['build']}"
    p = run.parent/'data'
    frames = table(p/'flight.csv')
    assert len(frames)==14*9
    assert all(int(r['arm'])==arm and r['specialized']=='1' and r['rt']=='1' and
               r['quality']=='1' and r['status']=='4' and r['interrupted']=='0'
               and r['weather']=='0' for r in frames)
    stages = table(p/'stages.csv')
    for shot in conf['ids']:
        q = [r for r in frames if r['id']==shot][1:]
        assert len(q)==8 and len({r['thermal'] for r in q})==1
        group = [r for r in stages if r['id']==shot]
        assert 'Survey and flight' in {r['stage'] for r in group}
        for stage in sorted({r['stage'] for r in group}):
            block = [r for r in group if r['stage']==stage]
            assert [int(r['repeat']) for r in block]==list(range(1,9))
            med=lambda k: st.median(float(r[k]) for r in block)
            rows.append(dict(label=label,arm=arm,id=shot,stage=stage,
                             thermal=q[0]['thermal'],v=med('v_ms'),f=med('f_ms')))
write(root/'stages.csv', rows)
pairs=[]
for shot,stage in sorted({(r['id'],r['stage']) for r in rows}):
    q = [r for r in rows if r['id']==shot and r['stage']==stage]
    assert len(q)==4
    for channel in ('v','f'):
        a,b,c,d=[r[channel] for r in q]
        pairs.append(dict(id=shot,stage=stage,phase=channel,
            heat=''.join(r['thermal'] for r in q),
            base=(a+d)/2,alt=(b+c)/2,gain=(a+d-b-c)/2,
            ab=a-b,ba=d-c,drift=max(abs(a-d),abs(b-c))))
write(root/'stages-diff.csv', pairs)
for p in pairs:
    if p['stage'] in ['Survey and flight','Planar reflection'] and p['phase']=='f':
        print(p['id'], p['stage'].split()[0],p['heat'],*(round(p[k],2) for k in ('base','alt','gain','ab','ba','drift')))
