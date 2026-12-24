"""Use only the installed ordinary entry point, no experimental options."""
from collect import *
with (SCOPE/'exclusive.lock').open('r') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    stop=P/'STOP'
    if not stop.exists():stop.write_text(now()+' 228 F · R4-R6 closed. No further trials. Keep both volumes mounted.\n')
    folder=P/'device'/('ordinary-'+stamp())
    folder.mkdir()
    d,transport=verify(folder/'before.json')
    info=tool('device','process','launch','--device',d,'--terminate-existing',BUNDLE)
    pid=int(info['process']['processIdentifier'])
    put(folder/'park.json',dict(at=now(),pid=pid,build=prov.current(),bundle=BUNDLE,arguments=[],transport=transport))
    time.sleep(4)
    require(verify(folder/'after.json')==(d,transport),'link changed')
    procs=tool('device','info','processes','--device',d)
    found=[s for s in procs['runningProcesses'] if s['processIdentifier']==pid]
    require(len(found)==1 and 'SkyArcApple' in str(found[0]),'process not running')
    put(folder/'running.json',dict(at=now(),pid=pid,running=True,executable='SkyArcApple'))
    print('ordinary verified',folder.name,pid)
