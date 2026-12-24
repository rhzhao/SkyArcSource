from pathlib import Path
import csv,json,hashlib,statistics as s
here=Path(__file__).resolve().parent
D=here.parents[1]
def read(path):
    with path.open() as f:return list(csv.DictReader(f))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def metrics(p,seq):
    meta=json.loads((p/'inputs.json').read_text())
    for side,src in zip(('control','sources'),('M03stable','MixPH1building') if seq=='CPPC' else ('MixPH1building','M03stable')):
        assert digest(D/'proof'/src/'hardware.metal')==meta[side]['hardware.metal']
    data=read(p/'raw.csv')
    raw={r['serial']:r for r in data}
    assert len(raw)==len(data)==64
    for st in read(p/'stages.csv'):
        r=raw[st['repeat']]
        assert st['id']==r['id']
        if st['stage'] in ('Survey and flight','Planar reflection'):
            name='main' if st['stage']=='Survey and flight' else 'mirror'
            for k in ('v','f'):
                assert name+'_'+k not in r
                r[name+'_'+k]=st[k+'_ms']
    for i in ('27','20','21','28'):
        rows=[r for r in data if r['id']==i]
        assert ''.join(r['arm'] for r in rows)=='AAAABBBBBBBBAAAA'
        assert all((r['slot'],r['weather'],r['vis'],r['lib'],r['quality'],r['pending'],r['skip'],r['sea'])==(str(j//4),'0','0','hardware','2','false','0','1') for j,r in enumerate(rows))
        for k in ('gpu_ms','main_f','main_v','mirror_f','mirror_v','encode_ms'):
            v=[float(r[k]) for r in rows]
            slots=[s.median(v[a:a+4]) for a in range(0,16,4)]
            c,b=([slots[j] for j in range(4) if seq[j]==a] for a in 'CP')
            C,P=(s.median(t for j,t in enumerate(v) if seq[j//4]==a) for a in 'CP')
            dc,dp=(100*abs(x-y)/min(x,y) for x,y in (c,b))
            heat=''.join(sorted(set(r['heat'] for r in rows)))
            if seq=='CPPC':
                x=next(r for r in read(D/'ph0.csv') if r['job']==p.name and r['id']==i)
                assert abs(float(x[{'gpu_ms':'gpu','encode_ms':'cpu'}.get(k,k)+'_delta'])-(C-P))<0.00002
            yield dict(job=p.name,id=i,ms=rows[0]['ms'],heat=heat,order=seq,metric=k,**{'s'+str(j):z for j,z in enumerate(slots)},C=C,P=P,diff=C-P,low=min(c)-max(b),high=max(c)-min(b),drift_C_pct=dc,drift_P_pct=dp,stable=int(len(heat)==1 and max(dc,dp)<10))
out=[]
for seq,label in [('CPPC','BBXvsXMixPH1building'),('PCCP','MixPH1buildingXvsXBB')]:
    p=D/'run'/(label+'-stages-2-probe')
    if (p/'ok').exists():out.extend(metrics(p,seq))
    else:print('missing',p)
with (here/'sensitivity.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=out[0])
    w.writeheader()
    for r in out:
        w.writerow({k:round(v,6) if type(v)==float else v for k,v in r.items()})
        if r['metric'] in ('gpu_ms','main_f','mirror_f'):print(*(round(v,3) if type(v)==float else v for v in list(r.values())[1:]))
