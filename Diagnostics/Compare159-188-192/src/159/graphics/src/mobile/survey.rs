//! Opt-in phone trial. Timing never reads pixels or waits for the GPU.
//! Pictures are taken on a separate pass, after the stream has settled.
use super::route::{self,LEGS};
use foreign_types::{ForeignType,ForeignTypeRef};
use crate::session::Session;
use block2::RcBlock;
use metal::*;
use objc::{class, msg_send, runtime::Object, sel, sel_impl};
use std::{
    fs,
    io::{self, Write},
    path::PathBuf,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

#[derive(Clone, Copy, Default)]
struct Stamp {
    present: Option<f64>,
    gpu: Option<(f64, f64, isize)>,
}
struct Row {
    prefix: String,
    stamp: Arc<Mutex<Stamp>>,
}
pub(super) struct Trial {
    pub photos: bool,
    pub diagnostic: bool,
    pub full_mirror: bool,
    pub mist_test:u8, flushed:bool,
    initialized: bool,
    repeat: usize,
    path: PathBuf,
    order: Vec<usize>,
    cursor: usize,
    epoch: Option<Instant>,
    end: Option<Instant>,
    pub period: u8,
    pub pose: route::Pose,
    frames: Vec<Row>,
    id: usize,
    local: f32,
    pub cpu: Instant,
    pub hud: f64,
    pub enc: f64,
    pub wait: f64,
    rejected: u32,
    interrupted: bool,
    picture: Option<Texture>,
    cold_photos: Vec<Row>,
    thermal: (isize, i8),
    checked: Option<Instant>,
}
impl Trial {
    pub fn new(args: &[String]) -> Option<Self> {
        let arg = |flag: &str| {
            args.windows(2)
                .find(|p| p[0] == flag)
                .map(|p| p[1].as_str())
        };
        let mode = arg("--duo")?;
        if !matches!(
            mode,
            "photos" | "stages" | "timing" | "city" | "check" | "shock"
        ) {
            return None;
        }
        let photos = mode == "photos";
        let mut order: Vec<_> = (0..4 * LEGS.len())
            .filter(|i| match mode {
                "city" => matches!(i % LEGS.len(), 5 | 6),
                "check" => *i == 0,
                "shock" => (i + 1) % LEGS.len() == 0,
                _ => true,
            })
            .collect();
        if let Some(p) = arg("--only-period")
            .and_then(|s| s.parse::<usize>().ok())
            .filter(|&p| p < 4)
        {
            order.retain(|i| i / LEGS.len() == p);
        }
        if let Some(n) = arg("--only-shot")
            .and_then(|s| s.parse::<usize>().ok())
            .filter(|n| (1..=4 * LEGS.len()).contains(n))
        {
            order.retain(|i| i + 1 == n);
        }
        if order.is_empty() {
            return None;
        }
        let label = arg("--run")
            .filter(|s| {
                !s.is_empty()
                    && s.len() <= 48
                    && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            })
            .unwrap_or(mode);
        let path = PathBuf::from(std::env::var_os("HOME")?)
            .join("Documents/SkyTrials")
            .join(label);
        if let Err(e) = fs::create_dir_all(&path) {
            eprintln!("Duo directory: {e}");
            return None;
        }
        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());
        Some(Self {
            photos,
            diagnostic: mode == "stages",
            full_mirror: args.iter().any(|a| a == "--full-mirror"),
            mist_test:0, flushed:false, repeat: 0,
            initialized: false,
            order,
            cursor: 0,
            epoch: None,
            end: None,
            period: 0,
            pose: route::at(0, 0.),
            path,
            frames: Vec::with_capacity(28000),
            id: 0,
            local: 0.,
            cpu: Instant::now(),
            hud: 0.,
            enc: 0.,
            wait: 0.,
            rejected: 0,
            interrupted: false,
            picture: None,
            cold_photos: Vec::new(),
            thermal: (-1, -1),
            checked: None,
        })
    }
    pub fn interrupt(&mut self) {
        if self.epoch.is_some() {
            self.interrupted = true;
        }
    }
    pub fn rejected(&mut self) {
        self.rejected += 1
    }
    // The first five legs are a single shot. Each subsequent cut gets its own warmup.
    pub fn advance(&mut self, s: &mut Session, now: Instant,current:u8) -> bool {
        self.cpu = now;
        self.hud = 0.;
        while self.cursor < self.order.len() {
            let n = self.order[self.cursor];
            let i = n % LEGS.len();
            let l = &LEGS[i];
            self.period = (n / LEGS.len()) as u8;
            if current!=self.period{self.epoch=None;return false;} let warm = route::warm(i);
            let elapsed = now
                .duration_since(*self.epoch.get_or_insert(now))
                .as_secs_f32();
            let t = if self.photos || self.diagnostic {
                l.photo
            } else {
                elapsed - warm
            };
            if t >= l.seconds {
                self.cursor += 1;
                self.epoch = Some(now - Duration::from_secs_f32(t - l.seconds));
                continue;
            }
            let id = route::number(self.period as usize, i);
            if self.id != id {
                let cut = self.id + 1 != id || warm > 0. || self.id == 0;
                if cut || self.photos || self.diagnostic {
                    *s = Session::new(10, true);
                }
                self.id = id;
                eprintln!(
                    "Duo {id:02} {} period={} thermal={}",
                    l.name, self.period, self.thermal.0
                );
            }
            route::fly(s, i, t);
            self.pose = route::at(i, t);
            self.local = t;
            if self
                .checked
                .is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5)
            {
                unsafe {
                    let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                    self.thermal = (
                        msg_send![info, thermalState],
                        msg_send![info, isLowPowerModeEnabled],
                    );
                }
                self.checked = Some(now);
            }
            return true;
        }
        false
    }
    pub fn observe(
        &mut self,
        cmd: &CommandBufferRef,
        drawable: &MetalDrawableRef,
        d: &DeviceRef,
        pose:&Sample, rays:bool, first:&CommandBufferRef,
        base: &TextureRef,
        fx: bool,
        input: [u32; 2],
        out: [u32; 2],
        stream: bool,
    ) {
        if self.photos {
            let size = [base.width() as u32, base.height() as u32];
            let Some(read) = texture(d, size,base.pixel_format(),true) else {
                eprintln!("Duo capture allocation failed");
                self.cursor += 1;
                return;
            };
            let b = cmd.new_blit_command_encoder();
            let zero = MTLOrigin { x: 0, y: 0, z: 0 };
            b.copy_from_texture(
                base,
                0,
                0,
                zero,
                MTLSize {
                    width: base.width(),
                    height: base.height(),
                    depth: 1,
                },
                &read,
                0,
                0,
                zero,
            );
            b.end_encoding();
            self.picture = Some(read);
        }
        let stamp = Arc::new(Mutex::new(Stamp::default()));
        let shown = stamp.clone();
        let presented = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let t: f64 = unsafe { msg_send![obj, presentedTime] };
            if let Ok(mut s) = shown.lock() {
                s.present = Some(t);
            }
        });
        let gpu = stamp.clone();
        let first=first.to_owned();
        let complete = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let times = unsafe {
                (
                    msg_send![first.as_ref(), GPUStartTime],
                    msg_send![obj, GPUEndTime],
                    if first.status()==MTLCommandBufferStatus::Completed{msg_send![obj, status]}else{-1},
                )
            };
            if let Ok(mut s) = gpu.lock() {
                s.gpu = Some(times);
            }
        });
        // Both Metal methods copy the blocks. Callbacks may arrive on arbitrary threads.
        unsafe {
            let p: *mut Object = std::ptr::from_ref(&*presented).cast_mut().cast();
            let _: () = msg_send![drawable,addPresentedHandler:p];
            let c: *mut Object = std::ptr::from_ref(&*complete).cast_mut().cast();
            let _: () = msg_send![cmd,addCompletedHandler:c];
        }
        let i = (self.id - 1) % LEGS.len();
        let [x, y, z] = pose.p.to_array();
        let prefix=format!("{:02},{},{},{},{:.5},{x:.3},{y:.3},{z:.3},{:.3},{:.4},{:.2},{:.2},{:.2},{:.3},{:.3},{:.3},{:.3},{},{},{},{},{},{},{},{},{},{},{},{}",
        self.id,self.period,LEGS[i].name,LEGS[i].city as u8,self.local,pose.v.length(),self.pose.mach(),self.pose.bank,self.pose.yaw,-self.pose.pitch,
        self.cpu.elapsed().as_secs_f64()*1e3,self.hud,self.enc,self.wait,
        self.thermal.0,self.thermal.1,d.current_allocated_size(),stream as u8,std::mem::take(&mut self.rejected),
        if fx {1} else {2},rays as u8,fx as u8,input[0],input[1],out[0],out[1]);
        self.frames.push(Row { prefix, stamp });
    }
    pub fn save_photo(&mut self, cmd: &CommandBufferRef) -> io::Result<()> {
        let Some(tex) = self.picture.take() else {
            return Ok(());
        };
        cmd.wait_until_completed();
        if cmd.status() != MTLCommandBufferStatus::Completed {
            return Err(io::Error::other("GPU readback failed"));
        }
        let (w, h) = (tex.width(), tex.height());
        let mut bytes = vec![0u8; (w * h * 4) as usize];
        tex.get_bytes(
            bytes.as_mut_ptr().cast(),
            w * 4,
            MTLRegion::new_2d(0, 0, w, h),
            0,
        );
        for c in bytes.chunks_exact_mut(4) {
            c.swap(0, 2)
        }
        let cold=(self.cursor==0 || self.order[self.cursor-1]/LEGS.len()!=self.order[self.cursor]/LEGS.len()) && self.cold_photos.len()<=self.cursor/LEGS.len();
        let dir=if cold { let p=self.path.join("warmup"); fs::create_dir_all(&p)?; p } else {self.path.clone()};
        let dest=dir.join(format!("{:02}.png",self.id));
        let mut png = png::Encoder::new(
            io::BufWriter::new(fs::File::create(&dest)?),
            w as u32,
            h as u32,
        );
        png.set_color(png::ColorType::Rgba);
        png.set_depth(png::BitDepth::Eight);
        png.set_compression(png::Compression::Fast);
        let mut writer=png.write_header()?;
        writer.write_image_data(&bytes)?;
        writer.finish()?;
        if cold { self.cold_photos.push(self.frames.pop().ok_or_else(||io::Error::other("missing photo stamp"))?); }
        else {self.cursor+=1;}
        Ok(())
    }
    pub fn finished(&mut self, now: Instant) -> bool {
        if now.duration_since(*self.end.get_or_insert(now)) < Duration::from_millis(800) {
            return false;
        }
        
        match self.flush() {
            Ok(()) => eprintln!(
                "Duo done rows={} interrupted={}",
                self.frames.len(),
                self.interrupted
            ),
            Err(e) => eprintln!("Duo save error {e}"),
        }
        true
    }
    fn flush(&self) -> io::Result<()> {
        if !self.cold_photos.is_empty() {
            self.write_rows(self.path.join("warmup/flight.csv"),&self.cold_photos)?;
        }
        self.write_rows(self.path.join("flight.csv"),&self.frames)
    }
    fn write_rows(&self,file:PathBuf,rows:&[Row])->io::Result<()> {
        let mut out = io::BufWriter::new(fs::File::create(file)?);
        writeln!(out,"id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror")?;
        for r in rows {
            let s = *r.stamp.lock().unwrap();
            let (a, b, code) = s.gpu.unwrap_or_default();
            writeln!(
                out,
                "{},{:.8},{a:.8},{b:.8},{code},{},{},{}",
                r.prefix,
                s.present.unwrap_or(-1.),
                self.interrupted as u8,
                self.mist_test as u8,
                self.full_mirror as u8
            )?;
        }
        out.flush()
    }
}

