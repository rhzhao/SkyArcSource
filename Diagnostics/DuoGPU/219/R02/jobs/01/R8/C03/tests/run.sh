#!/bin/zsh
# CPU-only self tests. No cargo, no GPU, no device. Writes only under ../tmp/ut.
set -e
H=${0:A:h}; C=${H:h}; U=$C/tmp/ut; mkdir -p $U; export TMPDIR=$C/tmp PYTHONDONTWRITEBYTECODE=1
R=/Volumes/SkyArcStorage/Library/render013/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
cd $U
$R --edition 2021 -O $H/t_build.rs -o t_build && ./t_build | tail -4      # writes out/ and table.rs
python3 -B $H/mk_lab_harness.py && cp $H/t_lab.rs .
OUT_DIR=$U/out $R --edition 2021 t_lab.rs -o t_lab
for m in G VS A normal ctrl recover; do ./t_lab $m > $m.log 2>&1; grep MODE $m.log; grep '^{"schema":1,"requested"' $m.log | python3 -c 'import json,sys; [json.loads(l) for l in sys.stdin]; print("  json ok")'; python3 -B $H/seal_ref.py < $m.log | tail -1; done
OUT_DIR=$U/out $R --edition 2021 --test t_lab.rs -o t_lab_test && ./t_lab_test | tail -1
grep -h "Duo219 closed\|stale close_part" $U/G.log $U/VS.log $U/A.log
(cd $U && ./t_lab use --diag219 use 2>&1 | grep -E "Duo219 (use|installed|encoded|attempt|submitted|presented|unbound|stale use|stale presented)|MODE")
