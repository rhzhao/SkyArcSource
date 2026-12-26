// Diagnostic copies only. No timer conclusions, snapshots, GPU work or waits.
use std::{cell::RefCell, fs::{File, OpenOptions}, io::{BufWriter, Write}, path::Path, time::Instant};
#[link(name = "proc")]
extern "C" {
    fn proc_pid_rusage(pid: i32, flavor: i32, output: *mut std::ffi::c_void) -> i32;
}
// macOS SDK sys/resource.h, struct rusage_info_v4. Static assertions in abi.c.
fn usage() -> [i64; 7] {
    let mut info = [0_u64; 37];
    // SAFETY: v4 requires 296 bytes of aligned storage. Self only.
    let rc = unsafe { proc_pid_rusage(std::process::id() as i32, 4, info.as_mut_ptr().cast()) };
    if rc != 0 {
        return [-1,-1,-1,-1,-1,-1,std::io::Error::last_os_error().raw_os_error().unwrap_or(-1) as i64];
    }
    [info[9] as i64,info[30] as i64,info[8] as i64,info[7] as i64,info[6] as i64,info[18] as i64,0]
}
// BEGIN HAL
fn native(device: &wgpu::Device) -> Option<metal::Device> {
    // SAFETY: borrow the actual wgpu device; retain the Objective-C device only
    // for the read-only MTLDevice.currentAllocatedSize getter. Never take ownership
    // of a wgpu resource. Release our retain before the flight Gpu is dropped.
    unsafe {
        device.as_hal::<wgpu::hal::api::Metal, _, _>(|d| {
            let g = d?.raw_device().try_lock()?;
            Some((*g).clone())
        })
    }
}
// END HAL
type Pair=(u64,u64);
const NONE:Pair=(0,0);
pub(crate) fn v<T>(x:&Vec<T>)->Pair {
    let n=std::mem::size_of::<T>() as u64;
    (x.len() as u64*n,x.capacity() as u64*n)
}
struct Trace {
    file:BufWriter<File>, start:Instant, seq:u64, device:Option<metal::Device>, high:i64,
    scene:i64, period:i64, view:i64, page:i64, owner:i64, frame:i64, tick:i64, selected:bool,
    broken:bool, mirror:[u64;3],
}
thread_local!{static TRACE: RefCell<Option<Trace>> = const { RefCell::new(None) };}
fn with(f:impl FnOnce(&mut Trace)) {
    TRACE.with(|s| { if let Some(t)=s.borrow_mut().as_mut(){f(t)} });
}
impl Trace {
    fn event(&mut self,name:&str,a:Pair,b:Pair,c:Pair){
        let us=self.start.elapsed().as_micros();
        let [phys,peak,rss,wired,pageins,reads,err]=usage();
        let metal=self.device.as_ref().map_or(-1,|d|d.current_allocated_size() as i64);
        self.high=self.high.max(metal);
        self.seq+=1;
        if writeln!(self.file,"{}\t{us}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{name}\t{phys}\t{peak}\t{rss}\t{wired}\t{metal}\t{}\t{pageins}\t{reads}\t{err}\t{}\t{}\t{}\t{}\t{}\t{}",
            self.seq,self.scene,self.period,self.view,self.page,self.owner,self.frame,self.tick,
            self.high,a.0,a.1,b.0,b.1,c.0,c.1).is_err(){self.broken=true}
    }
    fn mark(&mut self,name:&str){self.event(name,NONE,NONE,NONE)}
    fn flush(&mut self){ if self.file.flush().is_err(){self.broken=true} }
}
pub(crate) fn mark(name:&str){with(|x|x.mark(name))}
pub(crate) fn vecs(name:&str,a:Pair,b:Pair,c:Pair){with(|x|x.event(name,a,b,c))}
pub(crate) fn sizes(name:&str,a:u64,b:u64,c:u64){vecs(name,(a,0),(b,0),(c,0))}
pub(crate) fn page(id:usize){with(|x|{x.page=id as i64; x.owner=-1;})}
pub(crate) fn clear(){with(|x|{x.page=-1; x.owner=-1;})}
pub(crate) fn batch(id:usize){with(|x|x.owner=id as i64)}
pub(crate) struct Recorder;
pub(crate) fn begin(out:&Path,origin:&str)->Recorder {
    if std::env::var_os("SKY261_B_MEM").as_deref()==Some(std::ffi::OsStr::new("1")){
        assert!(!std::env::var("S259_CAPTURE").is_ok_and(|s|s.parse::<u64>().unwrap_or(1)!=0),"separate memory from captures");
        let file=OpenOptions::new().create_new(true).write(true).open(out.join("memory.tsv")).expect("new memory trace");
        let mut file=BufWriter::with_capacity(32768,file);
        writeln!(file,"seq\tus\tscene\tperiod\tview\tpage\towner\tframe\ttick\tphase\tphys_B\tpeak_B\trss_B\twired_B\tmetal_B\tmetal_high_sample_B\tpageins\tdiskread_B\terrno\ta_B\ta_cap_B\tb_B\tb_cap_B\tc_B\tc_cap_B").unwrap();
        let mut t=Trace{file,start:Instant::now(),seq:0,device:None,high:-1,scene:0,period:-1,view:-1,page:-1,owner:-1,frame:-1,tick:-1,selected:false,broken:false,mirror:[0;3]};
        t.mark("flight.enter");
        t.flush();
        TRACE.with(|s|assert!(s.replace(Some(t)).is_none()));
        eprintln!("[MEM261] {origin} pid={} memory.tsv diagnostic only",std::process::id());
    }
    Recorder
}
impl Drop for Recorder {
    fn drop(&mut self) {
        TRACE.with(|s|{
            if let Some(mut t)=s.take() {
                t.mark(if std::thread::panicking(){"flight.error"}else{"flight.exit"});
                t.flush();
                eprintln!("[MEM261] {} rows, write_error={}",t.seq,t.broken);
            }
        });
    }
}
pub(crate) struct Binding;
pub(crate) fn attach(device:&wgpu::Device)->Binding {
    with(|x|{
        x.device=native(device);
        if x.device.is_none(){eprintln!("[MEM261] Metal device unavailable at attach (metal_B=-1)");}
        x.mark("gpu.opened");
    });
    Binding
}
impl Drop for Binding {
    fn drop(&mut self){with(|x|{x.mark("gpu.before_drop"); x.device=None;})}
}
pub(crate) struct Scene;
pub(crate) fn scene(period:usize,id:usize)->Scene {
    with(|x|{
        x.scene+=1; x.period=period as i64; x.view=id as i64;
        x.frame=-1;x.tick=-1;x.page=-1;x.owner=-1;x.selected=false;
        x.mirror=[0;3]; x.mark("scene.begin");
    });
    Scene
}
impl Drop for Scene {
    fn drop(&mut self){with(|x|{x.page=-1;x.owner=-1;x.mark("scene.dropped");x.flush();})}
}
pub(crate) fn frame(i:usize,skip:usize,lead:usize,end:usize,stride:usize){
    with(|x|{
        x.frame=i as i64;x.tick=i as i64-lead as i64;
        x.selected=i<=skip.saturating_add(stride)||i.abs_diff(lead)<=stride||i%30==0||
           matches!(i,470|2572)||i.saturating_add(stride)>=end;
        if x.selected{x.mark("frame.begin");}
    });
}
// Count actual reflected passes independently of filter creation. At the
// existing sampled submit point, use otherwise empty auxiliary fields. No
// additional per-frame rusage call, Metal query, encoder or queue command.
pub(crate) fn mirror(filter:bool,pass:bool){
    with(|x| {
        if x.frame>=0 {
            x.mirror[0]+=1;
            x.mirror[1]+=u64::from(filter);
            x.mirror[2]+=u64::from(pass);
        }
    })
}
pub(crate) fn point(name:&str){
    with(|x|{
        if x.selected {
            if name=="frame.submitted" {
                let [calls,filter,active]=x.mirror;
                x.event(name,(calls,0),(filter,0),(active,0));
            } else { x.mark(name); }
        }
    })
}
pub(crate) fn next_page(){with(|x|{x.page=x.page.max(0)+1; x.owner=-1;})}
pub(crate) fn end_batch(){with(|x|x.owner=-1)}
