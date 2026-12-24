from pathlib import Path
import os,hashlib,difflib
d=Path(os.environ['D'])
w=Path(os.environ['W'])
p=d/'src/159'
base=Path(os.environ['O'])/'legacy/work'
m=Path('graphics/src')
lib=Path('vendor/wgpu-hal-24.0.4/src/metal')
patch=[]
def save(f,changes=(),add=''):
    orig=(base/f).read_bytes() if (base/f).is_file() else b''
    text=orig.decode().replace('\r\n','\n')
    old=text
    for a,b in changes:
        assert text.count(a)==1,(f,a,text.count(a))
        text=text.replace(a,b)
    text+=add
    patch.extend(difflib.unified_diff(old.splitlines(True),text.splitlines(True),'a/'+str(f),'b/'+str(f)))
    if b'\r\n' in orig:text=text.replace('\n','\r\n')
    (p/f).write_bytes(text.encode())
# Preserve the released 2112 cap and even-number rounding for .native.
save(Path('platform/Apple/FlightLab/Display.swift'),[
 ('if args.contains("--fine") { quality = .native }','if args.contains("--fine") || (args.contains("--duo") && param("--quality")==2) { quality = .native }'),
 ('let w = deck.args.contains("--duo") ?','let w = (deck.args.contains("--duo") && deck.quality == .native && deck.args.contains("--match-full")) ? UInt32(2853) : deck.args.contains("--duo") && deck.quality == .balanced ?'),
 ('let h = deck.args.contains("--duo") ?','let h = (deck.args.contains("--duo") && deck.quality == .native && deck.args.contains("--match-full")) ? UInt32(2007) : deck.args.contains("--duo") && deck.quality == .balanced ?'),
 ('if !idleTest && !verify { setRange(distance, save: false) }','if !idleTest && !verify { setRange(args.contains("--duo") ? 0 : distance, save: false) }')])
save(lib/'lab_meter.rs',add=(w/'graphics/src/apple/stages.rs').read_text().replace('use metal::*;','use ::metal::*;'))
save(lib/'command.rs', [('let encoder = raw.new_render_command_encoder(descriptor);','''#[cfg(target_os="ios")]
            super::lab_meter::attach(descriptor, desc.label.unwrap_or("unlabelled"));
            let encoder = raw.new_render_command_encoder(descriptor);''')])
save(lib/'mod.rs',[
 ('pub mod flight_time;','''pub mod flight_time;
#[cfg(target_os="ios")]
pub mod lab_meter;
#[cfg(target_os="ios")]
type TrialCallback = fn(&metal::CommandBufferRef, &metal::MetalDrawableRef);
#[cfg(target_os="ios")]
std::thread_local! {
    static TRIAL_CB: std::cell::Cell<Option<TrialCallback>> = const { std::cell::Cell::new(None) };
    static TRIAL_END: std::cell::Cell<Option<fn(&metal::CommandBufferRef)>> = const { std::cell::Cell::new(None) };
}
#[cfg(target_os="ios")]
pub fn observe_present(f:TrialCallback,end:fn(&metal::CommandBufferRef)) {
    TRIAL_CB.with(|c|c.set(Some(f)));
    TRIAL_END.with(|c|c.set(Some(end)));
}'''),
 ('command_buffer.set_label("(wgpu internal) Present");','''command_buffer.set_label("(wgpu internal) Present");
            #[cfg(target_os="ios")]
            if let Some(cb)=TRIAL_CB.with(|c|c.take()){cb(command_buffer,&texture.drawable);}'''),
 ('command_buffer.commit();\n\n            if texture.present_with_transaction {','''command_buffer.commit();
            #[cfg(target_os="ios")]
            if let Some(cb)=TRIAL_END.with(|c|c.take()){cb(command_buffer);}
            if texture.present_with_transaction {''')])
