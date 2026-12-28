//! Runtime flight recorder for native Dev and A1. Timestamps are Core Animation
//! seconds, except for the simulator clock. No images, motion history surfaces,
//! command buffers or drawables are retained. Never wait on the render thread.
//! The HUD is still submission FPS. Only a positive presentedTime is a display.
use super::{pacing, render::View};
use crate::session::Session;
use block2::RcBlock;
use metal::{CommandBufferRef, MetalDrawableRef};
use objc::{class, msg_send, runtime::Object, sel, sel_impl};
use std::{
    fs::{self, File, OpenOptions},
    io::{self, BufWriter, Read, Seek, Write},
    os::unix::fs::MetadataExt,
    path::{Path, PathBuf},
    sync::{atomic::{AtomicU64, Ordering}, mpsc::{sync_channel, SyncSender}, Arc},
    time::{Duration, Instant},
};
const PAGE: usize = 48;
const QUEUE: usize = 8;
const SLOT_BYTES: u64 = 8 * 1024 * 1024;
const SLOTS: usize = 8;
const HEADER:&str=concat!(
    "skyarc_v1,build,segment,attempt,submission,event,dropped,marker,live,aircraft,route,view,period,weather,quality,rt,t2,reset,phase,w,h,out_w,out_h,thermal,low_power,",
    "target_s,callback_s,frame_s,begin_s,poll_end_s,sim_end_s,prepare_s,acquire_s,acquired_s,commit_s,cpu_end_s,gpu_start_s,gpu_end_s,complete_cb_s,present_s,present_cb_s,status,",
    "elapsed_ms,interval_ms,jitter_ms,step_error_ms,wait_ms,work_ms,gpu_ms,delivery_ms,queued,wall_ms,step_ms,tick,blend,sim_s,x,y,z,vx,vy,vz,eye_x,eye_y,eye_z,look_x,look_y,look_z,up_x,up_y,up_z,",
    "qx,qy,qz,qw,agl,input_serial,input_s,pitch,roll,yaw,lever,hud,hud_ms,safe_area,dirty,stream,uploads,bytes,planar,clear_pair,batches,triangles,replaced,stale,late,allocated_bytes\n"
);
#[derive(Default)]
struct Stamp {
    gpu_start: AtomicU64, gpu_end: AtomicU64, complete: AtomicU64, status: AtomicU64,
    present: AtomicU64, shown: AtomicU64,
}
#[derive(Default)]
pub(super) struct Frame {
    serial:u64, segment:u64, submit:u64, dropped:u64, marker:u8,
    pub event: &'static str, pub wall:f64, pub step:f64, pub begin:f64, pub polled:f64, pub simulated:f64,
    pub prepare:f64, pub acquire:f64, pub acquired:f64, pub commit:f64, end:f64,
    host:f64, target:f64, callback:f64, queued:u64, replaced:u64, stale:u64, late:u64,
    thermal:isize, low:i8, safe:u8, input_serial:u64, input_time:f64,
    pub dirty:bool, pub hud:u8, pub hud_ms:f64, pub live:bool, pub jet:u8, pub route:usize, pub view:u8,
    pub period:u8, pub weather:u8, pub quality:u8, pub rt:bool, pub temporal:bool, pub reset:bool, pub phase:u8,
    pub input:[u32;2],pub output:[u32;2], pub tick:u32,pub blend:f32,pub sim:f32,
    pub pos:[f32;3],pub vel:[f32;3],pub eye:[f32;3],pub look:[f32;3],pub up:[f32;3],pub q:[f32;4],pub agl:f32,
    pub axes:[f64;3],pub lever:f64,pub streaming:bool,pub uploads:u32,pub bytes:u64,pub planar:bool,
    pub clear:bool,pub batches:u32,pub triangles:u64,pub allocated:u64, stamp:Option<Arc<Stamp>>,
}
impl Frame {
    pub fn pose(&mut self, v:&View,s:&Session,input:sky_sim::PilotInput) {
        self.simulated=pacing::seconds();
        self.live=s.live; self.jet=if s.is_quad(){0}else if s.is_arc49(){49}else{7};
        self.route=s.demo;self.view=v.camera; self.period=v.period; self.weather=s.weather; self.quality=v.quality;
        self.tick=s.cur().tick; self.blend=s.blend; self.sim=v.pose.time;
        self.pos=v.pose.p.to_array(); self.vel=v.pose.v.to_array(); self.eye=v.eye.to_array();
        self.look=v.vp.row(3).truncate().normalize_or_zero().to_array();
        self.up=v.vp.row(1).truncate().normalize_or_zero().to_array();
        self.q=v.pose.q.to_array();self.agl=v.pose.power[3];self.axes=input.axes;self.lever=s.cur().extra[0];
    }
    pub fn observe(&mut self,cmd:&CommandBufferRef,drawable:&MetalDrawableRef) {
        // Each pair of callbacks owns its own record. A delayed completion
        // cannot update a newly reused slot, flight, surface or generation.
        let s=Arc::new(Stamp::default());
        let a=s.clone();
        let shown=RcBlock::new(move |raw:*mut std::ffi::c_void| {
            let at=pacing::seconds();
            let t:f64=unsafe{msg_send![raw.cast::<Object>(),presentedTime]};
            a.present.store(t.to_bits(),Ordering::Relaxed);
            a.shown.store(at.to_bits(),Ordering::Release);
        });
        let b=s.clone();
        let done=RcBlock::new(move |raw:*mut std::ffi::c_void| {
            let at=pacing::seconds();
            let obj=raw.cast::<Object>();
            let (start,end,code):(f64,f64,u64)=unsafe{(msg_send![obj,GPUStartTime],msg_send![obj,GPUEndTime],msg_send![obj,status])};
            b.gpu_start.store(start.to_bits(),Ordering::Relaxed);
            b.gpu_end.store(end.to_bits(),Ordering::Relaxed);
            b.status.store(code,Ordering::Relaxed);
            b.complete.store(at.to_bits(),Ordering::Release);
        });
        // Both methods copy the block. No render-thread or UI references.
        unsafe{
            let a:*mut Object=std::ptr::from_ref(&*shown).cast_mut().cast();
            let b:*mut Object=std::ptr::from_ref(&*done).cast_mut().cast();
            let _:()=msg_send![drawable,addPresentedHandler:a];
            let _:()=msg_send![cmd,addCompletedHandler:b];
        }
        self.stamp=Some(s);
        self.commit=pacing::seconds();
        self.event="submitted";
    }
}

