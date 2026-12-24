import sys,os,json,time,re,subprocess,runpy
from pathlib import Path
p=Path(__file__).resolve().parent
exe=p/'build/MacOSX/SkyArc Apple.app/Contents/MacOS/SkyArcApple'
for spec in sys.argv[1:]:
 mode,period,label,arm=spec.split(':')
 dest=p/('mac-'+label)
 dest.mkdir()
 label='Mac218-'+label
 log=dest/'run.log'
 cmd=[exe,'--quality','1']
 if mode=='tour': cmd+=['--verify-tour']
 else: cmd+=['--duo',mode,'--only-period',period,'--run',label,'--experiment218',arm]
 with log.open('x') as out:
  proc=subprocess.Popen(cmd,env=dict(os.environ,HOME=str(dest),SKYARC_MOBILE_BUDGET='1',SKYARC_CHECK218_EXACT='1'),stdout=out,stderr=subprocess.STDOUT)
  try:
   deadline=time.monotonic()+240
   while time.monotonic()<deadline:
    data=log.read_text(errors='replace')
    if proc.poll()!=None or 'Duo done' in data or 'Duo save error' in data or 'Duo photo error' in data or 'Apple tour complete' in data and 'status=Completed' in data.split('Apple tour complete')[-1]:break
    time.sleep(.25)
  finally:
   if proc.poll()==None:proc.terminate()
   proc.wait(timeout=10)
 s=log.read_text(errors='replace')
 if mode=='tour':
  assert 'Apple tour complete' in s and list(map(int,re.findall(r'Apple tour (\d+) ',s)))==list(range(35)),s[-500:]
  assert all('status=Completed' in l for l in s.splitlines() if l.startswith('Apple frame'))
  planes=re.findall(r'SkyArc selected aircraft=(\w+)',s)
  assert planes==['Arc07','Arc49','Arc49','Quad','Arc07'],planes
  print('Mac tour ok',planes,s.count('status=Completed'),flush=True)
 else:
  assert re.search(r'Duo done rows=\d+ interrupted=false',s) and 'Duo aircraft=Arc07' in s,s[-500:]
  (dest/'data').symlink_to(dest/'Documents/SkyTrials'/label)
  (dest/'run.json').write_text(json.dumps(dict(period=int(period),mode=mode,build=218)))
  res=runpy.run_path(str(p/'src218/platform/Apple/duo-nora.py'))['validate'](dest)
  (dest/'metrics.json').write_text(json.dumps(res,indent=2))
  print(mode,res['size'],res.get('all','OK'),flush=True)
