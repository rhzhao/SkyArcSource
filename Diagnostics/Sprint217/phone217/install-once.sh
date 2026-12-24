set -euo pipefail
P="$D/phone217"
cd "$S"
grep -q 'Apple tour complete' "$P/sim-tour.err"
grep -q 'Mac tour ok' "$P/mac-3.log"
for t in s2 r2 p2; do test -s "$P/mac-$t/metrics.json"; done
for t in p2 s2; do sed -n '269p' "$P/mac-$t/data/nora.csv" |grep -q '^268,02,6.90000,'; done
python3 -B "$P/readback.py"
(cd "$K"; python3 -B -c 'import duo216; duo216.verify()')
app="$P/build/iPhoneOS/SkyArc Apple.app"
hash=$(shasum -a 256 "$app/SkyArcApple" |cut -d' ' -f1)
test "$hash" = "$(awk '/^iPhoneOS /{print $5}' "$P/packages-3.log")"
test ! -e "$P/install.log"
set -C
python3 -Bu platform/Apple/install-duo.py --install-only --native-app "$app" --native-sha256 "$hash" > "$P/install.log" 2>&1
xcrun devicectl device info apps --device "$U" --bundle-id "$B" --json-output "$P/after.json"
python3 -B "$P/readback.py" after
