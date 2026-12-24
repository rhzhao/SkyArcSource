import csv,sys,collections
import numpy as np
D='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/'
r=[x for x in csv.DictReader(open(D+'1-8/crates/sky-world/src/battle/registry/registry.csv')) if x['x']]
inv={}
for p in ('reports/world150/inventory.csv','reports/world152/03.csv','reports/world152/04.csv','reports/world152/06.csv'):
    inv.update({x['id']:x for x in csv.DictReader(open(D+'1-8/'+p,encoding='utf-8-sig'))})
print(len(r),'nan',[x['key'] for x in r if 'nan' in x.values()])
f=lambda x,k:float(x[k])
over=[(x['key'],x['hx'],x['reach_x'],x['hz'],x['reach_z']) for x in r if f(x,'reach_x')>f(x,'hx')+3 or f(x,'reach_z')>f(x,'hz')+3];print('over',len(over),over[:10])
under=[(x['key'],x['hx'],x['reach_x'],x['hz'],x['reach_z']) for x in r if f(x,'reach_x')<f(x,'hx')-.5 or f(x,'reach_z')<f(x,'hz')-.5];print('under',len(under),under[:20])
d=[(f(x,'height')-float(inv[x['key']]['height']),x['key'],x['height'],inv[x['key']]['height'],x['use'][:16]) for x in r]
d.sort();print('mesh minus register height',np.percentile([a[0] for a in d],[0,1,5,25,50,75,95,99,100]).round(2));print(d[:14]);print(d[-22:])
print(collections.Counter((x['district'],x['material']) for x in r))
