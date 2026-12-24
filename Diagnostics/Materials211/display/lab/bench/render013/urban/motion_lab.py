"""Additional 178 follow-up in the second cycle. Time moving passes separately from FPS."""
from pathlib import Path
import sys,shutil
old,new=(Path(x).resolve() for x in sys.argv[1:])
assert Path("/Volumes/SkyArcStorage/Diagnostics") in new.parents
assert old.name=='src178' and new.name=='src179' and not new.exists() and old.parent==new.parent
shutil.copytree(old,new)
def edit(path,*pairs):
    path=new/path
    s=path.read_text()
    for a,b in pairs:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    path.write_text(s)
edit('platform/Apple/build-native.sh',('CFBundleVersion="178"','CFBundleVersion="179"'))
edit('graphics/src/apple/trial.rs',
 ('    pub fixed: bool,','    pub fixed: bool,\n    pub sweep: bool,'),
 ('        let photos = mode == "photos";','        let photos = mode == "photos";\n        let sweep=arg("--moving-counters").is_some() && mode=="stages";'),
 ('            photos,','            photos, sweep,'),
 ('            } else if self.photos || self.diagnostic {','            } else if self.sweep { elapsed - warm } else if self.photos || self.diagnostic {'),
 ('        self.repeat += 1;', '        self.repeat += 1;\n        if self.sweep{return}'))
edit('graphics/src/apple/render.rs',
 ('t.photos || t.diagnostic || t.fixed','t.photos || (t.diagnostic && !t.sweep) || t.fixed'))
# Keep original leaf origin and depth precision, original caster order & sampling.
# A shadow lookup can only require the inner square. The scissor applies to shadow
# generation only. Test the conservative mask against uncropped frames before adoption.
edit('graphics/src/apple/scene.rs',
 ('e.set_render_pipeline_state(&pipes.foliage);','''e.set_render_pipeline_state(&pipes.foliage);
                if self.urban_arm==b'C' {
                    e.set_scissor_rect(MTLScissorRect{x:64,y:64,width:1408,height:1408});
                }'''))
edit('graphics/src/apple/trial.rs',('b"AFGSMBL"','b"AFGSMBLC"'))
# Additional bounded, nonblocking upload experiment. Keep the same residency plan.
edit('graphics/src/apple/geometry.rs',
 ('        let (tx, complete) = sync_channel(2);','        let (tx, complete) = sync_channel(6);'),
 ('        let takes = if settle { self.jobs.len() } else { 2 };','''        let takes = if settle {self.jobs.len()} else if std::env::args().any(|a|a=="--burst") {6} else {2};'''))
