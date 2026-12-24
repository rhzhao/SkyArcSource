#!/bin/bash
# Run manually only for an active authorized session.
set -euo pipefail
[[ "${AUTHORIZED_UPDATE:-}" == "yes" ]] || exit 2
case "$1" in
186|187) root="$E";;
188) root="$R";;
*) exit 2;;
esac
app="$root/Build$1/iPhoneOS/SkyArc Apple.app"
bin="$app/SkyArcApple"
[[ "$(/usr/libexec/PlistBuddy -c 'Print CFBundleVersion' "$app/Info.plist")" == "$1" ]]
python3 - "$bin" "$1" "$O/A.metal" <<'PY'
import sys,runpy
from pathlib import Path
data=Path(sys.argv[1]).read_bytes()
assert Path(sys.argv[3]).read_bytes() in data
assert (b'--traverse' in data) == (sys.argv[2] in ['186','187'])
m=runpy.run_path('platform/Apple/install-duo.py')
assert m['device_build'](m['duo']()[0])==str(int(sys.argv[2])-1)
PY
python3 platform/Apple/install-duo.py --install-only --native-app "$app" --native-sha256 "$(shasum -a 256 "$bin"|cut -c1-64)" > "$P/install$1.log" 2>&1 || { tail -10 "$P/install$1.log"; exit 1; }
tail -4 "$P/install$1.log"
