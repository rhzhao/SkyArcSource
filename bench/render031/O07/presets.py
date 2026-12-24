"""O07 read-only CPU check: can N07 counterexamples occur with the real four presets, Nora route and 01-56 poses?"""
import re,csv,sys
from pathlib import Path
import numpy as np
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217');L=D/'level1'
src=(L/'graphics/src/world/lighting/period.rs').read_text()
vec=lambda n:np.array([float(x) for x in re.search(n+r': \[f32; 3\] = \[([^\]]*)\]',src).group(1).split(',')],np.float32)
DAY,LOW,TW=vec('DAY_SUN'),vec('LOW_SUN'),vec('TWILIGHT_SUN')
def unit(v):
    v=v.astype(np.float32);return (v*np.float32(1)/np.sqrt(np.float32((v*v).sum()))).astype(np.float32)
presets={'Day':(DAY,1.0),'Dusk':(LOW,0.24),'Sunset':(TW,0.0),'Night':(LOW,0.0)}
table={'day':unit(DAY),'dusk':unit(LOW)}
for k,(v,w) in presets.items():
    s=unit(v)
    if w<=0: print(k,'w',w,'no_direct_sun -> town_sun returns 1 before old gate and SS07');continue
    gate='day' if w>0.5 else 'dusk'
    slot='day' if s[1]>0.5 else 'dusk'
    print(k,'w',w,'old gate slot',gate,'dir match',bool((table[gate].view(np.uint32)==s.view(np.uint32)).all()),
          'SS07 slot',slot,'bitwise',bool((table[slot].view(np.uint32)==s.view(np.uint32)).all()))
rows=[]
for p in sorted((D/'nora').glob('*/raw.csv')):
    for r in csv.DictReader(p.open()): rows.append((float(r['x']),float(r['y']),float(r['z']),r.get('period') or '?'))
if rows:
    a=np.array([r[:3] for r in rows]);print('Nora raw rows',len(rows),'periods',sorted({r[3] for r in rows}),'|x|max',abs(a[:,0]).max(),'|z|max',abs(a[:,2]).max(),'ymax',a[:,1].max())
poses=[l.split() for f in ('poses.txt','extra.txt') for l in (L/'reports/apple163'/f).read_text().splitlines() if l.strip()]
P=np.array([[float(x) for x in l[1:4]] for l in poses]+[[137,4,9380]])
print('fixed poses |x|max',abs(P[:,0]).max(),'|z|max',abs(P[:,2]).max(),'ymax',P[:,1].max(),'reach +3250 m',max(abs(P[:,0]).max(),abs(P[:,2]).max())+3250,'vs 24576')
z=np.float32(24575.998046875);print('edge row',int((z+np.float32(24576))/np.float32(64)))
