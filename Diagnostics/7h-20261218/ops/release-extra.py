"""Single repeat only. Physical runs must finish before this session's cut-off."""
import fcntl, json, os, subprocess as sp, time, runpy, sys
from pathlib import Path
h,y=map(lambda k:Path(os.environ[k]),('H','Y'))
stop=min(1797610380,int(os.environ['STOP_AT']))
m=sys.argv[1]
duration={'photos':360,'timing':720,'city':260}[m]
folder=sys.argv[2]
assert folder in ('repeat','retry','check') and __debug__ and (h/'ops/recovered192').is_file()
def check():
    assert time.time()<stop-duration-20
def verify():
    t=runpy.run_path('platform/Apple/install-duo.py')
    assert t['device_build'](t['duo']()[0])=='192'
with (h/'ops/device.lock').open('a') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    check()
    out=y/'phone'/folder/m
    assert not out.exists()
    verify()
    check()
    with (y/'phone'/f'{folder}-{m}.log').open('x') as f:
        sp.run([sys.executable,'platform/Apple/duo-flight.py',m,'--output',out],check=True,timeout=duration,stdout=f,stderr=sp.STDOUT)
    source,=out.glob(m+'-192-*')
    if time.time()<stop-80:verify()
    where=h/'release'/f'{folder}-{m}'
    if m!='photos':
        sp.run([sys.executable,Path(os.environ['B'])/'phone/delivery.py',source,where],check=True)
    (where.with_suffix('.ok')).write_text(str(source))
    sp.run([sys.executable,Path(os.environ['B'])/'phone/startup.py',source,h/'release'/('start-'+where.name)],check=True)
    print(source)