pub(super) fn allocate_texture(d: &DeviceRef, td: &TextureDescriptorRef) -> Option<Texture> {
    unsafe {
        let raw: *mut Object = msg_send![d,newTextureWithDescriptor:td];
        (!raw.is_null()).then(|| Texture::from_ptr(raw.cast()))
    }
}

pub(super) fn texture(
    d: &DeviceRef,
    size: [u32; 2],
    fmt: MTLPixelFormat,
    shared: bool,
) -> Option<Texture> {
    let t = TextureDescriptor::new();
    t.set_pixel_format(fmt);
    t.set_width(size[0] as u64);
    t.set_height(size[1] as u64);
    t.set_storage_mode(if shared {
        MTLStorageMode::Shared
    } else {
        MTLStorageMode::Private
    });
    t.set_usage(if shared {
        MTLTextureUsage::ShaderRead
    } else {
        MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead
    });
    allocate_texture(d, &t)
}

use super::TimeOfDay;
use crate::session::Sample;
use std::{cell::{Cell,RefCell}, ffi::c_void};
thread_local! {
    static LAB: RefCell<Option<Trial>> = RefCell::new(Trial::new(&std::env::args().collect::<Vec<_>>()));
    static CAMERA: Cell<Option<route::Pose>> = Cell::new(None);
    static SUB: RefCell<Option<(Vec<CommandBuffer>,Sample,bool,bool,[u32;2])>> = RefCell::new(None);
}
pub fn active()->bool { LAB.with(|l|l.borrow().is_some()) }
pub fn photos()->bool { LAB.with(|l|l.borrow().as_ref().is_some_and(|t|t.photos)) }
pub fn desired()->Option<TimeOfDay>{
    LAB.with(|l|{
        let r=l.borrow(); let t=r.as_ref()?;
        Some([TimeOfDay::Day,TimeOfDay::Dusk,TimeOfDay::Sunset,TimeOfDay::Night][t.order[t.cursor.min(t.order.len()-1)]/LEGS.len()])
    })
}
pub fn camera()->Option<(glam::Vec3,glam::Mat4)>{
    CAMERA.with(|p|p.get().map(|v|v.camera(2853./2007.)))
}
pub fn begin(s:&mut Session,current:TimeOfDay)->bool{
    LAB.with(|l|{
        let mut r=l.borrow_mut(); let t=r.as_mut().unwrap();
        if t.flushed {return false;}
        if t.diagnostic {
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
        if !t.advance(s,now,current as u8) {
            if t.cursor==t.order.len(){t.flushed=t.finished(now);}
            return false;
        }
        CAMERA.with(|p|p.set(Some(t.pose)));
        true
    })
}
pub fn submitted(cmds:Vec<CommandBuffer>,s:Sample,rt:bool,pending:bool,dim:[u32;2]) {
    LAB.with(|l|if let Some(t)=l.borrow_mut().as_mut(){t.enc=t.cpu.elapsed().as_secs_f64()*1000.;});
    SUB.with(|c|{ c.replace(Some((cmds,s,rt,pending,dim))); });
}
#[no_mangle]
pub unsafe extern "C" fn arc_lab_observe(cmd:*mut c_void, drawable:*mut c_void, base:*mut c_void, waited:f64) {
    let Some((cmds,s,rt,pending,dim))=SUB.with(|c|c.take()) else{return};
    LAB.with(|l|{
        let mut r=l.borrow_mut(); let Some(t)=r.as_mut() else{return};
        let Some(first)=cmds.first() else {eprintln!("Duo missing tracked scene");t.interrupted=true;return};
        let cmd=unsafe{CommandBufferRef::from_ptr(cmd.cast())};
        let drawable=unsafe{MetalDrawableRef::from_ptr(drawable.cast())};
        let base=unsafe{TextureRef::from_ptr(base.cast())};
        t.wait=waited;
        t.observe(cmd,drawable,base.device(),&s,rt,first,base,true,dim,[base.width() as u32,base.height() as u32],pending);
    })
}
#[no_mangle]
pub unsafe extern "C" fn arc_lab_committed(cmd:*mut c_void){
    if !fixed(){return;}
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
        if let Err(e)=t.save_photo(cmd) {
            t.interrupted=true;
            eprintln!("Duo picture error {e}");
        }
    })
}
#[no_mangle]
pub extern "C" fn arc_lab_missed(interrupted:i32){
    LAB.with(|l|if let Some(t)=l.borrow_mut().as_mut(){if interrupted!=0{t.interrupt()}else{t.rejected()}});
}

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
