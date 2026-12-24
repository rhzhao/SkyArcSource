"""Conservative descriptive effect ledger for real Duo launches. Never infer a
speedup from agreement between frames within one process. Weights belong to
independently launched four-slot blocks. Keep unfiltered slices in the output.
"""
import os,csv,collections,math,itertools,statistics
from time218 import units,complete
from metrics218 import save,P,table,R
from statistics import mean,median
KEYS=('fps','worst_frames','gap_95','gap_99','gpu_mean','gpu_95','gpu_99','encode_mean','gpu_to_show_med','gpu_idle_pct','top_mib')
def therm(text):
 return {int(s.split(':')[0]) for chunk in text.split('/') for s in chunk.strip().split('|')}
def reduce_one(rows,metric,heat,quality):
 vec=[r for r in rows if r.get(metric+'_benefit')not in ('',None) and (heat is None or therm(r['temperatures'])=={heat})]
 def take(data,order=None):
  return [r for r in vec if r['treatment']==data and (order is None or r['order']==order)]
 def flatten(rs,key):return [float(z[metric+'_'+key])for z in rs]
 aa=take('A')
 x,y=take('SEA','ABBA'),take('SEA','BAAB')
 assert set(r['order']for r in aa)<={'AAAA'}
 n=dict(sample='all'if heat is None else str(heat),a_count=len(aa),ab_count=len(x),ba_count=len(y),metric=metric)
 if aa:
  n.update(aa_delta=max(abs(z)for z in flatten(aa,'benefit')),aa_spread=max(flatten(aa,'spread')))
 for names,g in [('ab',x),('ba',y)]:
  if g:n.update({names+'_gain':mean(flatten(g,'benefit')),names+'_spread':max(flatten(g,'spread'))})
 if not x or not y:return dict(n,eligible=0,reason='missing order')
 for k in ('A','B','benefit'):
  n['balanced_'+k]=.5*(mean(flatten(x,k))+mean(flatten(y,k)))
 gains=flatten(x+y,'benefit')
 n.update(min_gain=min(gains),max_gain=max(gains),order_spread=abs(n['ab_gain']-n['ba_gain']),repeat=max(flatten(x+y,'spread')))
 if not aa:return dict(n,eligible=0,reason='missing four-slot null')
 fence=max(n['aa_delta'],n['aa_spread'],n['repeat'])
 n.update(fence=fence,above=int(min(gains)>fence),negative=int(max(gains)<-fence))
 if heat is None:return dict(n,eligible=0,reason='unfiltered')
 if heat not in (0,1,2):return dict(n,eligible=0,reason='invalid heat')
 if quality not in (1,2):raise ValueError('bad quality')
 if min(len(x),len(y),len(aa))<2:return dict(n,eligible=0,reason='single cycle')
 if n['negative']:return dict(n,eligible=0,reason='regression')
 if not n['above']:return dict(n,eligible=0,reason='drift or order')
 return dict(n,eligible=1,reason='timing signal only')
def tests():
 def spec(tag,h,n,v):
  return dict(order=tag,treatment='A' if tag=='AAAA'else 'SEA',temperatures=f'{h}:3 / {h}:4 / {h}:4 / {h}:3',fps_A=40.,fps_B=40.+n,fps_spread=v,fps_benefit=n)
 a=spec('AAAA',1,-.1,.2);x=spec('ABBA',1,1.2,.2);y=spec('BAAB',1,.9,.3)
 r=lambda d,h=1:reduce_one(d,'fps',h,1)
 assert r([a,x,y]*2)['eligible']==1
 assert abs(r([a,x,y,x,x])['balanced_benefit']-1.05)<1e-12
 for bad in ([a,x,y],[a,x,x]*2,[x,y]*3,[a,x,dict(y,temperatures='1:6|2:4')]*2,[a,x,spec('BAAB',2,1.,.1)]*2,[a,x,spec('BAAB',1,-1.,.1)]*2,[a,x,spec('BAAB',1,1.,1.2)]*2,[a,x,y]*2+[spec('AAAA',1,-.1,1.)]):
  assert not r(bad)['eligible']
 assert not r([a,x,y]*2,None)['eligible']
 print('two-order controls passed')
def balance():
 v=complete()
 data=collections.defaultdict(list)
 result=[]
 for item in v:
  s=units(item['block'])
  assert s['order']==item['order'] and len(set(x[0]for x in s['cases']))==4
  assert len({(x[1],x[2],x[4],x[5])for x in s['cases']})==1
  assert all(c[3]==('A' if tag=='A' else 'SEA') for tag,c in zip(item['order'],s['cases']))
  data[item['mode'],item['id'],item['p'],item['q'],item['window']].append(item)
 for (m,i,p,q,k),rows in sorted(data.items()):
  for h in [None]+sorted(set.union(*(therm(r['temperatures'])for r in rows))):
   for g in KEYS:
    a=reduce_one(rows,g,h,q)
    if not sum(a[t]for t in ('a_count','ab_count','ba_count')):continue
    result.append(dict(mode=m,id=i,p=p,q=q,window=k,**a))
    if 'balanced_A'in a and g=='fps' and k in ('full','no_sea'):
     print(m,i,p,q,k,h,round(a['balanced_A'],2),round(a['balanced_B'],2),round(a['balanced_benefit'],2),round(a.get('fence',-1),2),a['reason'])
 save('order-balanced',result)
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Checks disabled')
 tests();balance()
