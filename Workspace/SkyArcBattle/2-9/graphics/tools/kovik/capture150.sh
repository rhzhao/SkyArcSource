#!/bin/bash
# Run on a Mac with Metal, after comparator150.py and revision150.py.
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=/tmp/r150
out=${1:-"$HOME/Downloads/SkyArc-150"}
unset ATLAS_SURVEY ATLAS_SHOTS ATLAS_DISTRICTS ATLAS_REFERENCE ATLAS_CLAY ATLAS_SUNSET ATLAS_NIGHT
for file in views.txt README.md pairs.csv 127.z 150.z; do
    test -s "$root/reference/$file" || { echo "Missing $root/reference/$file" >&2; exit 1; }
done

# Isolate all environment switches between sets, including both comparison baselines.
shoot_set() (
    export ATLAS_SHOTS="$root/$1"
    export ATLAS_DISTRICTS="$PWD/graphics/assets/atlas150"
    views=graphics/tools/kovik/review150.txt
    case "$1" in
        prev7) export ATLAS_DISTRICTS="$PWD/graphics/assets/atlas148" ;;
        city) ;;
        claycity) export ATLAS_CLAY=1 ;;
        sun) export ATLAS_SUNSET=1 ;;
        nit) export ATLAS_NIGHT=1 ;;
        stage127|study)
            views="$root/reference/views.txt"
            if [[ "$1" = stage127 ]]; then
                export ATLAS_REFERENCE="$root/reference/127.z"
            else
                export ATLAS_REFERENCE="$root/reference/150.z"
            fi ;;
        *) exit 2 ;;
    esac
    mkdir -p "$ATLAS_SHOTS"
    cp "$views" "$ATLAS_SHOTS/views.txt"
    echo "Rendering $1"
    cargo test --offline --release -p sky-arc --lib -- --ignored --exact atlas::atlas_review --test-threads=1 | tee "$ATLAS_SHOTS/log"
    grep -q 'test atlas::atlas_review ... ok' "$ATLAS_SHOTS/log"
)
for name in prev7 city claycity sun nit stage127 study; do
    shoot_set "$name"
done
python3 graphics/tools/kovik/gallery150.py "$root" "$out"
