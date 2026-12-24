from measure import *
src=(D/'cells.py').read_text()
assert src.count("r['city']!='1' or ")==1
src=src.replace("r['city']!='1' or ","").replace("'grid-samples.csv'","'all-grid-samples.csv'").replace("'grid.csv'","'all-grid.csv'")
exec(compile(src,'cells.py','exec'))
legs=[]
for n in sorted({e['id'] for e in detail}):
 for a in 'ERB':
  part=[e for e in detail if e['id']==n and e['arm']==a]
  if not part:continue
  legs.append(dict(id=n,arm=a,n=len(part),gpu_delta=round(st.median(e['gpu_delta'] for e in part),3),display_delta=round(st.median(e['interval_delta'] for e in part),3),gpu_slower=sum(e['gpu_delta']>.5 for e in part),display_slower=sum(e['interval_delta']>.5 for e in part)))
save('all-grid-legs.csv',legs)
