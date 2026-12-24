from pairs import table,write
from pathlib import Path
from motion import read
import sys,numpy as np
base=Path(sys.argv[1])
frames=table(base/'poses.csv')
assert len(frames)==366
for i in (16,17,19,20,21,27):
    q=[r for r in frames if int(r['id'])==i]
    assert [int(r['frame']) for r in q]==list(range(61))
    for k,r in enumerate(q):
        p=base/f'{i}-{k*2:04d}.bgra'
        s=base/f'{i}-{k*2+1:04d}.bgra'
        a,b=read(p),read(s)
        r.update(changed=0,gt8=0,peak=0)
        if not np.array_equal(a,b):
            m=np.abs(a.astype('int16')-b).max(2)
            r.update(changed=int((m>0).sum()),gt8=int((m>8).sum()),peak=int(m.max()))
    print(i, 'crossings',sum(int(r['moved']) for r in q),'redraw differences',sum(bool(r['changed']) for r in q),'pixels',sum(r['changed'] for r in q),'peak',max(r['peak'] for r in q))
write(base/'compare.csv',frames)
