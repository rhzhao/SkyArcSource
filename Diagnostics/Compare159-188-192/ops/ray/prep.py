import os,pathlib,hashlib,shutil
d=pathlib.Path(os.environ['D'])
root=d/'src/159';t=d/'ops/ray'
s=t/'check/src'
for x,y in {'world':root/'graphics/src/world','harbour':root/'graphics/src/harbour','../assets':root/'graphics/assets','../../maps':root/'maps','../../crates':root/'crates'}.items():
 if not (s/x).exists():(s/x).symlink_to(y)
for file in ('world.rs','harbour.rs','traffic.rs'):
 shutil.copyfile(root/'graphics/src'/file,s/file)
# Build 188 uses the same Sunset water mesh even in Survey. Strip only the unused GPU buffer module.
txt=(pathlib.Path(os.environ['E'])/'frozen/graphics/src/world.rs').read_text()
assert txt.startswith("pub(crate) mod survey;")
(s/'world.rs').write_text(txt.replace('pub(crate) mod survey;','').replace('cfg!(feature="apple-native")','true'))
(s.parent/'Cargo.toml').write_text(f'''[package]
name="shadow-check"
version="0.1.0"
edition="2021"
[dependencies]
sky-world={{path="{root}/crates/sky-world"}}
bytemuck={{version="1",features=["derive"]}}
glam="0.29"
flate2="1"
''')
trace=(pathlib.Path(os.environ['E'])/'frozen/graphics/src/apple/trace.rs').read_text()
(s/'filter.rs').write_text(trace[trace.index('fn class_of'):trace.index('#[test]',trace.index('fn class_of'))])
(s/'world.rs').open('a').write("""
pub fn export_shells(m:&Mesh,f:&mut dyn std::io::Write) {
 for a in m.shells.iter().chain(&m.screens) {
  let v=[a.center.x,a.center.y,a.center.z,a.extent.x,a.extent.y,a.extent.z,a.axis.x,a.axis.y];
  f.write_all(bytemuck::cast_slice(&v)).unwrap()
 }
}
""")
