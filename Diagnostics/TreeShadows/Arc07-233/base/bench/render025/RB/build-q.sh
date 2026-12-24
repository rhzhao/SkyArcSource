#!/bin/bash
# render025 · RB 私有构建：q-wave crate -> Rust-GPU SPIR-V -> SPIRV-Cross MSL（macos/ios）。
# 复制自 bench/render013/rust-gpu/scripts/build-shader.sh 并改为：
#   · 只读调用已编译的 render013 builder 二进制（不 cargo run，不碰共享 target）；
#   · CARGO_TARGET_DIR / TMPDIR / 产物全部放 Diagnostics/Materials211/jobs/RB；
#   · 去掉 Metal 编译检查（禁止 GPU/设备；Metal 编译由主线程负责）。
# SPIRV-Cross 参数与 render013 完全相同（机械回译算法不改）。
set -euo pipefail
SK=/Volumes/SkyArcStorage
[ -d "$SK/Library" ] || { echo "SkyArcStorage not mounted" >&2; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
L=$SK/Library/render013; J=$SK/Diagnostics/Materials211/jobs/RB
mkdir -p "$J"
if [ ! -d "$J/cargo" ]; then
    mkdir "$J/cargo"
    cp -cR "$L/cargo/bin" "$L/cargo/registry" "$J/cargo/"
fi
export CARGO_NET_OFFLINE=true
export RUSTUP_HOME=$L/rustup CARGO_HOME=$J/cargo RUSTUP_TOOLCHAIN=nightly-2023-05-27
export CARGO_TARGET_DIR=$J/target TMPDIR=$J/tmp PATH=$J/cargo/bin:$PATH
SPIRV_CROSS=$L/spirv-cross/bin/spirv-cross; BUILDER=$L/target/release/skyarc-rgpu-builder
SYSROOT=$(rustc --print sysroot)
export DYLD_FALLBACK_LIBRARY_PATH=$L/target/release:$L/target/release/deps:$SYSROOT/lib
OUT=${1:-$J/build/$(date -u +%Y%m%dT%H%M%SZ)}; mkdir -p "$OUT" "$TMPDIR"; LOG=$OUT/build.log
"$BUILDER" "$HERE/q-wave" "$OUT" >"$LOG" 2>&1 || { tail -40 "$LOG"; echo FAIL rust-gpu; exit 1; }
grep -E '^(SPV|ENTRY)' "$LOG" > "$OUT/entries.txt"
SPV=$OUT/q_wave.spv
"$SPIRV_CROSS" "$SPV" --reflect > "$OUT/q_wave.reflect.json"
for P in macos ios; do
  IOS=""; [ $P = ios ] && IOS="--msl-ios"; mkdir -p "$OUT/$P"
  "$SPIRV_CROSS" "$SPV" --msl --msl-version 30000 $IOS --entry q_probe --stage comp \
      --msl-decoration-binding --output "$OUT/$P/q_probe.metal" 2>>"$LOG"
done
{ echo "date_utc=$(date -u +%FT%TZ)"; echo "crate=$HERE/q-wave"; echo "rustc=$(rustc -V)"
  echo "spirv_builder=0.9.0 builder_sha256=$(shasum -a 256 "$BUILDER"|cut -d' ' -f1)"
  echo "spirv_cross=vulkan-sdk-1.4.370.0 bin_sha256=$(shasum -a 256 "$SPIRV_CROSS"|cut -d' ' -f1)"
  echo "msl_version=30000 args=--msl --msl-version 30000 [--msl-ios] --entry q_probe --stage comp --msl-decoration-binding"
  echo "metal_compile=none (main thread)"; } > "$OUT/provenance.txt"
(cd "$OUT" && find . -type f \( -name '*.spv' -o -name '*.metal' \) | sort | xargs shasum -a 256 > SHA256SUMS)
echo "OUT $OUT"
