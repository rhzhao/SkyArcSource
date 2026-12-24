#!/bin/bash
set -euo pipefail
base="$D/stock/fleetfix"
mkdir -p "$base"
export WORKTREE="$base/first"
test ! -e "$WORKTREE"
cp -cR "$D/phone217/src217" "$WORKTREE"
python3 -B "$K/FleetFix/patch.py" "$WORKTREE"
cd "$WORKTREE"
for mode in orig native;do
  log="$base/$mode.log"
  bash "$D/phone217/test.sh" "$mode" > "$log" 2>&1 || { tail -18 "$log"; exit 1; }
  grep 'test result:' "$log"
done
