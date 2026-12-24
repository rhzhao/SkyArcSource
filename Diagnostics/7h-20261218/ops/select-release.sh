#!/bin/bash
set -euo pipefail
R="$SSD/Applications/SkyArc-Apple/Build192"
V="$Y/ship5"
P="$Y/ship"
AUTH="$H/ops/approve-release.sha256"
test -f "$H/cache/metal6/rays.csv"
test -f "$H/results/cache-base/timing/gate/screen.csv"
test -f "$H/release/Build192-stage-tour.log"
grep -q 'Apple tour complete' "$H/release/Build192-stage-tour.log"
test "$(date +%s)" -lt 1797607320
test -d "$R-stage"
test ! -e "$P/orig192"
test ! -e "$P/previous192.txt"
test ! -e "$H/ops/recovered192"
shasum -a256 -c "$AUTH"
python3 "$H/ops/recheck-ship.py" >"$H/release/check-before-select.log"
python3 "$B/package.py" "$R-stage" 192 "$V/variants" >"$H/release/recheck5.txt"
cmp "$Y/stage-check.txt" "$H/release/recheck5.txt"
python3 "$B/package.py" "$R" 192 "$P/variants" >"$P/previous192.txt"
cmp "$P/previous192.txt" "$Y/release-check.txt"
cp "$AUTH" "$P/previous192-approval"
function restore_previous_release() {
 if [[ -e "$P/orig192" ]];then
   if [[ -d "$R" ]] && [[ ! -e "$R-stage" ]];then mv "$R" "$R-stage";fi
   mv "$P/orig192" "$R"
   cp "$P/previous192.txt" "$Y/release-check.txt"
   cp "$P/previous192-approval" "$AUTH"
 fi
}
trap restore_previous_release ERR
mv "$R" "$P/orig192"
mv "$R-stage" "$R"
python3 "$B/package.py" "$R" 192 "$V/variants" >"$V/final.txt"
sed 's|/Build192-stage/|/Build192/|' "$Y/stage-check.txt" |cmp - "$V/final.txt"
cp "$V/final.txt" "$Y/release-check.txt"
shasum -a256 "$Y/release-check.txt" >"$AUTH.new"
mv "$AUTH.new" "$AUTH"
shasum -a256 -c "$AUTH"
trap - ERR
cat "$Y/release-check.txt"
deliver="$SSD/Deliveries/0.10.20"
mkdir -p "$deliver"
zip="$deliver/SkyArc-A1-0.10.20-b192-Mac.zip"
test ! -e "$zip"
ditto --keepParent -ck "$R/MacOSX/SkyArc Apple.app" "$zip"
unzip -tq "$zip"
unzip -p "$zip" 'SkyArc Apple.app/Contents/MacOS/SkyArcApple'|shasum -a 256|cut -d' ' -f1 |cmp - <(awk '$2=="MacOSX"{print $3}' "$V/final.txt")
shasum -a256 "$zip" > "$deliver/SHA256SUMS"
