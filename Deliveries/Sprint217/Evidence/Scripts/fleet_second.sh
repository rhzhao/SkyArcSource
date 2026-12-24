#!/bin/bash
set -euo pipefail
p="$D/stock/fleetfix"
trial="${FLEET_REV:-secondc}"
[[ "$trial" =~ ^secondc?$ ]] || exit 70
export FLEET_BASE="$trial" WORKTREE="$p/$trial"
test ! -e "$WORKTREE" || exit 70
cp -cR "$p/first" "$WORKTREE"
python3 -B "$K/ON8/patch.py" "$WORKTREE"
for mode in native orig;do
  log="$p/$trial-$mode.log"
  bash "$D/phone217/test.sh" "$mode" > "$log" 2>&1 || { tail -18 "$log"; exit 1; }
  grep 'test result:' "$log"
done
bash "$K/fleet_inject.sh"
