"""Rebuild & check the selector/no-selector comparison in the unchanged 221 binary."""
from isolation221 import check
from stage219pairs import analysis
from verify_run import lab
from common import *
import statistics as st
def test(path):
 m=load(path/'run.json')
 require(m.get('blind') and m['arm']=='A','test fixture')
 lab(path,221,m)
 for patch in [dict(blind=False),dict(arm='F'),dict(mode='nora'),dict(mode='photos'),dict(args=m['args']+['--meter','quick']),dict(args=m['args']+['--experiment219','A']),dict(motion='10-39'),dict(args=m['args'][:-1]+['2'])]:
  try:lab(path,221,dict(m,**patch))
  except (ValueError,RuntimeError,AssertionError):continue
  raise RuntimeError('missing rejection '+str(patch))
def main():
 check()
 root=D/'frames/b221/images/isolation'
 test(root/'02-A-d1q1')
 cases,poses,wins,q=analysis('isolation',221)
 raw=q.image/'isolation-diagnostic'
 for a,rs in [('stages',cases),('pairs',poses),('windows',wins)]:
  f=raw/(a+'.csv')
  table=rows(f);require(table and len(table)==len(rs),'report length')
  keys=set().union(*(set(r)for r in rs))
  require(set(table[0])==keys and all(all(x[k]==('' if y.get(k)is None else str(y[k]))for k in keys)for x,y in zip(table,rs)),'report changed '+a)
  q.pin(f)
 ordered=[]
 for i,f in enumerate(sorted(root.glob('*/run.json'))):
  m=load(f);meta=load(f.parent/'data/nora219.json')
  require(meta['selectors']==(0 if m['blind'] else 1) and meta['lab']['content']=='9000037dfb342b05','identity')
  r=[z for z in cases if z['run']==m['run'] and z['formal']>=0]
  require(len(r)==630 and len({(z['thermal'],z['power'])for z in r})==1,'mixed conditions')
  def med(v):return round(st.median(z['gpu']for z in v),6)
  ordered.append(dict(period=m['period'],order=r[0]['order'],rank=r[0]['rank'],run=m['run'],selectors=meta['selectors'],arm=m['arm'],seal=meta['lab']['seal'],content=meta['lab']['content'],library=m['library_sha256'],thermal=r[0]['thermal'],power=r[0]['power'],first100_ms=med(r[:100]),dome_ms=med(r[258:288]),route_ms=med(r),peak_formal_bytes=max(z['mem']for z in r),source=f.parent))
 require(len({x['seal'] for x in ordered})==1 and len({x['library'] for x in ordered})==2,'unexpected content or library')
 dst=R/'meter/Selector221'
 dst.mkdir()
 output(dst/'ordered.csv',ordered)
 output(dst/'windows.csv',wins)
 put(dst/'audit.json',dict(negative_rejections=8,source=q.audit,code={s:sha(K/s)for s in ['isolation221.py','verify_run.py','isolation_report.py','stage219pairs.py']},content=list(q.scene),hashes=tree(dst)))
 print('Verified slots',len(ordered),'checks',len(q.callback_audit),'seal',ordered[0]['seal'])
if __name__=='__main__':main()
