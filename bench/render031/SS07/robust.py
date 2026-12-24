"""Second independent build. Build the acceleration structures with priority.
No shader needing the grid can run after any failed allocation. Caller retains
the original compiled pipeline, and the proof is never attached to a new scene.
"""
from pathlib import Path
import sys,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prep_host import once
from SS07.patch import D,one,host,shader,function
import re,spatial31
def launch(root):
 r=Path(root).resolve()
 assert r.parent==D and r.name.startswith(('level','dynlight','srad','allss'))
 host(r)
 a=r/'graphics/src/apple';b=r/'bench/render025'
 f=a/'trace.rs'
 once(f,'    solar31: solar31::Solar,','''    solar31: Option<solar31::Solar>,
    pending31: Option<solar31::Pending>,''')
 once(f,'        let solar31 = {','        let pending31 = {')
 once(f,'            solar31::Solar::new(d,src)?','            solar31::prepare(src)')
 once(f,'            solar31,','            solar31: None, pending31,')
 once(f,'self.solar31.clear();','if let Some(s)=&self.solar31{s.clear();}')
 once(f,'self.solar31.drain()','self.solar31.as_ref().map_or([0;8],|s|s.drain())')
 once(f,'impl Trace {','''impl Trace {
    pub(super) fn solar_enable(&mut self, d:&metal::DeviceRef)->bool{
        if let Some(cpu)=self.pending31.take(){
            self.solar31=cpu.upload(d);
        }
        self.solar31.is_some()
    }''')
 once(f,'''        enc.set_fragment_buffer(8, Some(&self.solar31.data), 0);
        enc.set_fragment_buffer(9, Some(&self.solar31.audit), 0);''','''        if let Some(s)=&self.solar31 {
            enc.set_fragment_buffer(8, Some(&s.data), 0);
            if let Some(a)=&s.audit{enc.set_fragment_buffer(9, Some(a), 0);}
        }''')
 f=a/'solar31.rs';s=f.read_text()
 s=one(s,'audit: Buffer,','audit: Option<Buffer>,')
 s=one(s,'let b=scope.spawn(||low.raster(points,right));','let b=std::thread::Builder::new().spawn_scoped(scope,||low.raster(points,right));')
 s=one(s,'b.join().ok().flatten()','b.ok().and_then(|t|t.join().ok()).flatten()')
 s=s[:s.index('impl Solar {')]+'''
pub(super) struct Pending{cpu:Vec<Bin>,casters:usize,build_ms:f64,mode:String}
pub(super) fn prepare(points:&[V])->Option<Pending>{
    let mode=std::env::var("SS07").ok()?;
    if !matches!(mode.as_str(),"1"|"coarse"|"fine"){return None;}
    if std::env::var("SS07_FAIL").as_deref()==Ok("prepare"){return None;}
    let start=std::time::Instant::now();
    let cpu=table(points,&mode)?;
    let build_ms=start.elapsed().as_secs_f64()*1000.;
    Some(Pending{cpu,casters:points.len()/3,mode,build_ms})
}
impl Pending {
    pub(super) fn upload(self,d:&DeviceRef)->Option<Solar>{
        let begin=std::time::Instant::now();
        let injected=std::env::var("SS07_FAIL").unwrap_or_default();
        if injected=="upload"{return None;}
        let data=buffer(d,bytemuck::cast_slice(&self.cpu))?;
        let audit=if std::env::var("SS07_AUDIT").as_deref()==Ok("1"){
            if injected=="audit"{return None;}
            Some(shared(d,(SHARDS*8*4) as u64).ok()?)
        }else{None};
        eprintln!("SS07 ready=true mode={} bytes={} ms={:.5} casters={} gpu_upload_ms={:.5}",self.mode,data.length(),self.build_ms,self.casters,begin.elapsed().as_secs_f64()*1000.);
        Some(Solar{data,audit})
    }
}
impl Solar {
'''+s[s.index('    // Diagnostic context only.'):]
 s=one(s,'let mut out=[0u64;8];','let mut out=[0u64;8];let Some(buf)=&self.audit else{return out;};')
 s=one(s,'pub(super) fn clear(&self){','pub(super) fn clear(&self){\n        let Some(buf)=&self.audit else{return;};')
 assert s.count('self.audit.contents()')==2
 f.write_text(s.replace('self.audit.contents()','buf.contents()'))
 once(a/'scene.rs','    pub(super) fn ss_start(&self){','''    pub(super) fn ss_init(&mut self,d:&DeviceRef)->bool {
        self.rt.as_mut().is_some_and(|(_,tr)|tr.solar_enable(d))
    }
    pub(super) fn ss_code(lib:&str, src:String, ready:bool)->String {
        if !src.contains("inline int solar31(") {return src;}
        if ready && (!src.contains("ssCount [[buffer(9)]]") ||
            std::env::var("SS07_AUDIT").as_deref()==Ok("1")) {return src;}
        eprintln!("SS07 bypass {} table unavailable, retaining original RT",lib);
        let base=std::path::PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/Metal217/proof/AA");
        let text=std::fs::read_to_string(base.join(format!("{lib}.metal"))).unwrap();
        assert!(!text.contains("solar31(") && text.contains("tracer.intersect("));
        text
    }
    pub(super) fn ss_start(&self){''')
 for name in ['nora.rs','replay.rs']:
  f=b/name
  once(f,'        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();','''        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();''')
  once(f,'        let t=Targets::new(&d,[w,h]).unwrap();','''        let t=Targets::new(&d,[w,h]).unwrap();
        let ready31=scene.ss_init(&d);
        assert!(scene.supports_rt());''')
  once(f,'let code=fs::read_to_string(src.join(format!("{lib}.metal"))).unwrap();','let code=Scene::ss_code(lib,fs::read_to_string(src.join(format!("{lib}.metal"))).unwrap(),ready31);')
  if name=='replay.rs':
   once(f,'let base=fs::read_to_string(PathBuf::from(dir).join(format!("{lib}.metal"))).unwrap();','let base=Scene::ss_code(lib,fs::read_to_string(PathBuf::from(dir).join(format!("{lib}.metal"))).unwrap(),ready31);')
  once(f,'env::var_os("SS07_AUDIT").map','env::var("SS07_AUDIT").ok().filter(|v|v=="1").map')
 spatial31.apply(r)
