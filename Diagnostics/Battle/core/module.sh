#!/bin/bash
set -eu
S=/Volumes/SkyArcStorage
D="$S/Diagnostics/Battle"
T="$S/Temp/Battle"
job=$(basename "$PWD")
[[ "$PWD" = "$S/Workspace/SkyArcBattle/"* ]] && [[ "$job" =~ ^[12]-[0-9]+$ ]] || exit 2
export CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=3 TMPDIR="$T/$job" CARGO_TARGET_DIR="$S/Library/SkyArcBattle/modules/$job"
. ./tools/rust-env.sh
case "$1" in sky-battle|sky-aero|sky-world|sky-sim) ;; *) exit 2;; esac
test -n "$2"
mkdir -p "$CARGO_TARGET_DIR"
python3 - "$D" "$1" "$2" "$job" <<'PY'
import fcntl, pathlib, subprocess, sys, time, os
d,p,pattern,job=sys.argv[1:]
while True:
 for i in (1,2):
  lk=open(f"{d}/core/compilation-{i}.lock","a")
  try: fcntl.flock(lk,fcntl.LOCK_EX | fcntl.LOCK_NB)
  except BlockingIOError:
   lk.close();continue
  log=pathlib.Path(d)/job/f"{p}-{pattern.replace('/','-')}-{time.time_ns()}.log"
  with log.open('w') as f:
   completed=subprocess.run(['cargo','test','--locked','--release','-p',p,'--lib',pattern,'--','--nocapture'],stdout=f,stderr=subprocess.STDOUT)
  print(log)
  result=log.read_text()
  print(result[-2600:])
  sys.exit(completed.returncode or int('running 0 tests' in result))
 time.sleep(0.8)
PY
