"""Instrument each independent world generation; same camera compare before/after pipeline switch.
Apply after DYN/controls + prep_host + SS07/robust. No incremental data crosses revisions."""
from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prep_host import once
d=Path(os.environ['D'])
root=Path(sys.argv[1]).resolve()
assert root.parent==d and root.name.startswith('dynlight')
a=root/'graphics/src/apple'
f=a/'dyn_world.rs'
once(f,'            Scene, Targets,','            Scene, Targets, Programs,')
once(f,'            s.settle_only(&self.d, &v);','''            s.settle_only(&self.d, &v);
            let active=if self.t.size[0]==2853 {"hardware"} else if period==0 {"daylight"} else {"clear_dusk"};
            crate::apple::review::ACTIVE211.with(|x| x.set(active));
            s.ss_start();''')
once(f,'            let direct = period <= 1;','''            crate::apple::review::ACTIVE211.with(|x| x.set(""));
            let a=s.ss_finish();
            eprintln!("SS07 frame {} {} {} {} {} {} {} {} {} {}",i,active,a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7]);
            assert_eq!(a[3]+a[4],0,"SS07 invalid certificate, reject and retain hardware");
            let direct = period <= 1;''')
once(f,'            let (stamp, pages, rt) = stamp(&s);','''            let (stamp, pages, rt) = stamp(&s);
            assert!(self.rays);
            let dir=PathBuf::from(env::var_os("DYN_SS_SRC").expect("a designated library is required"));
            let test_fail=env::var("DYN_SS_FAIL_REVISION").is_ok_and(|v| v==label);
            // A dropped table must select exactly the 217 pipelines, never the previous revision.
            let ready=if test_fail {false} else {s.ss_init(&self.d)};
            assert_eq!(ready,!test_fail && env::var_os("SS07_FAIL").is_none());
            let grid=s.rt.as_ref().unwrap().1.solar_stamp();
            assert_eq!(grid.is_some(),ready);
            eprintln!("SS07 snapshot {label} {case} {stamp:016x} {} {ready}",grid.map_or("-".into(),|g|format!("{g:016x}")));
            let mut swaps: Vec<(&'static str, Programs)>=Vec::new();
            let libs=if self.t.size[0]==2853 {vec!["hardware"]} else {vec!["clear_dusk","daylight"]};
            for lib in libs {
                let src=fs::read_to_string(dir.join(format!("{lib}.metal"))).unwrap();
                let text=Scene::ss_code(lib,src,ready);
                if test_fail {assert!(!text.contains("solar31("));}
                let pipes=objc::rc::autoreleasepool(||Programs::experiment(&self.d,&text)).expect("SS07 compile");
                swaps.push((lib,pipes));
            }''')
once(f,'            let frames: Vec<Frame> = (0..SHOTS.len()).map(|i| self.one(&mut s, i)).collect();','''            // Direct A first in one process family and direct A last in the reverse family.
            // A,A and X,X give a matched control, without rebuilding any AS between slots.
            let reverse=env::var_os("DYN_REVERSE").is_some();
            let order=if reverse { [true,false,false,true] } else { [false,true,true,false] };
            let mut frames=Vec::new();
            let mut experiment=Vec::new();
            for (slot,&experimental) in order.iter().enumerate() {
                eprintln!("SS07 slot {label} {slot} {experimental}");
                if experimental { for (lib,other) in &mut swaps {s.exchange211(lib,other);} }
                s.invalidate_shadows();
                let v:Vec<Frame>=(0..SHOTS.len()).map(|i| self.one(&mut s,i)).collect();
                if experimental { for (lib,other) in &mut swaps {s.exchange211(lib,other);} }
                let old=if experimental {&mut experiment} else {&mut frames};
                if old.is_empty(){*old=v;}else{
                    for (i,&(shot,..)) in SHOTS.iter().enumerate(){
                        self.compare(&format!("{label}:same-{}",if experimental{"alt"}else{"orig"}),shot,&old[i],&v[i],true);
                    }
                }
            }
            for (i,&(shot,..)) in SHOTS.iter().enumerate(){
                self.compare(&format!("{label}:cross"),shot,&frames[i],&experiment[i],true);
            }
            // Keep the candidate installed during rollback and overlap checks.
            for (lib,other) in &mut swaps {s.exchange211(lib,other);}
            s.invalidate_shadows();
            let frames=experiment;
            eprintln!("SS07 extra {label}");''')
once(f, '                    let other = Scene::build_world(&run.d, &run.q, Default::default(), Some(&revision(Case::Towers, 3)));','''                    let mut other = Scene::build_world(&run.d, &run.q, Default::default(), Some(&revision(Case::Towers, 3)));
                    let other_ready=other.as_mut().unwrap().ss_init(&run.d);
                    assert_eq!(other_ready,env::var_os("SS07_FAIL").is_none());
                    eprintln!("SS07 resident second {}",other_ready);''')
once(a/'trace.rs','    pub(super) fn solar_enable(','''    pub(super) fn solar_stamp(&self)->Option<u64>{
        self.solar31.as_ref().map(|s|s.snapshot())
    }
    pub(super) fn solar_enable(''')
once(a/'solar31.rs','impl Solar {','''impl Solar {
    pub(super) fn snapshot(&self)->u64 {
        // Snapshot is immutable after upload, before submission to an encoder.
        use std::hash::Hasher;
        let data=unsafe{std::slice::from_raw_parts(self.data.contents().cast::<u8>(),self.data.length() as usize)};
        let mut h=std::collections::hash_map::DefaultHasher::new();h.write(data);h.finish()
    }''')
