set -eu
cd "$J"
for v in probe strict power entry;do 
sub=$v; if [ "$v" = probe ]; then sub=.; fi
for mode in split on; do
log=evidence/m1-$v-$mode
python3 -B "$D/jobs/MSL/R3/M1/msl219.py" check "$A" "generated/$sub/$mode" "$mode" --package --frozen "$log.json" >"$log.check" 2>&1 || { grep -m 3 'FAIL' "$log.check"; continue; }
grep '合计' "$log.check" || true
done
done
