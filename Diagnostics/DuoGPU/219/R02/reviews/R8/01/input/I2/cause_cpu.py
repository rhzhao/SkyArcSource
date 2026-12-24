"""Type-check the whole map module and the actual C03 build registry using CPU substitutes."""
import json,os,subprocess,tempfile,zlib
from pathlib import Path
from selftest import HERE,FMT
from map_cpu import PRELUDE,CACHE
from use_cpu import LAB,BASE
import cause_patch as A
import cause as C
from r5_test import reject

MOCK=r'''
    pub(super) fn seal()->String {"fixture-seal".into()}
'''
FIXTURE=r'''
    pub(in super::super) fn fixture(){
        let has=|k:&str|std::env::args().any(|v|v==k);
        let flight=has("flight");
        let r=Recorder{run:"map-test".into(),launch:startup_id(),build:223,flight,next:AtomicUsize::new(0),
            slots:(0..LIMIT).map(|_|OnceLock::new()).collect::<Vec<_>>().into_boxed_slice()};
        assert!(RUN.set(r).is_ok());
        let rec=RUN.get().unwrap();
        OPEN.store(true,Release);
        event(Event::Renderer{entry:if flight {"flight"} else {"cold"},build:223});
        let g=std::thread::spawn(||{
            let s=lab218::build();
            let gen=built();
            assert_eq!(gen,s.gen);
            assert_eq!(s.seq,2);
            gen
        }).join().unwrap();
        ready();
        installed(g);
        if has("overlap"){lab218::build();}
        if has("duplicate"){installed(g);}
        let scene=Scene{experiment218:super::Stats{library:1}};
        let mut v=View{vp:super::Matrix,pose:super::Sample{p:super::Point{x:0.,y:0.,z:0.}},map:!flight,quality:2,
            period:0,rays:true,preview:false,camera:0};
        let submit=|v:&View|{
            let seed=encoded(v.map,g,2,1);
            let mut t=capture(1.,seed,Some(&scene),&CommandBufferRef,&MetalDrawableRef,v,[2853,2007],[2853,2007],false,1,1.,1.);
            stamp(&mut t);
            submitted(t);
        };
        if flight {
            for _ in 0..60 {submit(&v);}
            assert!(GPU.get().is_none() && SHOW.get().is_none());
            v.map=true;
        }
        if has("lost"){ assert!(encoded(true,g,2,1).is_some()); }
        submit(&v);
        submit(&v);
        let n=rec.next.load(Acquire)&COUNT;
        finish_export(rec,n,n,"invalid",&Handoff::new(1.));
    }
}
}
pub fn test(){render::map_cut219::fixture();}
}
fn main(){apple::test();}
'''


