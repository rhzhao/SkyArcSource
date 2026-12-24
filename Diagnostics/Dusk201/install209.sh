set -e
export TMPDIR=$D/tmp
. tools/rust-env.sh
python3 "$D/bin209.py" iPhoneOS > "$D/ios209check.log"
app="$D/build209/iPhoneOS/SkyArc Apple.app"
digest=$(shasum -a 256 "$app/SkyArcApple"|cut -d' ' -f1)
python3 -B platform/Apple/install-duo.py --install-only --native-app "$app" --native-sha256 "$digest" >"$D/phone209/install.log" 2>&1 || { tail -18 "$D/phone209/install.log"; exit 1; }
cat "$D/phone209/install.log"
python3 -B -c 'import runpy; h=runpy.run_path("platform/Apple/install-duo.py"); n=h["device_build"](h["duo"]()[0]);print(n); assert str(n)=="209"' > "$D/phone209/readback"
cat "$D/phone209/readback"
