from pathlib import Path
import csv,json,hashlib
from statistics import median as med
here=Path(__file__).resolve().parent
d=here.parents[1]
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def drift(a,b):return abs(a-b)*2/(a+b)
ph={(r['job'],r['id']):r for r in rows(d/'ph0.csv')}
cal={r['id']:r for r in rows(d/'cal2/timing.csv') if r['job']=='BBXvsXBB-time-2-clean'}
for src in sorted((d/'proof/MixPH1vegetation').glob('*.metal')):
    base=(d/'proof/M03stable'/src.name).read_text()
    before,mark,after=src.read_text().partition('    // PH1 vegetation')
    if src.name=='post.metal':
        assert not mark and before==base
        continue
    assert mark and before.rstrip().endswith("if (_e66 < 0.415) {\n        metal::discard_fragment();\n    }")
    assert before+after.split('    // PH1 end\n',1)[1]==base
out=[]
for tag in ('terrain','vegetation'):
    for rev in (False,True):
        names=['BB','MixPH1'+tag][::(-1 if rev else 1)]
        p=d/'run'/('XvsX'.join(names)+'-stages-2-probe')
        if not (p/'ok').exists():
            print('missing',p.name)
            continue
        meta=json.loads((p/'inputs.json').read_text())
        for key,name in zip(['control','sources'],names):
            assert meta[key]['hardware.metal']==sha(d/'proof'/('M03stable' if name=='BB' else name)/'hardware.metal')
        raw=rows(p/'raw.csv')
        st={}
        for x in rows(p/'stages.csv'):
            k=x['id'],x['repeat'],x['stage']
            assert k not in st
            st[k]=x
        for i,t in [('27','2500'),('20','2000'),('21','3600'),('28','7850')]:
            rr=[r for r in raw if r['id']==i]
            assert ''.join(r['arm'] for r in rr)=='AAAABBBBBBBBAAAA'
            assert all([r[a] for a in 'ms weather vis lib quality pending sea skip'.split()]==[t,'0','0','hardware','2','false','1','0'] for r in rr)
            heat=''.join(sorted({r['heat'] for r in rr}))
            flags=['heat'] if len(heat)>1 else []
            res=dict(tag=tag,id=i,order='BAAB' if rev else 'ABBA',heat=heat,source=p.name)
            for k in ['main_f','gpu','main_v','mirror_f','cpu']:
                if k in ['gpu','cpu']:v=[float(r['gpu_ms' if k=='gpu' else 'encode_ms']) for r in rr]
                else:v=[float(st[i,r['serial'],'Planar reflection' if k=='mirror_f' else 'Survey and flight'][k[-1]+'_ms']) for r in rr]
                a,b=med(v[:4]+v[12:]),med(v[4:12])
                slots=[med(v[j:j+4]) for j in range(0,16,4)]
                delta=(b-a if rev else a-b)
                if (p.name,i) in ph:assert abs(float(ph[p.name,i][k+'_delta'])-(a-b))<.00002
                res[k]=round(delta,5)
                if k in ['main_f','gpu']:
                    z=max(drift(slots[0],slots[3]),drift(slots[1],slots[2]))
                    if z>=.10:flags.append(k+'_drift')
                    if any(delta*((slots[j]-slots[j+1])*(-1 if rev else 1)*(-1 if j else 1))<=0 for j in (0,2)):flags.append(k+'_pair')
                    res[k+'_drift_pct']=round(z*100,2)
                    res[k+'_slots']=' '.join(f'{n:.4f}' for n in slots)
            c=cal[i]
            res.update(cal_heat=c['heat'],cal_n=c['n'],cal_max=c['aa_max'])
            if c['heat']!=heat or int(c['n'])<3 or c['exe']!=meta['binary']:flags.append('no_cal')
            if res['main_f']*res['gpu']<=0:flags.append('stage_vs_gpu')
            res['flags']=','.join(flags)
            out.append(res)
for r in out:
    match=[x for x in out if (x['id'],x['tag'])==(r['id'],r['tag'])]
    r['cross']=' '.join(['few_blocks']+(['missing'] if len(match)<2 else (['heat'] if len({x['heat'] for x in match})>1 else [])+[k+'_flip' for k in ['main_f','gpu'] if match[0][k]*match[1][k]<=0]))
    print(*(r[k] for k in 'tag id order heat main_f gpu main_f_drift_pct gpu_drift_pct flags cross'.split()))
with (here/'audit.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=out[0]);w.writeheader();w.writerows(out)
