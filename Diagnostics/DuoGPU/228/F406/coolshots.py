"""Run the ordinary finite fixed-pose collection. Enforce the idle bound using even the moved take records."""
import time,sys
import shots
from shots import P,group,require,now
def latest():
    from audit_gaps import latest_end
    return latest_end()
def run(stage,period,pause,arms):
    require(stage==6 and 180<=pause<=1500 and all(a in ('A','F','FW','FC') for a in arms),'photo scope')
    def rest():
        prior=latest()
        delay=max(0,prior+pause+.2-time.time())
        print(now(),'R6 prior idle target',pause,'wait',round(delay,1),flush=True)
        if delay>0:time.sleep(delay)
        require(time.time()-latest()>=pause and not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'idle or stopped')
    shots.rest=rest
    shots.take(stage,period,arms)
if __name__=='__main__':
    k,p,t,*a=sys.argv[1:]
    run(int(k),int(p),int(t),a)
