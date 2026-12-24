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
    manifest=graphics/Cargo.toml
    cargo fmt --manifest-path "$manifest" -- --check
    cargo clippy --manifest-path "$manifest" --release --locked --all-targets -- -D warnings
    cargo test --manifest-path "$manifest" --release --locked
    cargo build --manifest-path "$manifest" --release --locked
    solver="$CARGO_TARGET_DIR/release/sky-replay"
    app="$CARGO_TARGET_DIR/release/sky-arc"
fi
mkdir -p .local
out=$(mktemp -d "$PWD/.local/gpu.XXXXXXXX")
echo "本轮结果保存在 $out"
python3 tools/handling.py "$solver" "$out/handling.csv"
if [ "$blender" -eq 1 ]; then
    mkdir -p "$out/graphics/tools"
    cp graphics/tools/airframe.py "$out/graphics/tools/"
    blender --background graphics/Arc07.blend --python-exit-code 1 --python "$out/graphics/tools/airframe.py" -- --export
    for asset in arc09.mesh arc09.json; do
        cmp "graphics/assets/$asset" "$out/graphics/assets/$asset"
    done
    echo 'Blender 再导出与内置模型逐字节相同。'
fi
if [ "$window" -eq 1 ]; then
    "$app" --smoke > "$out/window.txt"
    cat "$out/window.txt"
    "$app" --soak "$out"
    cmp out/00-skimming.bin "$out/00-skimming.bin"
    echo '30 秒窗口内的 3,600 步与离线物理逐字节相同。'
fi
"$app" --shots "$out" 1920 --check --bench
"$app" --shots "$out" 1680 --web
echo "原生自测通过。详细记录在 $out"
