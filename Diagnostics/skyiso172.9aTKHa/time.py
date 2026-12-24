import os,sys,time,subprocess,pathlib
t=pathlib.Path(os.environ['t']); trial=sys.argv[1]; arms=sys.argv[2]; ids=sys.argv[3]
home=t/'test_mac'; home.mkdir(exist_ok=True)
log=t/(trial+'.log')
with log.open('w') as f:
 proc=subprocess.Popen([t/'Build173/MacOSX/SkyArc Apple.app/Contents/MacOS/SkyArcApple','--quality','1','--duo','timing','--run',trial,'--isolate',arms,'--shots',ids,'--seconds','1.8'],env=dict(os.environ,HOME=str(home),ISO_MOBILE='1',MTL_DEBUG_LAYER='1'),stdout=f,stderr=subprocess.STDOUT)
 try:
  end=time.time()+360
  while time.time()<end and proc.poll() is None:
   data=log.read_text(errors='replace')
   if 'Duo done' in data or 'error:' in data or 'failed:' in data:break
   time.sleep(.4)
 finally:
  if proc.poll() is None:proc.terminate();proc.wait(timeout=12)
print(log.read_text(errors='replace')[-1850:])
