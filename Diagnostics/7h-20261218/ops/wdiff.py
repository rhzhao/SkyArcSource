import os,sys,csv
from pathlib import Path
from collections import defaultdict
root=Path(os.environ['H'])/'conditions'
for d in sys.argv[1:]:
 rows=list(csv.DictReader((root/d/'check.csv').open()))
 t=defaultdict(list)
 for r in rows:
    for k in ('before','recompute','cycle'):
        if r.get(k+'_peak'):t[r['id'],k].append((int(r[k+'_peak']),int(r[k+'_gt8']),int(r[k+'_changed']),r['path']))
 for (i,k),a in sorted(t.items()):
    if max(a)[0]>0:print(i,k,len(a),sum(x[0]>0 for x in a),max(a)[0],sum(x[1] for x in a),sum(x[2] for x in a),max(a)[-1])
