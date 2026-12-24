import csv,collections,statistics,sys,pathlib
p=pathlib.Path(sys.argv[1]); d=collections.defaultdict(lambda:collections.defaultdict(list))
for r in csv.DictReader((p/'stages.csv').open()):
 d[r['id']][r['stage']].append([float(r[k]) for k in ['v_ms','f_ms','v_start_ms','f_start_ms']])
with (p/'summary.csv').open('w',newline='') as f:
 out=csv.writer(f);out.writerow('id,stage,vertex_ms,fragment_ms,start_v_ms,start_f_ms'.split(','))
 for n,stages in d.items():
  line=[n]
  for name,vals in stages.items():
   stats=[round(statistics.median(v),3) for v in zip(*vals)]
   out.writerow([n,name,*stats]);line.append(name[:3]+' %.1f/%.1f'%tuple(stats[:2]))
  if (int(n)-1)%14 in (2,3,5,6,10,12,13):print(' '.join(line))
