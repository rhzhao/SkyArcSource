import csv, json, math, re
from pathlib import Path
import collections
def sites(p):
 return {r['building']:r for r in csv.DictReader(open(p))}
old=sites('.local/r128/owners127.csv')
new=sites('graphics/assets/day-owners.csv')
removed={r['site']:r['reason'] for r in csv.DictReader(open('graphics/src/world/district/studio06.csv'))}
p=json.load(open('fixtures/world/Studio06.json'))
for name,attr in p['changes'].items():
 assert name in old and name not in new,name
assert not (set(new)&set(removed)),list(set(new)&set(removed))[:10]
lost=old.keys()-new.keys()
added=new.keys()-old.keys()
print('Removed original sites',len(lost),dict(collections.Counter(removed.values())))
print('Additional differences',len(lost-set(removed)),sorted(lost-set(removed))[:12])
print('New sites',len(added),sorted(added)[:10])
print('Preserved landmarks',sum(k.startswith('anchor-') for k in new))
assert all(k in new for k in old if k.startswith('anchor-'))
assert any(k.startswith('plot@2045.2') and '/-2665.58' in k for k in new)
