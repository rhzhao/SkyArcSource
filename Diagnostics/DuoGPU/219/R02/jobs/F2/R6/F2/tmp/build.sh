set -eu
cd "$J"
M="$D/jobs/MSL/R5/M1"
for v in entry fog probe strict power;do
extra=""
case "$v" in
probe) p=patch; sub=.;;
strict) p=strict_patch; sub=strict;;
power) p=pow_patch; sub=power;;
entry|fog) p=$v"_patch"; sub=$v; extra=--night-a1;;
esac
for mode in split on; do
log=evidence/m1-$v-$mode
python3 -B "$M/apply219.py" "$J/$p.py" "$mode" "$A" "$J/generated/$sub/$mode" --package $extra --json "$log.json" >"$log.log" 2>&1 || { head -6 "$log.log"; grep -m 4 FAIL "$log.log"; continue; }
python3 -B "$M/msl219.py" check "$A" "generated/$sub/$mode" "$mode" --package $extra --frozen "$log.json" --json "$log.receipt.json" >"$log.check" 2>&1 || { head -6 "$log.check"; continue; }
echo "$v $mode"; grep '合计' "$log.check"
done
done
