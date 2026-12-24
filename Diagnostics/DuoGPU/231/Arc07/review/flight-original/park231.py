"""Close research first. Normal launch counted within the same 20-ticket envelope."""
from collect import *
def ordinary():
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        attempts=sorted((P/'device').glob('start-*.json'))
        assert 0<len(attempts)<20
        name=f'{len(attempts)+1:02d}-ordinary'
        assert not any(load(f)['name'].endswith('-ordinary') for f in attempts)
        prior=P/'runs'/load(attempts[-1])['name']
        require(time.time()>=load(prior/'ended.json')['epoch']+180,'cooldown')
        require(not (P/'device/CRITICAL').exists(),'critical')
        require((P/'device/closure.md').is_file(),'no stop issued')
        stop=P/'STOP'
        if not stop.exists(): stop.write_text(now()+' Research closed. Leave both volumes mounted.\n')
        b=prov.current(); certified(b)
        folder=P/'runs'/name
        folder.mkdir()
        d,transport=verify(folder/'before.json')
        put(folder/'spec.json',dict(kind='ordinary',at=now(),build=b,ablate='',args=[],purpose='return to signed app default'))
        put(P/'device'/f'start-{len(attempts)+1:02d}.json',dict(name=name,spec=sha(folder/'spec.json'),at=now()))
        try:
            info=tool('device','process','launch','--device',d,'--terminate-existing',BUNDLE)
            pid=int(info['process']['processIdentifier'])
            put(folder/'park.json',dict(at=now(),pid=pid,build=b,bundle=BUNDLE,arguments=[],transport=transport))
            time.sleep(5)
            require(verify(folder/'after.json')==(d,transport),'link changed')
            procs=tool('device','info','processes','--device',d)
            found=[s for s in procs['runningProcesses'] if s['processIdentifier']==pid]
            require(len(found)==1 and 'SkyArcApple' in str(found[0]['executable']),'not running')
            put(folder/'running.json',dict(at=now(),pid=pid,running=True,executable='SkyArcApple'))
            print('ordinary verified',folder.name,pid)
        except Exception as e:
            put(folder/'exception.json',dict(at=now(),reason=str(e)))
            raise
        finally:put(folder/'ended.json',dict(at=now(),epoch=time.time()))
if __name__=='__main__':ordinary()
