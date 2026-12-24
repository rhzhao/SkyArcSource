import csv,json,os,sys,hashlib
from pathlib import Path
D=Path(os.environ['D']);B=Path(os.environ['DEL']);parent=B/'data'
src=D/'ops/gallery.html';s=src.read_text()
builds=[188,159,192];modes=['native','balanced']
keys=[str(v)+'/'+m for m in modes for v in builds]
def rows(n):
 with (parent/(n+'.csv')).open() as f:return list(csv.DictReader(f))
def key(row):return row['build']+'/'+row['mode']
def subset(a,st):return {k:float(a[k]) if '.' in a[k] else int(a[k]) if a[k].isdigit() and k!='worst_id' else a[k] for k in st.split()}
a=dict(sizes={},legs={},perf={},pose={},pixels={},passes={},roi=json.loads((D/'ops/roi.json').read_text()))
for r in rows('runs'):
 if r['capture']=='photos':
  a['sizes'][key(r)]=r['input_x']+'×'+r['input_y']+(' → '+r['output_x']+'×'+r['output_y'] if r['input_x']!=r['output_x'] else '')
for r in rows('poses'):
 if key(r)=='192/native': a['pose'][r['id']]=subset(r,'scene t y yaw pitch bank')
for name,target,slot in [('legs','legs','id'),('performance','perf','subset')]:
 for r in rows(name):a[target].setdefault(key(r),{})[r[slot]]=subset(r,'fps p95 p99 worst_1s worst_id gpu_gap_med_ms peak_mib thermal_min thermal_max')
for r in rows('pixels'):
 k='-'.join(map(str,sorted((keys.index(r['left']),keys.index(r['right'])))))
 a['pixels'].setdefault(r['id'],{})[k]=subset(r,'mae gt8 peak resize sun_changed')
for r in rows('passes'):
 u=a['passes'].setdefault(key(r),{}).setdefault(r['id'],{})
 if r['key']=='other':continue
 for field,t in [('vertex_ms','v'),('fragment_ms','f')]:
  assert r['key']+'_'+t not in u
  u[r['key']+'_'+t]=float(r[field])
a['notes']={}
for r in rows('observations'):a['notes'].setdefault(r['id'],[]).append([r['review'],r['observation']])
assert len(a['notes'])==56
a['timeline']={}
for r in rows('timeline'):
 if r['run'] not in ('run1','hot'):continue
 u=a['timeline'].setdefault(key(r),{}).setdefault(r['id'],dict(rep=int(r['representative']),span=float(r['span_ms']),med=float(r['median_span_ms']),bars=[]))
 u['bars'].append([r['key'],r['stage'],*[float(r[f]) for f in ['v_start','v_ms','f_start','f_ms']]])
if '--final' in sys.argv:assert len(a['timeline'])==6 and all(len(x)==56 for x in a['timeline'].values())
if (parent/'matched-pixels.csv').exists():
 for r in rows('matched-pixels')+rows('aligned-159'):
  k=str(keys.index(r['right']))+'-6'
  a['pixels'][r['id']][k]=subset(r,'mae gt8 peak resize sun_changed')
for r in rows('self'):
 i=keys.index(key(r))
 a['pixels'][r['id']][f'{i}-{i+7}']=dict(subset(r,'mae gt8 peak'),resize=0,sun_changed=0)
a['zones']={}
for f in ('crops','matched-crops','aligned-crops-159'):
 for r in rows(f):
  def arm(n):return keys.index(r[n]) if r[n] in keys else 6
  pair='-'.join(str(x) for x in sorted([arm('left'),arm('right')]))
  rr=a['zones'].setdefault(r['id'],{}).setdefault(pair,{})
  assert r['zone'] not in rr
  rr[r['zone']]=[float(r['mae']),int(r['gt8']),int(r['peak'])]
assert len(a['zones'])==56 and all(len(arms)==13 and all(len(z)==3 for z in arms.values()) for arms in a['zones'].values())
a['proof']={}
for r in rows('repeat'):
 key_=r['id']+'/'+r['mode']
 a['proof'][key_]=subset(r,'first_gt8 second_gt8 both_gt8 stable_gt8 first_peak first_peak_x first_peak_y second_at_peak self188_at_peak self192_at_peak')
assert len(a['proof'])==112
a['extra']={}
for lab in ('matched','closing'):
 for kind,field in [('legs','id'),('performance','subset')]:
    f=lab+'-'+kind
    if not (parent/(f+'.csv')).exists():continue
    for r in rows(f):
        k=lab+'-'+r['mode']
        a['extra'].setdefault(k,{}).setdefault(kind,{})[r[field]]=subset(r,'fps p95 p99 worst_1s worst_id gpu_gap_med_ms peak_mib thermal_min thermal_max')
for r in rows('exact'):
 k=r['build']+'/'+r['mode']
 obj=a['extra']['closing-'+r['mode']]['performance'] if r['run']=='closing' else a['perf'][k]
 obj[r['subset']]['fps']=float(r['fps_exact'])
if '--final' in sys.argv:
 assert set(a['extra'])=={'closing-native','closing-balanced'} and all(len(k['legs'])==56 for k in a['extra'].values())
 assert len(a['pose'])==len(a['pixels'])==56
 assert set(a['sizes'])==set(a['legs'])==set(a['perf'])==set(a['passes'])==set(keys)
 assert all(len(a['legs'][k])==len(a['passes'][k])==56 for k in keys)
 assert all(len(t)==19 for t in a['pixels'].values())
 items=[]
 for v in builds:
  for m in modes:items.extend(rows('png-'+str(v)+'-'+m))
 assert len(items)==336
 items.sort(key=lambda x:(x['id'],keys.index(key(x))))
 for x in items:
  src_path=B/x['path']
  assert src_path==B/'originals'/x['build']/x['mode']/(x['id']+'.png')
  assert hashlib.sha256(src_path.read_bytes()).hexdigest()==x['sha256']
  assert (B/'previews'/x['build']/x['mode']/(x['id']+'.jpg')).is_file()
 for i in range(1,57):
  for zone in ('near','middle','far','overview'):assert (B/'compare'/zone/f'{i:02d}.jpg').stat().st_size>10000
 with (parent/'originals.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(items[0]));w.writeheader();w.writerows(items)
 for name,key_,n in [('matched-originals','path',56),('repeats-index','image',336)]:
  assert len(rows(name))==n
  for r in rows(name):
   p=B/r[key_]
   assert p.stem==r['id'] and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
 print('Verified 336 PNGs, 336 previews, 224 plates, 504 image comparisons plus 56 controls and 336 repeats')
elif '--draft' in sys.argv:
 # Check the local interface before the last source has arrived. No substitutions.
 pass
else:raise SystemExit('choose --draft or --final')
text=json.dumps(a,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
s=s.replace('/*DATA*/{}',text)
path=(B/'index.html') if '--final' in sys.argv else D/'tmp/test-gallery.html'
if '--draft' in sys.argv: s=s.replace('<title>',f'<base href="{B.as_uri()}/"><title>')
path.write_text(s)
print('HTML',path,len(s),'records',sum(map(len,a['legs'].values())))
