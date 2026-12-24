set -e
export TMPDIR=$D/tmp
. tools/rust-env.sh
python3 "$D/bin207.py" iPhoneOS > "$D/ios207check.log"
app="$D/build207/iPhoneOS/SkyArc Apple.app"
digest=$(shasum -a 256 "$app/SkyArcApple"|cut -d' ' -f1)
python3 -B platform/Apple/install-duo.py --install-only --native-app "$app" --native-sha256 "$digest" >"$D/phone207/install.log" 2>&1 || { tail -18 "$D/phone207/install.log"; exit 1; }
cat "$D/phone207/install.log"
python3 -B -c 'import runpy; h=runpy.run_path("platform/Apple/install-duo.py"); n=h["device_build"](h["duo"]()[0]);print(n); assert str(n)=="207"' > "$D/phone207/readback"
cat "$D/phone207/readback"
