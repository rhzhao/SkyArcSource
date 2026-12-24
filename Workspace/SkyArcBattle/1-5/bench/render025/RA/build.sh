#!/bin/bash
# render025 RA · 私有构建：Rust-GPU → SPIR-V → SPIRV-Cross MSL（macos/ios）。不做 Metal 编译（GPU 由主线程负责）。
# 复用 render013 锁定的 rustup 工具链与 SPIRV-Cross 二进制（只读）；CARGO_HOME/target/TMPDIR 全在 jobs/RA。
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
L=/Volumes/SkyArcStorage/Library/render013
J=/Volumes/SkyArcStorage/Diagnostics/Materials211/jobs/RA
[ -d "$L" ] && [ -d "$J" ] || { echo "SkyArcStorage not mounted" >&2; exit 1; }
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
CRATE=$HERE/kovik-p; OUT=${1:-$J/out/$(date -u +%Y%m%dT%H%M%SZ)}
mkdir -p "$OUT" "$TMPDIR"; LOG=$OUT/build.log; : > "$LOG"
( cd "$J/tools/builder" && cargo run -q --release --locked --offline -- "$CRATE" "$OUT" ) >>"$LOG" 2>&1 \
  || { grep -v rustc-check-cfg "$LOG" | tail -40; echo "FAIL rust-gpu (log $LOG)"; exit 1; }
SPV=$OUT/kovik_p.spv
"$SPIRV_CROSS" "$SPV" --reflect > "$OUT/kovik_p.reflect.json"
for P in macos ios; do
  IOS=""; [ $P = ios ] && IOS=--msl-ios
  "$SPIRV_CROSS" "$SPV" --msl --msl-version 30000 $IOS --entry kovik_probe --stage comp \
      --msl-decoration-binding --output "$OUT/kovik_probe.$P.metal" 2>>"$LOG"
done
{
  echo "date_utc=$(date -u +%FT%TZ)"
  echo "crate=$CRATE"
  echo "rustc=$(rustc -V)"
  echo "spirv_builder=0.9.0 (copied render013 builder/Cargo.lock, sha256 $(shasum -a 256 $J/tools/builder/Cargo.lock | cut -c1-64))"
  echo "spirv_cross=vulkan-sdk-1.4.370.0 bin_sha256=$(shasum -a 256 "$SPIRV_CROSS" | cut -d' ' -f1)"
  echo "msl_version=30000 metal_compile=none (GPU/Metal compile owned by main thread)"
} > "$OUT/provenance.txt"
(cd "$OUT" && shasum -a 256 kovik_p.spv kovik_probe.*.metal > SHA256SUMS)
echo "OUT $OUT"
