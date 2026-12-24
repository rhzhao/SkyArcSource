#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" evidence
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02
M=$D/jobs/MSL/R4/M1
A=$D/baseline/A1
for branch in main zero lifetime profile rough; do
dir="$PWD"; flags=(); modes=(split on)
if [[ $branch != main ]]; then dir="$PWD/$branch"; fi
if [[ $branch = profile ]]; then flags=(--allow-bind 'function_constant(0)'); modes=(on); fi
for mode in $modes; do dest="$dir/libraries/$mode"; if [[ $branch = profile ]]; then dest="$dir/libraries"; fi
log="evidence/$branch"_"$mode"
[[ ! -e "$dest" && ! -e "$log.json" ]] || { echo "Output exists: $dest"; exit 1; }
python3 -B "$M/apply219.py" "$dir/patch.py" "$mode" "$A" "$dest" $flags --night-a1 --json "$log.json" > "$log.log" || { grep FAIL "$log.log"; exit 1; }
echo "$branch $mode"; grep '合计' "$log.log";done;done
