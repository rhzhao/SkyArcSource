import json,sys,collections
from pathlib import Path
for p in sorted(Path(sys.argv[1]).glob('*.json')):
 d=json.load(open(p))
 print(p,d['totals'],d['outcomes'])
 print(collections.Counter(r.get("reason","")[:80] for r in d['inventory'] if r['grade']=="INVALID"))
 for k,g in d['groups'].items():
  print(k[:5],g["common"]["period"],g["common"]["quality"],collections.Counter(g["arms"]),len(g["dispatch_differences"]),[(s,sum(1 for a in v["comparisons"] if a["status"]!="COLOR_STRATIFIED_ONLY")) for s,v in g['shots'].items()])
