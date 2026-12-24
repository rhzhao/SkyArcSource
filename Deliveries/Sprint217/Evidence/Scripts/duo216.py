"""Run only on the authorized, already installed and wired Duo. No installer actions."""
from pathlib import Path
import datetime,fcntl,json,os,runpy,subprocess,sys,time
from run import D
APPLE=Path(__file__).resolve().parents[2]/'platform/Apple'
h=runpy.run_path(str(APPLE/'install-duo.py'))
def verify():
    dev,udid=h['duo']()
    if udid!=os.environ['U'] or h['device_build'](dev)!='216':raise RuntimeError('Duo identity or version mismatch')
    data=json.loads(h['output']('xcrun','devicectl','list','devices','--quiet','--json-output','-','--timeout','10'))
    d=next(v for v in data['result']['devices'] if v['identifier']==dev)
    link=d.get('connectionProperties',d.get('properties',{}).get('connection',{}))
    if link.get('transportType')!='wired':raise RuntimeError('Not wired')
    return dev
def main():
    base=D/'phone216'
    with (base/'serial.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        dev=verify()
        for i,spec in enumerate(sys.argv[1:]):
            mode,p,wait=spec.split(':')
            assert mode in ('timing','city','photos','shock','stages') and p in ('0','1')
            if int(wait):time.sleep(int(wait))
            assert verify()==dev
            print(datetime.datetime.now(), 'wired Duo, Build 216',spec,flush=True)
            subprocess.run([sys.executable,'-Bu',APPLE/'duo-flight.py', mode,'--period',p,'--output',base],check=True)
        assert verify()==dev
        subprocess.run(['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','org.skyarc.flightlab'],check=True)
        print(datetime.datetime.now(),'normal launch',flush=True)
if __name__=='__main__':main()
