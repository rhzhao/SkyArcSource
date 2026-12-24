"""Full desktop AS budget. Retain one reference to immutable city points until
all essential 217 structures are ready. The optional tables are built last.
"""
from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prep_host import once
from SS07.patch import D
def aircraft(r):
 p=Path(r).resolve()
 assert p.parent==D and p.name.startswith(('level','dynlight','allss','test07','occ','finaltest','glass'))
 q=p/'graphics/src/apple/trace.rs'
 s=q.read_text()
 marker='        // SAFETY. The freshly concatenated'
 if marker not in s:return
 fragment=s[s.index(marker):s.index('        let rays = Rays::build_buffer(d, q, gate, points, total)?;')]
 assert 'let pending31 =' in fragment
 once(q,fragment,'''        let saved31=std::env::var_os("SS07").map(|_|points.clone());
''')
 once(q,'        Ok(Trace {','''        // City geometry is read only. The synchronous BLAS build and all required
        // resources completed before the optional shadow table is attempted.
        let pending31=saved31.and_then(|source|{
            assert_eq!(source.length(),(12*total*3) as u64);
            // SAFETY. The shared immutable triangle buffer retains the AS order.
            let src=unsafe{std::slice::from_raw_parts(source.contents().cast::<[f32;3]>(),total*3)};
            solar31::prepare(src)
        });
        Ok(Trace {''')
def use(r):
 p=Path(r).resolve()
 assert p.parent==D and p.name.startswith(('level','dynlight','allss','test07','occ','finaltest','glass'))
 b=p/'bench/render025'
 for name in ['replay.rs','nora.rs']:
  f=b/name
  once(f,'assert!(super::mobile_profile());' if name=='replay.rs' else 'assert!(scene.supports_rt() && super::mobile_profile());','''assert_eq!(super::mobile_profile(),env::var_os("MAC_FULL").is_none());
        eprintln!("MAC217 mobile_budget={}",super::mobile_profile());''')
 once(b/'nora.rs','let lib=if quality==2 {','let lib=if quality==2 || (!super::mobile_profile() && period==3) {')
 once(b/'replay.rs','let lib=if native {','let lib=if native || (!super::mobile_profile() && period==3) {')
if __name__=='__main__':
 aircraft(sys.argv[1])
 use(sys.argv[1])
