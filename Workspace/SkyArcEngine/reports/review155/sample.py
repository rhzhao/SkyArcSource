"""Run from engine root on booted simulator, after installing Build 155."""
import runpy, os, pathlib, sys
p=runpy.run_path('platform/Apple/profile-sim.py')
device=os.environ['IOS_SIM']
print(p['runtime'](device))
data=pathlib.Path(p['sim']('get_app_container',device,p['BUNDLE'],'data'))/'Documents'
cases=[('day',14,821,''),('dusk',14,821,'--dusk'),('sunset',14,821,'--sunset'),('night',14,821,'--night'),('sea',1,488,''),('forest',17,430,''),('fjord',15,150,''),('nort',14,821,'--no-rays')]
for i in range(3):
 for name,preset,tick,flag in cases[i*3:]+cases[:i*3]:
  dest=pathlib.Path(__file__).parent/f'{name}-{i}.csv'
  if dest.exists(): continue
  raw=p['run_scene'](device,data,(name,preset,tick,None,['--hz60']+flag.split()))
  dest.write_text(raw)
  print(dest,raw.splitlines()[0:2],flush=True)
for flag in ['transitions','jumps']:
 dest=pathlib.Path(__file__).parent/f'{flag}.csv'
 if not dest.exists():
  dest.write_text(p['run_scene'](device,data,(flag,14 if flag=='jumps' else 1,821 if flag=='jumps' else 488,None,['--hz60','--stream-real-clock','--stream-'+flag])))
