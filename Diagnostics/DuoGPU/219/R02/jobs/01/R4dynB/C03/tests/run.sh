#!/bin/zsh
# CPU-only. C03 glue + real C05/C01 R4dyn files; no cargo, GPU or device.
set -e
H=${0:A:h}; C=${H:h}; export TMPDIR=$C/tmp PYTHONDONTWRITEBYTECODE=1
R4=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/CORE/R4dyn
C05=${1:-$R4/C05/dynamic}
C01=${2:-$( [ -f $R4/C01/dynamic/dyn219_evidence.rs ] && echo $R4/C01/dynamic/dyn219_evidence.rs || echo $R4/C01/dyn219_evidence.rs )}
RUSTC=/Volumes/SkyArcStorage/Library/render013/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
python3 -B $H/mk_harness.py $C05 $C01
cd $C/tmp/h
$RUSTC --edition 2021 -A warnings --cfg dyn219_harness t_dyn.rs -o t_dyn
for c in "--duo photos --dynamic219 redo" "--duo photos --dynamic219 remove" "--duo photos --dynamic219 move --experiment219 F" "--duo nora-photos --dynamic219 move" "--duo photos --dynamic219 paint --experiment219 GP" "--duo photos --dynamic219 bogus" "--duo photos" "notrial --duo photos --dynamic219 undo"; do
  rm -rf run; OUT=$C/tmp/h/run ./t_dyn ${=c} > out.log 2>&1 || { echo "CRASH $c"; tail -5 out.log; }
  python3 -B $H/check_log.py "$c" out.log run
done
