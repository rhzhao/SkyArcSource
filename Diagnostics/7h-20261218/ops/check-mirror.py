import pathlib,numpy as np,os,csv,sys
sys.path.insert(0,os.environ['B'])
from conditions import read,delta
dst=pathlib.Path(os.environ['Y'])/'ship'
full=dst/'allMirror192'
std=dst/'full192'
paths=sorted(std.glob('*.bgra'))
assert len(paths)==96 and {p.name for p in paths}=={p.name for p in full.glob('*.bgra')}
assert {int(p.name[:2]) for p in paths}==set(range(1,57))
rows=[dict(name=p.name,**delta(read(p),read(full/p.name),'')) for p in paths]
with (dst/'mirror.csv').open('x') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('mirror',len(rows),sum(r['changed']>0 for r in rows),max(r['peak'] for r in rows),sorted(rows,key=lambda r:-r['changed'])[:3])
