"""CPU-only Rust type/serialization fixture. No renderer, device, clock, delay or app build."""
from pathlib import Path
import tempfile,os,subprocess
from selftest import HERE,FMT
CACHE=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/target/native-4d6b912c4c5cc2465d70/release/build')
PRELUDE=r'''
#![allow(dead_code,unused_imports,unused_variables,unused_unsafe)]
extern crate self as block2;
extern crate self as objc;
pub struct RcBlock;
impl RcBlock{pub fn new<T>(t:T)->Box<T>{Box::new(t)}}
#[macro_export] macro_rules! msg_send { ($($t:tt)*)=>{std::mem::zeroed()} }
#[macro_export] macro_rules! class { ($($t:tt)*)=>{()} }
#[macro_export] macro_rules! sel { ($($t:tt)*)=>{()} }
#[macro_export] macro_rules! sel_impl { ($($t:tt)*)=>{()} }
mod apple {
    mod geometry {pub(super) const SLOTS:usize=168;}
    mod lab218{
        pub(super) fn diag_on()->bool{false}
        pub(super) fn meta_json()->String{String::new()}
        pub(super) fn load_json()->String{String::new()}
    }
    struct Ui{mode:u8}
    enum Action{Map}
    struct Client{trial:Option<()>,ui:Ui,session:Option<()>,active:bool}
    impl Client{fn action(&mut self,_:Action){self.session=None;self.ui.mode=1;}}
    mod render {
        struct CommandBufferRef;struct MetalDrawableRef;struct Object;
        struct Point{x:f32,y:f32,z:f32}
        struct Sample{p:Point}
        struct Matrix;
        impl Matrix{fn to_cols_array(&self)->[f32;16]{[1.;16]}}
        struct View{vp:Matrix,pose:Sample,map:bool,quality:u8,period:u8,rays:bool,preview:bool,camera:u8}
        struct Stats{library:u8}
        struct Scene{experiment218:Stats}
        impl Scene{
            fn uploaded(&self)->(u32,u64){(0,0)}
            fn streaming(&self)->bool{false}
        }
'''
TEST=r'''
    pub(in super::super) fn fixture(){
        let r=Recorder{run:"map-fixture".into(),flight:true,next:AtomicUsize::new(0),
            slots:(0..LIMIT).map(|_|OnceLock::new()).collect::<Vec<_>>().into_boxed_slice()};
        assert!(RUN.set(r).is_ok());
        OPEN.store(true,Release);
        assert!(draw(false,true).is_some());
        let scene=Scene{experiment218:super::Stats{library:1}};
        let mut v=View{vp:super::Matrix,pose:super::Sample{p:super::Point{x:0.,y:0.,z:0.}},map:false,quality:2,
            period:0,rays:true,preview:false,camera:0};
        let mut client=Client{trial:None,ui:super::super::Ui{mode:2},session:Some(()),active:true};
        let row=|v:&View|capture(1.,Some(&scene),&CommandBufferRef,&MetalDrawableRef,v,[1,1],[1,1],false,1,1.,1.);
        for i in 1..=60 {
            before_tick(&mut client);
            assert_eq!(client.ui.mode,2);
            let r=row(&v).unwrap();
            assert_eq!(r.serial,i);
            submitted(Some(r),Some(1.));
        }
        before_tick(&mut client);
        assert_eq!(client.ui.mode,1);
        assert!(client.session.is_none());
        assert!(draw(true,false).is_some());
        v.map=true;
        for _ in 1..=60 {submitted(row(&v),Some(1.));}
        assert!(row(&v).is_none());
        before_tick(&mut client);
        event(Event::Stream{start_s:1.,jobs:1,missing:Missing::collect([5,18,2303].into_iter()),
            active:0,wanted:3,pending:true,uploads:0,charged_bytes:0,resident_bytes:0,settle:false,stopped:false});
        let rec=RUN.get().unwrap();
        assert_eq!(rec.next.load(Acquire),122);
        let get=|index:usize|serde_json::to_value(&rec.slots[index].get().unwrap().1).unwrap();
        assert_eq!(get(59)["serial"],60);
        assert_eq!(get(59)["map"],false);
        assert_eq!(get(60)["event"],"cut");
        assert_eq!(get(60)["flight_frames"],60);
        assert_eq!(get(61)["event"],"frame");
        assert_eq!(get(61)["map"],true);
        assert_eq!(get(61)["serial"],1);
        assert_eq!(get(120)["serial"],60);
        assert_eq!(get(121)["missing"],json!([5,18,2303]));
        for _ in 122..=LIMIT {event(Event::Ready);}
        assert!(!OPEN.load(Acquire));
        assert_eq!(rec.next.load(Acquire),LIMIT+1);
        assert_eq!(get(60)["event"],"cut");
        println!("CPU-only stub: 60 natural flight commits, one cut, 60 map captures, actual serde event shapes, missing tile IDs and overflow/no overwrite OK. Slot bytes {} × {}",std::mem::size_of::<OnceLock<(f64,Event)>>(),LIMIT);
    }
}
}
pub fn test(){render::map_cut219::fixture();}
}
fn main(){apple::test();}
'''


def main():
    src=(HERE/'map_cut219.rs').read_text()
    start=src.index('    #[link(')
    end=src.index('    const LIMIT',start)
    src=src[:start]+'    fn now()->f64{1.}\n'+src[end:]
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as path:
        tmp=Path(path)
        file=tmp/'cpu.rs'
        file.write_text(PRELUDE+src.rstrip()[:-1]+TEST)
        cmd=[Path(FMT).with_name('rustc'),'--edition','2021',file,'-o',tmp/'fixture']
        for lib in ['serde','serde_core','serde_json','serde_derive','itoa','memchr','zmij']:
            for out in (CACHE/lib).glob('*/out'):
                cmd+=['-L','dependency='+str(out)]
                if lib in ('serde','serde_json'):
                    items=list(out.glob('lib'+lib+'-*.rlib'))
                    if len(items)==1:
                        cmd+=['--extern',lib+'='+str(items[0])]
        env=dict(os.environ,HOME=path,TMPDIR=path,CLANG_MODULE_CACHE_PATH=str(tmp/'clang'))
        subprocess.run(cmd,env=env,check=True)
        subprocess.run([tmp/'fixture'],env=env,check=True)


if __name__=='__main__':
    main()
