"""Generate a separate Mac instrument that keeps the primary frame output and
the input traces of all opaque scene reflections at the same time. No device hooks."""
import sys,os,shutil,subprocess
from pathlib import Path
D=Path(os.environ["D"]);K=Path(os.environ['K'])
sys.path.insert(0,str(K))
from prep_host import apply as base,once
def generate(root,queue=False,proof=False):
 assert root.name.startswith('glass') and root.resolve().parent==D
 if root.exists():raise RuntimeError('fresh host only')
 subprocess.run(['cp','-cR',D/'template',root],check=True)
 base(root)
 x=root/'graphics/src/apple'
 p=x/'pipeline.rs'
 once(p,'fn make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool) -> Result<Pipe, String> {','''fn make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool) -> Result<Pipe, String> {
    measured_make(d, lib, vs, fs, alpha, false)
}
pub(super) const AUDIT_FORMATS:[MTLPixelFormat;3]=[MTLPixelFormat::RGBA32Uint,MTLPixelFormat::RGBA32Uint,MTLPixelFormat::RG32Uint];
fn measured_make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, audit:bool) -> Result<Pipe, String> {''')
 once(p,'    d.new_render_pipeline_state(&p)','''    if audit && !fs.is_empty() && !matches!(fs,"cloud_fs"|"shock_fs"|"leaf_fs"|"solar_depth"|"fs"|"compose_fs") {
        for (i,fmt) in AUDIT_FORMATS.iter().enumerate() {
            let c=p.color_attachments().object_at(i as u64+1).unwrap();
            c.set_pixel_format(*fmt);
            if alpha {c.set_write_mask(MTLColorWriteMask::None);}
        }
    }
    d.new_render_pipeline_state(&p)''')
 once(p,'        let pipe = |vs, fs| make(d, &shader, vs, fs, false);','''        let audit=src.contains("struct AuditG02");
        let pipe = |vs, fs| measured_make(d, &shader, vs, fs, false,audit);''')
 once(p,'let alpha = |vs, fs| make(d, &shader, vs, fs, true);','let alpha = |vs, fs| measured_make(d, &shader, vs, fs, true,audit);')
 once(x/'ray.rs','    structure: AccelerationStructure,','    pub(super) structure: AccelerationStructure,')
 once(x/'trace.rs','impl Trace {','''impl Trace {
    pub(super) fn city_as(&self) -> &metal::AccelerationStructureRef {&self.rays.structure}''')
 p=x/'scene.rs'
 once(p,'pub(super) struct Scene {','''pub(super) struct Scene {
    pub(super) primary217:Option<Programs>,
    pub(super) audit:Option<g02::Audit>,''')
 once(p,'            mist_test: MistTest::Normal,','''            primary217:None, audit:None,
            mist_test: MistTest::Normal,''')
 # New variant of render encoder only for primary when tracking the actual winning reflection.
 s=p.read_text();old=s[s.index("fn begin_pass<'a>"):s.index('fn view_time(')]
 new=old.replace("fn begin_pass<'a>(","fn audit_pass<'a>(\n    audit:&g02::Audit,")
 new=new.replace('    if let Some(t) = depth {','''    for (i,tex) in audit.textures.iter().enumerate() {
        let c=pass.color_attachments().object_at(1+i as u64).unwrap();
        c.set_texture(Some(tex));
        c.set_load_action(MTLLoadAction::Clear);c.set_store_action(MTLStoreAction::Store);
        c.set_clear_color(MTLClearColor::new(0.,0.,0.,0.));
    }
    if let Some(t) = depth {''')
 once(p,old,old+new)
 once(p,'        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));','''        let pipes=self.primary217.as_ref().unwrap_or(pipes);
        let e = if let Some(track)=&self.audit {
            audit_pass(track,cmd,"Survey and flight",Some(&t.image),Some(&t.depth),measured)
        } else {pass("Survey and flight", Some(&t.image), Some(&t.depth))};''')
 once(p,'        let e = pass("Edge AA and grade", Some(&t.color), None);','''        if let Some(audit)=&self.audit {
            if measured && audit.selected {
                audit.encode(cmd,self.rt.as_ref().unwrap().1.city_as());
            }
        }
        let e = pass("Edge AA and grade", Some(&t.color), None);''')
 with p.open('a') as f:f.write('\n#[path="g02.rs"] pub(super) mod g02;\n')
 audit=(K/'G02/g02.rs').read_text()
 if queue:
  shutil.copyfile(K/'Q03/probe.rs',x/'rqueue.rs')
  audit='#[path="rqueue.rs"] mod rqueue;\n'+audit.replace('// G03FIELD','queue:Option<rqueue::Probe>,').replace('// G03INIT','queue:if mode.starts_with("q_") {Some(rqueue::Probe::new(d,size,out,&src,&mode[2..]))}else{None},').replace('// G03ENCODE','if let Some(q)=&self.queue {q.encode(cmd,self.textures.each_ref().map(|t| t.as_ref()),city); return;}').replace('// G03REPORT','if let Some(q)=self.queue.as_mut(){q.report(frame);return;}')
 if proof:
  shutil.copyfile(K/'BOUND/bounds.rs',x/'bounds.rs')
  once(x/'trace.rs','pub(super) struct Trace {','''#[path="bounds.rs"] mod bounds;
pub(super) struct Trace {
    pub(super) bounds: Option<Buffer>,''')
  once(x/'trace.rs','        let rays = Rays::build_buffer(d, q, gate, points, total)?;', '''        let bounds = if std::env::var_os("G02_BOUNDS").is_some() {
            let start=std::time::Instant::now();
            let pts=unsafe{std::slice::from_raw_parts(points.contents().cast::<[f32;3]>(),total*3)};
            let b=bounds::build(d,pts);eprintln!("G02 bounds {} bytes {:?} n={total}",b.length(),start.elapsed());Some(b)
        }else{None};
        let rays = Rays::build_buffer(d, q, gate, points, total)?;''')
  once(x/'trace.rs','Ok(Trace {','Ok(Trace {\n            bounds,')
  once(p,'audit.encode(cmd,self.rt.as_ref().unwrap().1.city_as());','audit.encode(cmd,self.rt.as_ref().unwrap().1.city_as(),self.rt.as_ref().unwrap().1.bounds.as_deref());')
  audit=audit.replace('city:&AccelerationStructureRef)','city:&AccelerationStructureRef,bounds:Option<&BufferRef>)').replace('// BOUNDBIND','if let Some(b)=bounds{e.set_buffer(5,Some(b),0);}')
 (x/'g02.rs').write_text(audit)
 t=root/'bench/render025/nora.rs'
 once(t,'        scene.exchange211(lib,&mut alt);','''        if code.contains("struct AuditG02"){
            scene.primary217=Some(alt);
            scene.audit=Some(super::scene::g02::Audit::new(&d,[w,h],&dst));
        }else{scene.exchange211(lib,&mut alt);}''')
 once(t,'                if stage {stages::clear();}', '''                if let Some(a)=scene.audit.as_mut(){ a.selected=a.choose(frame); }
                if stage {stages::clear();}''')
 once(t,'                if let Some(r)=read {','''                if let Some(a)=scene.audit.as_mut(){if a.selected { a.report(frame); }}
                if let Some(r)=read {''')
 # For settled benchmarks run the instrumented variant on both slots; the new capture sees the same frame twice.
 p=root/'bench/render025/replay.rs'
 once(p,'                    let mut images=Vec::new();','''                    if env::var_os("G02_MODE").is_some(){
                        assert_ne!(env::var("G02_MODE").unwrap(),"off");
                        let probe=fs::read_to_string(src.join(format!("{lib}.metal"))).unwrap();
                        assert!(probe.contains("struct AuditG02"));
                        scene.primary217=Some(Programs::experiment(&d,&probe).unwrap());
                        if scene.audit.is_none(){scene.audit=Some(super::scene::g02::Audit::new(&d,[w,h],&dst));}
                        scene.audit.as_mut().unwrap().selected=true;
                    }
                    let mut images=Vec::new();''')
 assert p.read_text().count("if arm=='B' {scene.exchange211(lib,other);}")==2
 p.write_text(p.read_text().replace("if arm=='B' {scene.exchange211(lib,other);}","if arm=='B' && scene.audit.is_none() {scene.exchange211(lib,other);}"))
 once(p,'                                    if let Some(r)=read {images.push(pixels211(r));}', '''                                    if let Some(a)=scene.audit.as_mut(){ if idx>=warm { a.report((id*10000+serial) as i32); } }
                                    if let Some(r)=read {images.push(pixels211(r));}''')
if __name__=='__main__':generate(D/sys.argv[1],'queue' in sys.argv,'proof' in sys.argv)
