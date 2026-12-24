set -e
export TMPDIR=$D/tmp
. tools/rust-env.sh
python3 "$D/bin208.py" iPhoneOS > "$D/ios208check.log"
app="$D/build208/iPhoneOS/SkyArc Apple.app"
digest=$(shasum -a 256 "$app/SkyArcApple"|cut -d' ' -f1)
python3 -B platform/Apple/install-duo.py --install-only --native-app "$app" --native-sha256 "$digest" >"$D/phone208/install.log" 2>&1 || { tail -18 "$D/phone208/install.log"; exit 1; }
cat "$D/phone208/install.log"
python3 -B -c 'import runpy; h=runpy.run_path("platform/Apple/install-duo.py"); n=h["device_build"](h["duo"]()[0]);print(n); assert str(n)=="208"' > "$D/phone208/readback"
cat "$D/phone208/readback"
