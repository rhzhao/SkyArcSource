#!/bin/sh
set -eu
cd "$(dirname "$0")"
bundle=0
window=0
blender=0
browser=""
for arg in "$@"; do
    case "$arg" in
        --bundle) bundle=1 ;;
        --window) window=1 ;;
        --blender) blender=1 ;;
        --browser) browser=--browser ;;
        *) echo 'usage: ./verify-native.sh [--bundle] [--window] [--blender] [--browser]' >&2; exit 2 ;;
    esac
done
if [ "$bundle" -eq 1 ]; then
    codesign --verify --deep ./SkyArc.app
    # File providers stamp FinderInfo on the enclosing bundle. Check the
    # on-disk signature above and the unadorned package in strict mode.
    python3 - <<'PY'
import shutil, subprocess, tempfile
with tempfile.TemporaryDirectory(prefix="skyarc-verify-") as root:
    app = shutil.copytree("SkyArc.app",root+"/SkyArc.app",symlinks=True,copy_function=shutil.copy)
    subprocess.run(["codesign","--verify","--deep","--strict",app],check=True)
PY
    ./run.sh
    if [ -n "$browser" ]; then
        node tools/reference.mjs --chrome
        node tools/check-dashboard.mjs
    fi
    solver=./bin/sky-replay-macos-arm64
    app=./SkyArc.app/Contents/MacOS/sky-arc
else
    . ./tools/rust-env.sh
    ./verify.sh "$browser"
    cargo build --release --locked -p sky-arc
    solver="$CARGO_TARGET_DIR/release/sky-replay"
    app="$CARGO_TARGET_DIR/release/sky-arc"
fi
mkdir -p .local
out=$(mktemp -d "$PWD/.local/gpu.XXXXXXXX")
echo "本轮结果保存在 $out"
python3 tools/handling.py "$solver" "$out/legacy-handling.csv"
if [ "$bundle" -ne 1 ]; then cargo run --example flight_audit --locked --release -- "$out/flight.csv"; fi
if [ "$blender" -eq 1 ]; then
    mkdir -p "$out/graphics/tools" "$out/graphics/assets"
    cp graphics/tools/airframe.py graphics/tools/levels.py graphics/tools/cabin.py graphics/tools/exterior.py "$out/graphics/tools/"
    blender --background graphics/Arc07.blend --python-exit-code 1 --python "$out/graphics/tools/airframe.py" -- --export
    blender --background graphics/Arc07.blend --python-exit-code 1 --python "$out/graphics/tools/levels.py"
    blender --background graphics/Arc07-Cockpit.blend --python-exit-code 1 --python "$out/graphics/tools/cabin.py" -- --export
    blender --background graphics/Arc07.blend --python-exit-code 1 --python "$out/graphics/tools/exterior.py" -- --export
    for pair in Airport:apron Grove:grove Marina:marina SkyArcFleet:fleet; do
        script=${pair#*:}.py
        cp "graphics/tools/$script" "$out/graphics/tools/"
        blender --background "graphics/${pair%:*}.blend" --python-exit-code 1 --python "$out/graphics/tools/$script" -- --export
    done
    for asset in outfit.mesh arc09.mesh arc09.json arc09-lod1.mesh arc09-lod1.json arc09-lod2.mesh arc09-lod2.json cabin.mesh \
                 apron.bin grove.rgba8 marina.mesh marina.json fleet-liner.mesh fleet-rescue.mesh fleet-wing.mesh fleet.json; do
        cmp "graphics/assets/$asset" "$out/graphics/assets/$asset"
    done
    echo 'Blender 再导出与内置模型逐字节相同。'
fi
if [ "$window" -eq 1 ]; then
    "$app" --smoke > "$out/window.txt" 2>&1
    cat "$out/window.txt"
    "$app" --soak "$out" >"$out/live.txt" 2>&1
    cat "$out/live.txt"
    cmp out/00-skimming.bin "$out/00-skimming.bin"
    echo '30 秒窗口内的 3,600 步与离线物理逐字节相同。'
fi
"$app" --shots "$out" 1920 --check --bench --tour
"$app" --shots "$out" 1920 --gallery --quality
if [ -n "$browser" ]; then
    node tools/compare-mist.mjs "$out/mist.csv" >"$out/web-mist.json"
    cat "$out/web-mist.json"
fi
echo "原生自测通过。详细记录在 $out"
