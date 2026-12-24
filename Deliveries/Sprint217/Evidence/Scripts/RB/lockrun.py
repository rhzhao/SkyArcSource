"""在 Sprint217 D/serial.lock 排他锁下运行整段子进程（RB 专用）。python3 -B lockrun.py CMD..."""
import fcntl, os, pathlib, subprocess, sys, time
D = pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
J = D / 'jobs' / 'RB'
J.mkdir(parents=True, exist_ok=True)
with open(D / 'serial.lock', 'a') as lk:
    t0 = time.time(); fcntl.flock(lk, fcntl.LOCK_EX); t1 = time.time()
    env = dict(os.environ, RB_SERIAL_LOCK_HELD='1', TMPDIR=str(J / 'tmp'))
    rc = subprocess.call(sys.argv[1:], env=env)
    t2 = time.time()
    with open(J / 'lock.log', 'a') as f:
        f.write(f'{time.strftime("%FT%T%z")} wait={t1-t0:.1f}s hold={t2-t1:.1f}s rc={rc} cmd={sys.argv[1:]}\n')
sys.exit(rc)
