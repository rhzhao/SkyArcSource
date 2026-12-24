#!/bin/bash
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
name=$1
tag=$2
cd "$M/work/$name"
. ./tools/rust-env.sh
export SKYARC_EXPERIMENT219=on CARGO_NET_OFFLINE=true TMPDIR="$M/tmp" CARGO_TARGET_DIR="$M/target"
test ! -e "$M/archive/$tag"
cargo test --no-run --offline --release --locked -p sky-arc --no-default-features --features apple-native --lib --message-format=json-render-diagnostics > "$M/logs/build-$tag.jsonl" 2> "$M/logs/build-$tag.log" || { tail -60 "$M/logs/build-$tag.log";exit 1; }
binary=$(python3 -B -c 'import json,sys; a=[j["executable"] for j in map(json.loads,open(sys.argv[1])) if j.get("executable") and j["target"]["name"]=="sky_arc"]; assert len(a)==1,a;print(a[0])' "$M/logs/build-$tag.jsonl")
cp -c "$binary" "$M/archive/$tag"
shasum -a 256 "$M/archive/$tag"
"$M/archive/$tag" --list | grep 'arc07_research231'
