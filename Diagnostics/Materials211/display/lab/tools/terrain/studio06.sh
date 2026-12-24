#!/bin/bash
# Re-bake fixtures/world/studio06.bin from Studio06.json. Run from anywhere.
# The base grid is compiled with --cfg accepted04, i.e. Build 127 terrain
# without the Studio 06 layer, so repeated runs produce identical bytes.
set -eu
cd "$(dirname "$0")/../.."
. tools/rust-env.sh
py=${PYTHON:-.local/py128/bin/python}
[ -x "$py" ] || py=.local/reg107/env/bin/python
[ -x "$py" ] || py=python3
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
rustc --edition 2021 -O --crate-name sky_world --crate-type rlib --cfg accepted04 crates/sky-world/src/lib.rs -o "$tmp/libsky_world.rlib"
cat >"$tmp/posts.rs" <<'RS'
fn main() {
    use std::io::Write;
    let n = sky_world::relief::NODES;
    let mut out = std::io::BufWriter::new(std::fs::File::create(std::env::args().nth(1).unwrap()).unwrap());
    for h in sky_world::relief::grid() { out.write_all(&h.to_le_bytes()).unwrap(); }
    let mut out = std::io::BufWriter::new(std::fs::File::create(std::env::args().nth(2).unwrap()).unwrap());
    for j in 0..n {
        for i in 0..n {
            let (x, z) = ((i * 16) as f64 - 24576., (j * 16) as f64 - 24576.);
            out.write_all(&(sky_world::water(x, z) as f32).to_le_bytes()).unwrap();
        }
    }
}
RS
rustc --edition 2021 -O --extern sky_world="$tmp/libsky_world.rlib" "$tmp/posts.rs" -o "$tmp/posts"
"$tmp/posts" "$tmp/base" "$tmp/water"
"$py" tools/terrain/studio06.py "$tmp/base" "$tmp/water"