save(m/'gpu.rs',[
 ('c.present_mode = w::PresentMode::AutoVsync;','''c.present_mode = w::PresentMode::AutoVsync;
            #[cfg(target_os="ios")]
            if crate::mobile::survey::photos() {
                c.usage |= w::TextureUsages::COPY_SRC;
            }'''),
 ('self.terrain.borrow_mut().advance(&gpu.device, &self.land.tiles, focus, drift, crate::mobile::survey::photos());','''let settle=crate::mobile::survey::fixed();
            let mut tiles=self.terrain.borrow_mut();
            tiles.advance(&gpu.device, &self.land.tiles, focus, drift, settle);
            // In the stills-only path let 159 replan when tile costs become known.
            // Do not alter the 112 MiB budget, geometry, or moving flight schedule.
            if settle {
                for _ in 0..12 {
                    if !tiles.unsettled() {break;}
                    tiles.advance(&gpu.device, &self.land.tiles, focus, drift, true);
                }
                if tiles.unsettled(){eprintln!("Duo static tiles still pending");}
            }''')])
save(m/'mobile.rs',[
 ('Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => {', 'Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => { if lab {survey::arc_lab_missed(0); }'),
 ('Err(wgpu::SurfaceError::Timeout | wgpu::SurfaceError::Other) => {', 'Err(wgpu::SurfaceError::Timeout | wgpu::SurfaceError::Other) => { if lab {survey::arc_lab_missed(0); }'),
 ('let frame = match self.gpu.surface.as_ref().unwrap().get_current_texture() {','''let lab=survey::active();
        if lab {
            if !survey::begin(&mut self.session,self.opt.time_of_day){
                return ArcInfo{status:3,..Default::default()};
            }
            self.opt.camera=0; self.opt.fx=true; self.opt.economy=false; self.first=false;
        }
        let before=std::time::Instant::now();
        let frame = match self.gpu.surface.as_ref().unwrap().get_current_texture() {'''),
 ('        self.advance(i, false);','''        let acquired=before.elapsed().as_secs_f64()*1000.;
        if !lab { self.advance(i, false); }'''),
 ('        self.gpu.queue.submit(Some(cmd));','''        if lab {
            let cmds=wgpu::hal::metal::flight_time::track_submission(||{self.gpu.queue.submit(Some(cmd));});
            survey::submitted(cmds,self.session.sample(),self.session.rays,self.renderer.map_pending(),dim);
            survey::native_wait(acquired);
            wgpu::hal::metal::observe_present(survey::native_present,survey::complete_present);
        } else {self.gpu.queue.submit(Some(cmd));}''')])
