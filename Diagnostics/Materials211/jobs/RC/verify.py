from pathlib import Path
import csv
from PIL import Image
rc=Path(__file__).parent
legacy=rc.parents[2]/'Dusk201'
def rows(path):
 with path.open() as f:
  return list(csv.DictReader(f))
digests={p:h for h,p in [x.split('  ',1) for x in (legacy/'capture210.sha256').read_text().splitlines()]}
ids=[f'{i:02}' for i in range(1,57)]
self210=rows(rc/'self210/summary.csv')
pair=rc/'pair200-210'
compared=rows(pair/'summary.csv')
old=rows(legacy/'sequence210.csv')
regions=rows(pair/'regions.csv')
peaks=rows(pair/'peaks.csv')
for t in [self210,compared,old]:
 assert [r['id'] for r in t]==ids
assert len(digests)==56
for x,y,z in zip(self210,compared,old):
 assert x['a_sha256']==x['b_sha256']==y['b_sha256']==digests[z['new']]
 assert x['a_path']==x['b_path']==y['b_path']==z['new']
 assert y['a_path']==z['baseline']
 assert all(int(x[k])==0 for k in ('changed','gt2','gt8','gt32','alpha_changed','peak','alpha_peak'))
 assert int(y['alpha_changed'])==0 and int(y['alpha_peak'])==0
 assert all(y[k]==z[k] for k in ('id','changed','gt8','peak','period','scene'))
 for k in ('changed','gt2','gt8','gt32'):
  assert int(y[k])==sum(int(r[k]) for r in regions if r['id']==y['id'])
 if int(z['peak'])>0:
  p,=[p for p in peaks if p['id']==z['id']]
  assert all(p[k]==z[k] for k in ('x','y','peak'))
  for arm in 'ab':
   with Image.open(y[arm+'_path']) as im:
    assert im.getpixel((int(p['x']),int(p['y'])))==tuple(int(p[arm+'_'+ch]) for ch in 'rgba')
print('56/56 paths + original SHA-256, self-identical controls, historical pairs, all region sums and 22 raw peaks match.')
for period in range(4):
 t=[r for r in compared if int(r['period'])==period]
 print('period',period,'frames',len(t),'changed,gt2,gt8,gt32',*[sum(int(r[k]) for r in t) for k in ('changed','gt2','gt8','gt32')],'peak',max(int(r['peak']) for r in t))
