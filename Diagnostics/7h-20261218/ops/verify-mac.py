import sys,subprocess,time,os
from pathlib import Path
a=Path(os.environ['SSD'])/'Applications/SkyArc-Apple'/sys.argv[1]/'MacOSX/SkyArc Apple.app/Contents/MacOS/SkyArcApple'
assert a.is_file() and a.name=='SkyArcApple'
log=Path(os.environ['H'])/'release'/(sys.argv[1]+'-tour.log')
with log.open('x') as out:
    proc=subprocess.Popen([a,'--verify-tour'],stdout=out,stderr=subprocess.STDOUT)
    deadline=time.monotonic()+180
    try:
        while time.monotonic()<deadline:
            txt=log.read_text(errors='replace')
            if 'Apple tour complete' in txt:
                assert 'hardware RT' in txt and 'panicked at' not in txt and all('Apple tour '+str(j)+' ' in txt for j in range(29))
                print('all 29 live tour actions ok',log)
                break
            if proc.poll() is not None:raise ValueError('premature exit')
            time.sleep(1)
        else:raise ValueError('tour not complete')
    finally:
        if proc.poll() is None:proc.terminate()
        proc.wait(15)
