from equal import *
from collections import Counter
# Make an order-preserving manifest covering the full set, including the pre-roll frames
groups=[('originals','path','main'),('repeats-index','image','repeat'),('matched-originals','path','aligned'),('cold','image','warmup')]
allrows=[]; mk={}
for ix,(table,field,step) in enumerate(groups):
 for r in read(B/f'data/{table}.csv'):
    p=B/r[field];name=p.stem
    h=hashlib.sha256(p.read_bytes()).hexdigest()
    assert r.get('sha256',h)==h
    with Image.open(p) as f:
        assert f.format=='PNG';wh=f.size;f.verify()
    row=dict(id=name,group=step,build=r['build'],mode=r.get('mode','native'),take=r.get('run',step),width=wh[0],height=wh[1],size=p.stat().st_size,sha256=h,relative=r[field])
    key=(int(name),ix,0 if row['mode']=='native' else 1,(188,159,192).index(int(row['build'])),('run1','repeat','full').index(row['take']) if step=='warmup' else 0)
    assert key not in mk;mk[key]=row
assert len(mk)==756
xs=[mk[z] for z in sorted(mk)]
assert len(set(t['relative'] for t in xs))==len(xs)
assert {f.relative_to(B).as_posix() for f in B.rglob('*.png')}=={t['relative'] for t in xs}
save('all-png',xs)
print(len(mk),'images',Counter(r['group'] for r in mk.values()))
