"""Only for independent Mac test copies. Stable snapshots for image comparisons; no forced settle in timing."""
from pathlib import Path
import os,sys
def once(p,a,b):
 s=p.read_text();assert s.count(a)==1,(str(p),a)
 p.write_text(s.replace(a,b))
def apply(r):
 r=Path(r).resolve()
 assert r.parent==Path(os.environ['D']) and r.name.startswith(('sight','occ','glass','render','dyn','proxy','duoheat','halo','level','survey','pilot','prime','tileX','finaltest','testb','hybrid','test07','a1h','mountain'))
 x=r/'graphics/src/apple'
 once(x/'scene.rs','    image: Texture,','    pub(super) image: Texture,')
 f=r/'bench/render025/nora.rs'
 once(f,'period<2 &&','period<4 &&')
 once(f,'else if period==1 {"clear_dusk"} else {"daylight"}','else {["daylight","clear_dusk","hardware","nocturnal"][period as usize]}')
 once(f,'        let mut images=Vec::new();','''        let mut images=Vec::new();
        let controls=env::var("DIAG_FRAMES").unwrap_or("".into());
        let extra=controls.split(',').filter(|x| !x.is_empty()).map(|x| x.parse::<i32>().unwrap()).collect::<Vec<_>>();
        let frozen=env::var("DIAG_SETTLE").is_ok_and(|x|x=="1");
        let mut membership=std::io::BufWriter::new(fs::File::create(dst.join("resident.csv")).unwrap());
        writeln!(membership,"frame,keys").unwrap();''')
 once(f,'let capture=photos &&','let capture=extra.contains(&frame) || photos &&')
 once(f,'&v,Some(&flight),false);','&v,Some(&flight),frozen);')
 once(f,'                let [x,y,z]=pose.p.to_array();','''                let active=scene.member217();
                writeln!(membership,"{frame},{}",active.iter().map(|x|x.to_string()).collect::<Vec<_>>().join(";")).unwrap();
                let [x,y,z]=pose.p.to_array();''')
 once(f,'if mark=="strip" {save211','if mark=="strip" || extra.contains(&frame) {save211')
 once(x/'scene.rs','    pub fn streaming(&self) -> bool {','''    pub(super) fn member217(&self)->Vec<usize>{
        let mut active=self.stream.active.keys().copied().collect::<Vec<_>>();active.sort_unstable();active
    }
    pub fn streaming(&self) -> bool {''')
 once(x/'review.rs','blit.copy_from_texture(\n            &targets.color,','blit.copy_from_texture(\n            if std::env::var_os("DIAG_PREGRADE").is_some() { &targets.image } else { &targets.color },')
if __name__=='__main__':apply(sys.argv[1])
