"""Receipt, serial gates, camera clocks and startup costs. Local evidence only.
Every test has a launch receipt. Separate the six subintervals that the dispatch
preflight ran ahead of Mac measurements while holding the same exclusive lock.
No package construction, reconnection, signing, launch or installation here.
"""
from pathlib import Path
from collections import Counter,defaultdict
import datetime,sys,os,re,json,math,hashlib,statistics,copy,bisect
from checks import table,sha
from metrics218 import save,present
from accept218 import P,load
D=P.parent;S=Path(os.environ['S']);K=Path(os.environ['K'])
def local(t):return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec='milliseconds')
def owner(cmd):
 if 'DUO218/queue.sh'in cmd or 'DUO218/filmlab.py'in cmd or 'DUO218/tour218.py'in cmd or 'DUO218/device.py'in cmd or 'DUO218/normal218.py'in cmd:return 'duo'
 if 'build.sh'in cmd:return 'compile'
 if 'PACE06/power.py'in cmd or 'show31.py'in cmd:return 'display'
 if 'DUO218/frames.sh'in cmd or 'DUO218/filmcheck.py'in cmd or 'DUO218/images218.py'in cmd:return 'decode'
 if 'nora.py'in cmd or 'survey.py'in cmd or 'choose.py'in cmd or 'block.py'in cmd or 'DUO218/exit31.py'in cmd or 'G02/desktop31.py'in cmd:return 'offscreen'
 return 'local'
