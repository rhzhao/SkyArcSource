#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
[[ "$PWD" == "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1" ]] || exit 1
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
name="${1:?choose a fresh subdirectory}"
python3 -B run.py "$name"
python3 -B summarize.py "$name"
python3 -B inspect_owners.py "$name" > "$name/owner_checks.log"
cat "$name/owner_checks.log"
(cd "$name"
 shasum -a 256 -c inputs.sha256 >/dev/null
 shasum -a 256 -c outputs.sha256 >/dev/null
 shasum -a 256 -c tables.sha256 >/dev/null
 shasum -a 256 -c ../data/outputs.sha256 >/dev/null
 shasum -a 256 -c ../data/tables.sha256 >/dev/null
 cmp ../data/region_owners.csv region_owners.csv
 cmp ../data/owner_checks.log owner_checks.log
 cmp ../data/inputs.sha256 inputs.sha256)
echo "PASS byte-for-byte repeat of payloads, owner maps, receipts and summary tables against data."
