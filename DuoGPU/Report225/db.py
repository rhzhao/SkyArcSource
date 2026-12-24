from pathlib import Path
import json,os,csv,statistics as st,re,collections,math
R,D,L,H,O,W,B=[Path(os.environ[k]) for k in ['R','D','L','H','O','W','B']]
def read(f):return list(csv.DictReader(f.open(encoding='utf-8-sig')))
def pick(d,k):return {i:d[i] for i in k.split()}
def slim(f,k):return [pick(d,k) for d in read(f)]
def dump(data):return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def write(n,rs):
 with (B/(n+'.csv')).open('w',encoding='utf-8-sig') as f:
  c=csv.DictWriter(f,fieldnames=list(rs[0]));c.writeheader();c.writerows(rs)
metrics='fps p99_ms worst p95_ms longest_ms uploads charged_bytes frames gpu_p50_ms first_min_t'.split()
def window(x):
 return [round(float(x[k]),6) if x.get(k) not in (None,'') else None for k in metrics]
data=dict(paths={k:str(v)+'/' for k,v in zip(['R','D','L','H','O'],[R,D,L,H,O])})
runs={};timing={r['run']:r for r in read(R/'timing/runs.csv')}
for d in read(R/'steady/runs.csv'):
 uid=d['run'];r=timing[uid]
 if uid not in runs:
  n=pick(d,'run block build p q stage order slot letter arm candidate')
  n.update(heat=d['heat_run'],power=d['power_run'],ok=d['usable_block']=='True',issue=d['block_issues'],drift=d['drift']=='True',w={},link=str(R/'timing'/d['frames_path']/'flight.csv'),peak=int(r['process_peak_bytes']),lib=r['origin'],source=r['lib_sha'],preroll=int(d['preroll_frames']),construction=None,debit=None,scene=None)
  runs[uid]=n
 runs[uid]['w'][str(d['cut_ms'])]=window(d)
for f in sorted((H/'results/225').glob('time*.json')):
 d=json.load(f.open());uid=d['run']
 _,g,typ,order,slot=d['folder'].split('-')
 root=H/'runs/225'/d['folder']
 log=(root/'launch.log').read_text()
 m=re.search(r'land triangles, ([0-9.]+)(ms|s) build',log)
 assert m
 n=dict(run=uid,block=g,build='225',p=str(d['p']),q=str(d['q']),stage=typ,order=order,slot=slot[0],letter=order[int(slot[0])-1],arm=d['arm'],candidate='S' if typ=='test' else 'A',
 heat='|'.join(map(str,d['heat'])),power='|'.join(map(str,d['battery'])),ok=g not in ['d1','m2'],issue={'d1':'热变中止','m2':'停测未齐'}.get(g,''),drift=None,w={str(x['cut_ms']):window(x) for x in d['windows']},link=str(root/'data/flight.csv'),peak=d['process_peak'],lib=d['origin'],source=d['sha'],preroll=d['rows']-d['windows'][0]['frames'],construction=d.get('construction_ms'),debit=d.get('debit'),scene=round(float(m[1])*(1000 if m[2]=='s' else 1),4))
 runs[uid]=n
allrows=[]
for r in runs.values():
 assert len(r['w'])==4
 a=read(Path(r['link']));u=read(Path(r['link']).with_name('nora.csv'));assert len(a)==len(u)
 raw=[(float(x['t']),round(float(x['present_s'])*1e8),int(y['uploads'])) for x,y in zip(a,u) if 0<=float(x['t'])<21]
 assert len(raw)==int(r['w']['0'][7]) and len(a)==len(raw)+r['preroll']
 def speed(x,y):
  t=[t for z,t,_ in raw if x<=z<y];return round((len(t)-1)*1e8/(t[-1]-t[0]),6) if len(t)>1 else None
 r['seg']=[speed(*win) for win in [(6.18,7.18),(7.37,9.6),(8.6,9.6),(14.3,15.3),(16.3,17.3),(17.8,18.8),(19.6,20.6)]]
 for key,a in r['w'].items():
  assert abs(a[0]-speed(int(key)/1000,21))<2e-5,(r['run'],key,a[0],speed(int(key)/1000,21))
  x={k:v for k,v in r.items() if k not in ['w','seg']};x['cut_ms']=key;x.update(dict(zip(metrics,a)));x.update(dict(zip('port oldtown dome lake east roof exit'.split(),r['seg'])));allrows.append(x)
 r['trace']=[[round(y[0]*1000),round((y[1]-x[1])/1000),y[2]] for x,y in zip(raw,raw[1:])]
write('flights',allrows)
data.update(runs=list(runs.values()),metrics=metrics)
data['noise']={}
for r in read(R/'steady/paired.csv'):
 if r['scope']=='first_valid_per_order':
  data['noise'].setdefault(r['block'],{}).setdefault(r['cut_ms'],{})[r['metric']]=[round(float(r['N']),6) if r['N'] else None,r['controls']]
for g in ['d2','e1','n1','m1','d3','e2','n2','m2']:
 for arm in ['A','S']:
  a=[r for r in runs.values() if r['block']==g and r['arm']==arm]
  if a:print(g,arm,len(a),[round(st.mean(r['w']['1000'][i] for r in a),3) for i in range(3)],'old',round(st.mean(r['seg'][1] for r in a),3),'build',round(st.mean(r['scene'] for r in a)),round(st.mean(r['construction'] or 0 for r in a)),[r['power'] for r in a])
data['iterations']=slim(R/'iterations.csv','track round authors code_review N_models N_path ideas J_models J_path frozen_pst review_state disposition decision replies manifest snapshot')
data['final']=read(R/'scheduling/final-sources.csv')
data['cand']=slim(R/'candidates.csv','id track owner hypothesis observed_scope observation misjudgment revision stop_reason alternative evidence')
data['jobs']=slim(R/'scheduling/work.csv','track owner round ordinal status executedModel duration_seconds startedAt scope')
data['single']=slim(L/'single-frames.csv','number scene period city compared sample_hits sample_total fine_share s_minus_a_ms A_elapsed_ms S_elapsed_ms p_to_a')
data['blind']=slim(L/'visual.csv','number group role build scene period quality left_mode right_mode left_file right_file pixels peak bytes_equal')
data['still']=read(R/'quality/still_groups.csv')
data['edits']=slim(R/'quality/222/pixels.csv','period arm purpose source_arm source_edit edit view id changed peak a_path b_path')
for k in ['runs','jobs','iterations','cand','single','blind','still','edits']:print(k,len(data[k]))
print('total225',sum(len(x['trace'])+1+x['preroll'] for x in runs.values() if x['build']=='225'))
print('formal225',sum(len(x['trace'])+1 for x in runs.values() if x['build']=='225'))
print('absent',[(i['track'],i['round'],k) for i in data['iterations'] for k in ['N_path','J_path','decision','snapshot'] if i[k] and not (D/i[k]).exists()][:8])
print([a for a in data['jobs'] if a['status']=='failed'][:1])
print('feedback',sum(len(i['replies'].split('|')) for i in data['iterations'] if i['replies']))
print('debug',data['noise'].get('balF1r',{}).get('1000',[]))
assert len(runs)==172
(W/'db.json').write_text(dump(data))

