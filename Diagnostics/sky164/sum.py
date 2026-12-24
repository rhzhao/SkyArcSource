import csv,sys,statistics
for f in sys.argv[1:]:
 a=list(csv.reader(open(f)))
 print(f,'wall p50 p95 / GPU p50 / per-frame overhead (ms)')
 for n in sorted(set(r[0] for r in a)):
  d=[list(map(float,r[2:])) for r in a if r[0]==n and int(r[1])>60]
  wall,gpu=[sorted(l) for l in zip(*d)] if len(d[0])==2 else (sorted(r[0] for r in d), [0])
  print(n, *[round(v,3) for v in [statistics.median(wall),statistics.quantiles(wall,n=100,method='inclusive')[94],statistics.median(gpu),statistics.median([(r[0]-r[1]) for r in d]) if len(d[0])>1 else 0]])
