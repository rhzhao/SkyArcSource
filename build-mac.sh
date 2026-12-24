#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./tools/rust-env.sh
cargo build --release --locked -p sky-arc --lib --bin sky-arc
plutil -lint graphics/Info.plist
# A file provider can immediately add a FinderInfo attribute to .app folders.
# Construct and strictly validate in the platform's build scratch directory.
python3 - "$CARGO_TARGET_DIR/release/libsky_arc.a" <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil, subprocess, sys
with TemporaryDirectory(prefix="skyarc-") as build:
    app = Path(build)/'SkyArc.app'
    exe = app/'Contents/MacOS'
    exe.mkdir(parents=True)
    shutil.copyfile('graphics/Info.plist',app/'Contents/Info.plist')
    (app/'Contents/Resources').mkdir()
    for cover in ['Coast.jpg', 'Quad.jpg']:
        shutil.copy(Path('platform/Apple/FlightLab')/cover, app/'Contents/Resources')
    shutil.copy(Path(sys.argv[1]).parent/'sky-arc', exe/'sky-arc')
    subprocess.run(['codesign','--force','--sign','-','--timestamp=none',exe/'sky-arc'],check=True)
    subprocess.run(['xcrun','--sdk','macosx','swiftc','-sdk',subprocess.check_output(['xcrun','--sdk','macosx','--show-sdk-path'],text=True).strip(),'-parse-as-library','-target','arm64-apple-macos13.0','-O',
                    '-import-objc-header','platform/Apple/FlightLab/Game.h',
                    'platform/Apple/FlightLab/MapTrace.swift','platform/Apple/FlightLab/FlightFX.swift',
                    'platform/Apple/FlightLab/Departure.swift','platform/Apple/FlightLab/Atlas.swift', 'platform/Apple/FlightLab/MapNotes.swift',
                    Path(sys.argv[1]),'-framework','ApplicationServices',
                    '-framework','CoreVideo','-framework','Carbon','-framework','Metal','-framework','QuartzCore',
                    '-liconv','-Xlinker','-dead_strip','-o',exe/'SkyArcMenu'],check=True)
    subprocess.run(['codesign','--force','--sign','-','--timestamp=none',app],check=True)
    subprocess.run(['codesign','--verify','--deep','--strict','--verbose',app],check=True)
    with TemporaryDirectory(dir='.',prefix='.atlas-build-') as staging:
        new=Path(staging)/'SkyArc.app'
        shutil.copytree(app,new,copy_function=shutil.copy)
        old=Path('SkyArc.app')
        rollback=Path(staging)/'previous.app'
        if old.exists():old.rename(rollback)
        try:
            new.rename(old)
        except Exception:
            if rollback.exists():rollback.rename(old)
            raise
PY
codesign --verify --deep --verbose ./SkyArc.app
echo "打开 $PWD/SkyArc.app 即可飞行或浏览地图。"
