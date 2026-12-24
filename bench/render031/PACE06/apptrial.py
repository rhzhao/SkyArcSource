"""Local Mac laboratory. Preserve raw 217 render inputs and one executable across
both orders. Use an opt-in private mode for synthetic event response only. No
event is posted to the OS or to other processes."""
from pathlib import Path
import sys,os,subprocess,hashlib,json
D=Path(os.environ['D'])
K=Path(os.environ['K'])
sys.path.insert(0,str(K))
from prep_host import once
def create(r,latency=False):
 assert r.parent==D and r.name.startswith(('phaseLive','mark06','liveGeo','live07'))
 assert not r.exists()
 subprocess.run(['cp','-cR',str(D/'paceexact'),str(r)],check=True)
 a=r/'graphics/src/apple'; f=a/'scene.rs'
 # Reuse the exact SEA implementation and the preconditions of the 217 lab.
 # Only the A/B diagnostic world-support changes are taken from the lab.
 # No hand-specialization is keyed on screen size or route frame index.
 src=(D/'template/graphics/src/apple/scene.rs').read_text()
 extra=src[src.index('// SEA-sea_proof-v1'):]
 assert 'fn hidden' in extra
 before=f.read_text();assert 'mod sea_proof' not in before
 f.write_text(before+'\n'+extra)
 once(f,'    pub(super) full_mirror: bool,','    pub(super) full_mirror: bool,\n    relief31:Option<sea_proof::Relief>,\n    pub(super) sea_hidden31:bool,\n    pub(super) lib31:u8,')
 once(f,'            full_mirror: false,','''            full_mirror: false,
            relief31: if matches!(super::pace::arm(), "B"|"SEA") {Some(sea_proof::Relief::new(heights))}else{None},
            sea_hidden31:false,
            lib31:0,''')
 lo=src.index('            && !self.full_mirror\n',src.index('        self.sea_hidden = self.sea_proof'))
 hi=src.index('\n\n        if self.nora_dark',lo)
 cond=src[lo:hi].replace('self.relief.hidden(v.vp, eye, absolute, cutoff);','self.relief31.as_ref().is_some_and(|r|r.hidden(v.vp, eye, absolute, cutoff));')
 assert 'matches!(t.size,' in cond and 'self.relief31.as_ref()'in cond
 # The 217 experiment has a size validity gate. It is retained to measure that
 # precise baseline, not introduced as a new production heuristic.
 anchor='        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some();'
 once(f,anchor,'''        self.sea_hidden31=self.relief31.is_some()
'''+cond+'\n'+anchor[:-1]+' && !self.sea_hidden31;')
 once(f,'        let clip = planes(v.vp);\n        let cutoff = if u.atmosphere[0] > 0. {','''        self.lib31=if self.rt.as_ref().is_some_and(|(p,_)|std::ptr::eq(p, pipes)) {1}
          else if self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)){2}
          else if self.clear_dusk.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)){3}
          else{0};
        let clip = planes(v.vp);\n        let cutoff = if u.atmosphere[0] > 0. {''')
 f=a/'pipeline.rs'
 # Embed both originals and the locked terrain controls. The glTF aircraft is
 # never exchanged mid-flight. Stock imports must match proof/AA for every stage.
 for lib in ['daylight','clear_dusk','hardware']:
  anchor='include_str!(concat!(env!("OUT_DIR"), "/'+lib+'.metal"))'
  s=f.read_text();start=s.index(anchor)
  alt='''{
            let base=!!ANCHOR!!;
            assert!(base.as_bytes()==include_bytes!("!!REF!!"));
            let test=matches!(super::pace::arm(),"B"|"M03");
            eprintln!("Trial31 variant={} library=!!LIB!! terrain={} sea={}",super::pace::arm(),test,matches!(super::pace::arm(),"B"|"SEA"));
            if test {include_str!("!!PATH!!")}else{base}
        }'''.replace('!!ANCHOR!!',anchor).replace('!!LIB!!',lib).replace('!!REF!!',str(D/'proof/AA'/(lib+'.metal'))).replace('!!PATH!!',str(D/'proof/M03stable'/(lib+'.metal')))
  f.write_text(s[:start]+alt+s[start+len(anchor):])
 f=a/'pace.rs'
 with f.open('a')as w:w.write('''
pub(super) fn arm()->&'static str {
    static ARM:std::sync::OnceLock<String>=std::sync::OnceLock::new();
    ARM.get_or_init(||{
        let x=std::env::var("PACE_ARM31").unwrap_or("A".into());
        assert!(matches!(x.as_str(),"A"|"M03"|"SEA"|"B"));
        x
    }).as_str()
}
''')
 once(f,'resident_bytes";','resident_bytes,uploads31,charged31,mirror31,proved31,library31";')
 once(f,'pub(super) struct Cols {','pub(super) struct Cols {\n    pub(super) traffic31:(u32,u64,bool,bool,u8),')
 once(f,'        Cols {\n            lap: self.lap,','        Cols {\n            traffic31:Default::default(),\n            lap: self.lap,')
 once(f,'{proxy},{origin},{kind},{latency},{},{},{}",','{proxy},{origin},{kind},{latency},{},{},{},{},{},{},{},{}",')
 once(f,'            c.memory.2\n','            c.memory.2,\n            c.traffic31.0,c.traffic31.1,c.traffic31.2 as u8,c.traffic31.3 as u8,c.traffic31.4\n')
 t=a/'trial.rs'
 once(t,'    pub nora_stats: (u32, u64, bool),','    pub nora_stats: (u32, u64, bool),\n    pub traffic31:(bool,u8),')
 once(t,'            nora_stats: (0, 0, false),','            nora_stats: (0, 0, false),\n            traffic31:(false,0),')
 once(t,'        if self.nora.is_some() {\n            if self.count() == 0 {','''        let m=std::mem::take(&mut self.nora_stats);
        if self.nora.is_some() {
            if self.count() == 0 {''')
 once(t,'            let (tiles, bytes, planar) = std::mem::take(&mut self.nora_stats);','            let (tiles, bytes, planar) = m;')
 once(t,'            Some(p) => p.cols(),','''            Some(p) => {
                let mut c=p.cols();
                c.traffic31=(m.0,m.1,m.2,self.traffic31.0,self.traffic31.1);
                c
            },''')
 once(a/'render.rs','                t.nora_stats.2 = scene.planar_encoded;','                t.nora_stats.2 = scene.planar_encoded;\n                t.traffic31=(scene.sea_hidden31,scene.lib31);')
 if latency:add_events(a)
 (r/'variant31.json').write_text(json.dumps({str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in a.glob('*') if p.is_file()},indent=2))
if __name__=='__main__':
 if len(sys.argv)>2:from eventpatch import add_events
 create(Path(sys.argv[1]).resolve(),len(sys.argv)>2)
