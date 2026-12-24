"""Predeclared 580-610 counterexample from jobs/X/verdict/fixed.md. Gets its own row,
never changes the full track or its fixed partition. No new GPU timings."""
from persistence import read,write
from collections import defaultdict
from statistics import fmean as avg
import math
def p(v,q):return sorted(v)[math.ceil(len(v)*q)-1]
def part(period,end=610,prefix='seqx'):
 n=prefix+str(period)
 table=defaultdict(list)
 for line in read(n+'-continuous.csv'):
  if 580<=int(line['serial'])<=end:table[line['run']].append(line)
 data={}
 for arm,lines in table.items():
  assert [int(x['serial']) for x in lines]==list(range(580,end+1))
  data[arm]=[float(a['gpu_ms']) for a in lines]
 assert len(data)==(23 if prefix=='seqx' else 15)
 out=[]
 for line in read(n+'-paired.csv'):
  if line['zone']!='all' or line['tag']=='drift':continue
  l,r,v=(data[line[k]]for k in ['left','right','run'])
  def ref(f):return f(l) if line['tag']=='FF' else .5*(f(l)+f(r))
  out.append(dict(batch=n,tag=line['tag'],direction=line['direction'],arm=line['run'],left=line['left'],right=line['right'],begin=580,end=end,n=end-579,baseline=ref(avg),actual=avg(v),gain=ref(avg)-avg(v),drift=abs(avg(l)-avg(r)),pair_abs=avg(abs(a-b)for a,b in zip(l,r)),p95_gain=ref(lambda s:p(s,.95))-p(v,.95),p99_gain=ref(max)-max(v),peak=max(v),worst_frame=580+v.index(max(v)),beats_both=sum(x<min(a,b)for x,a,b in zip(v,l,r)),loses_to_both=sum(x>max(a,b)for x,a,b in zip(v,l,r))))
 return out
if __name__=='__main__':write('extra-x580.csv',part(0)+part(1)+part(0,600)+part(1,600)+[x for t in (0,1) for e in (600,610)for x in part(t,e,'repx')])
