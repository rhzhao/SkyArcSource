"""Mac battery controller counters. Whole-machine observations only. No device enumeration."""
import csv,sys,subprocess,time,plistlib,math,json
from pathlib import Path
keys='SystemLoad SystemCurrentIn SystemVoltageIn SystemPowerIn SystemLoadAccumulatorCount AccumulatedSystemLoad SystemPowerInAccumulatorCount AccumulatedSystemPowerIn PowerTelemetryErrorCount BatteryPower SystemEnergyConsumed WallEnergyEstimate AccumulatedSystemEnergyConsumed AccumulatedWallEnergyEstimate'.split()
import re,os,signal
def locked():
 r=subprocess.check_output(['/usr/sbin/ioreg','-n','Root','-d1','-l'],timeout=3)
 return bool(re.search(rb'"CGSSessionScreenIsLocked"\s*=\s*Yes',r))
def invalid_stream(d):
 # Only inspect the current run. File is flushed once per second.
 p=d/'pace'/'pace.csv'
 if not p.is_file():return False
 with p.open('rb') as f:
  header=next(f,b'').decode().strip().split(',')
  if 'present_s' not in header:return False
  ix=header.index('present_s')
  f.seek(max(0,p.stat().st_size-100000))
  rec=[s.split(b',') for s in f.read().splitlines()[1:-1]]
  return len(rec)>300 and all(len(s)>ix and float(s[ix])<=0 for s in rec[-300:])
def sample():
 start=time.clock_gettime(time.CLOCK_UPTIME_RAW)
 r=plistlib.loads(subprocess.check_output(['/usr/sbin/ioreg','-ard1','-n','AppleSmartBattery'],timeout=1.5))
 b=r[0];p=b['PowerTelemetryData']
 return [start, time.clock_gettime(time.CLOCK_UPTIME_RAW),time.time(),int(b['ExternalConnected']),int(b['IsCharging']),b['CurrentCapacity']]+[p.get(k,'') for k in keys]
if len(sys.argv)==1:
 print(list(zip(['begin_s','end_s','wall_s','ac','charging','capacity']+keys,sample())))
else:
 output=Path(sys.argv[1])
 if locked():sys.exit("macOS screen locked; presented trial not started")
 run_dir=Path(sys.argv[sys.argv.index("--out")+1])
 with output.open('x') as f:
  w=csv.writer(f);w.writerow(['begin_s','end_s','wall_s','ac','charging','capacity']+keys)
  w.writerow(sample());f.flush()
  job=subprocess.Popen(sys.argv[2:],start_new_session=True)
  invalid=False; tick=0
  try:
   while job.poll() is None:
    try:job.wait(timeout=1.0)
    except subprocess.TimeoutExpired:pass
    tick+=1
    if job.poll() is None and tick%10==0 and (locked() or invalid_stream(run_dir)):
     invalid=True
     print("macOS locked or no presentation timestamps, rejecting run",file=sys.stderr,flush=True)
     try:os.killpg(job.pid,signal.SIGTERM)
     except ProcessLookupError:pass
     break
    try:w.writerow(sample())
    except Exception as err:print(type(err).__name__,file=sys.stderr)
    f.flush()
  finally:code=job.wait()
  sys.exit(91 if invalid else code)