def protect(src,mode):
 s=shader(src,mode)
 old=function(s,'town_sun')
 j=old.index('    if ((dist_5')
 k=old.index('    metal::float4 _e57 = g.sun;',j)
 assert '24576.0' in old[j:k]and 'cell_1' in old[j:k]
 # Match coefficients before any use of the old packed map. A direction that
 # does not match the current snapshot falls back to the entire 1150m segment.
 gate='''    if (dist_5 > 3250.0f) return 1.0f;
    const uint sun31=g.sun.y>0.5f ? 0u:4u;
    device const metal::float4 *slots31=reinterpret_cast<device const metal::float4 *>(ssData);
    const metal::float4 dir31=slots31[sun31];
    const bool match31=dir31.w>=16.0f && metal::all(as_type<metal::uint3>(dir31.xyz)==as_type<metal::uint3>(g.sun.xyz));
    if (match31 && metal::all(metal::abs(p_24.xz)<metal::float2(24576.0f))) {
        const metal::uint2 cell31=static_cast<metal::uint2>((p_24.xz + metal::float2(24576.0f)) / metal::float2(64.0f));
        if (metal::all(cell31<metal::uint2(768u))) {
            const uint limits31=static_cast<uint>(blocks[cell31.x+768u*cell31.y].z);
            const uint cap31=sun31==0u ? (limits31&4095u) : (limits31>>12u);
            if (cap31<4095u && p_24.y >= float(cap31)-8.f) return 1.f;
        }
    }
'''
 new=old[:j]+gate+old[k:]
 return one(s,old,new)
def lamps(src,mode):
 if 'float town_sun('in src and 'tracer.intersect('in src:return protect(src,mode)
 return src
def grow(prefix,base='AA'):
 paths=list((D/'proof'/base).glob('*.metal'));assert len(paths)==7
 for m in ['audit','use','lit','dark']:
  target=D/'proof'/(prefix+m)
  code={p.name:lamps(p.read_text(),m) for p in paths}
  assert sum('solar31(' in z for z in code.values())==5
  if target.exists():assert all((target/k).read_text()==v for k,v in code.items())
  else:
   target.mkdir()
   for k,v in code.items():(target/k).write_text(v)
if __name__=='__main__':
 if sys.argv[1]=='make':grow('Ss2')
 else:launch(sys.argv[1])
