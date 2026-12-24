import time,sys,os,subprocess,runpy,fcntl,datetime,csv,json
from pathlib import Path
p=Path(__file__).resolve().parent
sys.path.insert(0,os.environ['K'])
from duo217 import verify
with (p/'serial.lock').open('a') as f:
 fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
 dev=verify()
 for s in sys.argv[1:]:
  mode,period,rest=s.split(':')
  assert mode in ('nora','city','timing','stages','shock','photos','nora-photos','nora-stages') and period in ('0','1')
  print(datetime.datetime.now(), 'rest',s,flush=True)
  time.sleep(int(rest))
  assert dev==verify()
  subprocess.run(['bash',p/'flight.sh',mode+':'+period],check=True)
 assert dev==verify()
 subprocess.run(['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','org.skyarc.flightlab'],check=True)
 print('normal launch',datetime.datetime.now(),flush=True)
