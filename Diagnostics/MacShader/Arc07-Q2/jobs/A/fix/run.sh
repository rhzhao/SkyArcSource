#!/bin/zsh
# MAIN THREAD ONLY, in a free compile window: the ten CPU checks that failed in
# jobs/A/r2. CPU clang only. No GPU, cargo, Metal compile or generation.
# Reads jobs/A/r2, writes jobs/A/fix/{tmp,out}.   ./run.sh [parallel checks, default 5]
set -uo pipefail
cd "${0:A:h}"; mkdir -p tmp out; export TMPDIR="$PWD/tmp"
N=${1:-5}; [[ $N == <1-10> ]] || { echo "parallel checks must be 1 to 10"; exit 2 }
(cd ../r2 && shasum -a 256 -c metal.sha256 && shasum -a 256 -c "$OLDPWD/inputs.sha256") > out/inputs.log 2>&1 || { echo "r2 inputs changed, see out/inputs.log"; exit 1 }
python3 -B semantics.py --static > out/static.log 2>&1 || { echo "static check failed, see out/static.log"; exit 1 }
pids=(); names=(); bad=0
halt() { trap - INT TERM HUP; (( $#pids )) && kill -TERM $pids 2>/dev/null; wait; exit 130 }
trap halt INT TERM HUP
flush() {
  local i
  for i in {1..$#pids}; do if wait $pids[$i]; then echo "ok $names[$i]"; else echo "FAILED $names[$i], see out/$names[$i].log"; bad=1; fi; done
  pids=(); names=()
}
for l in daylight clear_dusk; do for c in H O G P W; do
  python3 -B semantics.py $c $l > out/semantics-$c-$l.log 2>&1 & pids+=($!); names+=(semantics-$c-$l)
  if (( $#pids == N )); then flush; fi
done; done
(( $#pids )) && flush
exit $bad
