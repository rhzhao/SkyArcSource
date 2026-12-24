"""Successful flight callback timings, excluding 12 initial frames for steady statistics."""
import csv, math, pathlib, statistics
root=pathlib.Path(__file__).parent
def pct(x,q): return sorted(x)[math.ceil(len(x)*q/100)-1]
def read(f):
 with f.open() as s: rows=[{k:int(v) for k,v in row.items()} for row in csv.DictReader(s)]
 assert len(rows)==132
 return rows
with (root/'summary.csv').open('w') as s:
 out=csv.writer(s)
 out.writerow('case,runs,start_ms,draw0_ms,interval_p50_ms,interval_p95_ms,interval_p99_ms,max_ms,over_25ms,draw_p95_ms,peak_rss_MiB,world_Mtri,flags'.split(','))
 for name in ['day','dusk','sunset','night','nort','sea','forest','fjord']:
  runs=[read(f) for f in sorted(root.glob(name+'-*.csv'))]
  if not runs:continue
  for rows in runs:
   assert all(r['tick']==rows[0]['tick']+2*i and (r['width'],r['height'])==(1536,1054) and r['camera']==rows[0]['camera'] for i,r in enumerate(rows))
  steady=[row for rows in runs for row in rows[12:]]
  t=[r['interval_us']/1000 for r in steady]
  values=[statistics.median(run[0][k] for run in runs)/1000 for k in ['startup_us','draw_us']]+[pct(t,p) for p in [50,95,99,100]]+[sum(x>25 for x in t),pct([r['draw_us'] for r in steady],95)/1000,max(r['peak_rss_bytes'] for r in steady)/2**20,statistics.median(r['world_triangles'] for r in steady)/1e6]
  out.writerow([name,len(runs),*[round(x,2) for x in values],sorted(set(r['flags'] for r in steady))])
