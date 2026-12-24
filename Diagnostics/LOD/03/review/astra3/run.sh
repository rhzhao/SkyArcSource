set -eu
export TMPDIR="$PWD" CARGO_HOME="$PWD/cargo" CARGO_TARGET_DIR="$PWD/target"
export PATH=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH
A=../../clean/graphics/src/apple
{
echo '#![allow(dead_code,unused_imports)]'
echo 'mod world {pub type Vertex=[f32;11];} mod audit { use std::io::Read;'
sed -n '19,209p' "$A/distant.rs"
sed -n '/echo "use std::cell/p' ../astra2/run.sh | cut -d'"' -f2
sed -n '450,479p' "$A/distant.rs"
echo "fn finish(&self,triangles:u32,mirror:bool){struct T{triangles:u32} let t=T{triangles};"
sed -n '509,511p' "$A/distant.rs"
echo "}}"
cat more.rs
sed -n '518,551p;607,648p' "$A/distant.rs"
echo '}'
echo 'fn retry(spare:u64,mut fill:impl FnMut(u64)->Result<u64,()>)->Result<(u64,u64),()>{'
sed -n '141,144p' "$A/geometry.rs"
echo 'Ok((v,spare))}'
echo '}'
sed -n '169,226p' "$A/../../../crates/sky-lod/src/footprint.rs"
} > src/lib.rs
cargo test --offline --release --locked -j3 -- --nocapture --test-threads=1
