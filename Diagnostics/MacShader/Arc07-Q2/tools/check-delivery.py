"""Re-read the local record and delivery only. No launch of the engine, build or device operations."""
from pathlib import Path
import csv, json, hashlib, re, math, statistics
from urllib.parse import unquote
from collections import Counter, defaultdict
m=Path(__file__).resolve().parents[1]
out=m.parents[2]/'Deliveries'/'Arc07-Mac-Materials'
a=m/'analysis'
def rows(name):
 with (a/(name+'.csv')).open(encoding='utf-8-sig') as f: return list(csv.DictReader(f))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def assertclose(x,y,eps=1e-5):
 assert abs(float(x)-float(y))<=eps,(x,y)
def links(f):return [f.parent/unquote(path) for path in re.findall(r'\]\(([^)]+)\)',f.read_text())]
t={f.stem:json.loads(f.read_text())for f in (a/'delegation').glob('*.json') if not f.name.endswith('-sent.json')}
assert all(s['status']=='completed' for s in t.values())
for team in ['A','B','C','D','X','E1','E2']:
 assert t[team]['childThreadId']==t[team+'r2']['childThreadId']
 assert all(t[k]['executedModel']=='claude-opus-5-6' for k in (team,team+'r2'))
assert t['final']['executedModel']=='gemini-4-neon-high'
assert sum(v['childThreadId']==t['final']['childThreadId'] for v in t.values())==1
print('Completed assignments by executed model',Counter(v['executedModel']for v in t.values()),'Original Opus leads for both iterations. Separate Neon final.')
run=rows('all-trials')
assert Counter(r['status'] for r in run)=={'complete':1126,'compiler_discard':4,'pilot':5}
verified=rows('run-verification')
assert {x['name'] for x in verified}=={x['name'] for x in run if x['status']=='complete'}
assert all(x['success']=='1' for x in verified)
assert Counter(r['role'] for r in verified)=={'reference':408,'control':156,'candidate':240,'image':322}
assert Counter(r['tag'] for r in verified if r['role']=='reference')=={'F':337,'XF':63,'e_F':8}
assert sum(x['flags']!='[]' for x in verified)==449 and sum(x['unproven']!='[]' for x in verified)==87
assert len([r for r in run if r['status']=='complete' and r['name'].startswith('t2solo')])==40
timed=[r for r in run if r['status']=='complete' and r['read']=='0']
assert len(timed)==804 and all(r['thermal']=='0' for r in timed)
assert sum(r['thermal']=='1' and r['status']=='complete' and r['read']=='1' for r in run)==9
assert sum(int(r['formal'])for r in run if r['status']=='complete' and r['read']=='1')==5828
for row in run:
 if row['status']!='complete' or not row['other_build']:continue
 g=json.loads((m/'logs'/(row['name']+'.json')).read_text())
 assert not g['overlap'] and not g['preflight'][-1][1]
print('Trial log',Counter(r['status']for r in run),'timed',len(timed),'no accepted overlap. Tags and references verified.')
pair=rows('echo-pairs')
assert len(pair)==396 and all(x['role'] in ('control','candidate') for x in pair)
delta=max(abs(float(x[k])) for x in pair for k in ['delta_E2','delta_main'])
assert delta<.000005
print('Time agreement across three calculations, maximum mean delta (ms)',delta)
seq=defaultdict(list)
for f in sorted(a.glob('*-continuous.csv')):
 for x in rows(f.stem):
  assert x['heat']==x['heat_before']=='0'
  seq[x['run']].append(x)
assert len(seq)==344 and set(seq)=={r['name']for r in timed if r['seq']=='1'}
for s in seq.values():
 assert [int(x['serial']) for x in s]==list(range(211,611))
 assert sum(int(x['upload'])for x in s)==47 and sum(int(x['upload'])>0 for x in s)==29
 assert sum(int(x['charge'])for x in s)==37054888
 assert max(s,key=lambda x:float(x['cpu_ms']))['serial']=='581'
assert Counter(sum(float(x['cpu_ms'])>16.67 for x in s)for s in seq.values())=={3:341,4:3}
print('344 complete 400-position flights, 137600 samples with consistent uploads. All CPU peaks at 581.')
ref={r['name'] for r in verified if r['role']=='reference'}
assert len(set(seq)&ref)==202
for loc,v in [(450,38.918),(581,46.004),(599,26.013)]:
 assertclose(statistics.median(float(seq[k][loc-211]['cpu_ms'])for k in set(seq)&ref),v,.00051)
