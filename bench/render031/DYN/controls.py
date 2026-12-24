"""Test-only same-camera AA stress, revision repetition, and capture of all failures."""
from pathlib import Path
import sys;sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prep_host import once
import os,sys
p=Path(sys.argv[1]).resolve()
assert p.parent==Path(os.environ['D']) and p.name.startswith(('dynloop','dynlight','dynextra','dyncombo'))
src=p/'graphics/src/apple/dyn_world.rs'
once(src,'            if same && !pass {','''            if same && !pass {
                let tag=format!("mismatch-{:03}", self.failures.len());
                for (suffix,point) in [("A",a),("B",b)] {
                    fs::write(self.out.join(format!("{tag}-{suffix}.bgra")),&point.color).unwrap();
                    if let Some(m)=&point.mirror {
                        fs::write(self.out.join(format!("{tag}-{suffix}-mirror.bgra")),m).unwrap();
                    }
                }
                eprintln!("{tag} check={check} shot={shot} bounds={bbox}");''')
once(src,'        fn scene(\n','''        fn repeats(&mut self,scene:&mut Scene,base:&[Frame],tag:&str) {
            let count=env::var("DYN_CYCLES").ok().map_or(0,|s|s.parse::<u32>().unwrap());
            for i in 0..count {
                let k=match i%24 { 6=>1, 7=>6, 14=>3, 15=>4, 16=>5,_=>0 };
                if i%24==12 {scene.invalidate_shadows();}
                let name=format!("{tag}-{:03}",i);
                let trial=self.one(scene,k);
                self.compare(&name,SHOTS[k].0,&base[k],&trial,true);
            }
        }
        fn scene(
''')
once(src,'                match Scene::build_world(&run.d, &run.q, Default::default(), Some(&revision(Case::Invalid, 2))) {','''                run.repeats(s,frames,"repeat");
                match Scene::build_world(&run.d, &run.q, Default::default(), Some(&revision(Case::Invalid, 2))) {''')
once(src,'                    drop(other);','''                    assert!(other.is_ok(), "2nd scene not ready");
                    run.repeats(s,frames,"with-resident");
                    drop(other);
                    run.repeats(s,frames,"released");''')
once(src,'                let (name, time, period, flip) = SHOTS[i];','''                let (name, time, period, flip) = SHOTS[i];''')
