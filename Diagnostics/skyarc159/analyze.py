import csv,collections,statistics,pathlib
def data(path):
 d=collections.defaultdict(list)
 for row in csv.DictReader(open(path)):
  d[(row['case'],row['weather'],row['version'])].append(row)
 return d
pre=data('/tmp/skyarc159/pre-flow.csv')
post=data('/tmp/skyarc159/post-flow.csv')
for k,v in pre.items():
 assert len(v)==len(post[k])==10
 assert len(set((r['speed_mps'],r['peak_slip_deg'],r['mean_drag_n'],r['end']) for r in v+post[k]))==1
 print(k,*(statistics.median([int(r['ns_per_tick']) for r in d[k]]) for d in (pre,post)))
