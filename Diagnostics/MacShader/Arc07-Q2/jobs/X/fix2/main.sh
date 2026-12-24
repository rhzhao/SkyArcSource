#!/bin/bash
# X r2 offline checks, repaired. Two groups, each with its own verdict:
#   bash main.sh recorded          text only, any time: AIR rules on the files already made in r2/tmp/air, plus planted faults
#   bash main.sh resolve           MAIN THREAD, compile slot: CPU day + dusk, then AIR of the deferred resolve (X1, X2)
#   bash main.sh forward           MAIN THREAD, compile slot: CPU day + dusk, then AIR of the forward controls (XI, XI2, XI0)
# No GPU and no cargo. The candidates stay in r2 and are only read. Build x02 with r2/main.sh as before.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2; J=$M/jobs/X/fix2; R=$M/jobs/X/r2
export TMPDIR=$M/tmp
test "$(stat -f %d "$M")" != "$(stat -f %d /)"                    # the image is mounted, not an empty folder
(cd "$R" && shasum -a 256 -c handoff.sha256 > /dev/null) || { echo 'r2 changed since its handoff'; exit 1; }
python3 -B "$R/gen.py" --check
mkdir -p "$J/tmp"
group=${1:-}
case $group in
  recorded) python3 -B "$J/air.py" selftest; python3 -B "$J/air.py" resolve; python3 -B "$J/air.py" forward; exit;;
  resolve|forward) ;;
  *) sed -n '2,6p' "$0"; exit 2;;
esac
# three independent processes: at most six C++ and five Metal compilers, then four runs of eight threads
names=("cpu-$group-0" "cpu-$group-1" "air-$group"); pids=(); bad=0
for p in 0 1; do python3 -B "$J/cpu.py" "$group" $p > "$J/tmp/cpu-$group-$p.log" 2>&1 & pids+=($!); done
python3 -B "$J/air.py" "$group" --compile > "$J/tmp/air-$group.log" 2>&1 & pids+=($!)
for i in 0 1 2; do
  if wait "${pids[$i]}"; then echo "PASS ${names[$i]}"; else echo "FAIL ${names[$i]}"; bad=1; fi
  tail -n 6 "$J/tmp/${names[$i]}.log"
done
exit $bad
