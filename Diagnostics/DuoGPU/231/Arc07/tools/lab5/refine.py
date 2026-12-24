"""Complete the pre-measurement reset and regenerate patches for offline clones only."""
from pathlib import Path
import difflib
if not __debug__: raise RuntimeError
D=Path(__file__).resolve().parents[2]
for suffix in ('fc','glass'):
 clone=D/f'work/lab5-{suffix}';orig=D/f'work/lab4-{suffix}';apple=Path('graphics/src/apple')
 scene=clone/apple/'scene.rs';s=scene.read_text()
 a='if !measured {r.uses=0;r.switches=0;r.drawn_switches=0;r.pages=0;r.profile=0;r.source="";}'
 assert s.count(a)==1
 s=s.replace(a,'if !measured {r.reset5();}')
 s=s.replace('impl Lab231 {','''impl Lab231 {
    pub(super) fn reset5(&mut self){
        self.uses=0; self.bindings=0; self.switches=0; self.drawn_switches=0;
        self.pages=0; self.profile=0; self.source=""; self.trace.clear();
    }''')
 scene.write_text(s)
 review=clone/apple/'review.rs';r=review.read_text()
 a='            assert_eq!(state.uses,if mixed{n-hits19}else if extra{n}else{0});'
 assert r.count(a)==1
 review.write_text(r.replace(a,a+'''
            state.reset5();
            assert_eq!((state.pages,state.bindings,state.switches,state.drawn_switches,state.uses),(0,0,0,0,0));'''))
 out=[]
 for f in ['pipeline','scene','review']:
  p=apple/(f+'.rs')
  out.extend(difflib.unified_diff((orig/p).read_text().splitlines(True),(clone/p).read_text().splitlines(True),fromfile='a/'+str(p),tofile='b/'+str(p)))
 (D/f'tools/lab5/{suffix}-final.diff').write_text(''.join(out))
