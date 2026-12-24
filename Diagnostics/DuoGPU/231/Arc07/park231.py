"""Start only the ordinary application with no arguments. Confirmation is process-level."""
from collect import *
import gate231 as gate,shutil
def ordinary():
    with (SCOPE/'exclusive.lock').open('r') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require((P/'device/closure.md').is_file(),'no closure')
        stop=P/'STOP'
        if not stop.exists():stop.write_text(now()+' CLOSED. No new trials. Both volumes stay mounted.\n')
        pair,folder,proof=gate.preflight('ordinary',True)
        d,transport=pair
        retries=[t for t in (P/'runs').glob('*-ordinary') if t.is_dir()]
        if retries:
            require(len(retries)==1 and (P/'device/recover-after-failure.md').is_file(),'check previous recovery')
        folder.mkdir()
        try:
            shutil.copyfile(proof,folder/'before.json')
            put(folder/'spec.json',dict(kind='ordinary',at=now(),build=231,ablate='',args=[],purpose='start signed default'))
            put(P/'device'/('start-'+folder.name[:2]+'.json'),dict(name=folder.name,spec=sha(folder/'spec.json'),at=now()))
            info=tool('device','process','launch','--device',d,'--terminate-existing',BUNDLE)
            pid=int(info['process']['processIdentifier'])
            put(folder/'park.json',dict(at=now(),pid=pid,build=231,bundle=BUNDLE,arguments=[],transport=transport))
            time.sleep(6)
            require(verify(folder/'after.json')==pair and phone.display_id(d),'unexpected display or route')
            _,exe=gate.app_pid(d,pid)
            put(folder/'running.json',dict(at=now(),pid=pid,running=True,executable_sha=exe,observed='ordinary process only',gpu_arm_confirmed=False))
            print(now(),'ordinary process verified',folder.name)
        except Exception as e:
            put(folder/'exception.json',dict(at=now(),reason=str(e)))
            raise
        finally:
            put(folder/'ended.json',dict(at=now(),epoch=time.time()))
            put(P/'device'/(folder.name+'-seal.json'),dict(at=now(),files=tree(folder)))
if __name__=='__main__':ordinary()
