from analysis231 import *
for d in sorted((P/'runs').glob('*')):
    if not (d/'ended.json').exists():continue
    info=load(d/'spec.json');rows1=d/'data/flight.csv'
    if not rows1.exists():print(d.name,'no capture');continue
    f=rows(rows1);n=rows(d/'data/nora.csv');r=rows(d/'data/route218.csv')
    q=[(i+1,x['t'],x['thermal'],n[i]['battery_state'])for i,x in enumerate(f) if not i or f[i-1]['thermal']!=x['thermal'] or n[i-1]['battery_state']!=n[i]['battery_state']]
    print(d.name, len(f),q, 'end',load(d/'data/nora219.json')['end_thermal'],'records', (d/'record.json').exists(), 'selector',sorted(set(t['used231'] for t in r)))
    if (d/'exception.json').exists():print(load(d/'exception.json')['reason'])
