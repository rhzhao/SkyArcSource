if __name__=='__main__':
    from DUO218.priority import preflight
    preflight()
"""Recorded, balanced process orders. Never insert a meter, counter or forced settle in flight.
A four-run group and its external controls share the lock for the duration.
"""
from run import D
from pathlib import Path
from datetime import datetime
import subprocess,os,sys,json,re
def control(tag):
 out=D/'cal'/('iso'+tag)
 if not (out/'ok').is_file():subprocess.run(['bash','M01/test.sh','meter3',out.name,'4'],env={**os.environ,'METER_ISOLATED':'1'},check=True)
def do(instruction):
 assert os.environ.get('EXCLUSIVE217')=='1'
 group,setup,p,q,mode,order=instruction.split(':')
 assert order in ('ABBA','BAAB','AB','BA','AA','BB')
 for k in ('DIAG_SETTLE','DIAG_PREGRADE','DIAG_FRAMES','SS07_AUDIT','SKYARC_STAGE_TIMES','METER_ISOLATED'):assert k not in os.environ
 assert re.fullmatch(r'\w+',group)
 opts={'frustum':('occView','A','A',dict(OCCMODE='off'),dict(OCCMODE='skip')),
       'hill':('mountain','A','A',dict(HILL08='0'),dict(HILL08='1')),
       'hill64':('mountain','A','A',dict(HILL08='0'),dict(HILL08='1',HILL08_BLOCK='64')),
       'solar':('skyLight1','A','Ssuse',{},dict(SS07='1')),
       'solarfine':('skyLight1','A','Ssuse',{},dict(SS07='fine')),
       'ssdark':('skyLight1','A','Ssdark',{},dict(SS07='1')),
       'sslit':('skyLight1','A','Sslit',{},dict(SS07='1')),
       'sunlim':('sight2','A','Sunlim',{},{}),
       'same':('sight2','A','A',{},{}),
       'sea':('sight2','A','SEA',{},{}),
       'm03':('sight2','A','M03stable',{},{}),
       'albedo':('sight2','A','B',{},{}),
       'vertex':('sight2','A','Sunoff',{},{}),
       }
 for tag,ref,alt in [('pre','off','depth'),('pyr','depth','pyramid'),('cul','pyramid','cull'),('ind','cull','null'),('run','off','nullrun'),('chain','off','null')]:
  opts['z'+tag]=('depth1','A','A',dict(DEPTH05=ref),dict(DEPTH05=alt))
 for tag,alt in [('sun','Ss2use'),('lit','Ss2lit'),('dark','Ss2dark'),('gate','Ss2gate'),('bypass','Ss2test')]:
  opts['s2'+tag]=('skyLight2','A',alt,{},dict(SS07='1'))
  opts['s2cost'+tag]=('skyLight2','Ss2gate',alt,dict(SS07='1'),dict(SS07='1'))
 for ns,gap in [(2048,1024),(512,1024),(8192,1024),(2048,4096),(512,4096)]:
  opts['geo'+str(ns)+'g'+str(gap)]=('geo1','A','A',dict(GEOMODE='off'),dict(GEOMODE='skip',GEO_SEG=str(ns),GEO_GROUP='8',GEO_MINGAP=str(gap)))
 match=setup.removesuffix('_null') if hasattr(str,'removesuffix') else setup.replace('_null','')
 exe,x,y,u,v=opts[match]
 if setup.endswith('_null'):y=x;v=u
 exe=os.environ.get('BX',exe)
 if match in ('solar','ssdark','sslit','solarfine') and not setup.endswith('_null'):
  assert (D/'tickets'/match).is_file() and not (D/'NO_SUN_SKIP').exists()
 if match.startswith('s2') and match!='s2gate' and not setup.endswith('_null'):
  assert (D/'tickets'/('ss2_mac' if os.environ.get('MAC_FULL') else 'ss2')).is_file() and not (D/'NO_SUN_SKIP').exists()
 if match=='frustum':
  assert (D/'tickets'/'frustum').is_file() and not (D/'NO_OCC_SKIP').exists()
 tags=[f"{x if arm=='A' else y}:{p}:{q}:{mode}:{group}{order}{i+1}" for i,arm in enumerate(order)]
 log=dict(name=group,x=x,y=y,order=order,specs=tags,exe=exe,meter=True,setup=setup,params=[u,v])
 info=D/'blocks'/(group+order+'.json')
 if info.exists():assert json.loads(info.read_text())==log
 else:info.write_text(json.dumps(log,indent=2))
 control(group+order+'lo')
 for arm,t in zip(order,tags):
  d=D/'nora'/t.replace(':','-')
  if (d/'ok').is_file():continue
  print(datetime.now(),setup,arm,t,flush=True)
  env={**os.environ,'EXE':exe,**(u if arm=='A' else v)}
  subprocess.run([sys.executable,'-B','nora.py',t],env=env,check=True)
 control(group+order+'hi')
if __name__=='__main__':
 for a in sys.argv[1:]:do(a)
