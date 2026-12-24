"""One foreground recovery, for the current 191 lab only; release offline analysis outside the lock."""
import fcntl,time,os,runpy,sys,hashlib,subprocess as sp,datetime as dt
from pathlib import Path
H,Y,S=map(lambda k:Path(os.environ[k]),('H','Y','SSD'))
stop=min(1797610380,int(os.environ['STOP_AT']))
ops=H/'ops'
tool=runpy.run_path('platform/Apple/install-duo.py')
def read():
    return tool['device_build'](tool['duo']()[0])
def note(*args):print(dt.datetime.now().isoformat(timespec='seconds'),*args,flush=True)
def do():
    assert 1797607860<=time.time()<stop-300 and __debug__
    live=Y/'release-check.txt'
    assert (ops/'approve-release.sha256').read_text().split()[0]==hashlib.sha256(live.read_bytes()).hexdigest()
    with (ops/'device.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        assert time.time()<stop-300
        current=read()
        if current=='191':
            app=S/'Applications/SkyArc-Apple/Build192/iPhoneOS/SkyArc Apple.app'
            with (Y/'phone/install192.log').open('x') as f:
                sp.run(['bash',ops/'authorized-update.sh','192',app,live],check=True,timeout=180,stdout=f,stderr=sp.STDOUT)
        else:
            assert current=='192',current
        current=read()
        assert current=='192',current
        (ops/'recovered192').write_text('org.skyarc.flightlab '+current+' '+dt.datetime.now().isoformat())
        note('Confirmed installed version',current)
        for mode,buffer in [('photos',390),('city',260),('timing',720)]:
            if time.time()>=stop-buffer:note(mode,'insufficient time');continue
            assert read()=='192'
            out=Y/'phone/release'/mode
            if out.exists():note('already attempted',mode);continue
            with (Y/'phone'/('release-'+mode+'.log')).open('x') as f:
                note('starting',mode)
                task=sp.run([sys.executable,'platform/Apple/duo-flight.py',mode,'--output',out],timeout=min(buffer,int(stop-time.time())-60),stdout=f,stderr=sp.STDOUT)
            note('exit',mode,task.returncode)
            if task.returncode!=0:continue
            src,=out.glob(mode+'-192-*')
            if mode!='photos':
                sp.run([sys.executable,Path(os.environ['B'])/'phone/delivery.py',src,H/'release'/mode],check=True)
            (H/'release'/(mode+'.ok')).write_text(str(src))
        if time.time()<stop-90:note('after release tests',read())
if __name__=='__main__':do()
