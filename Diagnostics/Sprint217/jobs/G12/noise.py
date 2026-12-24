import csv,json,itertools
from statistics import median as med
from pathlib import Path
out=Path(__file__).resolve().parent
run=out.parents[1]/'run'
def write(name,rows):
    with (out/(name+'.csv')).open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader()
        for r in rows:w.writerow({k:round(x,6) if isinstance(x,float) else x for k,x in r.items()})
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
ids=['27','20','21','28']
rows=[];hashes=set();ph={}
for p in sorted(list(run.glob('BBXvsXMixPH*-stages-2-probe'))+list(run.glob('MixPH*XvsXBB-stages-2-probe'))):
    assert (p/'ok').exists()
    m=json.loads((p/'inputs.json').read_text())
    a,b=m['spec'].split(':')[0].split('XvsX')
    F=a=='BB';name=b if F else a
    assert m['base']==a and m['left_sea']==m['right_sea']==1
    hashes.add((m['binary'],json.dumps(m['control' if F else 'sources'],sort_keys=True)))
    assert ph.setdefault(name,m['sources' if F else 'control'])==m['sources' if F else 'control']
    raw=read(p/'raw.csv')
    assert len(raw)==64
    for i,r in enumerate(raw):
        assert int(r['serial'])==i+1 and r['id']==ids[i//16] and r['arm']=='ABBA'[i%16//4] and int(r['slot'])==i%16//4
        assert [r[k] for k in 'weather vis lib quality pending sea skip'.split()]==['0','0','hardware','2','false','1','0']
        assert r['ms']==['2500','2000','3600','7850'][i//16]
    for s in read(p/'stages.csv'):
        if s['stage']=='Survey and flight':
            r=raw[int(s['repeat'])-1];assert r['id']==s['id'] and 'main_f' not in r
            r['main_f']=s['f_ms']
    for cam in ids:
        rr=[r for r in raw if r['id']==cam]
        h=''.join(sorted(set(r['heat'] for r in rr)))
        for k in ('gpu_ms','main_f'):
            v=[float(r[k]) for r in rr]
            bb,x=(v[:4]+v[12:],v[4:12]) if F else (v[4:12],v[:4]+v[12:])
            first,last=med(bb[:4]),med(bb[4:])
            drift=abs(med(v[:4])-med(v[12:]))/min(med(v[:4]),med(v[12:]))
            rows.append(dict(cam=cam,k=k,ph=name,order='F' if F else 'R',h=h,started=m['started'],bb=med(bb),first=first,last=last,slot_gap=last-first,outer_pct=100*drift,stable=len(h)==1 and drift<.1 and abs(last-first)<.1*min(first,last),probe=med(x),delta=med(bb)-med(x),slot_flip=(first-med(x))*(last-med(x))<0))
assert len(rows)==240 and len(ph)==15 and len(hashes)==1
write('blocks',rows)
pairs=[];summary=[]
for cam,k in itertools.product(ids,['gpu_ms','main_f']):
    rr=[r for r in rows if r['cam']==cam and r['k']==k]
    for n in sorted(ph):
        f,r=sorted([x for x in rr if x['ph']==n],key=lambda x:x['order'])
        assert f['order']=='F' and r['order']=='R'
        pairs.append(dict(cam=cam,k=k,ph=n,heat=f['h']+'>'+r['h'],stable_both=f['stable'] and r['stable'],bb_R_minus_F=r['bb']-f['bb'],f_delta=f['delta'],r_delta=r['delta'],flip=f['delta']*r['delta']<0))
    for h,o in [('0','F'),('1','F'),('1','R')]:
        g=sorted([x for x in rr if x['h']==h and x['order']==o],key=lambda x:x['started'])
        vals=[x['bb'] for x in g];gap=[x['slot_gap'] for x in g];span=max(vals)-min(vals)
        summary.append(dict(cam=cam,k=k,heat=h,order=o,n=len(g),stable=sum(x['stable'] for x in g),median=med(vals),span=span,median_abs_gap=med(list(map(abs,gap))),max_abs_gap=max(map(abs,gap)),positive=sum(v>0 for v in gap),negative=sum(v<0 for v in gap),slot_flips=sum(x['slot_flip'] for x in g),adj_max=max(abs(a-b) for a,b in zip(vals,vals[1:])),sensitive=sum(abs(x['delta'])<=max(span,.03*x['bb'],.5) for x in g)))
write('summary',summary);write('pairs',pairs)
for cam,k,h in itertools.product(ids,['gpu_ms','main_f'],['1>1','0>1']):
    g=[x for x in pairs if x['cam']==cam and x['k']==k and x['heat']==h]
    vals=[x['bb_R_minus_F'] for x in g]
    print(cam,k,h,len(g),*[round(q,3) for q in [med(vals),max(map(abs,vals))]],sum(x['stable_both'] for x in g),[x['ph'] for x in g if x['flip']])
audit=[]
for cam,k in itertools.product(ids,['gpu_ms','main_f']):
    g=[x for x in pairs if x['cam']==cam and x['k']==k and x['heat'] in ('1>1','0>1')]
    a=[x for x in g if x['heat']=='1>1']
    clean=[x for x in a if x['stable_both']]
    def bias(q):return med(x['bb_R_minus_F'] for x in q)
    audit.append(dict(cam=cam,k=k,same=bias(a),pooled=bias(g),shift=bias(g)-bias(a),clean_n=len(clean),clean_max=max(abs(x['bb_R_minus_F']) for x in clean),flip=' '.join(x['ph'] for x in clean if x['flip'])))
write('audit',audit)
