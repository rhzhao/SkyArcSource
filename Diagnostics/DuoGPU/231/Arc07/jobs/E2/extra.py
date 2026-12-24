"""Mutation checks of the 2,067 comparator from pixels.csv, skip counts, archived 221 motion inventory."""
import csv,json,hashlib
from pathlib import Path
from collections import defaultdict
E=Path(__file__).resolve().parent
P=[r for r in csv.DictReader((E/'pixels.csv').open())]
base={(r['shot'],int(r['x']),int(r['y'])):tuple(int(r['d'+c]) for c in 'RGBA') for r in P}
def same(o): return sum(base.get(k)!=o.get(k) for k in set(base)|set(o))
M=dict(identity=dict(base), negate={k:tuple(-v for v in d) for k,d in base.items()}, absolute={k:tuple(abs(v) for v in d) for k,d in base.items()},
 swapRB={k:(d[2],d[1],d[0],d[3]) for k,d in base.items()}, shift_x1={(s,x+1,y):d for (s,x,y),d in base.items()}, drop_one=dict(list(base.items())[1:]),
 extra_in_05={**base,('Nora-05.png',0,0):(1,0,0,0)}, magnitude_plus1={k:tuple(v+(v>0)-(v<0) for v in d) for k,d in base.items()})
print('points',len(base)); mut={k:same(v) for k,v in M.items()}; print('mismatching points per mutation',mut)
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs'); sk={}
for d in sorted(O.iterdir()):
    if not (d/'record.json').is_file() or json.loads((d/'record.json').read_text())['mode']!='nora': continue
    f=list(csv.DictReader((d/'data/flight.csv').open()))
    sk[d.name]=[(r['t'],int(r['skips'])) for r in f if int(r['skips'])]
print('lost drawables (t,n)',sk)
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221'); inv=defaultdict(list)
for m in sorted(B.rglob('Motion')):
    r=json.loads((m.parent.parent/'run.json').read_text()); fs=sorted(m.glob('frame-*.png'))
    inv[(r['quality'],r['period'],r.get('motion219') or f"{fs[0].stem[-4:]}-{fs[-1].stem[-4:]}")].append((r['arm'],str(m.relative_to(B)),{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in fs}))
mot=[]
for k,v in sorted(inv.items()):
    for i in range(len(v)):
        for j in range(i+1,len(v)):
            a,b=v[i],v[j]; mot.append(dict(q=k[0],period=k[1],window=k[2],arms=[a[0],b[0]],frames=len(a[2]),identical=sum(a[2][n]==b[2].get(n) for n in a[2]),a=a[1],b=b[1])); 
    print(k,[(x[0],len(x[2])) for x in v])
for m in mot: print(m['q'],m['period'],m['window'],m['arms'],f"{m['identical']}/{m['frames']}")
(E/'extra.json').write_text(json.dumps(dict(mutations=mut,lost=sk,motion=mot),indent=1))
