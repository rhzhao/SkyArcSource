"""A short native built-in route through the entire fleet; does not change defaults."""
from trial218 import check_temperature,P,park,confirm,write,fcntl,B,os,subprocess,sys,time
from accept218 import receipt,tour_ok
if __name__=='__main__':
 assert os.environ.get('SERIAL_DUO218')=='1' and len(sys.argv)==2 and sys.argv[1].isalnum()
 with (P/'phone.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  check_temperature()
  ref=receipt()
  out=P/('tour'+sys.argv[1]);out.mkdir()
  device=confirm()
  log=out/'tour.log'
  try:
   cmd=['xcrun','devicectl','device','process','launch','--device',device[0],'--terminate-existing','--timeout','180','--console',B,'--','--quality','1','--verify-tour']
   with log.open('xb') as f:
    proc=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
    try:
     deadline=time.monotonic()+165
     while time.monotonic()<deadline:
      s=log.read_text(errors='replace')
      if proc.poll()!=None or ('Apple tour complete'in s and 'status=Completed'in s.split('Apple tour complete')[-1]):break
      time.sleep(.25)
    finally:
     if proc.poll()==None:proc.terminate()
     proc.wait(timeout=8)
   stats=tour_ok(log);print(stats,flush=True)
   assert confirm()==device
  finally:park()
  write(out/'complete.json',dict(receipt=ref['receipt'],tour=stats,park=True))
