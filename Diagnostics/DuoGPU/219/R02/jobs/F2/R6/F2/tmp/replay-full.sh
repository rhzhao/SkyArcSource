set -eu
export PYTHONPATH="$D/jobs/MSL/R5/M1"
python3 -B verify.py --baseline "$D/baseline" >tmp/complete.json
cmp tmp/complete.json evidence.json
python3 -B receipts.py >tmp/full-receipts.log
cmp tmp/full-receipts.log evidence/receipts.log
python3 -B paths.py >tmp/full-paths.csv
cmp tmp/full-paths.csv evidence/paths.csv
python3 -B shadow_audit.py >tmp/full-shadow.csv
cmp tmp/full-shadow.csv evidence/shadow.csv
echo 'PASS complete R6 verify, receipts, paths, shadow' >evidence/replay.log
