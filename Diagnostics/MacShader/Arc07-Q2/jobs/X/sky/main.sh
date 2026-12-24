#!/bin/bash
# X r2 CPU checks with a working window-sky gate. MAIN THREAD, compile slot, no GPU, no cargo:
#   bash main.sh resolve     XD, X1, X2     day and dusk side by side
#   bash main.sh forward     XI0, XI, XI2   day and dusk side by side
#   bash main.sh text        any time, compiles nothing: generated C++, verdict logic, ray arithmetic
# Reads r2 and fix2, writes only here. The AIR half of fix2 passed and is not repeated: no candidate changed.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2; J=$M/jobs/X/sky
export TMPDIR=$M/tmp
test "$(stat -f %d "$M")" != "$(stat -f %d /)"                    # the image is mounted, not an empty folder
for d in r2 fix2; do (cd "$M/jobs/X/$d" && shasum -a 256 -c handoff.sha256 > /dev/null) || { echo "$d changed since its handoff"; exit 1; }; done
python3 -B "$M/jobs/X/r2/gen.py" --check
mkdir -p "$J/tmp"
group=${1:-}
case $group in
  text) python3 -B "$J/cpu.py" text; python3 -B "$J/dry.py"; python3 -B "$J/probe.py" > /dev/null; echo 'text ok'; exit;;
  resolve|forward) ;;
  *) sed -n '2,6p' "$0"; exit 2;;
esac
start=$(python3 -c 'import time; print(time.time())')
pids=(); bad=0                                                    # at most six compilers, then four runs of eight threads
for p in 0 1; do python3 -B "$J/cpu.py" "$group" $p > "$J/tmp/cpu-$group-$p.log" 2>&1 & pids+=($!); done
for i in 0 1; do
  if wait "${pids[$i]}"; then echo "PASS cpu $group $i"; else echo "FAIL cpu $group $i"; bad=1; fi
  python3 -B - "$J/cpu-$group-$i.json" "$J/tmp/cpu-$group-$i.log" "$start" <<'P' || bad=1
import json, os, sys
if not os.path.exists(sys.argv[1]) or os.path.getmtime(sys.argv[1]) < float(sys.argv[3]):      # an older result is never shown as this run's
    print(open(sys.argv[2]).read()[-1500:]); raise SystemExit(1)
d = json.load(open(sys.argv[1])); print('  recorded miss', d['recorded_miss']); print('  shared sky   ', d['shared_sky'])
for n, r in d['sky_faults'].items(): print(f'  {n:9}', 'pixels in added scenes', [x['pixels'] for x in r[22:]])
print('  failures     ', d['failures'][:6])
P
done
exit $bad
