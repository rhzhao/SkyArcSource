"""Record only the visible end of an Arc07 replay; no installation or outside-app browsing.
Do not place these recordings or timing data in the phone FPS population.
"""
from trial218 import *
from accept218 import receipt
from checks import sha
import threading,signal
V=P/'screen'
def clip(label,arm,p):
 assert arm in ('A','SEA')and p in (1,0) and label.isalnum()
 check_temperature()
 ref=receipt()
 dev,u=confirm()
 path=V/label
 path.mkdir(exist_ok=False,parents=True)
 name='D218-'+label+'-'+datetime.datetime.now().strftime('%m%d%H%M%S')+'-'+os.urandom(2).hex()
 # nora-photos deterministically submits all 690 poses. The device captures at
 # actual presentation times, with repeats, dropped frames and compression.
 opts=SimpleNamespace(photo_weather=0,full_mirror=False,mist_test=None,period=p,mode='nora-photos',q=1,arm=arm,shot=None)
 vid=path/'flight.mp4'
 lg=path/'launch.log'
 started=time.monotonic()
 events=[];ok=[]
 stop=threading.Event()
 def stamp(mark):events.append([mark,round(time.monotonic()-started,6)])
 def capture():
  rec=None
  try:
   while not stop.wait(.035):
    s=lg.read_text(errors='replace')if lg.exists() else ''
    if any(x in s for x in ('Duo done','interrupted=true','panicked at','save error','terminated due to','Duo photo error')):return
    if time.monotonic()-started>110:return
    if 'Nora-03 'in s:break
   if stop.is_set():return
   assert 'Duo218 arm='+arm+' 'in s and 'Duo aircraft=Arc07'in s and 'SkyArc A1 Metal hardware RT' in s and 'Nora-02 'in s
   assert 'Nora-04 'not in s and 'Duo done'not in s
   stamp('begin03')
   # No audio, no device wake/unlock, and no recording outside this single app trial.
   with (path/'capture.log').open('xb')as out:
    rec=subprocess.Popen(['xcrun','devicectl','device','capture','screenrecording','--device',dev,'--no-wake-display','--duration','17','--timeout','28','--destination',str(vid),'--codec','h264'],stdout=out,stderr=subprocess.STDOUT)
    after=False
    while rec.poll() is None:
     s=lg.read_text(errors='replace')
     if not after and 'Nora-04 ' in s:
      after=True;stamp('begin04')
     if stop.is_set()or any(x in s for x in ('Duo done','interrupted=true','panicked at','save error','terminated due to','Duo photo error')):
      stamp('end')
      rec.send_signal(signal.SIGINT)
      break
     time.sleep(.025)
    rc=rec.wait(timeout=14)
    stamp('done')
    ok.append((rc,after))
  finally:
   if rec is not None and rec.poll() is None:
    rec.terminate();rec.wait(timeout=10)
 worker=threading.Thread(target=capture,daemon=False);worker.start()
 meta=dict(mode=opts.mode,period=p,weather=0,quality=1,model='Arc07',ids=nora['LABELS'],arm=arm,run=name,build=218,receipt=ref['receipt'],container=label,driver=sha(Path(__file__)))
 write(path/'run.json',meta)
 try:driver['record'](dev,path,name,opts)
 finally:
  stop.set();worker.join(timeout=20)
  write(path/'events.json',dict(cues=events,rc=ok))
 assert not worker.is_alive()and confirm()==(dev,u)
 d=path/'data'
 rows=table(d/'flight.csv')
 check_temperature(rows,label)
 stats=view(d,arm,1,690,p,opts.mode)
 m=nora['validate'](path)
 a=table(d/'route218.csv')
 assert [i-60 for i,r in enumerate(a) if r['hidden_sea']=='1']==(list(range(557,630))if arm=='SEA'else[])
 assert all(int(r['planar'])+int(r['hidden_sea'])==1 for r in a)
 assert ok and ok[0][1] and vid.is_file() and vid.stat().st_size>50000 and set(i[0]for i in events)>={'begin03','begin04','end','done'},(ok,events)
 y=dict(stats,clip=sha(vid),events=events,heat=sorted({int(x['thermal']) for x in rows}),hashes={str(f.relative_to(path)):sha(f)for f in path.glob('**/*')if f.is_file()})
 write(path/'complete.json',y)
 print('Recorded',label,arm,y['heat'],y['hidden_sea'],y['events'],flush=True)
 return y
def main():
 assert os.environ.get('SERIAL_DUO218')=='1'
 with (P/'phone.lock').open('a')as fp:
  fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
  try:
   for slot in sys.argv[1:]:
    label,arm,p=slot.split(':')
    result=clip(label,arm,int(p))
    if max(result['heat'])>=2:time.sleep(75)
  finally:park()
if __name__=='__main__':main()