def segments(q,events):
 rows=[]
 for n in range(0,len(q)-1,2):
  a,b=q[n:n+2]
  assert a['pid']==b['pid'] and a['argv']==b['argv'] and a['event']=='start' and isinstance(b['event'],int)
  left,right=a['at'],b['at']
  assert left<=right and (n==0 or q[n-1]['at']<=left)
  key=a['pid'];v=a['argv'];kind=owner(v)
  def add(j,s,e,c,ret,label):
   assert left<=s<=e<=right
   rows.append(dict(slot=n//2+1,part=j,category=c,result=ret,label=label,start=local(s),end=local(e),seconds=e-s,at=s,until=e,command_hash=hashlib.sha256(json.dumps(v).encode()).hexdigest()))
  k=next((x for x in events if x['parent']==key and left<=x['start']<=right),None)
  if k:
   assert k['end']<=right and k['start']-left<4
   add(0,left,k['start'],'setup',0,'preflight')
   add(1,k['start'],k['end'],'preflight' if k['job']!='queue.sh' else 'duo',k['rc'],k['name'])
   left=k['end'];k['accounted']=True
  label=next((Path(t).name for t in v if t.endswith(('.sh','.py'))),Path(v[0]).name)
  add(2,left,right,kind,b['event'],label)
 assert all(a['until']<=b['at']for a,b in zip(rows,rows[1:]))
 return rows
def test():
 q=[dict(pid=100,at=t,argv=['python3','-B','nora.py'],event=x)for t,x in [(1,'start'),(16,0),(17,'start'),(18,1)]]
 e=[dict(parent=100,start=1.2,end=7,name='q',job='queue.sh',rc=0)]
 rows=segments(q,e)
 assert len(rows)==4 and rows[1]['category']=='duo'and rows[2]['seconds']==9 and rows[3]['result']==1
 for f in range(6):
  a,b=copy.deepcopy(q),copy.deepcopy(e)
  if f==0:a[1]['pid']=0
  if f==1:a[2]['at']=15.999
  if f==2:a[1]['event']='start'
  if f==3:b[0]['end']=16.5
  if f==4:b[0]['end']=1.
  if f==5:a[3]['argv']=['changed']
  try:segments(a,b)
  except AssertionError:continue
  raise ValueError('invalid case accepted')
def serial():
 q=[json.loads(x)for x in (D/'timeline.jsonl').read_text().splitlines()]
 events=[]
 for f in P.glob('*-done.json'):
  name=f.name.split('-done')[0]
  x=load(f);take=P/('taken-'+name+'.json');job=load(take)
  assert job['tag']==name
  if name in ('gate1','gate2'):
   assert job['job']=='resume.sh' and job['args']==['rc1'] and x['rc']==1
  else:
   assert job==load(P/('request-'+name+'.json'))
  start=(P/(name+'-priority.txt')).read_text().splitlines()[0]
  assert start.startswith(f"preflight {x['start']} {x['parent']} ") and job['job'] in start and all(repr(n) in start for n in job['args'])
  events.append(dict(x,name=name,job=job['job']))
 rows=segments(q,events)
 assert all(x.get('accounted')for x in events)
 return rows,q[-1] if len(q)%2 else None
def match(start,end,spans):
 inside=[x for x in spans if x['at']<=start and x['until']>=end]
 assert len(inside)==1 and inside[0]['category'] in ('duo','preflight'),(local(start),local(end),inside)
 return inside[0]
def time_value(text,pattern):
 p=re.findall(pattern,text)
 if not p:return None
 assert len(p)==1
 val,u=p[0]
 return float(val)*{'s':1000,'ms':1,'µs':.001,'μs':.001,'ns':.000001}[u]
def record(path,spans):
 s=load(path/'complete.json');m=load(path/'run.json')
 assert m['receipt']==sha(P/'receipt.json') and m['container']==path.name and m['build']==218
 assert all(sha(path/n)==s['hashes'][n]for n in ('run.json','launch.log','data/flight.csv','data/route218.csv'))
 log=(path/'launch.log').read_text()
 f=table(path/'data/flight.csv');g=table(path/'data/route218.csv')
 assert len(f)==s['rows']==len(g)>0
 run=m['run'];mode=m['mode'];arm=m['arm']
 assert f'Duo start mode={mode} run={run} ' in log and f'Duo done rows={len(f)} interrupted=false' in log
 assert 'SkyArc A1 Metal hardware RT'in log and set(re.findall('Duo aircraft=(\\w+)',log))=={'Arc07'}
 assert arm in ('A','SEA','B','M03')
 terrain=str(arm in ('B','M03')).lower();sea=str(arm in ('B','SEA')).lower()
 assert f'Duo218 arm={arm} terrain={terrain} sea={sea} city=false'in log
 assert all(x['status']=='4'and x['rt']=='1'and x['low_power']==x['interrupted']=='0' and a['arm']==arm and int(a['serial'])==i+1 for i,(x,a)in enumerate(zip(f,g)))
 ntri=re.findall('SkyArc A1 Metal hardware RT . (\\d+) triangles',log);assert len(ntri)==1
 city=re.search('SkyArc A1 . (\\d+) city pages, (\\d+) city triangles, (\\d+) land triangles, ',log);assert city
 locked=mode.startswith('nora')
 if locked:assert f[0]['t']=='-2.00000'and [int(t['serial'])for t in g]==list(range(1,len(g)+1))
 day=time_value(log,r'SkyArc daylight D ready in ([0-9.]+)([a-zµμ]+)')
 dusk=time_value(log,r'SkyArc clear dusk ready in ([0-9.]+)([a-zµμ]+)')
 night=time_value(log,r'SkyArc night N ready in ([0-9.]+)([a-zµμ]+)')
 scene=time_value(log,r'land triangles, ([0-9.]+)([a-zµμ]+) build')
 init=time_value(log,r'Scene initialization Completed ([0-9.]+)([a-zµμ]+)')
 if locked:assert len(re.findall('Nora startup_ms=',log))==1
 s0=m['start'];s1=s0+s['elapsed']
 assert abs(datetime.datetime.fromisoformat(s['at']).timestamp()-s1)<.01
 x=match(s0,s1,spans)
 heat=sorted({int(r['thermal'])for r in f if float(r['t'])>=0})
 assert heat==s['thermal'] and max(heat)<3
 libraries=Counter(y['library']for y in g);fallback='none'
 if m['period']==3 and m['quality']==1:
  fallback='mixed' if len(libraries)>1 else ('night specialized'if '4' in libraries else 'general or fallback')
  if '4'in libraries:assert night is not None
 if m['quality']==1 and m['period']in (0,1):assert (day if m['period']==0 else dusk)is not None
 pres=[present(r) for r in f if present(r)>0];official=[r for r in f if float(r['t'])>=0]
 timed=mode in ('nora','timing','shock','city')
 if timed:assert all(present(r)>0 for r in official)and all(a<b for a,b in zip(pres,pres[1:]))
 return dict(label=path.name,mode=mode,arm=arm,p=m['period'],q=m['quality'],slot=x['slot'],part=x['part'],serial_result=x['result'],start=local(s0),end=local(s1),elapsed=s1-s0,frames=len(f),formal=len(official),live=int(timed),formal_missing=sum(present(r)==0 for r in official),wall_span_s=(pres[-1]-pres[0])/1e8 if len(pres)>1 else '',heat='|'.join(map(str,heat)),pipeline='|'.join(f'{k}:{libraries[k]}'for k in sorted(libraries)),night=fallback,geometry=int(ntri[0]),pages=int(city[1]),city=int(city[2]),land=int(city[3]),day_lib_ms=day,dusk_lib_ms=dusk,night_lib_ms=night,scene_build_ms=scene,scene_initialization_ms=init,trial_startup_ms=float(re.search('Nora startup_ms=([0-9.]+)',log)[1])if locked else None,sha256=sha(path/'complete.json')),s0,s1
def main():
 test()
 spans,live=serial()
 data=[];runs=[]
 for f in sorted((P/'runs').glob('*/complete.json'),key=lambda p:load(p.parent/'run.json')['start']):
  m=load(f.parent/'run.json')
  if live and m['start']>=live['at']:continue
  z,a,b=record(f.parent,spans);runs.append((a,b));data.append(z)
 assert all(a[1]<=b[0]for a,b in zip(runs,runs[1:]))
 print(len(spans),'closed phases',len(data),'nonoverlapping phone runs',len({r['slot']for r in data}),'owner slots')
 save('serial',spans);save('startup',data)
 for key in ('scene_build_ms','scene_initialization_ms','trial_startup_ms'):
  v=[i[key]for i in data if i['mode']=='nora' and i[key]!=None]
  if v:print(key,len(v),round(min(v),2),round(statistics.median(v),2),round(max(v),2))
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Use validation')
 main()
