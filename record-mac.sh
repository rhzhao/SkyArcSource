#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
app=./SkyArc.app/Contents/MacOS/sky-arc
[ -x "$app" ] || ./build-mac.sh
mkdir -p .local
dir=$(mktemp -d "$PWD/.local/movie.XXXXXXXX")
xcrun swiftc -O -module-cache-path "$PWD/.local/swift-cache" graphics/tools/Movie.swift -o "$dir/movie"
if [ "${1:-}" = "--deck" ]; then
    "$app" --video - 1920 --deck | "$dir/movie" "$dir/260-Arc07.mp4" 1920
    echo "$dir/260-Arc07.mp4"
else
    "$app" --video - 1920 --showcase --quality | "$dir/movie" "$dir/271-Arc07.mp4" 1920
    echo "$dir/271-Arc07.mp4"
fi
