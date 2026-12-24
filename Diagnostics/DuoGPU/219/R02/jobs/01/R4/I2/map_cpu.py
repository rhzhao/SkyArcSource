"""CPU-only Rust type/serialization fixture. No renderer, device, clock, delay or app build."""
from pathlib import Path
import tempfile,os,subprocess,json,zlib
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
        event(Event::Renderer{entry:"flight",build:221});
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
        assert_eq!(rec.next.load(Acquire),FROZEN|122);
        let get=|i:usize|serde_json::to_value(&rec.slots[i].get().unwrap().1).unwrap();
        assert_eq!(get(60)["serial"],60);
        assert_eq!(get(60)["map"],false);
        assert_eq!(get(61)["event"],"cut");
        assert_eq!(get(61)["flight_frames"],60);
        assert_eq!(get(62)["serial"],1);
        assert_eq!(get(121)["serial"],60);
        assert_eq!(get(121)["map"],true);
        let old=rec.next.load(Acquire);
        for (map,serial) in [(false,60)].into_iter().chain((1..=60).map(|i|(true,i))) {
            event(Event::Present{map,serial,present_s:0.});
            event(Event::Complete{map,serial,gpu_start_s:1.,gpu_end_s:2.,status:4});
        }
        assert!(!seal_slots(&rec.next,old,122,false));
        export(rec);
        event(Event::Invalid{reason:"too late"});
        assert_eq!(rec.next.load(Acquire),CLOSED|FROZEN|244);
        let state=AtomicUsize::new(220);
        assert_eq!(reserve(&state,&Event::Ready),Some(220));
        assert!(!seal_slots(&state,220,220,false));
        assert!(!seal_slots(&state,221,220,false));
        assert!(seal_slots(&state,221,221,false));
        assert!(reserve(&state,&Event::Ready).is_none());
        let full=AtomicUsize::new(LIMIT);
        assert!(reserve(&full,&Event::Ready).is_none());
        assert_eq!(full.load(Acquire),OVERFLOW|LIMIT);
        let hole=AtomicUsize::new(1);
        assert!(seal_slots(&hole,1,0,true));
        assert_eq!(hole.load(Acquire),CLOSED|1);
        assert!(publish_files("map-fixture",b"overwrite",b"bad").is_err());
        let failed=Recorder{run:"map-invalid".into(),flight:false,next:AtomicUsize::new(0),
            slots:(0..2).map(|_|OnceLock::new()).collect::<Vec<_>>().into_boxed_slice()};
        for e in [Event::Renderer{entry:"cold",build:221},Event::Invalid{reason:"scene failed"}] {
            let i=reserve(&failed.next,&e).unwrap();
            assert!(failed.slots[i].set((1.,e)).is_ok());
        }
        assert!(reserve(&failed.next,&Event::Ready).is_none());
        export(&failed);
        assert_eq!(failed.next.load(Acquire),CLOSED|FROZEN|2);
        println!("CPU 60+60 freeze / late receipt / CAS race / delayed slot / overflow / timeout / no overwrite OK, {} x {} bytes",LIMIT,std::mem::size_of::<OnceLock<(f64,Event)>>());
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
        (tmp/'Documents').mkdir()
        src=src.replace('std::thread::sleep(std::time::Duration::from_millis(50));','panic!("unexpected wait");')
        file=tmp/'cpu.rs' 
        file.write_text(PRELUDE+src.rstrip()[:-1]+TEST)
        cmd=[Path(FMT).with_name('rustc'),'--edition','2021',file,'-o',tmp/'fixture']
        for lib in ['serde','serde_core','serde_json','serde_derive','itoa','memchr','zmij','flate2','crc32fast','cfg-if','miniz_oxide','adler2','simd-adler32']:
            for out in (CACHE/lib).glob('*/out'):
                cmd+=['-L','dependency='+str(out)]
                if lib in ('serde','serde_json','flate2'):
                    items=list(out.glob('lib'+lib+'-*.rlib'))
                    if len(items)==1:
                        cmd+=['--extern',lib+'='+str(items[0])]
        env=dict(os.environ,HOME=path,TMPDIR=path,CLANG_MODULE_CACHE_PATH=str(tmp/'clang'))
        subprocess.run(cmd,env=env,check=True)
        run=subprocess.run([tmp/'fixture'],env=env,check=True,stderr=subprocess.PIPE)
        d=tmp/'Documents/SkyTrials/map-fixture'
        body=(d/'map219.jsonl').read_bytes()
        commit=json.loads((d/'map219.commit.json').read_bytes())
        assert commit['crc32']==f'{zlib.crc32(body):08x}' and commit['bytes']==len(body)
        error=(d.parent/'map-invalid/map219.jsonl').read_bytes()
        assert run.stderr.replace(b'DuoMap219 ',b'')==body+error
        err=list(map(json.loads,error.splitlines()))
        assert [r['event'] for r in err]==['renderer','invalid','end'] and err[2]['stop']=='invalid'
        print('Early scene failure retained, closed with no sleep')
        rows=list(map(json.loads,body.splitlines()))
        assert [r['seq'] for r in rows]==list(range(245)) and rows[-1]['reserved']==244
        assert rows[-1]['stop']==commit['stop']=='unsettled' and commit['lines']==245
        assert sum(r['event']=='present' and r['present_s']==0 for r in rows)==61
        print('CPU commit bytes, CRC, console equality, 61 zero receipts retained, unsettled end OK')


if __name__=='__main__':
    main()
