import csv,hashlib,json
from statistics import median as med
from pathlib import Path
here=Path(__file__).resolve().parent
d=here.parents[1]
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def matrix(name):
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (d/'proof'/name).glob('*.metal')}
bb=matrix('M03stable')
assert len(bb)==7
cal={r['id']:r for r in read(d/'cal2/timing.csv') if r['job']=='BBXvsXBB-time-2-clean'}
ph={(r['job'],r['id']):r for r in read(d/'ph0.csv')}
rows=[]
for key in ('fog','indirect'):
    name='MixPH2'+key
    probe=matrix(name)
    for lib in bb:
        orig=(d/'proof/M03stable'/lib).read_text()
        edit=(d/'proof'/name/lib).read_text()
        if lib in ('apple.metal','post.metal'):
            assert orig==edit
            continue
        assert edit.count('/*PH2*/')==1
        a,b=edit.split('    /*PH2*/')
        head,c=b.split('/*PH2_ORIGINAL*/\n')
        body,end=c.split('    } /*PH2_END*/\n')
        assert orig==a+body+end and 'g.origin.w == 0.0f' in head
        assert ('return c_' in head and 'transmittance' in body) if key=='fog' else ('transfer' in body and 'pigment' in body)
    for rev in (False,True):
        job=(name+'XvsXBB' if rev else 'BBXvsX'+name)+'-stages-2-probe'
        p=d/'run'/job
        assert (p/'ok').exists()
        meta=json.loads((p/'inputs.json').read_text())
        assert meta['sources']==(bb if rev else probe) and meta['control']==(probe if rev else bb)
        assert '2853x2007' in (p/'log').read_text() and 'hardware RT' in (p/'log').read_text()
        raw=read(p/'raw.csv')
        stages=read(p/'stages.csv')
        for n in ('27','20','21','28'):
            ref=cal[n]
            r=[x for x in raw if x['id']==n]
            assert ref['exe']==meta['binary']
            assert ''.join(x['arm'] for x in r)=='AAAABBBBBBBBAAAA'
            assert all(x['sea']=='1' and x['skip']=='0' and x['pending']=='false' and all(x[k]==ref[k] for k in ['ms','weather','vis','lib','quality']) for x in r)
            o=dict(probe=key,id=n,order='R' if rev else 'F',heat=''.join(sorted(set(x['heat'] for x in r))),ms=r[0]['ms'])
            data={'gpu':[float(x['gpu_ms']) for x in r],'cpu':[float(x['encode_ms']) for x in r]}
            for stage,tag in [('Survey and flight','main'),('Planar reflection','mirror')]:
                m={x['repeat']:x for x in stages if x['stage']==stage and x['id']==n}
                assert len(m)==16
                for k in 'fv':data[tag+'_'+k]=[float(m[x['serial']][k+'_ms']) for x in r]
            for k,v in data.items():
                slots=[med(v[j:j+4]) for j in range(0,16,4)]
                a,b=med(v[:4]+v[12:]),med(v[4:12])
                if not rev:assert abs(float(ph[job,n][k+'_delta'])-(a-b))<.00002
                if rev:a,b=b,a
                for suf,z in [('BB',a),('probe',b),('diff',a-b),('outer_pct',100*abs(slots[0]-slots[3])/min(slots[0],slots[3])),('inner_pct',100*abs(slots[1]-slots[2])/min(slots[1],slots[2]))]:o[k+'_'+suf]=round(z,5)
            rows.append(o)
            print(key,n,o['order'],*(round(o[k],2) for k in 'main_f_diff gpu_diff main_f_outer_pct main_f_inner_pct gpu_outer_pct gpu_inner_pct mirror_f_diff'.split()))
with (here/'audit.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