candidates={r['name'] for r in verified if r['role']=='candidate'}
control={r['name'] for r in verified if r['role']=='control'}
assert all(x['first'] in control and x['second'] in control for x in rows('mac-control-only'))
results=rows('mac-compare')
assert len(results)==210
idx={(e['batch'],e['tag'],e['zone']):e for e in results}
assert len(idx)==210
for k in ('all','old','lake','east','tail'):
 r=[x for x in results if x['zone']==k]
 assert len(r)==42
 print(k,'of 42, mean/absolute/stable:',*[sum(int(z[v])for z in r)for v in ('screen','abs_screen','stable')])
 if k in ('all','old'):assert sum(int(x['abs_screen']) for x in r)==(0 if k=='all' else 5)
 if k=='all':assert sum(int(x['screen'])for x in r)==16
def gpu(run,z):
 lo,hi={'old':(211,348),'lake':(349,523),'east':(524,600),'tail':(601,610),'all':(211,610)}[z]
 return statistics.mean(float(x['gpu_ms'])for x in seq[run] if lo<=int(x['serial'])<=hi)
brackets={p['name']:p for p in pair}
for e in results:
 z=e['zone'];gains=[]
 for k,h in [('first','up'),('second','down')]:
  name=e[k];assert name in candidates
  r=brackets[name];assert r['before'] in ref and r['after'] in ref
  def baseline(n):return gpu(r[n],z)
  gain=(baseline('before')+baseline('after'))/2-gpu(name,z)
  assertclose(gain,e[h],.000002)
  gains.append(gain)
 assertclose(statistics.mean(gains),e['saved'],.000007)
assert max([x for x in results if x['zone']=='all'],key=lambda x:float(x['saved']))['tag']=='X2'
for n,v in [('repa0',.123316),('repa1',-.003321)]:
 j=next(x for x in rows(n+'-within')if x['control']=='a_R2W' and x['candidate']=='a_R2C' and x['zone']=='all')
 assertclose(j['net_gain'],v)
print('All 210 signed means and 420 order readings checked independently against 400-position time series.')
series=json.loads((out/'分区比较.html').read_text().split('id="arc07-series">')[1].split('</script>')[0])
removed=[]
for s in series:
 for zone,both in s['z'].items():
  for period,point in enumerate(both):
   key=(s['key']+str(period),s['tag'],zone);e=idx.pop(key)
   if 'discard' in point:
    assert point['saved'] is None and point['ref'] is None
    removed.append((key,point['discard']))
   for k,v in point.items():
    if k!='discard' and v is not None: assertclose(v,e[k],1e-9)
assert not idx
assert set(removed)=={(('seqb0','Bm','all'),'down'),(('repx1','XD','all'),'up')}
print('Charts match. No aggregate or bar rendered for:',removed)
assert len(rows('check329'))==168 and all(x['equal_orig_F']=='1' for x in rows('check329'))
for i in '01':
 r=[x for x in rows('x-stream-events')if x['period']==i]
 assert len(r)==127 and sum(int(x['uploads']) for x in r)==18 and sum(int(x['uploads'])>0 for x in r)==9
assert [(x['serial'],x['final_XD_outside'],x['final_XD_max_out'])for x in rows('x-stream-events')if int(x['final_XD_outside'])]==[('329','28','97'),('597','2','1')]
blind=rows('blind-resolved');detail=rows('detail-resolved')
for c in ('G1','G2','G3'):
 assert [(x['id'],x[c])for x in blind if x[c]!='—']==[('05','L'),('08','R'),('24','L')]
 assert len(detail)==29 and all(x[c]=='same' for x in detail)
assert len(blind)==38 and sum(int(x['pixels'])==0 for x in blind)==23
assert sum(int(x['pixels'])>0 for x in detail)==22 and sum(int(x['outside'])>0 for x in detail)==13
photos=rows('photo-check')
expected=[f'{i:02d}-{s}.png' for i in range(1,68) for s in 'LR']
assert [x['file']for x in photos]==expected
for x in photos:
 f=Path(x['png'])
 assert f.name==x['file'] and digest(f)==x['png_sha256'] and x['decoded_identical']=='1' and x['matched_review_files']=='3'
images=[link for name in ('画面复核.md','质量补图.md') for link in links(out/name) if link.suffix=='.png']
assert images==[Path(x['png']) for x in photos]
print('134 original numbered files and paths in the same order. 3/3 evaluations per pair. Motion and 329 recheck verified.')
paths=[]
for f in sorted(out.glob('*.md'))+[a/'decision-draft.md']:
 assert '@M/' not in f.read_text()
 for path in links(f):
  assert path.exists(),(f.name,path)
  paths.append(path)
print('Verified all links including internal decision and Markdown',len(paths),'links,',len(set(paths)),'targets.')
print('Done. No benchmark, compiler, engine, install, game, or device launched.')