def main():
    src=(HERE/'cause/full'/A.RENDER).read_text()
    original=(HERE/'opt-in'/A.RENDER).read_text()
    assert A.transform(original)==src and A.transform(src,True)==original
    reject(A.transform,src)
    reject(A.transform,original.replace('cmd.commit();',''))
    reject(A.transform,original.replace('scene.display_queue(&self.q);',''))
    for token in ('cmd.commit();','addPresentedHandler:', 'addCompletedHandler:', 'cmd.present_drawable(',
                  'wait_until_completed(', 'request_redraw(', '.get_bytes(', 'scene.encode(','.draw_primitives('):
        assert src.count(token)==original.count(token),token
    src=src[src.index('pub(super) mod map_cut219 {'):]
    src=src[:src.index('    #[link(')]+'    fn now()->f64{1.}\n'+src[src.index('    const LIMIT'):]
    lab=(HERE.parent/'C03/src/lab218_tail.rs').read_text()
    lab=LAB.replace('SHA',BASE[1]).replace('// REGISTRY',lab[lab.index('static PROGRAMS_SEQ:'):]+MOCK)
    lab=lab.replace('enum Lib {Hardware=1}','enum Lib {Raster=0,Hardware=1}').replace(
        'let seq=next_programs_seq();',
        'let _=FROZEN[0].set(Frozen{sha:"'+BASE[0]+'"});'
        'assert_eq!(constructed(Lib::Raster,next_programs_seq()),guard.gen());'
        'let seq=next_programs_seq();')
    metadata=dict(seal='fixture-seal',libs={name:dict(loaded=i<2,id=i,sha256=BASE[i],origin='A')
                                           for i,name in enumerate(C.R.LIBS)})
    pre=PRELUDE.replace('    mod lab218{',lab.rstrip()[:-1])
    pre=pre.replace('fn meta_json()->String{String::new()}','fn meta_json()->String{r#"'+json.dumps(metadata)+'"#.into()}')
    pre=pre.replace('pub fn new<T>(t:T)->Box<T>{Box::new(t)}',
                    'pub fn new<T:Fn(*mut std::ffi::c_void)>(t:T)->Box<T>{t(std::ptr::null_mut());Box::new(t)}')
    pre=pre.replace('macro_rules! msg_send {', '''macro_rules! msg_send {
       ($o:ident,drawableID)=>{73u64}; ($o:ident,presentedTime)=>{1.5f64};
       ($o:ident,GPUStartTime)=>{1.1f64}; ($o:ident,GPUEndTime)=>{1.3f64}; ($o:ident,status)=>{4isize};''')
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as path:
        tmp=Path(path)
        src=src.replace('std::thread::sleep(std::time::Duration::from_millis(50));','panic!("unexpected wait");')
        file=tmp/'cpu.rs'
        file.write_text(pre+src.rstrip()[:-1]+FIXTURE)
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
        seen=set()
        for mode in ('cold','flight','lost','duplicate','overlap'):
            home=tmp/mode
            (home/'Documents').mkdir(parents=True)
            res=subprocess.run([tmp/'fixture',mode],env=dict(env,HOME=str(home)),capture_output=True,check=True)
            folder=home/'Documents/SkyTrials/map-test'
            data=(folder/'map219.jsonl').read_bytes()
            commit=json.loads((folder/'map219.commit.json').read_bytes())
            assert res.stderr.replace(b'DuoMap219 ',b'')==data
            assert commit['schema']==3 and commit['crc32']==f'{zlib.crc32(data):08x}'
            launch=commit['launch']
            assert len(launch)==32 and launch not in seen
            seen.add(launch)
            events=list(map(json.loads,data.splitlines()))
            assert all(r['launch']==launch for r in events)
            assert events[-1]['cause_bad'] is (mode in ('lost','duplicate'))
            assert events[-1]['build_count']==(2 if mode=='overlap' else 1)
            if mode=='duplicate':
                assert any(e['event']=='invalid' and e['reason']=='duplicate cause' for e in events)
            elif mode=='lost':
                assert all(not v for e in events for k,v in e.items() if k in ('cause_encoded','cause_committed'))
            else:
                nodes={k:v for e in events for k,v in e.items() if k.startswith('cause_') and type(v) is dict}
                assert len(nodes)==7 and sorted(n['id'] for n in nodes.values())==list(range(1,8))
                assert nodes['cause_first']['map'] is (mode!='flight')
                assert nodes['cause_build']['roster']==dict(gen=1,instances=[dict(seq=i+1,library=i,sha=BASE[i]) for i in range(2)])
                assert all(v['parent']==3 and v['epoch']==nodes['cause_encoded']['epoch']
                           for k,v in nodes.items() if k in ('cause_complete','cause_present','cause_committed'))
                assert len([e for e in events if e['event']=='present'])==2+int(mode=='flight')
            # Consume the Rust payload byte-for-byte without editing or inventing any edge.
            # The clock and library metadata are fixtures. This calls only the inner matcher.
            args=([C.parse(x) for x in data.splitlines()],dict(run='map-test',entry=commit['entry'],
                  build=223,quality=2,period=0),'fixture-seal',commit)
            if mode in ('cold','flight'):
                trace=C.match(*args)
                assert trace['program']==2 and trace['first_submission']['program']==2
                assert trace['first_submission']['map'] is (mode=='cold')
            else:
                reject(C.match,*args)
            print(mode,'pre-commit callbacks, raw console/file equality and Rust-to-Python edge matcher OK')
    print('Fixture stop is deliberately invalid. No renderer, real callbacks, timing, or receipt acceptance.')


if __name__=='__main__':
    main()
