"""Main-layer points only, the first saved layer that differs. Glass share at the point itself."""
import csv
from collections import defaultdict
rd=lambda p:list(csv.DictReader(open(p)));G=('32','37','63');S={(r['serial'],r['x'],r['y']):r['tag']for f in('surface.csv','valid/surface.csv')for r in rd(f)}
E=defaultdict(list)
for p in rd('points.csv'):
    if p['layer']=='main':E['frozen',p['runs_other'],p['serial']].append(S[p['serial'],p['x'],p['y']])
for p in rd('supplement_points.csv'):
    if p['layer']=='main':E['later',p['run'],p['serial']].append(S[p['serial'],p['x'],p['y']])
for k,v in E.items():print(*k,'main tags',['none'if t==''else t for t in v])
for g in('frozen','later'):
    v=[x for k,x in E.items()if k[0]==g];print(g,'events with main',len(v),'touching glass',sum(any(t in G for t in x)for x in v),'points',sum(map(len,v)),'on glass',sum(t in G for x in v for t in x))
