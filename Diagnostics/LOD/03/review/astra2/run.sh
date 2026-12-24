set -eu
export TMPDIR="$PWD" CARGO_HOME="$PWD/cargo" CARGO_TARGET_DIR="$PWD/target"
export PATH=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH
A=../frozen2/clean/graphics/src/apple
{
echo 'mod world {pub type Vertex=[f32;11];} mod audit { use std::io::Read;'
sed -n '19,50p;51,203p;508,542p;600,627p' "$A/distant.rs"
echo "use std::cell::{Cell,RefCell}; struct Control{pages:Vec<()>,governor:RefCell<super::Governor>,learning:Cell<bool>,learnt:Cell<u32>,tolerance:Cell<f32>,last:Cell<u32>} impl Control{"
sed -n "445,469p" "$A/distant.rs"
echo "fn finish(&self,triangles:u32,mirror:bool){struct T{triangles:u32} let t=T{triangles};"
sed -n "499,501p" "$A/distant.rs"
echo "}}"
cat more.rs
echo '}'
sed -n '169,226p' "$A/../../../crates/sky-lod/src/footprint.rs"
echo '}'
} > src/lib.rs
cargo test --offline --locked -j3 -- --nocapture --test-threads=1
