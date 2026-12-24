"""In-session safety stop for the explicitly authorised window only. Never downgrade or uninstall."""
import fcntl, os, subprocess as sp, time, runpy, datetime as dt
from pathlib import Path
H,Y=map(lambda s:Path(os.environ[s]), ('H','Y'))
stop=min(1797610380,int(os.environ['STOP_AT']))
when=stop-2220
def log(*args): print(dt.datetime.now().isoformat(timespec='seconds'),*args,flush=True)
def read():
    return tool['device_build'](tool['duo']()[0])
def attempt():
    if time.time()>=stop-240:return
    current=read()
    log('recovery check',current)
    if current=='192':
        log('done, signed build already recovered')
        return True
    if current!='191':
        log('refusing unexpected device state');return True
    assert time.time()<stop-240
    live=Y/'release-check.txt'
    if live.exists() and (H/'ops/approve-release.sha256').is_file():
        import hashlib
        assert (H/'ops/approve-release.sha256').read_text().split()[0]==hashlib.sha256(live.read_bytes()).hexdigest()
        app=Path(os.environ['SSD'])/'Applications/SkyArc-Apple/Build192'
        report=live
    else:
        app=Y/'restore192v3'
        report=Y/'restore192v3-check.txt'
    log('restoring',app)
    sp.run(['bash',str(H/'ops/authorized-update.sh'),'192',str(app/'iPhoneOS/SkyArc Apple.app'),str(report)],check=True,timeout=180)
    return True
if __name__=='__main__':
    log('single session recovery guard until',stop)
    time.sleep(max(0,when-time.time()))
    tool=runpy.run_path('platform/Apple/install-duo.py')
    with (H/'ops/device.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if (H/'ops/recovered192').is_file():
            log('recovery already confirmed by main process')
        else:
            for n in range(3):
                if time.time()>=stop-240: break
                try:
                    if attempt():break
                except Exception as e:
                    log('failed, next check will re-read device build',str(e));time.sleep(30)
