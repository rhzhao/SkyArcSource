"""Launch exactly one pre-registered timed run; no self-scheduling or retry."""
import climate
from score3 import names,one
from collect import *
def go(idx):
    name=names[idx]
    prior=P/'runs'/(names[idx-1] if idx else 'r2-dusk-A')
    finish=datetime.datetime.fromisoformat(load(prior/'after.json')['at']).timestamp()
    require(not (P/'runs'/name).exists() and not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'halted')
    if idx:
        prev=load(P/'results'/(names[idx-1]+'.json'))
        require(max(prev['heat'])<2,'previous leg too hot')
    delay=max(0,(180 if idx else 240)+finish-time.time())
    print(now(),'cooldown',round(delay,2),flush=True)
    time.sleep(delay)
    if not idx:climate.temperature('begin','quick')
    climate.temperature('pre-'+name)
    capture(name,'nora',name[-1],0)
    stats=one(name)
    put(P/'results'/(name+'.json'),stats)
    if idx==3:climate.temperature('end','quick')
if __name__=='__main__':
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        go(names.index(sys.argv[1]))
