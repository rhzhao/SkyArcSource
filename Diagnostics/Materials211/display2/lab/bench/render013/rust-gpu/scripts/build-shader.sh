#!/bin/bash
# Rust-GPU shader crate -> SPIR-V -> MSL (SPIRV-Cross, per entry point) -> Metal compile check.
# Usage: build-shader.sh <shader-crate-dir> [out-dir]   (out-dir default: $RGPU_DIAG/<crate>/<UTC stamp>)
# Env:   MSL_VERSION (30000 = MSL 3.0)  PLATFORMS ("macos ios")
#        METAL_COMPILE auto|offline|runtime  (auto: offline xcrun metal if Xcode MetalToolchain is
#        installed, else runtime newLibraryWithSource via msl-check = production path, compile only)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/env.sh"
CRATE=$(cd "$1" && pwd); NAME=$(basename "$CRATE"); MOD=${NAME//-/_}
OUT=${2:-$RGPU_DIAG/$NAME/$(date -u +%Y%m%dT%H%M%SZ)}
MSL_VERSION=${MSL_VERSION:-30000}; PLATFORMS=${PLATFORMS:-"macos ios"}; METAL_COMPILE=${METAL_COMPILE:-auto}
if [ "$METAL_COMPILE" = auto ]; then
  if xcodebuild -showComponent MetalToolchain 2>/dev/null | grep -q 'Status: installed'; then METAL_COMPILE=offline; else METAL_COMPILE=runtime; fi
fi
mkdir -p "$OUT"; LOG=$OUT/build.log; : > "$LOG"
# cargo run sets the dylib search path rustc_codegen_spirv + rustc_driver need.
BUILDER() { ( cd "$HERE/../builder" && cargo run -q --release --locked -- "$@" ); }
MSLCHECK=$RGPU_LIB/target-stable/release/skyarc-msl-check
if [ "$METAL_COMPILE" = runtime ] && [ ! -x "$MSLCHECK" ]; then
  ( cd "$HERE/../msl-check" && RUSTUP_TOOLCHAIN=stable CARGO_TARGET_DIR=$RGPU_LIB/target-stable cargo build -q --release --locked ) >>"$LOG" 2>&1
fi

echo "== rust-gpu $CRATE"
BUILDER "$CRATE" "$OUT" >>"$LOG" 2>&1 || { grep -v rustc-check-cfg "$LOG" | tail -40; echo "FAIL rust-gpu (log: $LOG)"; exit 1; }
grep -E '^(SPV|ENTRY)' "$LOG" > "$OUT/entries.txt"
SPV=$OUT/$MOD.spv
"$SPIRV_CROSS" "$SPV" --reflect > "$OUT/$MOD.reflect.json"
stage_of() { python3 -I -c 'import json,sys
for e in json.load(open(sys.argv[1]))["entryPoints"]:
    if e["name"]==sys.argv[2]: print(e["mode"]); break' "$OUT/$MOD.reflect.json" "$1"; }

echo "== spirv-cross -> MSL, metal compile ($METAL_COMPILE)"
CHECKS=()
for EP in $(awk '/^ENTRY/{print $2}' "$OUT/entries.txt"); do
  STAGE=$(stage_of "$EP")
  for P in $PLATFORMS; do
    case $P in macos) SDK=macosx; IOS="";; ios) SDK=iphoneos; IOS="--msl-ios";; esac
    MSL=$OUT/$P/$EP.metal; mkdir -p "$OUT/$P"
    "$SPIRV_CROSS" "$SPV" --msl --msl-version "$MSL_VERSION" $IOS --entry "$EP" --stage "$STAGE" \
        --msl-decoration-binding --output "$MSL" 2>>"$LOG" \
      || { echo "FAIL spirv-cross $P $EP"; exit 1; }
    # SPIRV-Cross only renames an entry literally called `main` (-> main0).
    FN=$EP; [ "$EP" = main ] && FN=main0
    echo "MSL $P $STAGE $EP -> $FN"
    if [ "$METAL_COMPILE" = offline ]; then
      xcrun -sdk $SDK metal -std=metal3.0 -c "$MSL" -o "$OUT/$P/$EP.air" 2>>"$LOG" || { echo "FAIL metal $P $EP"; exit 1; }
    else
      CHECKS+=("$MSL" "$FN")
    fi
  done
done
if [ "$METAL_COMPILE" = offline ]; then
  for P in $PLATFORMS; do case $P in macos) SDK=macosx;; ios) SDK=iphoneos;; esac
    xcrun -sdk $SDK metallib "$OUT/$P"/*.air -o "$OUT/$P/$MOD.metallib" 2>>"$LOG"; done
else
  "$MSLCHECK" "${CHECKS[@]}" | tee "$OUT/msl-check.txt"
fi
{
  echo "date_utc=$(date -u +%FT%TZ)"
  echo "crate=$CRATE"
  echo "rustc=$(rustc -V)"
  echo "spirv_builder=0.9.0 (builder/Cargo.lock)"
  echo "spirv_cross=$(git -C "$RGPU_LIB/spirv-cross/src" describe --tags --always 2>/dev/null) bin_sha256=$(shasum -a 256 "$SPIRV_CROSS" | cut -d' ' -f1)"
  echo "metal_compile=$METAL_COMPILE msl_version=$MSL_VERSION xcode=$(xcodebuild -version | tr '\n' ' ')"
  [ "$METAL_COMPILE" = runtime ] && echo "note=ios MSL compiled by macOS runtime compiler (proxy, not iOS compiler)"
} > "$OUT/provenance.txt"
(cd "$OUT" && find . -type f \( -name '*.spv' -o -name '*.metal' -o -name '*.metallib' \) | sort | xargs shasum -a 256 > SHA256SUMS)
echo "OUT $OUT"
