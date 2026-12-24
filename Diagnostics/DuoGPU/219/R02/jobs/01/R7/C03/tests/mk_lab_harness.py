"""Builds tests/t_lab.rs from src/lab218_head.rs + src/lab218_tail.rs (metal-free parts)."""
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent
h = (H.parent/"src/lab218_head.rs").read_text().replace("use crate::world::{Tile, Vertex};\nuse glam::{Mat4, Vec3, Vec4};\n", "")
t = (H.parent/"src/lab218_tail.rs").read_text().replace('include!(concat!(env!("OUT_DIR"), "/lab219_table.rs"));', 'include!("table.rs");')
a = t.index("/// Logs the device RT capability once"); b = t.index("pub(super) fn rt_caps()"); t = t[:a] + t[b:]
test = (H.parent/"src/edits/11_lab_test.new").read_text()
t += "\n#[derive(Debug, Default, Clone, Copy)]\npub(super) struct Stats { pub library: u8, pub seq: u64, pub gen: u64 }\n"
run = (H/"lab_run.rs.in").read_text()
t = t.replace("bytemuck::cast_slice", "crate::bytemuck::cast_slice")
stub = """mod world { #[derive(Default)] pub struct Mesh { pub vertices: Vec<[f32; 11]>, pub indices: Vec<u32>, pub lights: Vec<[f32; 4]>, pub street_trees: Vec<[f32; 11]> } }
mod bytemuck { pub fn cast_slice<T: Copy>(v: &[T]) -> &[u8] { unsafe { std::slice::from_raw_parts(v.as_ptr() as *const u8, std::mem::size_of_val(v)) } } }
"""
(H/"t_lab.rs").write_text("#![allow(dead_code)]\n" + stub + "mod apple {\npub(super) mod lab218 {\n" + h + t + "#[cfg(test)] mod tests { use super::*;\n" + test + "}\n}\n" + run)
