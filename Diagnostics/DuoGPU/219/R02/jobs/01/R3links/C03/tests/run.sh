#!/bin/zsh
# CPU-only: compiles C03 glue with the real C05/C01 files (no cargo, GPU or device).
set -e
H=${0:A:h}; C=${H:h}; export TMPDIR=$C/tmp PYTHONDONTWRITEBYTECODE=1
C05=${1:-/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R3/C05/dynamic}
C01=${2:-/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R3/C01/dynamic}
R=/Volumes/SkyArcStorage/Library/render013/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
python3 -B $H/mk_harness.py $C05 $C01
cd $C/tmp/h
$R --edition 2021 -A warnings t_dyn.rs -o t_dyn
for c in "--duo photos --dynamic219 remove" "--duo nora-photos --dynamic219 rebuild" "--duo photos --dynamic219 paint --experiment219 GP" "--duo timing --dynamic219 move" "--duo photos --dynamic219 bogus" "--duo photos" "notrial --duo photos --dynamic219 undo"; do
  ./t_dyn ${=c} > out.log 2>&1 || true
  python3 -B $H/check_log.py "$c" out.log $C01/compare219.py
done
