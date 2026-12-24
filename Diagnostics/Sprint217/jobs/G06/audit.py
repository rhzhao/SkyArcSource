import csv, json, hashlib
from pathlib import Path
from statistics import median as med
P=Path(__file__).resolve().parent
D=P.parents[1]
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
index={(x['job'],x['id']):x for x in read(D/'ph0.csv')}
cal=read(D/'cal2/timing.csv')
out=[]
for k in ['all_shadow','sun_rt','tree_shadow']:
    key='MixPH3'+k
    for rev in [False,True]:
        sides=[key,'BB'] if rev else ['BB',key]
        p=D/'run'/('XvsX'.join(sides)+'-stages-2-probe')
        if not (p/'ok').exists():
            print('missing',p);continue
        meta=json.loads((p/'inputs.json').read_text())
        assert meta['base']==sides[0] and meta['left_sea']==meta['right_sea']==1
        for side,m in zip(sides,['control','sources']):
            f=D/'proof'/('M03stable' if side=='BB' else side)/'hardware.metal'
            assert hashlib.sha256(f.read_bytes()).hexdigest()==meta[m][f.name]
        raw=read(p/'raw.csv')
        stages=read(p/'stages.csv')
        for n in ['27','20','21','28']:
            a=[r for r in raw if r['id']==n]
            assert ''.join(r['arm'] for r in a)=='AAAABBBBBBBBAAAA'
            assert all((r['weather'],r['vis'],r['lib'],r['quality'],r['skip'],r['sea'],r['pending'])==('0','0','hardware','2','0','1','false') for r in a)
            ht=''.join(sorted({r['heat'] for r in a}))
            ref=next(x for x in cal if x['job']=='BBXvsXBB-time-2-clean' and x['id']==n and x['exe']==meta['binary'])
            ph=index.get((p.name,n))
            row=dict(probe=k,id=n,ms=a[0]['ms'],order='PBBP' if rev else 'BPPB',heat=ht,ph0=int(bool(ph)),cal_heat=ref['heat'],bb_n=ref['n'],bb_noise=ref['aa_max'])
            for name,stage,field in [('main_f','Survey and flight','f_ms'),('gpu',None,'gpu_ms'),('mirror_f','Planar reflection','f_ms'),('main_v','Survey and flight','v_ms'),('cpu',None,'encode_ms')]:
                v=[]
                for r in a:
                    if stage:
                        t,=[t for t in stages if t['repeat']==r['serial'] and t['id']==n and t['stage']==stage]
                    else:t=r
                    v.append(float(t[field]))
                x,y=med(v[:4]+v[12:]),med(v[4:12])
                if ph:assert abs(float(ph[name+'_delta'])-(x-y))<0.000021
                row[name]=round((y-x if rev else x-y),5)
                if name in ('main_f','gpu'):
                    row[name+'_B'],row[name+'_P']=(y,x) if rev else (x,y)
                    s=[med(v[i:i+4]) for i in range(0,16,4)]
                    for j in [0,1]:
                        u,w=s[j],s[3-j]
                        row[name+('_inner' if j else '_outer')]=round(100*abs(u-w)/min(u,w),3)
            out.append(row)
            print(*[row[t] for t in 'probe id order heat ph0 main_f gpu mirror_f main_f_outer main_f_inner gpu_outer gpu_inner'.split()])
with (P/'blocks.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=out[0]);w.writeheader();w.writerows(out)
