#!/bin/sh
# Run from SkyArcEngine. Keep raw failures as well as successful runs.
set -eu
. ./tools/rust-env.sh
base=/Volumes/SkyArcStorage/Diagnostics/7h-20261218/cache/oracle
test -d "$base" || { echo "Mount SkyArcStorage and prepare $base first." >&2; exit 1; }
out=$(mktemp -d "$base/run.XXXXXXXX")
export TMPDIR="$out"
echo "Evidence $out"
src=bench/render020/proxy/oracle
mkdir -p "$out/source/$src" "$out/source/graphics/src/world"
cp "$src"/oracle.rs "$src"/geometry.rs "$src"/run.sh "$out/source/$src/"
cp "${1:-graphics/src/world/proxy.rs}" "$out/source/graphics/src/world/proxy.rs"
cd "$out/source"
{
    rustc --version
    shasum -a 256 graphics/src/world/proxy.rs "$src"/oracle.rs "$src"/geometry.rs "$src"/run.sh
} > "$out/inputs.txt"
rustc --edition=2021 --test -O "$src/oracle.rs" -o "$out/oracle" 2>"$out/build.log" || { cat "$out/build.log"; exit 1; }
status=0
"$out/oracle" --nocapture --test-threads=1 >"$out/run.log" 2>&1 || status=$?
{
    echo 'step,phase,change,snapshot,receiver,effect,dirty,updated,cached_id,cached_primitive,cached_face,cached_m,cached_value,dynamic_id,dynamic_primitive,dynamic_face,dynamic_m,dynamic_value,full_id,full_primitive,full_face,full_m,full_value,match'
    sed -n 's/^ROW //p' "$out/run.log"
} > "$out/receivers.csv"
grep -E '^(SUMMARY|EXCESS|LAND|test result:)' "$out/run.log" || :
if [ "$status" -ne 0 ]; then tail -27 "$out/run.log"; fi
exit "$status"
