"""Join each of the two RT probes to the adjacent uninstrumented pixels."""
from pathlib import Path
import csv,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from measure import require,write
from collections import Counter
root=Path(sys.argv[1])
data=[]
for n in range(1,15):
    d=root/f'hit{n}'
    def px(i,x,y):
        path=d/f'49-{i:04}.bgra'
        return list(map(int,np.memmap(path,mode='r',dtype='u1',shape=(1081,1536,4))[y,x,2::-1]))
    with (d/'rays.csv').open() as f:
        a=list(csv.DictReader(f))
    require(len(a)==12 and len(set((r['frame'],r['x'],r['y']) for r in a))==12,'multiple writes or missed pixels')
    for r in a:
        i,x,y=map(int,(r['frame'],r['x'],r['y']))
        rgb=px(i,x,y)
        first=px(10*int(r['weather'])+1,x,y)
        last=px(10*int(r['weather'])+4,x,y)
        require(abs(float(r['dist'])-float(r['query_dist']))<0.0002, 'extra ray and original disagree')
        data.append(dict(run=n,**r,base=first,logged=rgb,after=last,match=first==last==rgb))
write(root/'observed',{'match':data})
for w,x in [('1','1349'),('2','1348')]:
    sample=[r for r in data if r['weather']==w and r['x']==x and r['frame'].endswith('2')]
    print(w,len(sample),'matching',sum(r['match'] for r in sample))
    print(Counter((r['rx'],r['dist'],r['triangle'],r['material'],r['roomR'],str(r['base']),str(r['logged'])) for r in sample))
