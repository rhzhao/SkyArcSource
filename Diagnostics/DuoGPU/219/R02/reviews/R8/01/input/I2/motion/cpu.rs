// Standalone CPU substitute. The generated source inserts the real parser,
// capture predicate, readback gate and save_photo from the transformed R3.
use std::{io::{self,Write},path::PathBuf,sync::atomic::{AtomicUsize,Ordering::Relaxed}};
static FAIL_FLUSH: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
static READS: AtomicUsize = AtomicUsize::new(0);
static ENCODES: AtomicUsize = AtomicUsize::new(0);
mod nora { /*ROUTE*/ }
/*PARSER*/
mod fs {
    use std::{cell::RefCell,collections::HashMap,io,path::{Path,PathBuf}};
    thread_local!{pub static FILES: RefCell<HashMap<PathBuf,Vec<u8>>> = RefCell::new(HashMap::new());}
    pub struct File(PathBuf);
    impl File {
        pub fn create(p:&Path) -> io::Result<Self> {
            FILES.with(|f|assert!(f.borrow_mut().insert(p.to_owned(),vec![]).is_none()));
            Ok(Self(p.to_owned()))
        }
    }
    impl io::Write for File {
        fn write(&mut self, data:&[u8])->io::Result<usize>{
            FILES.with(|f|f.borrow_mut().get_mut(&self.0).unwrap().extend(data));
            Ok(data.len())
        }
        fn flush(&mut self)->io::Result<()>{
            if super::FAIL_FLUSH.swap(false,super::Relaxed){return Err(io::Error::other("simulated flush error"));}
            Ok(())
        }
    }
    pub fn copy(src:&Path,dest:PathBuf)->io::Result<u64>{
        FILES.with(|f|{
            let mut files=f.borrow_mut();
            let bytes=files[src].clone();
            assert!(files.insert(dest,bytes).is_none());
        });
        Ok(4)
    }
    pub fn create_dir_all(_: &Path)->io::Result<()>{panic!("unexpected cold frame")}
}
mod png {
    use super::*;
    pub enum ColorType{Rgba}
    pub enum BitDepth{Eight}
    pub enum Compression{Fast}
    pub struct Encoder<W:Write>(W);
    impl<W:Write> Encoder<W>{
        pub fn new(out:W,_:u32,_:u32)->Self{Self(out)}
        pub fn set_color(&mut self,_:ColorType){}
        pub fn set_depth(&mut self,_:BitDepth){}
        pub fn set_compression(&mut self,_:Compression){}
        pub fn write_header(self)->io::Result<Self>{Ok(self)}
        pub fn write_image_data(&mut self,b:&[u8])->io::Result<()>{ENCODES.fetch_add(1,Relaxed);self.0.write_all(b)}
        pub fn finish(self)->io::Result<()>{Ok(())}
    }
}
#[derive(PartialEq)] enum MTLCommandBufferStatus{Completed}
struct CommandBufferRef;
impl CommandBufferRef {
    fn wait_until_completed(&self){}
    fn status(&self)->MTLCommandBufferStatus{MTLCommandBufferStatus::Completed}
}
struct MTLRegion;
impl MTLRegion {fn new_2d(_:u64,_:u64,_:u64,_:u64)->Self{Self}}
struct FakeImage(u32);
impl FakeImage{
    fn width(&self)->u64{1}
    fn height(&self)->u64{1}
    fn get_bytes(&self,p:*mut u8,_:u64,_:MTLRegion,_:usize){
        READS.fetch_add(1,Relaxed);
        unsafe{std::ptr::copy_nonoverlapping(self.0.to_le_bytes().as_ptr(),p,4);}
    }
}
struct Trial {
    photos:bool,nora:Option<u8>,motion219:Option<(usize,usize)>,frames:Vec<()>,picture:Option<FakeImage>,
    path:PathBuf,cold_photo:Option<()>,cursor:usize,id:usize,interrupted:bool,
}
impl Trial {
    /*METHODS*/
    fn wants(&self)->bool { /*GATE*/ }
    /*SAVE*/
}
fn run(range:Option<(usize,usize)>){
    let mut trial=Trial{photos:true,nora:Some(1),motion219:range,frames:vec![],picture:None,
        path:PathBuf::from("test"),cold_photo:None,cursor:0,id:0,interrupted:false};
    fs::FILES.with(|f|f.borrow_mut().clear());
    READS.store(0,Relaxed); ENCODES.store(0,Relaxed);
    let mut wanted=0;
    for frame in 0usize..690 {
        let idx=frame.checked_sub(60);
        let shot=idx.is_some_and(|i|nora::PHOTOS.contains(&i));
        let motion=range.is_some_and(|(a,b)|idx.is_some_and(|i|(a..=b).contains(&i)));
        trial.id=nora::marker(nora::frame_time(frame));
        assert_eq!(trial.capture(),shot);
        assert_eq!(trial.wants(),shot||motion);
        if trial.wants(){trial.picture=Some(FakeImage(frame as u32));wanted+=1;}
        trial.frames.push(());
        trial.save_photo(&CommandBufferRef).unwrap();
        assert!(trial.picture.is_none());
    }
    assert_eq!(READS.load(Relaxed),wanted);
    assert_eq!(ENCODES.load(Relaxed),wanted);
    fs::FILES.with(|f|{
        let files=f.borrow();
        assert_eq!(files.len(),5+range.map_or(0,|(a,b)|b-a+1));
        let payload=|i:usize|{let mut b=((i+60) as u32).to_le_bytes();b.swap(0,2);b};
        for (k,&i) in nora::PHOTOS.iter().enumerate(){
            assert_eq!(files[&PathBuf::from(format!("test/Nora-{:02}.png",k+1))],payload(i));
        }
        if let Some((a,b))=range{
            for i in a..=b{
                assert_eq!(files[&PathBuf::from(format!("test/Motion/frame-{i:04}.png"))],payload(i));
            }
        }
    });
    println!("range {:?} reads={} encodes={} canonical=5",range,wanted,wanted);
}
fn main(){
    assert_eq!(nora::DURATION,21.); assert_eq!(nora::LABELS.len(),5);
    let parse=|arg:&str,mode:&str|parse_motion219(&arg.split_ascii_whitespace().map(String::from).collect::<Vec<_>>(),mode);
    let photo="nora-photos";
    run(None);
    assert_eq!(parse("--motion 0-31",photo),Ok(Some((0,31))));
    assert!(parse("--motion 0-31 --motion219 0-31",photo).is_err());
    for mode in ["nora","nora-stages","photos","meter","timing","stages","city","check","shock","airframe"]{
        assert!(parse("--motion219 0-0",mode).is_err());
        assert_eq!(parse("",mode),Ok(None));
    }
    assert_eq!(parse("--experiment219 GP",photo),Ok(None));
    for arg in ["--motion219","--motion219 --quality 2","--motion219=0-1","--motion219 0-32",
        "--motion219 2-1","--motion219 629-630","--motion219 1-1 --motion219 1-1",
        "--motion219 1-1 --motion219=1-1","--motion219 1-1 --experiment219 GP","--motion219 1-1 --gp219-plane G-E",
        "--motion219 -1-1","--motion219 1","--motion219 x-2","--motion219 0-1-2","--motion219 +1-9",
        "--motion219 1-999999999999999999999999999999999999","--motion219 1-1 --v3-proof"]{
        assert!(parse(arg,photo).is_err(),"{arg}");
    }
    for (a,b) in [(0,0),(0,31),(598,629),(629,629),(489,518),(150,150),(260,285),(420,451),(535,566)]{
        let r=parse(&format!("--experiment219 A --motion219 {a:04}-{b:04}"),photo).unwrap();
        assert_eq!(r,Some((a,b)));run(r);
    }
    fs::FILES.with(|f|f.borrow_mut().clear());
    let mut t=Trial{photos:true,nora:Some(1),motion219:Some((150,150)),frames:vec![();211],
        picture:Some(FakeImage(210)),path:PathBuf::from("test"),cold_photo:None,cursor:0,id:1,interrupted:false};
    FAIL_FLUSH.store(true,Relaxed);
    assert!(t.save_photo(&CommandBufferRef).is_err());
    fs::FILES.with(|f|assert!(!f.borrow().contains_key(&PathBuf::from("test/Motion/frame-0150.png"))));
    println!("Forced flush error stopped overlap copy");
    println!("CPU stub only: 10 trajectories of 690 rows. All five overlaps, lead, endpoints, bounds and mode gates OK");
}
