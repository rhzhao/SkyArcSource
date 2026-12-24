"""python3 -B apply.py <labfull copy root>
Adds the R1 resolve to variant D of an isolated labfull copy. Never touches review.rs, scene.rs or the
frozen shaders. Env at run time: SKYARC_X_RESOLVE = r1 (default) or base (the original D)."""
import hashlib, json, os, sys
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import shader
if not __debug__: raise RuntimeError('assertions required')
LAB = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2')
CAND = '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'
PIPE = 'bf8e165bf8f80ef6bb08fc4ac194fc1272f6ece1fb08564d20b4302c980536a7'
NEW = 'xresolve_r1.metal'
KEEP = ['review.rs', 'scene.rs', 'pilot231.metal', 'bench219/F/daylight.metal', 'bench219/F/clear_dusk.metal']
EDITS = [
    ('        let makep=|vs:&str,base:&str,alpha:bool,opaque:bool|->Result<Pipe,String>{\n',
     '        let make_in=|shader:&LibraryRef,vs:&str,base:&str,alpha:bool,opaque:bool|->Result<Pipe,String>{\n'),
    ('        let mut p=self.clone();\n        p.air=makep("air_vs","air_fs",false,true)?;\n',
     '        let makep=|vs:&str,base:&str,alpha:bool,opaque:bool|make_in(&shader,vs,base,alpha,opaque);\n'
     '        let mut p=self.clone();\n        p.air=makep("air_vs","air_fs",false,true)?;\n'),
    ('        let extra=if resolve{Some(makep("x2_screen","x2_resolve60",false,false)?)}else{None};\n',
     '        // Q2-X R1: D only. Same store, attachments and draws; the resolve has no derivatives.\n'
     '        let arm=std::env::var("SKYARC_X_RESOLVE").unwrap_or_else(|_|"r1".into());\n'
     '        assert!(matches!(arm.as_str(),"r1"|"base"));\n'
     '        let extra=if kind=="D" && arm=="r1" {\n'
     '            let lib=d.new_library_with_source(include_str!("' + NEW + '"),&CompileOptions::new())?;\n'
     '            Some(make_in(&lib,"x2_screen","x2_resolve60_r1",false,false)?)\n'
     '        }else if resolve{Some(makep("x2_screen","x2_resolve60",false,false)?)}else{None};\n'
     '        println!("xresolve kind={kind} resolve={} sha={}",\n'
     '            if !resolve{"none"}else if kind=="D"{arm.as_str()}else{"base"},\n'
     '            if kind=="D" && arm=="r1"{"' + CAND + '"}else{"' + shader.BASE + '"});\n'),
]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    assert len(sys.argv) == 2, __doc__
    root = Path(sys.argv[1]).resolve(strict=True)
    assert root.is_relative_to(LAB) and root != LAB, 'only an isolated copy under Arc07-Q2'
    A = root/'graphics/src/apple'
    assert A.resolve(strict=True) == A
    pipe, new = A/'pipeline.rs', A/NEW
    for p in [pipe, *(A/k for k in KEEP)]:
        assert p.is_file() and p.resolve() == p, p
    assert pipe.stat().st_nlink == 1, 'pipeline.rs is hard-linked to another tree'
    assert not os.path.lexists(new), 'already applied'
    before = {k: sha(A/k) for k in KEEP}
    old = pipe.read_text(); text = old
    for a, b in EDITS: text = shader.once(text, a, b)
    lib = shader.derive((A/'pilot231.metal').read_bytes())
    assert shader.sha(lib) == CAND
    tmp = A/'pipeline.rs.xr1'
    with tmp.open('x') as f: f.write(text)
    with new.open('xb') as f: f.write(lib)
    os.replace(tmp, pipe)                              # new inode: never writes through a shared file
    assert before == {k: sha(A/k) for k in KEEP}
    was = shader.sha(old.encode())
    print(json.dumps(dict(root=str(root), input=dict(pipeline=was, pipeline_is_frozen=was == PIPE, **before),
                          output={'pipeline.rs': sha(pipe), NEW: sha(new)}, untouched=KEEP), indent=1))
if __name__ == '__main__': main()
