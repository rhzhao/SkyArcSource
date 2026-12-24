if __name__=='__main__':
    from DUO218.priority import preflight
    preflight()
"""Isolated display contrasts. Whole orders hold the exclusive Mac lock.
All event-response rows are kept outside the FPS/power tables.
"""
from pathlib import Path
from data31 import *
from energy import psamples
import subprocess,time,re,itertools
def check(d,*,route,p,q,exe,name,mark,cap,sec):
 b=d/'pace'
 cf=json.loads((b/'pace.json').read_text())
 l=(d/'stderr.log').read_text()
 assert 'hardware RT • 8772752 triangles'in l and 'SkyArc selected aircraft=Arc07'in l
 assert not cf['interrupted'] and not cf['write_errors']
 assert not sec or float(cf['run_s'])>=sec-.4
 assert cf['cap_fps']==int(cap) and cf.get('gap_s',0)<1
 assert set(re.findall('Trial31 variant=(\\w+) library=(\\w+)',l))=={(name,x) for x in ('daylight','hardware','clear_dusk')}
 assert json.loads((d/'launch.json').read_text())['exe_sha256']==digest(ROOT/exe)
 f=read(b/'flight.csv');c=read(b/'pace.csv')
 assert len(f)==len(c)>300
 nora=route=='nora'
 if nora:
  n=read(b/'nora.csv')
  assert len(n)==len(f) and all(v['aircraft']=='Arc07'for v in n)
 periods=Counter()
 flags=Counter()
 prev=0
 for i,(x,y) in enumerate(zip(f,c)):
  assert int(y['serial'])==i+1 and int(x['status'])==4 and x['interrupted']=='0'and x['rt']=='1'and x['weather']=='0'
  assert (x['w'],x['h'],x['out_w'],x['out_h'],x['quality'],x['fx'])==(('1536','1081','2853','2007','1','1')if q==1 else ('2853','2007','2853','2007','2','0'))
  period=int(x['period']);t=float(x['t'])
  real=float(x['present_s'])
  assert abs(real-float(y['present_s']))<=5.1e-7 and (real>prev or real==0 and t<0),(d,i,real,prev)
  if real>0:prev=real
  assert int(y['library31'])==([2,3,1,1][period]if q==1 else 1),(i,x['period'],y['library31'])
  if p!='all':assert period==int(p)
  if t>=0:periods[period]+=1
  if nora:
   for a,u in [('planar','mirror31'),('uploads','uploads31'),('charged_bytes','charged31')]:
    assert y[u]==n[i][a]
  if y['proved31']=='1':
   assert name in ('SEA','B') and y['mirror31']=='0'
   flags['no_sea']+=1
  assert y['capped']==str(int(bool(cap and x['city']=='0')))
  if mark and y['event_id']!='0' and t>=0:
   flags['event']+=1
 assert not mark or flags['event']>10
 if not sec:assert len(periods)==(4 if p=='all' else 1)
 return dict(n=len(f),laps=cf['laps_completed'],periods=periods,flags=flags,process_ms=cf['startup'])
def run(route,p,q,exe,name,mark,cap,sec,tag):
 assert route in ['a','nora','city']and name in ['A','B','M03','SEA'] and q in [1,2]
 assert mark==int(exe.startswith('marker')) and (not mark or name=='A')
 assert bool(int(os.environ.get('EXCLUSIVE217','0')))
 assert re.fullmatch('[A-Za-z0-9_-]+',tag)
 out=D/('event06' if mark else 'display')/tag
 out.parent.mkdir(exist_ok=True)
 info=dict(route=route,p=p,q=q,exe=exe,name=name,mark=mark,cap=cap,sec=sec)
 if (out/'checked').is_file():
  assert json.loads((out/'flight31.json').read_text())['spec']==info
  return
 assert not out.exists() and (ROOT/exe).is_file(),(exe,out)
 cmd=[sys.executable,'-B','PACE06/power.py',str(out.parent/(tag+'-power.csv')),sys.executable,'-B','PACE06/pace_run.py','--app',str(ROOT/exe),'--route',route,'--quality',str(q),'--fps',str(cap),'--out',str(out),'--window','2853x2007px','--margin','90']
 if p!='all':cmd+=['--period',str(p)]
 if sec:cmd+=['--seconds',str(sec)]
 env={**os.environ,'PACE_ARM31':name,'PACE_EVENT31':str(mark)}
 print(time.asctime(),tag,info,flush=True)
 with (D/'logs'/('show-'+tag)).open('a')as fd:
  subprocess.run(cmd,check=True,env=env,stdout=fd,stderr=subprocess.STDOUT)
 facts=check(out,**info)
 (out/'flight31.json').write_text(json.dumps(dict(spec=info,result=facts),indent=2))
 (out/'checked').write_text(str(facts['n']))
 print(tag,facts,flush=True)
def block(spec):
 # launch:route:period:quality:variant:ordered-label[:fps:seconds]
 tag,rt,p,q,variant,order,*extras=spec.split(':')
 mark=variant=='mark';cap=int(extras[0])if extras else 0;sec=int(extras[1])if len(extras)>1 else 0
 exe=os.environ.get('LIVE_EXE','marker2' if mark else 'phaseLive2')
 assert order in ['ABBA','BAAB','A','B','AA','AB','BA']and cap in [0,40,45,48]
 for n,arm in enumerate(order):
  name='A'if mark or arm=='A'else variant
  run(rt,p,int(q),exe,name,int(mark),cap,sec,tag+order+str(n+1))
if __name__=='__main__':
 for spec in sys.argv[1:]:block(spec)
