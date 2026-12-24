"""One owner for the Mac. Keep setup, calibration, measurement and readback distinct."""
from pathlib import Path
import os,sys,fcntl,time,subprocess,datetime,json
root=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
def serial(cmd):
 with (root/'serial.lock').open('a') as lk:
  fcntl.flock(lk,fcntl.LOCK_EX)
  def note(state):
   with (root/'timeline.jsonl').open('a') as f:
    print(json.dumps(dict(pid=os.getpid(),event=state,at=time.time(),local=datetime.datetime.now().astimezone().isoformat(),argv=cmd)),file=f)
  note('start')
  status=subprocess.call(cmd)
  note(status)
  return status
if __name__=='__main__':sys.exit(serial(sys.argv[1:]))
