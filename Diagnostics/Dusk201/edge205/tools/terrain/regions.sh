#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
. tools/rust-env.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
rustc --edition 2021 -O --crate-name sky_world --crate-type rlib --cfg original_survey crates/sky-world/src/lib.rs -o "$tmp/libsky_world.rlib"
cat >"$tmp/posts.rs" <<'RS'
fn main() {
    use std::io::Write;
    let mut out = std::io::BufWriter::new(std::io::stdout());
    for h in sky_world::relief::grid() { out.write_all(&h.to_le_bytes()).unwrap(); }
}
RS
rustc --edition 2021 -O --extern sky_world="$tmp/libsky_world.rlib" "$tmp/posts.rs" -o "$tmp/posts"
"$tmp/posts" > "$tmp/base"
python3 tools/terrain/regions.py "$tmp/base"
