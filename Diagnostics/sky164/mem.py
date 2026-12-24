from pathlib import Path
p=Path("graphics/src/apple")
s=(p/"geometry.rs").read_text()
a=Path("/tmp/sky164/restored/geometry.rs").read_text()
s=s[:s.index('const GROUP_INDICES')]+a[a.index('pub(super) struct Geometry {'):a.index('            let packed: Vec<_>')]+s[s.index('            pack(d, &m.vertices'):]
s=s.replace('            draw_tiles,','            above_water,').replace('use glam::{Vec3, Vec4};','use glam::Vec3;')
(p/"geometry.rs").write_text(s)
(p/"scene.rs").write_text(Path("/tmp/sky164/restored/scene.rs").read_text())
