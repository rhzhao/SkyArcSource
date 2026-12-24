"""One foreground, explicitly specified sequence of numbered stills, no retries."""
from collect import *
import fixed,group
def rest():
    prior=max([group.last_stamp()]+[group.when(p)for p in P.glob('R*/rejected/*/after.json')])
    gap=max(0,prior+180.1-time.time())
    print(now(),'cooling seconds',round(gap,1),flush=True)
    if gap>0:time.sleep(gap)
def take(k,p,arms):
    require(k in (4,5,6) and p in (0,1) and arms and len(arms)==len(set(arms)) and len(arms)<=4,'shot range')
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for a in arms:
            require(not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'stopped')
            require(a in ('A','F',*certified(224+k)['arms']) and not (P/'runs'/fixed.name(k,p,a)).exists(),'package or duplicate')
            holds=P/f'R{k}'/'hold.json'
            if holds.exists():require(a not in load(holds)['held'],'frozen arm')
            if a not in ('A','F') and p==1:
                require(fixed.diff(fixed.checked(k,0,'F'),fixed.checked(k,0,a))['same'],'failed day photo')
            rest()
            fixed.photo(k,p,a)
if __name__=='__main__':take(int(sys.argv[1]),int(sys.argv[2]),sys.argv[3:])
