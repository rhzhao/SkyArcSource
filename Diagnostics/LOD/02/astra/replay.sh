set -e
export LOD_HOME=$PWD
. ../env.sh
rustc --edition=2021 --crate-name sky_lod --crate-type rlib -O kit/sky-lod/src/lib.rs -o tmp/libsky_lod.rlib
rustc --edition=2021 -O time_receiver.rs --extern sky_lod=tmp/libsky_lod.rlib -o tmp/replay
tmp/replay >logs/replay.txt
