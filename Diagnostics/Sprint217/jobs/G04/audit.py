from pathlib import Path
from statistics import median as med
import csv,json,hashlib
j=Path(__file__).resolve().parent
D=j.parents[1]
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
ph={(r['job'],r['id']):r for r in read(D/'ph0.csv')}
rows=[]
for probe in ('MixPH2glass','MixPH2pane','MixPH1building'):
 for direction,left,right,sign in [('F','BB',probe,1),('R',probe,'BB',-1)]:
    p=D/'run'/f'{left}XvsX{right}-stages-2-probe'
    if not (p/'ok').exists():
        print('missing',p);continue
    m=json.loads((p/'inputs.json').read_text())
    for side,key in [(left,'control'),(right,'sources')]:
        src=D/'proof'/('M03stable' if side=='BB' else side)/'hardware.metal'
        assert hashlib.sha256(src.read_bytes()).hexdigest()==m[key]['hardware.metal']
    raw=read(p/'raw.csv')
    by={r['serial']:r for r in raw}
    assert len(by)==len(raw)==64
    for s in read(p/'stages.csv'):
        r=by[s['repeat']]
        assert r['id']==s['id']
        k={'Survey and flight':'main','Planar reflection':'mirror'}.get(s['stage'])
        if k:
            for a in 'fv':
                assert k+'_'+a not in r
                r[k+'_'+a]=s[a+'_ms']
    for n in ('27','20','21','28'):
        rr=[r for r in raw if r['id']==n]
        assert ''.join(r['arm'] for r in rr)=='AAAABBBBBBBBAAAA'
        assert all((r['sea'],r['skip'],r['pending'],r['quality'],r['lib'],r['weather'],r['vis'])==('1','0','false','2','hardware','0','0') for r in rr)
        row=dict(job=p.name,id=n,ms=rr[0]['ms'],direction=direction,heat=''.join(sorted({r['heat'] for r in rr})))
        for k in ['main_f','mirror_f','gpu','main_v','mirror_v','cpu']:
            x=[float(r[{'gpu':'gpu_ms','cpu':'encode_ms'}.get(k,k)]) for r in rr]
            a,b=round(med(x[:4]+x[12:]),5),round(med(x[4:12]),5)
            delta=round(sign*(a-b),5)
            if sign==1: assert abs(delta-float(ph[p.name,n][k+'_delta']))<.000011
            row[k+'_BB'],row[k+'_probe'],row[k+'_delta']=(a,b,delta) if sign==1 else (b,a,delta)
            if k=='gpu':
                v=[med(x[t:t+4]) for t in range(0,16,4)]
                for t,y in enumerate(v):row['slot'+str(t)]=y
                row['drift_pct']=round(100*max(abs(v[i]-v[3-i])/min(v[i],v[3-i]) for i in [0,1]),3)
        rows.append(row)
        print(probe,n,direction,row['heat'],*(row[k] for k in ('main_f_delta','mirror_f_delta','gpu_delta','drift_pct')))
with (j/'data.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
