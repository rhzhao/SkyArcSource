set -e
source tools/rust-env.sh
python3 .local/r143/smoke.py
tmp=$(cat .local/r143/tmp)
ditto SkyArc.app "$tmp/Editor.app"
exe="$tmp/Editor.app/Contents/MacOS/SkyArcMenu"
xcrun --sdk macosx swiftc -sdk "$(xcrun --sdk macosx --show-sdk-path)" -parse-as-library -target arm64-apple-macos13.0 -g .local/r143/Smoke.swift platform/Apple/FlightLab/Studio.swift "$CARGO_TARGET_DIR/release/libsky_arc.a" -framework ApplicationServices -framework CoreVideo -framework Carbon -framework Metal -framework QuartzCore -liconv -Xlinker -dead_strip -o "$exe"
xattr -cr "$tmp/Editor.app"
codesign --force --sign - --timestamp=none "$tmp/Editor.app"
"$exe" --studio-editor --test
