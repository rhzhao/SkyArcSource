#!/bin/bash
# A-stage near-water candidate audit (CPU only, frozen Build 188 sources).
# Run from the SkyArcEngine repository root:
#   bench/render019/terrain/audit.sh [--tests] [run-name]
# Copies the needed sources into an isolated directory under
#   /Volumes/SkyArcStorage/Diagnostics/0.10.19/metal/terrain/<run-name>/
# and builds and runs there with its own CARGO_TARGET_DIR and TMPDIR.
# Never touches GPU, devices or the working tree. Does not eject any volume.
set -eu

TESTS=0
if [ "${1:-}" = "--tests" ]; then TESTS=1; shift; fi
RUN="${1:-a-$(date +%Y%m%d-%H%M%S)}"

[ -f Cargo.toml ] && [ -d crates/sky-world ] && [ -f bench/render019/terrain/audit/src/main.rs ] || {
    echo "Run from the SkyArcEngine repository root." >&2; exit 1; }
mount | grep -q ' on /Volumes/SkyArcStorage ' || {
    echo "/Volumes/SkyArcStorage is not mounted. Run ./SkyArc-Mount.command from the workspace root first." >&2; exit 1; }

ROOT=/Volumes/SkyArcStorage/Diagnostics/0.10.19/metal/terrain
FREEZE=/Volumes/SkyArcStorage/Diagnostics/0.10.17/endurance/188.sha256
[[ "$RUN" =~ ^[[:alnum:]][[:alnum:]_.-]*$ ]] || { echo "Invalid run name" >&2; exit 2; }
ISO="$ROOT/$RUN"
[ -e "$ISO" ] && { echo "$ISO already exists; choose another run name." >&2; exit 1; }
mkdir -p "$ISO/src" "$ISO/tmp" "$ISO/target" "$ISO/out"
export TMPDIR="$ISO/tmp" CARGO_TARGET_DIR="$ISO/target"
LOG="$ISO/out/run.log"
exec > >(tee -a "$LOG") 2>&1
echo "run=$RUN start=$(date -u +%FT%TZ) repo=$(pwd)"

# 1 · Files: the sky-world crate, everything it include_bytes!, and the frozen
#     graphics sources whose rules the audit replays (for hash proof only).
FILES=$(
    { ls crates/sky-world/Cargo.toml crates/sky-world/src/*.rs;
      ls fixtures/world/*;
      echo graphics/assets/district.mask;
      echo graphics/assets/atlas148/grade.f32;
      echo graphics/assets/atlas154/cape.f32;
      echo graphics/src/world.rs;
      echo graphics/src/world/grove.rs;
      echo graphics/src/world/water.rs;
      echo graphics/src/gpu/stream.rs; } | sort -u)

# 2 · Freeze proof against the Build 188 manifest. Files absent from the
#     manifest are listed as UNTRACKED (hash recorded, not proven frozen).
: > "$ISO/out/freeze-check.txt"
DRIFT=0
for f in $FILES; do
    now=$(shasum -a 256 "$f" | cut -d' ' -f1)
    want=$(awk -v p="$f" '$2==p {print $1}' "$FREEZE")
    if [ -z "$want" ]; then st=UNTRACKED
    elif [ "$want" = "$now" ]; then st=OK
    else st=DRIFT; DRIFT=1; fi
    echo "$st $now $f" >> "$ISO/out/freeze-check.txt"
done
grep -c '^OK' "$ISO/out/freeze-check.txt" | sed 's/^/frozen OK files: /'
grep -v '^OK' "$ISO/out/freeze-check.txt" || true
[ "$DRIFT" = 0 ] || { echo "Source drift from frozen 188. Aborting." >&2; exit 3; }

# 3 · Isolated copy (paths preserved so include_bytes! resolves).
for f in $FILES; do
    mkdir -p "$ISO/src/$(dirname "$f")"
    cp -p "$f" "$ISO/src/$f"
done
cp -Rp bench/render019/terrain/audit "$ISO/src/audit"
cp -p bench/render019/terrain/audit.sh "$ISO/src/audit.sh.copy"
rust_ver=$(awk -F'"' '/^rust-version/ {print $2}' Cargo.toml)
cat > "$ISO/src/Cargo.toml" <<EOF
# Isolated audit workspace; mirrors [workspace.package] of the frozen root Cargo.toml.
[workspace]
resolver = "2"
members = ["crates/sky-world", "audit"]
[workspace.package]
edition = "2021"
version = "0.8.0"
rust-version = "$rust_ver"
publish = false
EOF
( cd "$ISO/src" && find . -type f ! -path './target/*' -exec shasum -a 256 {} + | sort -k2 ) > "$ISO/out/copied.sha256"

# 4 · Toolchain (project helper; CARGO_TARGET_DIR is already isolated).
. ./tools/rust-env.sh
export CARGO_TARGET_DIR="$ISO/target"
rustc --version; cargo --version

cd "$ISO/src"
if [ "$TESTS" = 1 ]; then
    echo "== sky-world unit tests (CPU) =="
    cargo test --offline --release -p sky-world 2>&1 | tail -40
fi
echo "== build audit =="
cargo build --offline --release -p shore-audit
echo "== run audit =="
set +e
/usr/bin/time -l "$CARGO_TARGET_DIR/release/shore-audit" "$ISO/out" 2> "$ISO/out/time.txt"
status=$?
set -e
tail -20 "$ISO/out/time.txt" | grep -E 'real|maximum resident' || true
( cd "$ISO/out" && shasum -a 256 cells.csv tiles.csv regions.csv summary.txt regression.txt > outputs.sha256 )
echo "out=$ISO/out end=$(date -u +%FT%TZ) status=$status"
