"""在 D/serial.lock 独占锁内运行 build.sh 整段子进程。用法：python3 -B locked_build.py [OUT]"""
import fcntl, os, subprocess, sys, time
from pathlib import Path
D = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
HERE = Path(__file__).resolve().parent
with open(D / 'serial.lock', 'a') as fh:
    t0 = time.time(); fcntl.flock(fh, fcntl.LOCK_EX)
    print(f'lock acquired after {time.time()-t0:.1f}s', flush=True)
    env = dict(os.environ, RA_LOCK_HELD='1', TMPDIR=str(D / 'jobs/RA/tmp'))
    rc = subprocess.call(['bash', str(HERE / 'build.sh'), *sys.argv[1:]], env=env)
    print(f'build rc={rc} held {time.time()-t0:.1f}s', flush=True)
sys.exit(rc)
