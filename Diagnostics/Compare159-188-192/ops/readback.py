from pathlib import Path
import runpy,datetime,os,sys,fcntl,json
d=Path(os.environ['D'])
with (d/'ops/device.lock').open('a') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    check=runpy.run_path(str(Path(os.environ['W'])/'platform/Apple/install-duo.py'))
    code=int(check['device_build'](check['duo']()[0]))
    report=dict(checked=datetime.datetime.now().isoformat(timespec='seconds'),app=check['BUNDLE'],installed_build=code,device='iPhone Duo')
    print(report)
    if len(sys.argv)>1:
        assert code==int(sys.argv[1])
        (d/'logs/readback.json').write_text(json.dumps(report,indent=2))
