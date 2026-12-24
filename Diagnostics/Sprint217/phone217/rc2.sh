set -eu
P="$D/phone217"
export WORKTREE="$P/src217"
bash "$P/test.sh" native > "$P/native-3.log" 2>&1
for t in mac ios sim; do
 bash "$P/build.sh" "$t" > "$P/$t-3.log" 2>&1
 echo "$t built" 
done
python3 -B "$P/check-package.py" MacOSX iPhoneOS iPhoneSimulator > "$P/packages-3.log"
python3 -B "$P/mac.py" tour:1:t2 nora-photos:1:p2 nora-stages:1:s2 nora:1:r2 > "$P/mac-3.log" 2>&1
touch "$P/sim-tour.out" "$P/sim-tour.err"
bash "$P/simcheck.sh" > "$P/simcheck.log" 2>&1
