"""An explicitly spaced, single ABBA. Use group.py's sealed plan, raw validation and scoring unchanged."""
from group import *
def cooled(tag,k,p,arms,pause):
    require(((k==5 and tag=='five4' and pause==180 and arms==['F','A','A','F']) or (k==6 and 180<=pause<=1500)) and not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'pause or stop')
    require((P/f'R{k}'/'screen.json').is_file(),'no screen')
    with (SCOPE/'exclusive.lock').open('r')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=lock_group(tag,k,p,arms)
        plan.update(cooldown_sec=pause,wrapper_sha=sha(Path(__file__)))
        ip=P/'results'/(tag+'-intent.json')
        put(ip,plan)
        put(ip.with_suffix('.pin'),dict(sha=sha(ip)))
        plan_check(plan)
        def latest():
            from audit_gaps import latest_end
            return latest_end()
        booked=[]
        stable=None
        for idx,name in enumerate(plan['names']):
            prior=latest()
            delay=max(0,prior+pause+.2-time.time())
            print(now(),'rest',round(delay,1),name,flush=True)
            time.sleep(delay)
            require(time.time()-latest()>=pause and not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'cooldown')
            if idx==0:climate.temperature(tag+'-begin','quick')
            climate.temperature('pre-'+name)
            capture(name,'nora',arms[idx],p)
            receipt(name)
            x=flight.one(name)
            e=recheck(name,x)
            put(P/'results'/(name+'.json'),x)
            put(P/'results'/(name+'-e2.json'),e)
            z=(x['heat'],x['battery'],x['connection'])
            if stable is None:stable=z
            require(z==stable and len(x['heat'])==1 and len(x['battery'])==1 and max(x['heat'])<2 and x['battery'][0] in (1,2,3),'different conditions')
        climate.temperature(tag+'-end','quick')
        score_group(tag)
if __name__=='__main__':
    tag,k,p,pause,*a=sys.argv[1:]
    cooled(tag,int(k),int(p),a,int(pause))
