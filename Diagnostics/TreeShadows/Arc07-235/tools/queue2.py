from pathlib import Path
import os,subprocess as sub,sys,json
D=Path(__file__).resolve().parents[1]
os.chdir(D)
def test(tag,stage,p,label,flight=False):
 name=f'{stage}-{p}-{label}'
 shot=D/'shots'/name
 for i in range(1,16):
  log=D/'logs'/(name+'.json')
  if log.exists():
   rec=json.loads(log.read_text())
   if rec.get('exit')==0 and not rec.get('overlap') and (shot/'complete.txt').exists():return
   if rec.get('overlap'):
    dst=D/'discard'/name/str(i)
    if dst.exists():continue
    dst.mkdir(parents=True)
    for it in [*log.parent.glob(name+'.*'),shot]:
     if it.exists():it.rename(dst/it.name)
   else:raise RuntimeError('non-overlap failure '+name)
  env=os.environ.copy()
  if flight:env['SHOT_FLIGHT']='1'
  rc=sub.call([sys.executable,'tools/run-qa.py',tag,stage,p,label],env=env)
  if not rc:return
  if not log.exists():raise RuntimeError(name)
 raise RuntimeError('max retries')
def build(tag,src):
 if not (D/'packages'/tag).exists():sub.check_call(['bash','tools/build-qa',tag,'native',src])
if __name__=='__main__':
 test('app1','raster236','dusk','pass1',True)
 build('app0','base')
 for s in ['A1234','raster234']:
  for p in ['dusk','day']:test('app0',s,p,'pass1',True)
 if not (D/'ab1').exists():sub.check_call([sys.executable,'tools/ablate.py','ab1','check1'])
 build('ab1','check1')
 for s in ['repeated','noBoat','noHorizon','oldRange']:
  for p in ['day','dusk']:test('ab1',s,p,'ctrl1')
