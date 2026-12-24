"""Generate the separate 178 lab copy, starting with the archived 177 source tree."""
from pathlib import Path
from shutil import copytree
import sys
old,new=map(Path,sys.argv[1:])
assert old.name=='src177' and new.name=='src178' and old.parent==new.parent and str(old).startswith('/Volumes/SkyArcStorage/Diagnostics/')
copytree(old,new)
def replace(name,*pairs):
    path=new/name
    code=path.read_text()
    for before,after in pairs:
        assert code.count(before)==1,before
        code=code.replace(before,after)
    path.write_text(code)
replace('platform/Apple/build-native.sh',('CFBundleVersion="177"','CFBundleVersion="178"'))
for name in ['graphics/Cargo.toml','Cargo.lock']:
    replace(name,('version = "0.10.13"','version = "0.10.14"'))
replace('graphics/src/apple/urban.rs',('fragment: Library,','fragment: Library,\n    main: Library,'),
    ('&libs.fragment,vs,fs','if reflected{&libs.fragment}else{&libs.main},vs,fs'),
    ('Ok(Self{base,fragment})','''let source=include_str!(concat!(env!("OUT_DIR"),"/city.metal")).replace(" = skyReflected;", " = g.origin.w;");
        let main=d.new_library_with_source(&source,&options)?;
        Ok(Self{base,fragment,main})'''))
replace('graphics/src/apple/scene.rs',
    ('let restrict=b"BG".contains(&self.urban_arm) && !map;', 'let restrict=false;'),
    ('b"FGM"','b"FGML"'),
    ('if self.urban_arm==b\'L\' || self.leaves.as_ref() != Some(&key) {','''if b"BGL".contains(&self.urban_arm) && !map {
                if let Some(old)=&self.leaves {
                    if key.time==old.time && key.tiles==old.tiles && key.center[2..]==old.center[2..]
                      && (0..2).all(|i|(key.center[i]-old.center[i]).abs()<=48.) {
                        key.center=old.center;
                        u.leaf_center=old.center;
                    }
                }
            }
            if self.leaves.as_ref() != Some(&key) {'''),
    ('b"FGSM".contains(&self.urban_arm)','b"FGSML".contains(&self.urban_arm)'),
    ('b"FGSM".contains(&x)','b"FGSML".contains(&x)'))
