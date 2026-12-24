import csv, json, hashlib
from pathlib import Path
from statistics import median, mean
J=Path(__file__).resolve().parent
D=J.parents[1]
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
out=[]
for key in ('water','aircraft'):
    probe='MixPH1'+key
    for rev in (False,True):
        left,right=(probe,'BB') if rev else ('BB',probe)
        p=D/'run'/f'{left}XvsX{right}-stages-2-probe'
        assert (p/'ok').is_file()
        meta=json.loads((p/'inputs.json').read_text())
        assert meta['base']==left and meta['right_sea']==meta['left_sea']==1
        for k,name in [('sources',right),('control',left)]:
            src=D/'proof'/('M03stable' if name=='BB' else name)
            assert all(hashlib.sha256((src/n).read_bytes()).hexdigest()==v for n,v in meta[k].items())
        raw=read(p/'raw.csv')
        by={r['serial']:r for r in raw}
        assert len(raw)==len(by)==64
        for x in read(p/'stages.csv'):
            r=by[x['repeat']]
            assert x['id']==r['id']
            prefix={'Planar reflection':'mirror','Survey and flight':'main','Articulated aircraft sunlight':'sun','Condensation':'mist'}.get(x['stage'])
            if prefix:
                for k in 'vf':
                    assert prefix+k not in r
                    r[prefix+k]=x[k+'_ms']
        for i,t in dict.fromkeys((r['id'],r['ms']) for r in raw):
            rows=[r for r in raw if r['id']==i]
            assert ''.join(r['arm'] for r in rows)=='AAAABBBBBBBBAAAA'
            assert all((r['ms'],r['weather'],r['vis'],r['lib'],r['quality'],r['pending'],r['sea'],r['skip'])==(t,'0','0','hardware','2','false','1','0') for r in rows)
            h=''.join(sorted({r['heat'] for r in rows}))
            rec=dict(key=key,id=i,ms=t,order='BAAB' if rev else 'ABBA',heat=h)
            for k in ['mainf','mainv','mirrorf','mirrorv','sunf','gpu_ms','encode_ms']+(['mistf'] if i=='28' else []):
                v=[float(r[k]) for r in rows]
                b,a=(median(v[4:12]),median(v[:4]+v[12:])) if rev else (median(v[:4]+v[12:]),median(v[4:12]))
                s=[median(v[n:n+4]) for n in range(0,16,4)]
                drift=100*max(abs(s[x]-s[y])/min(s[x],s[y]) for x,y in [(0,3),(1,2)])
                rec.update({k+'_BB':round(b,6),k+'_probe':round(a,6),k+'_diff':round(b-a,6),k+'_drift_pct':round(drift,4)})
                if k=='gpu_ms':rec['stable']=int(len(h)==1 and h.isdigit() and drift<10)
            if not rev:
                ref=next(x for x in read(D/'ph0.csv') if x['job']==p.name and x['id']==i)
                for k,n in [('mainf','main_f'),('mirrorf','mirror_f'),('gpu_ms','gpu')]:
                    assert abs(rec[k+'_diff']-float(ref[n+'_delta']))<0.00002
            out.append(rec)
            print(*(rec[k] for k in ['key','id','ms','order','heat','mainf_diff','mainf_drift_pct','mirrorf_diff','gpu_ms_diff','gpu_ms_drift_pct','stable']))
assert len({json.loads((p/'inputs.json').read_text())['binary'] for p in (D/'run').glob('*PH1*stages-2-probe') if ('aircraft' in p.name or 'water' in p.name)})==1
with (J/'deltas.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(out[-1]))
    w.writeheader()
    w.writerows(out)
