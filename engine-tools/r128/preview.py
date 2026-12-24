from pathlib import Path
import runpy, secrets, time, subprocess
run=runpy.run_path('platform/Apple/capture-flight.py')['run']
bundle='org.skyarc.flightlab'
dev=Path('.local/duo/simid').read_text().strip()
folder=Path('.local/r128/preview')
shots=[('01-estuary',14,77),('02-dam',14,78),('03-cbd',14,79),('04-ridges',14,80),('05-southern-massif',2,81),('06-bay',14,82)]
for name,route,cam in shots:
 token=str(secrets.randbits(60))
 f=Path(run("get_app_container",dev,bundle,"data"))/"Documents"/f"flight-check-{token}.txt"
 try:
  run('launch','--terminate-running-process',dev,bundle,'--id',token,'--capture','--freeze','--preset',route,'--station',cam,'--seek',120)
  start=time.monotonic()
  while not f.is_file():
   if time.monotonic()-start>50:raise TimeoutError(name)
   time.sleep(.15)
  assert f.read_text()==f"120 {cam} {route}",(name,f.read_text())
  time.sleep(.8)
  run("io",dev,"screenshot","--display=3","--type=png",folder/(name+'.png'))
  print(name, f.read_text(), flush=True)
 finally:
  f.unlink(missing_ok=True)
  subprocess.run(["xcrun","simctl","terminate",dev,bundle], check=False)
