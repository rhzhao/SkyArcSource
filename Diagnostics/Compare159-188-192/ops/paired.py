"""Check direction over identical IDs and report distributions instead of treating FPS gains as effects of a single shader."""
from equal import *
from statistics import median
def records(label,kind):
 p=B/'data'/(label+kind+'.csv')
 if p.exists():return read(p)
 return []
def paired():
 a={(r['build'],r['mode'],r['id']):r for r in records('','legs')}
 c={(r['build'],r['mode'],r['id']):r for r in records('closing-','legs')}
 radiance=records('','counter-check')
 g={(r['build'],r['mode'],r['run'],r['id']):r for r in radiance}
 result=[]; detail=[]
 for m in ('native','balanced'):
  for f in ('run1','closing'):
   x=a if f=='run1' else c
   for src,base in [('188',a),('159',a)]+([('192',a)] if f=='closing' else []):
    if ('192',m,'56') not in x:continue
    records_=[]
    for i in ids:
     z=(src,m,i);t=('192',m,i)
     b=base[z];v=x[t]
     bg=g[src,m,'run1' if src!='192' else 'hot',i];vg=g['192',m,'hot' if f=='run1' else f,i]
     def d(field,n,r):return float(n[field])-float(r[field])
     def gain(field,n,r):return 100*d(field,n,r)/float(r[field])
     row=dict(mode=m,reference=src,to_192=f,id=i,scene=b['scene'],slot=1+(int(i)-1)//14,
        same_lighting=int(src=='192' or i<'29' or i>'42'),reference_fps=b['fps'],to_fps=v['fps'],
        gain_pct=gain('fps',v,b),diff_fps=d('fps',v,b),worst_diff=d('worst_1s',v,b),p95_delta_ms=d('p95',v,b),
        gap_med_delta_ms=d('gpu_gap_med_ms',v,b),span_delta_ms=d('span',vg,bg),
        main_f_delta_ms=d('main_f',vg,bg),main_v_delta_ms=d('main_v',vg,bg),
        mirror_f_delta_ms=d('mirror_f',vg,bg) if bg['mirror_f'] and vg['mirror_f'] else '',
        same_heat=int(v['thermal_max']==v['thermal_min']==b['thermal_min']==b['thermal_max']))
     records_.append(row);detail.append(row)
    for tag,ns in list(banks())[:7]:
     j=[t for t in records_ if t['id'] in ns]
     stats=dict(mode=m,reference=src,to_192=f,subset=tag,n=len(j),same_heat=sum(t['same_heat'] for t in j),
        fps_greater=sum(t['diff_fps']>0 for t in j),worst_better=sum(t['worst_diff']>0 for t in j),worst_same=sum(t['worst_diff']==0 for t in j),
        span_lower=sum(t['span_delta_ms']<0 for t in j),main_f_lower=sum(t['main_f_delta_ms']<0 for t in j),
        median_gain_pct=median(t['gain_pct'] for t in j),min_delta_shot=min(j,key=lambda t:t['diff_fps'])['id'],max_delta_shot=max(j,key=lambda t:t['diff_fps'])['id'])
     result.append(stats)
 save('paired',result);save('paired-legs',detail)
 for r in result:
  if r['subset']=='same-sun' and r['reference']=='188':print(r)
def cost():
 # Reference heat change and timing-vs-stages comparison at the same pose.
 slices=[];st=records('','intervals')
 for k in dict.fromkeys((x['build'],x['mode'],x['run']) for x in st):
    for tag,ns in list(banks())[:7]:
        seq=[x for x in st if (x['build'],x['mode'],x['run'])==k and x['id'] in ns]
        assert len(seq)==len(ns)
        slices.append(dict(build=k[0],mode=k[1],run=k[2],subset=tag,shots=len(ns),
         median_v_covered=median(float(i['v_covered_ms']) for i in seq),
         median_f_covered=median(float(i['f_covered_ms']) for i in seq),
         median_overlap=median(float(i['both_ms']) for i in seq),
         median_fraction=median(float(i['both_ms'])/float(i['span_ms']) for i in seq)))
 save('coverage',slices)
def archive():
 import shutil
 target=B/'data'/'readback.json'
 if (D/'logs/readback.json').is_file():
    obj=json.loads((D/'logs/readback.json').read_text())
    assert obj['installed_build']==195
    shutil.copyfile(D/'logs/readback.json',target)
 # Keep the imperfect raw controls in an explicitly labelled path. No copying of provisioning profiles or logs.
 rows=[]
 for label in ['full','full2']:
  src=D/f'raw/159/native/{label}/timing/data'
  assert not (src.parent/'valid.json').exists()
  anchor=next(r['raw_sha256'] for r in records('','matched-bound') if r['run']==label)
  for f in sorted(src.glob('*.csv')):
    t=B/'unscored'/label/f.name
    t.parent.mkdir(parents=True,exist_ok=True)
    if not t.exists():os.link(f,t)
    sha=hashlib.sha256(t.read_bytes()).hexdigest()
    assert t.samefile(f)
    if f.name=='flight.csv':assert sha==anchor
    rows.append(dict(build='159',mode='2853x2007',run=label,reason='missing_display',path=str(t.relative_to(B)),sha256=sha))
 first=D/'raw/192/native/closing/timing/data/flight.csv'
 assert not (first.parent.parent/'valid.json').exists()
 dst=B/'unscored/192-native-closing/flight.csv'
 dst.parent.mkdir(parents=True,exist_ok=True)
 if not dst.exists():os.link(first,dst)
 assert first.samefile(dst)
 rows.append(dict(build='192',mode='2853x2007',run='closing',reason='missing_display',path=str(dst.relative_to(B)),sha256=hashlib.sha256(dst.read_bytes()).hexdigest()))
 save('unscored',rows)
if __name__=='__main__':paired();cost();archive()
