from measure import *
import re
report=[]
for m in ('photos','stages','timing'):
 for p in (0,1):
  for a in 'ERB':
   d=root(m,a,p)
   log=(d.parent/'launch.log').read_text()
   count=int(re.search(r'Duo done rows=(\d+) interrupted=false',log)[1])
   assert '5038538 triangles' in log
   rr=rows(d/'flight.csv')
   assert len(rr)==count
   assert sorted(set(int(r['id']) for r in rr))==list(range(1+p*14,15+p*14))
   for r in rr:
    common(r,a)
    assert int(r['period'])==p and r['full_mirror']=='0'
   for b in [d.parent/'run.json',d.parent/'launch.log',*sorted(d.glob('*.csv'))]:
    report.append(dict(mode=m,period=p,arm=a,frames=count,file=str(b.relative_to(D)),sha256=hashlib.sha256(b.read_bytes()).hexdigest()))
   print(m,p,a,count)
save('raw.csv',report)
