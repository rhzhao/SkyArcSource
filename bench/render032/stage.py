from score import *
from collections import defaultdict
def diag(root):
 summary=[]
 for path in sorted(root.glob('*/metrics.json')):
  d=path.parent; receipt=load(d/'complete.json')
  require(all(sha(d/name)==h for name,h in receipt['hashes'].items()),'changed')
  m=load(path)
  require(m['mode']=='nora-stages' and m['rows']==690,'must be fixed-stage')
  data=d/'data'
  a=rows(data/'flight.csv'); n=rows(data/'nora.csv')
  by=defaultdict(dict)
  for r in rows(data/'stages.csv'):
   i=int(r['repeat'])-1
   require(0<=i<690 and r['id']==a[i]['id'] and r['stage'] not in by[i],'bad stage')
   by[i][r['stage']]=r
  require(len(a)==len(n)==len(by)==690,'coverage')
  for k,start in SLOTS.items():
   win=[i for i,x in enumerate(a) if start*10**6<=tick(x['t'])<(start+100)*10**6]
   require(len(win)==30,'shot count')
   s={key:m[key] for key in ('build','arm','period','quality','run','library_sha256','thermal','battery')}
   s.update(window=k,lo=win[0]-60,hi=win[-1]-60,planar=sum(int(n[i]['planar']) for i in win),upload=sum(int(n[i]['charged_bytes']) for i in win))
   s['gpu_ms']=st.median((tick(a[i]['gpu_end_s'])-tick(a[i]['gpu_start_s']))/1e5 for i in win)
   for stage,name in [('Survey and flight','main'),('Planar reflection','planar'),('Foliage sunlight','foliage'),('Articulated aircraft sunlight','aircraft'),('Cloud volume','cloud')]:
    kept=[by[i][stage] for i in win if stage in by[i]]
    s[name+'_count']=len(kept)
    if name=='main':require(len(kept)==30,'main missing')
    for c in ('v_ms','f_ms'):s[name+'_'+c]=st.median(float(x[c]) for x in kept) if kept else None
   summary.append(s)
 return summary
if __name__=='__main__':
 b=int(sys.argv[1]);tag=slug(sys.argv[2])
 results=diag(D/'frames'/f'b{b}'/'images'/tag)
 require(results,'Empty')
 output(D/'images'/f'b{b}'/(tag+'-stages.csv'),results)
 for s in results:print(s['arm'],s['period'],s['window'],*[round(s[k],2) for k in ('gpu_ms','main_f_ms','main_v_ms','planar_f_ms')])
