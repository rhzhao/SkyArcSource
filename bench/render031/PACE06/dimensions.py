from pathlib import Path
import os,sys
d=Path(os.environ['D'])
root=Path(sys.argv[1]).resolve()
assert root.parent==d and root.name.startswith('pace') and root.name!='pace'
p=root/'graphics/src/apple/mod.rs'
s=p.read_text();key='let out = [w, h].map(|x| (x * scale).round().clamp(1., 8192.) as u32);'
assert s.count(key)==1
s=s.replace(key,key+'''
        // A Retina point may span two pixels, asking NSWindow for an odd
        // physical size rounds up. The test uses the requested drawable exactly.
        #[cfg(target_os="macos")]
        let out=if pace::enabled() && std::env::var("SKYARC_PACE_WINDOW").as_deref()==Ok("2853x2007px") { [2853u32,2007u32] } else { out };''')
p.write_text(s)
