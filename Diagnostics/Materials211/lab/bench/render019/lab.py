"""Patch a separate disposable Mac test source copy. Never patch Dev or an app."""
from pathlib import Path
import os
root=Path(os.environ["X"]).resolve()
assert str(root).startswith("/Volumes/SkyArcStorage/Diagnostics/")
def patch(name, edits, extra=""):
    path=Path("graphics/src/apple")/name
    s=(root/"frozen"/path).read_text()
    for before,after,count in edits:
        assert s.count(before)==count,(name,before,s.count(before))
        s=s.replace(before,after)
    dst=root/"src189"/path
    assert dst.resolve().is_relative_to(root/"src189") and not dst.samefile(root/"frozen"/path)
    dst.write_text(s+extra)
patch("review.rs", [
    ('if mode != "time" {\n        assert_eq!', 'if counters {\n        assert_eq!',1),
    ('assert!("ANTCBHXZY".contains(candidate));','assert!(candidate.is_ascii_uppercase());\n                if "DFPUN".contains(candidate) {assert!(period < 2);}',1),
    ('if "NT".contains(candidate)', 'if false',1),
    ("let tag = if use_other { candidate } else { 'A' };", """let tag = if use_other { candidate } else { 'A' };
                                if "DFPUN".contains(tag) {assert!(u.sun[3]>0. && u.canopy_origin[3]==0. && u.optics[..2]==[1.,1.]);}
                                scene.isolation = tag as u8;
                                scene.invalidate_shadows();
                                scene.mist_test = if tag=='Q' {super::scene::MistTest::Clear} else {super::scene::MistTest::Normal};""",1),
    ("let warm: usize = if frames == 1 { 0 } else { 3 };","let warm: usize = 3;",1),
    ("let read = (frames == 1).then", "let read = (frames == 1 && idx == warm).then",1),
],(Path(__file__).parent/"survey.rs").read_text() if (Path(__file__).parent/"survey.rs").exists() else "")
patch("scene.rs",[
    ('#[cfg(target_os = "ios")]','#[cfg(any(target_os = "ios", test))]',4),
    ('pub(super) mist_test: MistTest,','pub(super) isolation: u8,\n    pub(super) mist_test: MistTest,',1),
    ('mist_test: MistTest::Normal,',"isolation: b'A',\n            mist_test: MistTest::Normal,",1),
    ('        let mut sea =',"""        if self.isolation==b'M' {u.atmosphere[3]=0.;}
        let mut sea =""",1),
    ('for m in &self.city {\n            e.set_render_pipeline_state(if m.facade',"""for m in self.city.iter().filter(|_| self.isolation!=b'J') {
            e.set_render_pipeline_state(if m.facade""",1),
    ('        e.set_render_pipeline_state(&pipes.grove);',"""        if self.isolation!=b'L' {
        e.set_render_pipeline_state(&pipes.grove);""",1),
    ('            m.grove(e, tile, absolute);\n        }','            m.grove(e, tile, absolute);\n        }}',1),
])
patch("pipeline.rs",[('assert_eq!(src.matches("tracer.intersect(").count(), 5);','assert_eq!(src.matches("tracer.intersect(").count(), if src.contains("float town_occluder(") {7} else {5});',1)])
# The Naga source has no function constants. For F only, supply index 0 to
# functions using this library. Full A, including post, retains its old path.
p=root/"src189/graphics/src/apple/pipeline.rs"
s=p.read_text()
sig='fn make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool) -> Result<Pipe, String> {'
assert s.count(sig)==1
s=s.replace(sig,sig+"""
    make_period(d,lib,vs,fs,alpha,false)
}
fn make_period(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, day_dusk:bool) -> Result<Pipe, String> {
    let values=|| day_dusk.then(||{
        let spec = FunctionConstantValues::new();
        let flag:u8=0;
        spec.set_constant_value_at_index((&flag as *const u8).cast(),MTLDataType::Bool,0);
        spec
    });""")
for stage in ["vs","fs"]:
    s=s.replace(f"lib.get_function({stage}, None)",f"lib.get_function({stage}, values())")
for blend in ["true","false"]:
    s=s.replace(f"make(d, &shader, vs, fs, {blend})",f'make_period(d, &shader, vs, fs, {blend},src.contains("skyarc_other_period"))')
assert s.count('src.contains("skyarc_other_period")')==2
p.write_text(s)
if (Path(__file__).parent/"survey.rs").is_file():
    # Expose read-only shell bounds to the isolated replay, never to Dev.
    world=Path("graphics/src/world.rs")
    dst=root/"src189"/world
    assert not dst.samefile(root/"frozen"/world)
    dst.write_text((root/"frozen"/world).read_text()+"""
#[cfg(test)]
pub(crate) fn lab_shells(m:&Mesh)->Vec<(glam::Vec3,f32)> {
    m.shells.iter().map(|s|(s.center,s.extent.length())).collect()
}
""")
    (root/"src189/graphics/src/apple/detail.rs").write_text((Path(__file__).parent/"detail.rs").read_text())
