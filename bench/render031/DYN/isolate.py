"""Match the same world and pipeline interface while isolating derivative placement,
atomic output, depth, and a post-raster count. No tested variant changes query results."""
from pathlib import Path
import os,sys,subprocess
K=Path(os.environ['K']);D=Path(os.environ['D'])
sys.path.insert(0,str(K))
from SS07.patch import one,function
from prep_host import once
def msl():
 lib={}
 for f in (D/'proof/AA').glob('*.metal'):
  aa=f.read_text(); v=(D/'proof/Vs2audit'/f.name).read_text()
  if 'inline int solar31(' in v:
   ref=function(aa,'town_sun');cur=function(v.replace('town_sun(thread uint& flag31,','town_sun('),'town_sun')
   x=ref[ref.index('    if ((dist_5 > 3250.0)'):ref.index('    metal::float4 _e57')]
   y=cur[cur.index('    if (dist_5 > 3250.0f)'):cur.index('    metal::float4 _e57')]
   v=one(v,y,x)
   assert 'match31' not in v and 'cert31==1'in v and 'ssCount'not in v
  else:assert aa==v
  lib[f.name]=v
 assert len(lib)==7 and sum('visible31'in s for s in lib.values())==5
 dst=D/'proof/VisAAaudit'
 if dst.exists():assert all((dst/n).read_text()==v for n,v in lib.items())
 else:
  dst.mkdir()
  for n,v in lib.items():(dst/n).write_text(v)
def host(name):
 r=D/name; assert r.parent==D and name.startswith('isolate') and not r.exists()
 subprocess.run(['cp','-cR',D/'dynlightv1',r],check=True)
 a=r/'graphics/src/apple'
 p=a/'dyn_world.rs'
 once(p,'let base=fs::read_to_string(PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/Metal217/proof/AA").join(format!("{lib}.metal"))).unwrap();','''let base_path=env::var_os("DYN_BASE31").map(PathBuf::from).unwrap_or_else(||PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/Metal217/proof/AA"));
                    let base=fs::read_to_string(base_path.join(format!("{lib}.metal"))).unwrap();
                    assert!(!base.contains("solar31(") && !base.contains("ssCount"));
                    eprintln!("ID31 base {label} {lib} {:016x}",hash(base.as_bytes()));''')
 once(p,'let text=Scene::ss_code(lib,src,ready);','''let expected=hash(src.as_bytes());
                let text=Scene::ss_code(lib,src,ready);
                if ready { assert_eq!(expected,hash(text.as_bytes()),"unexpected AA fallback"); }
                eprintln!("ID31 alt {label} {lib} {:016x} {}",hash(text.as_bytes()),ready);''')
 once(p,'            let a=s.ss_finish();','''            if env::var_os("DYN_DEPTH31").is_some(){
                let z=read(&self.d,&self.q,&self.t.depth);
                let mirror=s.planar_encoded.then(||read(&self.d,&self.q,&self.t.mirror_depth));
                let validate=|b:&[u8]| {
                    let mut valid=0u64;
                    for b in b.chunks_exact(4) {
                        let v=f32::from_ne_bytes(b.try_into().unwrap());
                        assert!((0.0..=1.0).contains(&v),"bad depth");
                        valid+=u64::from(v>0.);
                    }
                    (hash(b),valid)
                };
                let (h,n)=validate(&z);
                let (r,m)=mirror.as_ref().map_or((0,0),|x|validate(x));
                assert!(n>0);
                eprintln!("Z31 {i} {h:016x} {n} {r:016x} {m}");
            }
            let a=s.ss_finish();''')
 once(p,'                if experimental { for (lib,other) in &mut swaps {s.exchange211(lib,other);} }\n                let old=', '''                if experimental && ready && env::var_os("SS07_WINNERS").is_some() {
                    let n=s.visible31.as_ref().expect("missing winner buffer").issued.get();
                    assert!(n>0,"no winner pass");
                }
                if experimental { for (lib,other) in &mut swaps {s.exchange211(lib,other);} }
                let old=''')
 p=a/'scene.rs';s=p.read_text();needle='z.set_store_action(if color.is_some() {'
 assert s.count(needle)==2
 p.write_text(s.replace(needle,'z.set_store_action(if color.is_some() && std::env::var_os("DYN_DEPTH31").is_none() {'))
 p=a/'visible31.rs'
 once(p,'    bins:Buffer,','''    bins:Buffer,
    issued:std::cell::Cell<u8>,''')
 once(p,'let this=Self{tex,pipe,bins};','let this=Self{tex,pipe,bins,issued:std::cell::Cell::new(0)};')
 once(p,'fn reset(&self) {','fn reset(&self) {\n        self.issued.set(0);')
 once(p,'let e=cmd.new_compute_command_encoder();','''assert_eq!(self.issued.replace(1+u8::from(planar)),0);
        let e=cmd.new_compute_command_encoder();''')
 once(p,'let rows=unsafe','eprintln!("V31 issued {}",self.issued.get());\n        let rows=unsafe')
if __name__=='__main__':
 msl()
 if len(sys.argv)>1:host(sys.argv[1])
