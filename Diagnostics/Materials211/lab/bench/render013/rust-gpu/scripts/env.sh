# Source me. Isolated render013 Rust-GPU toolchain; touches no global or project-main Rust settings.
export SKYARC_STORAGE=/Volumes/SkyArcStorage
if [ ! -d "$SKYARC_STORAGE/Library" ]; then echo "SkyArcStorage not mounted: run ./SkyArc-Mount.command" >&2; return 1 2>/dev/null || exit 1; fi
export RGPU_LIB=$SKYARC_STORAGE/Library/render013
export RGPU_TMP=$SKYARC_STORAGE/Temp/render013/tool
export RGPU_DIAG=${RGPU_DIAG:-$SKYARC_STORAGE/Diagnostics/0.10.13/render013/tool}
export RUSTUP_HOME=$RGPU_LIB/rustup
export CARGO_HOME=$RGPU_LIB/cargo
export RUSTUP_TOOLCHAIN=nightly-2023-05-27
export CARGO_TARGET_DIR=$RGPU_LIB/target
export TMPDIR=$RGPU_TMP
export SPIRV_CROSS=$RGPU_LIB/spirv-cross/bin/spirv-cross
export PATH=$CARGO_HOME/bin:$PATH
mkdir -p "$RGPU_TMP" "$RGPU_DIAG"
