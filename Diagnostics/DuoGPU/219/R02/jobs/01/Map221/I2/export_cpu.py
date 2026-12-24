"""Small CPU-only check. Stubs replace Metal, Objective-C and time. No renderer or app."""
import os
from pathlib import Path
import subprocess
import tempfile
import json
import zlib

HERE=Path(__file__).resolve().parent
BIN=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin')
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
    pub(in super::super) fn fixture() {
        let recorder = |run:&str| Recorder{run:run.to_owned(), flight:false, next:AtomicUsize::new(0),
            slots:(0..LIMIT).map(|_|OnceLock::new()).collect::<Vec<_>>().into_boxed_slice()};
        let put = |r:&Recorder,i:usize,e:Event|{assert!(r.slots[i].set((i as f64+1.,e)).is_ok());};
        for (run,skip,count,seen) in [("map-clean",false,3,3),("map-hole",true,3,3),
                                    ("map-race",false,3,2),("map-overflow",false,LIMIT+1,3)] {
            let r=recorder(run);
            put(&r,0,Event::Renderer{entry:"cold",build:222});
            if !skip{put(&r,1,Event::Cut{flight_frames:0});}
            put(&r,2,Event::Present{map:true,serial:1,present_s:0.0});
            finish_export(&r,seen,count,"idle");
            assert!(publish_files(run,b"cannot overwrite",b"bad").is_err());
        }
        let r=recorder("map-closed");
        assert!(RUN.set(r).is_ok());
        let r=RUN.get().unwrap();
        OPEN.store(true,Release);
        event(Event::Renderer{entry:"cold",build:222});
        event(Event::Invalid{reason:"fixture"});
        export(r); // Invalid stops immediately. No sleep or time query in this fixture.
        assert!(!OPEN.load(Acquire));
        let next=r.next.fetch_add(1,AcqRel);
        assert!(next>=LIMIT && r.slots.get(next).is_none());
    }
}
}
pub fn test(){render::map_cut219::fixture();}
}
fn main(){apple::test();}
'''

def main():
    module=(HERE/'map_cut219.rs').read_text()
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as path:
        tmp=Path(path)
        (tmp/'Documents').mkdir()
        env=dict(os.environ,HOME=path,TMPDIR=path,CLANG_MODULE_CACHE_PATH=str(tmp/'clang'))
        subprocess.run([BIN/'rustfmt','--edition','2021','--emit','stdout'],input=module.encode(),
                       stdout=subprocess.DEVNULL,env=env,check=True)
        module=module[:module.index('    #[link(')]+'    fn now()->f64{100.}\n'+module[module.index('    const LIMIT'):]
        source=tmp/'fixture.rs'
        source.write_text(PRELUDE+module.rstrip()[:-1]+TEST)
        cmd=[BIN/'rustc','--edition','2021',source,'-o',tmp/'fixture']
        for name in ('serde','serde_core','serde_json','serde_derive','itoa','memchr','zmij',
                     'flate2','crc32fast','cfg-if','miniz_oxide','adler2','simd-adler32'):
            for out in (CACHE/name).glob('*/out'):
                cmd+=['-L','dependency='+str(out)]
                if name in ('serde','serde_json','flate2'):
                    items=list(out.glob('lib'+name+'-*.rlib'))
                    if len(items)==1:
                        cmd+=['--extern',name+'='+str(items[0])]
        subprocess.run(cmd,env=env,check=True)
        console=subprocess.run([tmp/'fixture'],env=env,check=True,capture_output=True).stderr
        for folder,stop in [('clean','idle'),('hole','invalid'),('race','invalid'),
                            ('overflow','overflow'),('closed','invalid')]:
            run='map-'+folder
            p=tmp/'Documents/SkyTrials'/run
            body=(p/'map219.jsonl').read_bytes()
            marker=json.loads((p/'map219.commit.json').read_bytes())
            lines=[json.loads(x) for x in body.splitlines()]
            assert marker==dict(schema=1,run=run,entry='cold',build=222,bytes=len(body),
                                lines=len(lines),crc32=f'{zlib.crc32(body):08x}',stop=stop,reserved=lines[-1]['reserved'])
            assert lines[-1]['stop']==stop
            assert b''.join(b'DuoMap219 '+row for row in body.splitlines(True)) in console
            if folder!='closed':
                assert lines[-2]['present_s']==0. and lines[-2]['seq']==2
            if folder=='hole':
                assert [x['seq'] for x in lines]==[0,2,3]
            assert len(list(p.iterdir()))==2
            print(run,stop,'file, CRC, console, no overwrite OK')
        print('rustfmt syntax, CPU-only Rust/serde/flate2, closed boundary OK')
if __name__=='__main__':
    main()
