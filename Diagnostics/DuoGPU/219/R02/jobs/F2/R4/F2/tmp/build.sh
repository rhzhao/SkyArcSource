set -eu
cd "$J"
for v in probe strict power entry; do
case "$v" in
probe) p=patch; sub=.;;
strict) p=strict_patch; sub=strict;;
power) p=pow_patch; sub=power;;
entry) p=entry_patch; sub=entry;;
esac
for mode in split on; do
log=evidence/m1-$v-$mode
python3 -B "$D/jobs/MSL/R3/M1/apply219.py" "$J/$p.py" "$mode" "$A" "$J/generated/$sub/$mode" --package --json "$log.json" >"$log.log" 2>&1 || { head -5 "$log.log"; continue; }
grep '合计' "$log.log" || true
done
done
