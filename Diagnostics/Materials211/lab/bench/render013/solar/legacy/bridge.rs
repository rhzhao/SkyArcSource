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
    if !photos(){return;}
    LAB.with(|l|{
        let mut r=l.borrow_mut(); let t=r.as_mut().unwrap();
        if let Err(e)=t.save_photo(unsafe{CommandBufferRef::from_ptr(cmd.cast())}) {
            t.interrupted=true;
            eprintln!("Duo picture error {e}");
        }
    })
}
#[no_mangle]
pub extern "C" fn arc_lab_missed(interrupted:i32){
    LAB.with(|l|if let Some(t)=l.borrow_mut().as_mut(){if interrupted!=0{t.interrupt()}else{t.rejected()}});
}