enum Msg { Page(Vec<Frame>), Seal(u64,u64) }
#[derive(Default)]
pub(super) struct Recorder {
    tx:Option<SyncSender<Msg>>, page:Vec<Frame>, count:u64, submits:u64, segment:u64, dropped:u64,
    therm:(isize,i8), sampled:f64, pub host:f64, pub safe:u8, input_serial:u64,input_time:f64,
}
impl Recorder {
    pub fn new(args:&[String])->Self{
        if args.iter().any(|a|matches!(a.as_str(),"--verify"|"--verify-tour"|"--check-reflight"|"--map-only")){return Self::default()}
        let mut trial=None;
        if let Some(p)=args.windows(2).find(|a|a[0]=="--duo"){
            if !matches!(p[1].as_str(),"nora"|"coast"|"timing"|"city"|"shock"|"check"){return Self::default()}
            trial=args.windows(2).find(|a|a[0]=="--run").map(|a|a[1].clone());
        }
        #[cfg(feature="jitter-lab")]
        {
            if args.iter().any(|a|a=="--j-no-trace"){return Self::default()}
            if let Some(p)=args.windows(2).find(|a|a[0]=="--j-live"){trial=Some(p[1].clone())}
        }
        if trial.as_ref().is_some_and(|s| s.is_empty() || s.len()>48 ||
            !s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b,b'-'|b'_'))) {return Self::default()}
        let (tx,rx)=sync_channel(QUEUE);
        if std::thread::Builder::new().name("skyarc-cadence".into()).spawn(move||{
            let run=|| -> io::Result<()>{
                let mut output=None;
                while let Ok(msg)=rx.recv(){
                    match msg {
                        Msg::Page(rows)=>{
                            let w=match &mut output{Some(w)=>w,None=>output.insert(Log::new(trial.as_deref())?)};
                            w.page(rows)?;
                        }
                        Msg::Seal(count,dropped)=>{
                            if let Some(w)=&mut output{w.out.flush()?}
                            if trial.is_some(){eprintln!("SkyArc cadence sealed attempts={count} dropped={dropped}")}
                        }
                    }
                }
                Ok(())
            };
            if let Err(e)=run(){eprintln!("SkyArc cadence unavailable {:?}",e.kind());}
        }).is_err(){return Self::default()}
        Self{tx:Some(tx),page:Vec::with_capacity(PAGE),..Self::default()}
    }
    pub fn input(&mut self){
        if self.tx.is_some(){self.input_time=pacing::seconds();self.input_serial+=1}
    }
    pub fn begin(&mut self,update:Option<&pacing::Update>,queued:u64,wall:Duration,marker:u8)->Option<Frame>{
        self.tx.as_ref()?;
        let begin=pacing::seconds();
        if begin-self.sampled>=0.5 || self.sampled==0.{
            unsafe {
                let info:*mut Object=msg_send![class!(NSProcessInfo),processInfo];
                self.therm=(msg_send![info,thermalState],msg_send![info,isLowPowerModeEnabled]);
            }
            self.sampled=begin;
        }
        self.count+=1;
        Some(Frame{
           serial:self.count, segment:self.segment, dropped:self.dropped,marker,begin,queued,
           wall:wall.as_secs_f64()*1e3,thermal:self.therm.0,low:self.therm.1,
           target:update.map_or(0.,|u|u.presentation), callback:update.map_or(0.,|u|u.callback),
           replaced:update.map_or(0,|u|u.replaced),stale:update.map_or(0,|u|u.stale),late:update.map_or(0,|u|u.late),
           host:self.host,safe:self.safe, event:"before_draw", ..Frame::default()
        })
    }
    pub fn push(&mut self,mut frame:Frame) {
        frame.end=pacing::seconds();frame.input_serial=self.input_serial;frame.input_time=self.input_time;
        if frame.stamp.is_some(){self.submits+=1;frame.submit=self.submits;}
        self.page.push(frame);
        if self.page.len()>=PAGE { self.send() }
    }
    fn send(&mut self){
        if self.page.is_empty(){return}
        let rows=std::mem::replace(&mut self.page,Vec::with_capacity(PAGE));
        if let Some(tx)=&self.tx{
            let n=rows.len() as u64;
            if tx.try_send(Msg::Page(rows)).is_err(){
                self.dropped+=n;
                if self.dropped==n{eprintln!("SkyArc cadence queue unavailable");}
            }
        }
    }
    pub fn boundary(&mut self){
        self.send();self.segment+=1;
    }
    pub fn seal(&mut self){
        self.boundary();
        if let Some(tx)=&self.tx {let _=tx.try_send(Msg::Seal(self.count,self.dropped));}
    }
    pub fn mark(&self,f:&mut Frame,marker:u8){f.marker=marker;}
}
impl Drop for Recorder {fn drop(&mut self){self.boundary();}}
#[derive(Default)]
struct Prior { generation:u64, id:u64, at:f64, gap:f64, sim:f64 }
fn valid(t:f64)->bool{t.is_finite() && t>0.}
fn delta(a:f64,b:f64)->f64{if valid(a)&&valid(b)&&b>=a{(b-a)*1e3}else{f64::NAN}}
impl Prior {
    fn gaps(&mut self,frame:&Frame,p:f64)->(f64,f64,f64){
        if frame.submit==0{return (f64::NAN,f64::NAN,f64::NAN)}
        let gap=if self.generation==frame.segment && self.id+1==frame.submit && p>self.at{delta(self.at,p)}else{f64::NAN};
        let jitter=gap-self.gap;
        let error=if frame.sim as f64>=self.sim{(frame.sim as f64-self.sim)*1e3-gap}else{f64::NAN};
        *self=Self{generation:frame.segment,id:frame.submit,at:p,gap,sim:frame.sim as f64};
        (gap,jitter,error)
    }
}
fn home()->io::Result<PathBuf>{
    std::env::var_os("HOME").map(PathBuf::from).ok_or_else(||io::Error::other("no home"))
}
fn dir()->io::Result<PathBuf>{
    #[cfg(target_os="ios")]
    {Ok(home()?.join("Documents/SkyFramePacing"))}
    #[cfg(target_os="macos")]
    {
        let root=if let Some(p)=std::env::var_os("SKYARC_CADENCE_DIR"){PathBuf::from(p)}
        else if Path::new("/Volumes/SkyArcStorage").metadata().is_ok_and(|m|Path::new("/Volumes").metadata().is_ok_and(|v|v.dev()!=m.dev())){
            PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/FrameCadence")
        }else if std::env::current_exe()?.starts_with("/Volumes"){
            return Err(io::Error::other("missing project mount"))
        }else{home()?.join("Library/Caches/org.skyarc.flightlab/FrameCadence")};
        if !root.is_absolute() || root.components().any(|c|matches!(c,std::path::Component::ParentDir)){return Err(io::Error::other("invalid log root"))}
        if let Ok(p)=root.strip_prefix("/Volumes"){
            let volume=Path::new("/Volumes").join(p.iter().next().ok_or_else(||io::Error::other("empty volume"))?);
            if volume.symlink_metadata()?.dev()==Path::new("/Volumes").metadata()?.dev(){return Err(io::Error::other("volume not mounted"))}
        }
        Ok(root.join(if cfg!(feature="moire-dev"){"Dev-Apple"}else{"A1"}))
    }
}
fn slot(root:&Path)->io::Result<File>{
    let mut paths:Vec<_>=(0..SLOTS).map(|i|{let p=root.join(format!("frames-v1-{i}.csv"));(p.symlink_metadata().and_then(|m|m.modified()).ok(),p)}).collect();
    paths.sort_by_key(|t|t.0);
    for (_,p) in paths {
        let (mut f,new)=match OpenOptions::new().read(true).write(true).create_new(true).open(&p){
            Ok(f)=>(f,true),
            Err(e) if e.kind()==io::ErrorKind::AlreadyExists=>{
                if !p.symlink_metadata()?.is_file(){continue}
                let Ok(f)=OpenOptions::new().read(true).write(true).open(&p) else{continue};
                (f,false)
            }
            Err(e)=>return Err(e)
        };
        if f.try_lock().is_err() || f.metadata()?.nlink()!=1 {continue}
        if !new{
            let mut h=[0u8;HEADER.len()];
            if f.read_exact(&mut h).is_err() || h!=HEADER.as_bytes(){continue}
            f.rewind()?;f.set_len(0)?;
        }
        return Ok(f)
    }
    Err(io::Error::other("no free pacing log slots"))
}
struct Log{root:Option<PathBuf>,out:BufWriter<File>,bytes:u64,prev:Prior,origin:f64}
impl Log{
    fn new(label:Option<&str>)->io::Result<Self>{
        let (root,file)=if let Some(label)=label{
            let dir=home()?.join("Documents/SkyTrials").join(label);
            fs::create_dir_all(&dir)?;
            (None,OpenOptions::new().create(true).write(true).truncate(true).open(dir.join("cadence.csv"))?)
        }else{
            let root=dir()?;
            fs::create_dir_all(&root)?;
            if !root.symlink_metadata()?.is_dir(){return Err(io::Error::other("pacing directory"))}
            let f=slot(&root)?;
            (Some(root),f)
        };
        let mut out=BufWriter::with_capacity(65536,file);
        out.write_all(HEADER.as_bytes())?;
        Ok(Self{root,out,bytes:HEADER.len() as u64,prev:Prior{gap:f64::NAN,..Prior::default()},origin:0.})
    }
    fn page(&mut self,rows:Vec<Frame>)->io::Result<()>{
        let limit=Instant::now()+Duration::from_millis(450);
        for f in rows {
            let mut p=f64::NAN;let mut shown=f64::NAN;let mut a=f64::NAN;let mut b=f64::NAN;let mut done=f64::NAN;let mut code=0;
            if let Some(s)=&f.stamp{
                // Only the I/O worker may wait for final receipts. Never
                // extrapolate a missing timestamp or bridge across it.
                loop{
                    let read=|t:&AtomicU64|f64::from_bits(t.load(Ordering::Acquire));
                    done=read(&s.complete);shown=read(&s.shown);
                    if done>0.{a=read(&s.gpu_start);b=read(&s.gpu_end);code=s.status.load(Ordering::Relaxed);}
                    if shown>0.{p=read(&s.present);}
                    if (shown>0. && done>0.) || Instant::now()>=limit {break}
                    std::thread::sleep(Duration::from_millis(2));
                }
            }
            let (interval,jitter,error)=self.prev.gaps(&f,p);
            if self.origin==0.{self.origin=f.begin}
            let wait=delta(f.acquire,f.acquired);
            let work=delta(f.begin,f.end)-if wait.is_finite(){wait}else{0.};
            let x=&mut self.out;
            macro_rules! emit { ($($n:expr),+) => {$(write!(x,"{},",$n)?;)+} }
            macro_rules! time { ($($n:expr),+) => {$(write!(x,"{:.8},",$n)?;)+} }
            emit!(env!("CARGO_PKG_VERSION"),env!("SKYARC_APPLE_BUILD"),f.segment,f.serial,f.submit,f.event,f.dropped,f.marker,f.live as u8,f.jet,f.route,f.view,f.period,f.weather,f.quality,f.rt as u8,f.temporal as u8,f.reset as u8,f.phase,f.input[0],f.input[1],f.output[0],f.output[1],f.thermal,f.low);
            time!(f.target,f.callback,f.host,f.begin,f.polled,f.simulated,f.prepare,f.acquire,f.acquired,f.commit,f.end,a,b,done,p,shown);
            emit!(code);
            time!((f.begin-self.origin)*1e3,interval,jitter,error,wait,work,delta(a,b),delta(b,p));
            emit!(f.queued); time!(f.wall,f.step);emit!(f.tick,f.blend,f.sim);
            for v in [f.pos.as_slice(),&f.vel,&f.eye,&f.look,&f.up,&f.q] {for n in v{write!(x,"{n},")?;}}
            emit!(f.agl,f.input_serial);time!(f.input_time);emit!(f.axes[0],f.axes[1],f.axes[2],f.lever,f.hud);time!(f.hud_ms);
            emit!(f.safe,f.dirty as u8,f.streaming as u8,f.uploads,f.bytes,f.planar as u8,f.clear as u8,f.batches,f.triangles,f.replaced,f.stale,f.late);
            writeln!(x,"{}",f.allocated)?;
        }
        self.out.flush()?;
        self.bytes=self.out.get_ref().metadata()?.len();
        if self.bytes>=SLOT_BYTES{
            if let Some(dir)=&self.root{
                self.out=BufWriter::with_capacity(65536,slot(dir)?);
                self.out.write_all(HEADER.as_bytes())?;
                self.bytes=HEADER.len() as u64;
            }
        }
        Ok(())
    }
}

#[cfg(test)]mod tests{
    use super::*;
    #[test]fn cadence_tracks_submission_order_and_rejects_gaps(){
        let mut p=Prior::default();
        let mut f=Frame{submit:1,segment:1,sim:0.,..Default::default()};
        assert!(p.gaps(&f,10.).0.is_nan());
        f.submit+=1;f.sim=0.02;
        let (d,j,e)=p.gaps(&f,10.02);
        assert!((d-20.).abs()<1e-7&&j.is_nan()&&e.abs()<0.0001);
        f.submit+=1;f.sim=0.04;
        let (_,j,e)=p.gaps(&f,10.05);
        assert!((j-10.).abs()<1e-6&&(e+10.).abs()<0.0001);
        f.submit+=1;assert!(p.gaps(&f,0.).0.is_nan());
        f.submit+=1;assert!(p.gaps(&f,10.09).0.is_nan());
        f.submit+=2;assert!(p.gaps(&f,10.11).0.is_nan());
        f.segment+=1;f.submit+=1;assert!(p.gaps(&f,10.13).0.is_nan());
    }
}
