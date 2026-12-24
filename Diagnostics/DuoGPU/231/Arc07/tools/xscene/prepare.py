from pathlib import Path
from hashlib import sha256
d=Path(__file__).resolve().parents[2]
src=d/'work/labmac/graphics/src/apple'
dst=d/'work/labscene/graphics/src/apple'
cfg='#[cfg(all(test,target_os="macos"))]'
x=(d/'jobs/X2/out/x2_daylight.metal').read_bytes()
assert x.startswith((src/'bench219/F/daylight.metal').read_bytes())
assert sha256(x).hexdigest().startswith('67d7530b')
(dst/'pilot231.metal').write_bytes(x)
(dst/'pilot231.rs').write_bytes((d/'tools/xscene/pilot.rs').read_bytes())
def change(f,old,new,suffix=''):
    s=(src/f).read_text()
    assert s.count(old)==1,(f,old)
    (dst/f).write_text(s.replace(old,new)+suffix)
change('pipeline.rs','fn descriptors(vs:','pub(super) fn descriptors(vs:')
change('geometry.rs','    i: Buffer,\n    index_type:', '    pub(super) i: Buffer,\n    index_type:')
change('scene.rs','        let e = pass("Survey and flight"',f'''        {cfg}
        if measured {{PILOT231.with(|a|a.set(Some(u)));}}
        let e = pass("Survey and flight"''',f'\n{cfg}\ninclude!("pilot231.rs");\n')
change('review.rs','let state=super::scene::retire231();','''let state=super::scene::retire231();
                    if role=="read" && env::var("SKYARC_X2_WINDOW").as_deref()==Ok("1"){
                        assert!(id==2 && mode=="F" && serial==325 && s.planar_encoded && !s.streaming());
                        s.pilot231(&d,&q,&targets,&dir,&state.trace);
                    }''')
(dst/'pilot-id.metal').write_bytes((d/'tools/xscene/id.metal').read_bytes())
