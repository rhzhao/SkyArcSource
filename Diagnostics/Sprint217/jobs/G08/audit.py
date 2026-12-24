from pathlib import Path
import csv,json
from statistics import median as med, quantiles
O=Path(__file__).resolve().parent
D=O.parents[1]
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def save(name,rows):
    with (O/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader();w.writerows(rows)
def verify(actual,reference):
    for k,v in actual.items():
        if isinstance(v,(float,int)):assert abs(float(reference[k])-v)<1e-8,(actual,reference,k)
        else:assert reference[k]==v,(actual,reference,k)
def q(x,p):return quantiles(x,n=100,method='inclusive')[p-1]
def drift(a,b):return abs(a-b)/min(a,b)
bs=[];scores=[];controls={};identity={};stage=[]
for name in ('AA','BBXvsXBB','Checked'):
    job=name+'-time-2-clean';p=D/'run'/job
    meta=json.loads((p/'inputs.json').read_text())
    assert (p/'ok').exists() and 'M5 Pro 2853x2007' in (p/'log').read_text() and 'hardware RT • 5038538 triangles' in (p/'log').read_text()
    for side,lib in [('left','control'),('right','sources')]:
        key=meta[side+'_sea']
        value=(meta['binary'],meta[lib])
        assert controls.setdefault(key,value)==value
    raw=read(p/'raw.csv')
    assert len(raw)==1024 and [int(r['serial']) for r in raw]==list(range(1,1025))
    for i in meta['spec'].split(':')[3].split(','):
        frame=[r for r in raw if r['id']==i]
        assert len(frame)==128
        for r in frame:
            assert r['heat']=='1' and r['pending']=='false' and r['weather']==r['vis']=='0' and r['lib']=='hardware' and r['quality']=='2'
            assert identity.setdefault(i,r['ms'])==r['ms']
            assert int(r['sea'])==meta[('left' if r['arm']=='A' else 'right')+'_sea']
        valid=[];pool=[]
        for rep,order in enumerate(('ABBA','BAAB')*2):
            batch=[r for r in frame if int(r['rep'])==rep]
            s=[]
            for j,a in enumerate(order):
                f=[r for r in batch if int(r['slot'])==j]
                assert [int(r['frame']) for r in f]==list(range(3,11)) and all(r['arm']==a for r in f)
                s.append(med(float(r['gpu_ms']) for r in f))
            outer,inner=drift(s[0],s[3]),drift(s[1],s[2])
            a,b=[med(x for k,x in zip(order,s) if k==t) for t in 'AB']
            record=dict(job=job,id=i,rep=rep,order=order,heat=1,valid=int(max(outer,inner)<.1),drift_outer=outer,drift_inner=inner,a=a,b=b,gain=a-b)
            bs.append(record)
            if record['valid']:valid.append(record);pool+=batch
        parts={a:[r for r in pool if r['arm']==a] for a in 'AB'}
        def values(k):return [r[k] for r in valid]
        def grouped(k):return [r['gain'] for r in valid if r['order']==k]
        score=dict(job=job,id=i,n=len(valid),heat=1,ABBA=len(grouped('ABBA')),BAAB=len(grouped('BAAB')),A_ms=med(values('a')),B_ms=med(values('b')),paired_ms=med(values('gain')),frames_arm=len(pool)//2)
        for a,f in parts.items():
            t=[float(r['gpu_ms']) for r in f]
            score.update({'P95_'+a:q(t,95),'P99_'+a:q(t,99),'skip_'+a:sum(int(r['skip']) for r in f),'cpu_'+a:med(float(r['encode_ms']) for r in f)})
        for order in ('ABBA','BAAB'):
            if grouped(order):score['gain_'+order]=med(grouped(order))
            else:score['gain_'+order]=''
        ref=next((r for r in scores if r['id']==i),None) if name=='Checked' else None
        noise=ref['aa_max'] if ref else max(map(abs,values('gain')))
        threshold=max(.5,.03*score['A_ms'],noise)
        status='insufficient' if len(valid)<3 or not min(score['ABBA'],score['BAAB']) else ('control' if not ref else ('check-image' if min(values('gain'))>0 and score['paired_ms']>threshold else 'noise'))
        score.update(aa_max=noise,threshold=threshold,timing=status)
        scores.append(score)
for rows,filename,keys in [(bs,'blocks.csv',('job','id','rep')),(scores,'timing.csv',('job','id'))]:
    key=lambda x:tuple(str(x[k]) for k in keys)
    table={key(r):r for r in read(D/'cal2'/filename)}
    assert len(rows)==len(table)
    for row in rows:verify(row,table[key(row)])
    save(filename,rows)
p=D/'run'/'Checked-stages-2-base'
raw=read(p/'raw.csv')
c={r['repeat']:r for r in read(p/'stages.csv') if r['stage']=='Survey and flight'}
for i in dict.fromkeys(r['id'] for r in raw):
    seq=[r for r in raw if r['id']==i]
    assert ''.join(r['arm'] for r in seq)=='AAAABBBBBBBBAAAA'
    assert all(r['heat']=='1' and r['id']==c[r['serial']]['id'] for r in seq)
    d=dict(id=i)
    for k,v in [('main_f',[float(c[r['serial']]['f_ms']) for r in seq]),('gpu',[float(r['gpu_ms']) for r in seq])]:
        slots=[med(v[j:j+4]) for j in range(0,16,4)]
        d[k+'_delta']=med(v[:4]+v[12:])-med(v[4:12])
        d[k+'_outer']=drift(slots[0],slots[3])
        d[k+'_inner']=drift(slots[1],slots[2])
    stage.append(d)
save('stage.csv',stage)
print('Matched',len(bs),len(scores))
