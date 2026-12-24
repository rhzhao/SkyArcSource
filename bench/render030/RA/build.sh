#!/bin/bash
# render030 RA · 私有离线构建：Rust-GPU → SPIR-V → SPIRV-Cross MSL（macos/ios）。不做 Metal 编译。
# 照 render025/RA/build.sh：只读复用 Library/render013 锁定的 nightly-2023-05-27、Rust-GPU 0.9.0 builder Cargo.lock、
# SPIRV-Cross；CARGO_HOME/target/TMPDIR 均私有于 D/jobs/RA，OFFLINE。须经 locked_build.py（serial.lock 独占）调用。
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
L=/Volumes/SkyArcStorage/Library/render013
J=/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/RA
[ -d "$L" ] && [ -d "$J" ] || { echo "SkyArcStorage not mounted" >&2; exit 1; }
[ "${RA_LOCK_HELD:-}" = 1 ] || { echo "run via locked_build.py" >&2; exit 2; }
export RUSTUP_HOME=$L/rustup CARGO_HOME=$J/cargo RUSTUP_TOOLCHAIN=nightly-2023-05-27
export CARGO_TARGET_DIR=$J/target TMPDIR=$J/tmp CARGO_NET_OFFLINE=true
mkdir -p "$J/tools" "$TMPDIR"
if [ ! -d "$CARGO_HOME" ]; then
    mkdir "$CARGO_HOME"
    cp -cR "$L/cargo/bin" "$L/cargo/registry" "$CARGO_HOME/"
fi
[ -d "$J/tools/builder" ] || cp -cR "$HERE/../../render013/rust-gpu/builder" "$J/tools/"
export PATH=$CARGO_HOME/bin:$PATH
SPIRV_CROSS=$L/spirv-cross/bin/spirv-cross
CRATE=$HERE/fglass; OUT=${1:-$J/out/$(date -u +%Y%m%dT%H%M%SZ)}
mkdir -p "$OUT"; LOG=$OUT/build.log; : > "$LOG"
( cd "$J/tools/builder" && cargo run -q --release --locked --offline -- "$CRATE" "$OUT" ) >>"$LOG" 2>&1 \
  || { grep -v rustc-check-cfg "$LOG" | tail -40; echo "FAIL rust-gpu (log $LOG)"; exit 1; }
SPV=$OUT/fglass.spv
"$SPIRV_CROSS" "$SPV" --reflect > "$OUT/fglass.reflect.json"
for P in macos ios; do
  IOS=""; [ $P = ios ] && IOS=--msl-ios
  "$SPIRV_CROSS" "$SPV" --msl --msl-version 30000 $IOS --entry fglass_probe --stage comp \
      --msl-decoration-binding --output "$OUT/fglass_probe.$P.metal" 2>>"$LOG"
done
{
  echo "date_utc=$(date -u +%FT%TZ)"
  echo "crate=$CRATE"
  echo "rustc=$(rustc -V)"
  echo "spirv_builder=0.9.0 (render013 builder/Cargo.lock sha256 $(shasum -a 256 $J/tools/builder/Cargo.lock | cut -c1-64))"
  echo "spirv_cross bin_sha256=$(shasum -a 256 "$SPIRV_CROSS" | cut -d' ' -f1)"
  echo "msl_version=30000 metal_compile=none"
} > "$OUT/provenance.txt"
(cd "$OUT" && shasum -a 256 fglass.spv fglass_probe.*.metal > SHA256SUMS)
echo "OUT $OUT"
