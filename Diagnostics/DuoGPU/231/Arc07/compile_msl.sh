#!/bin/bash
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp"
dest="$PWD/logs/air231"; mkdir -p "$dest"
root="$PWD/work/f231/graphics/src/apple"
xcrun --sdk iphoneos metal --version; xcrun --sdk iphoneos --show-sdk-version
for f in "$root"/diag231/*.metal "$root"/bench219/F/{daylight,clear_dusk}.metal;do
 base=$(basename "$f" .metal)
 shasum -a 256 "$f"
 xcrun --sdk iphoneos metal -target air64-apple-ios17.0 -std=metal3.1 -O2 -c "$f" -o "$dest/$base.air" >"$dest/$base.log" 2>&1 || { tail -14 "$dest/$base.log";exit 1; }
 xcrun --sdk iphoneos metallib "$dest/$base.air" -o "$dest/$base.metallib"
 shasum -a 256 "$dest/$base.metallib"
done
