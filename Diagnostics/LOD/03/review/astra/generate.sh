source env.sh
{
echo 'use glam::{Vec3,Vec4}; use std::io::Read; mod world {pub type Vertex=[f32;11];} type Buffer=();'
sed -n '20,21p;41,43p;64,73p;94,99p;139,226p;227p;231,332p' "$A/distant.rs"
sed -n '169,227p' "$A/../../../crates/sky-lod/src/footprint.rs"
} > src/core.rs
sed -i '' 's/pub(super)/pub/g' src/core.rs
