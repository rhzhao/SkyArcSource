from localize import *
from collections import Counter
from itertools import combinations
cross()
pts=load()
pairs=list(csv.DictReader(open('main-pairs.csv')))
assert len(pairs)==234
assert len(list(csv.DictReader(open('aux-hash.csv'))))==180
assert len(list(csv.DictReader(open(idx))))==324
for row in pairs:
    if row['set']=='Survey':
        assert int(row['diff'])==int(row['max'])==0
        continue
    z=pts[row['time'],row['file']]
    vals=[]
    for p,(m,vs) in z.items():
        d=[abs(x-y) for x,y in zip(vs[row['a']],vs[row['b']])]
        vals.append((max(d),sum(d)))
    assert max(a for a,b in vals)==int(row['max'])
    assert sum(b for a,b in vals)==int(row['sumAbsRGBA'])
    for k,n in [(0,'diff'),(1,'gt1'),(4,'gt4'),(16,'gt16'),(64,'gt64')]:
        assert sum(a>k for a,b in vals)==int(row[n])
with open('separation.csv','w') as out:
    cw=csv.writer(out)
    cw.writerow('time file singledLetter onlyThisDiff otherFiveDiff otherFivePeak totalUnion'.split())
    for (t,f),z in pts.items():
        g='K' if t=='Day' else 'L'
        rest=[max(max(c)-min(c) for c in zip(*(v[i] for i in v if i!=g))) for m,v in z.values()]
        cw.writerow([t,f,g,rest.count(0),len(rest)-rest.count(0),max(rest),len(rest)])
        for p,(m,v) in z.items():
            assert m==max(max(c)-min(c) for c in zip(*v.values()))
        print(t,f,len(z),round(len(z)/5725971*100,5),sum(m>16 for m,v in z.values()))
print('pairs identical', Counter((r['set'],r['time'],r['diff']=='0') for r in pairs))
print('points',sum(map(len,pts.values())))