save(m/'mobile/survey.rs',[
 ('    picture: Option<Texture>,','    picture: Option<Texture>,\n    cold_photos: Vec<Row>,'),
 ('            picture: None,','            picture: None,\n            cold_photos: Vec::new(),'),
 ('let dest = self.path.join(format!("{:02}.png", self.id));','''let cold=(self.cursor==0 || self.order[self.cursor-1]/LEGS.len()!=self.order[self.cursor]/LEGS.len()) && self.cold_photos.len()<=self.cursor/LEGS.len();
        let dir=if cold { let p=self.path.join("warmup"); fs::create_dir_all(&p)?; p } else {self.path.clone()};
        let dest=dir.join(format!("{:02}.png",self.id));'''),
 ('png.write_header()?.write_image_data(&bytes)?;\n        self.cursor += 1;', '''let mut writer=png.write_header()?;
        writer.write_image_data(&bytes)?;
        writer.finish()?;
        if cold { self.cold_photos.push(self.frames.pop().ok_or_else(||io::Error::other("missing photo stamp"))?); }
        else {self.cursor+=1;}'''),
 ('let mut out = io::BufWriter::new(fs::File::create(self.path.join("flight.csv"))?);','''if !self.cold_photos.is_empty() {
            self.write_rows(self.path.join("warmup/flight.csv"),&self.cold_photos)?;
        }
        self.write_rows(self.path.join("flight.csv"),&self.frames)
    }
    fn write_rows(&self,file:PathBuf,rows:&[Row])->io::Result<()> {
        let mut out = io::BufWriter::new(fs::File::create(file)?);'''),
 ('for r in &self.frames {','for r in rows {'),
 ('"photos" | "timing"','"photos" | "stages" | "timing"'),
 ('1,rays as u8,fx as u8,input[0]', 'if fx {1} else {2},rays as u8,fx as u8,input[0]'),
 ('let now=Instant::now();\n        if !t.advance', '''if t.diagnostic {
            if !t.initialized {
                let dev=Device::system_default().expect("Metal device");
                if let Err(e)=wgpu::hal::metal::lab_meter::begin(&dev,&t.path){
                    t.interrupted=true; t.flushed=true;
                    eprintln!("Duo save error stage counters: {e}");
                    return false;
                }
                t.initialized=true;
            }
            wgpu::hal::metal::lab_meter::clear();
        }
        let now=Instant::now();
        if !t.advance'''),
 ('    if !photos(){return;}\n    LAB.with(|l|{\n        let mut r=l.borrow_mut(); let t=r.as_mut().unwrap();\n        if let Err(e)=t.save_photo(unsafe{CommandBufferRef::from_ptr(cmd.cast())}) {','''    if !fixed(){return;}
    complete_present(unsafe{CommandBufferRef::from_ptr(cmd.cast())});
}
pub fn complete_present(cmd:&CommandBufferRef){
    if !fixed(){return;}
    LAB.with(|l|{
        let mut r=l.borrow_mut(); let t=r.as_mut().unwrap();
        if t.diagnostic {
            cmd.wait_until_completed();
            if cmd.status()==MTLCommandBufferStatus::Completed {
                wgpu::hal::metal::lab_meter::finish(t.id,t.repeat);
            } else {t.interrupted=true;}
            t.repeat+=1;
            if t.repeat>=9 {t.repeat=0;t.cursor+=1;}
            return;
        }
        if let Err(e)=t.save_photo(cmd) {''')],add='''
pub fn fixed()->bool { LAB.with(|l|l.borrow().as_ref().is_some_and(|t|t.photos||t.diagnostic)) }
#[no_mangle]
pub unsafe extern "C" fn arc_lab_composite(raw:*mut c_void) {
    if raw.is_null(){return;}
    if LAB.with(|l|l.borrow().as_ref().is_some_and(|t|t.diagnostic)){
        let p=unsafe{RenderPassDescriptorRef::from_ptr(raw.cast())};
        wgpu::hal::metal::lab_meter::attach(p,"Composite");
    }
}
pub fn native_wait(wait:f64) {
    LAB.with(|l|{
        let mut r=l.borrow_mut();let t=r.as_mut().unwrap();
        t.wait=wait;t.enc=(t.enc-wait).max(0.);
    });
}
pub fn native_present(cmd:&CommandBufferRef,drawable:&MetalDrawableRef) {
    let Some((cmds,s,rt,pending,dim))=SUB.with(|c|c.take()) else{return};
    LAB.with(|l|{
        let mut r=l.borrow_mut(); let t=r.as_mut().unwrap();
        let Some(first)=cmds.first() else {t.interrupted=true;return};
        let base=drawable.texture();
        let out=[base.width() as u32,base.height() as u32];
        if dim!=out { t.interrupted=true; eprintln!("Duo native size mismatch {dim:?} -> {out:?}"); }
        t.observe(cmd,drawable,base.device(),&s,rt,first,base,false,dim,out,pending);
    });
}
''')
save(Path('platform/Apple/FlightLab/Game.h'),add='\nvoid arc_lab_composite(void *);\n')
save(Path('platform/Apple/FlightLab/FlightFX.swift'),[
 ('      guard let enc = cmd.makeRenderCommandEncoder(descriptor: p)', '''      arc_lab_composite(Unmanaged.passUnretained(p as AnyObject).toOpaque())
      guard let enc = cmd.makeRenderCommandEncoder(descriptor: p)''')])
(d/'inputs/159-compare.patch').write_text(''.join(patch))
