"""Serialize builds, exports and measurement on this host."""
import fcntl,subprocess,sys
from run import ROOT,D
with (ROOT/'serial.lock').open('a') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))
