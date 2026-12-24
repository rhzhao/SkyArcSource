"""Builds tests/t_lab.rs from src/lab218_head.rs + src/lab218_tail.rs (metal-free parts)."""
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent
h = (H.parent/"src/lab218_head.rs").read_text().replace("use crate::world::{Tile, Vertex};\nuse glam::{Mat4, Vec3, Vec4};\n", "")
t = (H.parent/"src/lab218_tail.rs").read_text().replace('include!(concat!(env!("OUT_DIR"), "/lab219_table.rs"));', 'include!("table.rs");')
a = t.index("/// Logs the device RT capability once"); b = t.index("pub(super) fn rt_caps()"); t = t[:a] + t[b:]
test = (H.parent/"src/edits/11_lab_test.new").read_text()
run = (H/"lab_run.rs.in").read_text()
(H/"t_lab.rs").write_text("#![allow(dead_code)]\nmod apple {\npub(super) mod lab218 {\n" + h + t + "#[cfg(test)] mod tests { use super::*;\n" + test + "}\n}\n" + run)
