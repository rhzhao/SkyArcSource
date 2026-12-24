import csv,collections,statistics as S
P='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/analysis/metal/swept4/'
R=list(csv.DictReader(open(P+'parts.csv')))
F={r['cmd']:r for r in csv.DictReader(open(P+'frames.csv'))}
W=dict(town=(7.37,9.6),east=(16.3,17.3))
for w,(a,b) in W.items():
  q=[r for r in R if a<=float(r['t'])<b and r['eligible']=='True']
  n=len(set(r['cmd'] for r in q))
  T=collections.Counter()
  for r in q: T[(r['stage'],r['channel'])]+=float(r['logged_ns'])
  V=sum(v for (s,c),v in T.items() if c=='Vertex')/n/1e6
  G=sum(v for (s,c),v in T.items() if c=='Fragment')/n/1e6
  print(w,n,'vertex channel ms/frame',round(V,2),'fragment',round(G,2))
  for k,v in sorted(T.items(),key=lambda x:-x[1])[:8]: print('  ',k,round(v/n/1e6,2))
  print('  parts per cmd',collections.Counter(collections.Counter((r['cmd'],r['stage'],r['channel']) for r in q).values()))
