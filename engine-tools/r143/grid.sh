set -e
source tools/rust-env.sh
d=.local/r143
rustc --edition 2021 -O --crate-name sky_world --crate-type rlib crates/sky-world/src/lib.rs -o $d/libsky_world.rlib
rustc --edition 2021 -O --extern sky_world=$d/libsky_world.rlib $d/posts.rs -o $d/posts
$d/posts $d/after $d/newwater
