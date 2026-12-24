"""Immutable world generation witness. Record the geometry actually consumed
by AS, its materials, the shadow table, and projection coverage separately."""
from pathlib import Path
import sys,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prep_host import once
from SS07.desktop import aircraft,use
D=Path(os.environ['D']);root=Path(sys.argv[1]).resolve()
assert root.parent==D and root.name.startswith('dynlightid')
aircraft(root);use(root)
a=root/'graphics/src/apple'; tr=a/'trace.rs';f=a/'dyn_world.rs'
once(tr,'pub(super) struct Trace {','''pub(super) struct Trace {
    pub(super) id31:u64,''')
once(tr,'        let saved31=std::env','''        let id31 = {
            use std::hash::Hasher;
            let pt=unsafe{std::slice::from_raw_parts(points.contents().cast::<u8>(),total * 36)};
            let mut h=std::collections::hash_map::DefaultHasher::new();h.write(pt);
            let id=h.finish();
            eprintln!("DYN31 points {id:016x} tiers {levels:?} budget {}",self.cap);
            id
        };
        let saved31=std::env''')
once(tr,'        Ok(Trace {','''        Ok(Trace {
            id31,''')
once(f,'            let grid=s.rt.as_ref().unwrap().1.solar_stamp();','''            let tr=&s.rt.as_ref().unwrap().1;
            let mut surf=H(0x5DEE_CE66_D1CE_4E5B);surf.eat(contents(tr.surface_buffer()));
            let mut packed=H(0x5DEE_CE66_D1CE_4E5B);packed.eat(contents(s.inputs.blocks_buffer()));
            eprintln!("DYN31 snapshot {label} points={:016x} mats={:016x} blocks={:016x} tris={}",tr.id31,surf.0,packed.0,tr.triangles());
            let grid=tr.solar_stamp();''')
once(f,'            let mut swaps: Vec<', '''            let spatial = if env::var_os("DYN_SS_QUICK").is_some(){1u8}else{0u8};
            let mut swaps: Vec<''')
once(f,'            for lib in libs {','''            for lib in libs {
                if env::var_os("DYN_EXTERNAL_A").is_some() {
                    let base=fs::read_to_string(PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/Metal217/proof/AA").join(format!("{lib}.metal"))).unwrap();
                    let mut direct=objc::rc::autoreleasepool(||Programs::experiment(&self.d,&base)).unwrap();
                    s.exchange211(lib,&mut direct);
                }''')
once(f,'            for (i,&(shot,..)) in SHOTS.iter().enumerate(){\n                self.compare(&format!("{label}:cross")','''            for (i,&(shot,..)) in SHOTS.iter().enumerate(){
                if spatial==1 && i<2 {
                    for (side,frame)in [("orig",&frames[i]),("alt",&experiment[i])] {
                        fs::write(self.out.join(format!("raw-{i}-{side}.bgra")),&frame.color).unwrap();
                        if let Some(m)=&frame.mirror {fs::write(self.out.join(format!("raw-{i}-{side}-mirror.bgra")),m).unwrap();}
                    }
                }
                self.compare(&format!("{label}:cross")''')
once(f,'            // Keep the candidate installed during rollback and overlap checks.', '''            // The quick probe is for single-process attribution only; it
            // cannot be substituted for a full rebuild or rollback test.
            if spatial==1 {
                return Some(Done {frames,stamp,pages,rt,ledger:s.revision.clone()});
            }
            // Keep the candidate installed during rollback and overlap checks.''')
once(f,'            // S0: the unchanged default entry must equal the empty revision.', '''            if env::var_os("DYN_SS_QUICK").is_some(){
                failures=std::mem::take(&mut run.failures);return;
            }
            // S0: the unchanged default entry must equal the empty revision.''')
