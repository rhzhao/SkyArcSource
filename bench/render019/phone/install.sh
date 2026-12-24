#!/bin/bash
# No device access without separate, current authorization.
set -euo pipefail
[[ "$#" == 2 && "$2" == --authorized-in-place ]]
case "$1" in
189) path="$X";;
190) path="$SSD/Applications/SkyArc-Apple";;
*) exit 2;;
esac
python3 "$Z/package.py" verify 190
if [[ "$1" == 189 ]]; then python3 "$Z/package.py" verify 189; fi
app="$path/Build$1/iPhoneOS/SkyArc Apple.app"
python3 - "$1" <<'PY'
import runpy,sys
t=runpy.run_path('platform/Apple/install-duo.py')
if int(t['device_build'](t['duo']()[0]))!=int(sys.argv[1])-1:raise SystemExit('Unexpected installed build')
PY
python3 platform/Apple/install-duo.py --install-only --native-app "$app" --native-sha256 "$(shasum -a256 "$app/SkyArcApple" | cut -c1-64)" > "$X/phone/install$1.log" 2>&1 || { tail -4 "$X/phone/install$1.log"; exit 1; }
tail -2 "$X/phone/install$1.log"
