"""Serial, bounded repeats on the authorized installed v217. Restore normal app on exit."""
from duo217 import *
base=D/'phone217'
specs=[
 (1,'normal'),(1,'clear'),(1,'clear'),(1,'normal'),
 (0,'normal'),(0,'clear'),(0,'clear'),(0,'normal'),
 (1,'clear'),(1,'normal'),(1,'normal'),(1,'clear'),
 (1,'normal'),(1,'direct'),(1,'direct'),(1,'normal'),
 (0,'clear'),(0,'normal'),(0,'normal'),(0,'clear')]
with (base/'serial.lock').open('a') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    dev=verify()
    with (base/'shock-sequence.csv').open('x') as ledger:
        print('slot,period,mode,folder,started,ended',file=ledger,flush=True)
        try:
            for idx,(period,mode) in enumerate(specs):
                time.sleep(132 if idx%4==0 else 75)
                if (base/'pause-shock').exists():break
                assert verify()==dev
                before=set(base.glob('shock-217-*'))
                start=time.time()
                extra=[] if mode=='normal' else ['--mist-test',mode]
                print(datetime.datetime.now(),idx,period,mode,flush=True)
                subprocess.run([sys.executable,'-Bu',APPLE/'duo-flight.py','shock','--period',str(period),'--output',base,*extra],check=True)
                folder,=set(base.glob('shock-217-*'))-before
                print(idx,period,mode,folder.name,start,time.time(),sep=',',file=ledger,flush=True)
        finally:
            if dev==verify():
                subprocess.run(['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','org.skyarc.flightlab'],check=True)
                print(datetime.datetime.now(),'normal launch',flush=True)
