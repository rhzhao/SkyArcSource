"""Full redraw and repeated rollout checks, identically ordered per surface."""
from pathlib import Path
import csv
import sys
import numpy as np
from PIL import Image
from motion import read
base = Path(sys.argv[1])
replay = Path(sys.argv[2]) if len(sys.argv)>2 else base
assert (base/'roll.csv').read_bytes() == (replay/'roll.csv').read_bytes()
with (base/'roll.csv').open() as f:
    rows = list(csv.DictReader(f))
assert len(rows)==180
for n in range(1,4):
    flight = [x for x in rows if int(x['id'])==n]
    assert [int(x['tick']) for x in flight] == list(range(1,238,4))
    print(n,'first sampled contact',next(x for x in flight if x['grounded']=='1')['tick'],
          'contact transitions', sum(x['grounded']!=y['grounded'] for x,y in zip(flight[1:],flight[:-1])))
    for j,row in enumerate(flight):
        p=f'{n:02}-{j*2:04}.bgra'
        q=f'{n:02}-{j*2+1:04}.bgra'
        a=read(base/p)
        for path in [base/q,replay/p,replay/q]:
            b=read(path)
            if not np.array_equal(a,b):
                delta=np.abs(a.astype(np.int16)-b).max(2)
                print('difference',p,path,int((delta>0).sum()),(delta>8).sum(),delta.max())
        if j in (0,5,6,7,9,13,22,40,59):
            Image.fromarray(a).save(base/f'R{n:02}-{j+1:02}.png')
