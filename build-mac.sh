#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./tools/rust-env.sh
cargo build --release --locked -p sky-arc -p sky-replay
mkdir -p bin
cp "$CARGO_TARGET_DIR/release/sky-replay" bin/sky-replay-macos-arm64
plutil -lint graphics/Info.plist
# A file provider can immediately add a FinderInfo attribute to .app folders.
# Construct and strictly validate in the platform's build scratch directory.
python3 - "$CARGO_TARGET_DIR/release/sky-arc" <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil, subprocess, sys
with TemporaryDirectory(prefix="skyarc-") as build:
    app = Path(build)/'SkyArc.app'
    exe = app/'Contents/MacOS'
    exe.mkdir(parents=True)
    shutil.copyfile('graphics/Info.plist',app/'Contents/Info.plist')
    shutil.copyfile(sys.argv[1],exe/'sky-arc')
    (exe/'sky-arc').chmod(0o755)
    subprocess.run(['codesign','--force','--sign','-','--timestamp=none',app],check=True)
    subprocess.run(['codesign','--verify','--deep','--strict','--verbose',app],check=True)
    shutil.copytree(app,'SkyArc.app',copy_function=shutil.copy,dirs_exist_ok=True)
PY
codesign --verify --deep --verbose ./SkyArc.app
echo "打开 $PWD/SkyArc.app 即可开始飞行。"
