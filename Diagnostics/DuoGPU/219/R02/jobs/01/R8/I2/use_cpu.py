"""Use the R8 C03 registry and I2 fragments in a CPU fixture. No device."""
import json,os,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch as mock
import use_patch as U
from selftest import FMT,HERE
from map_cpu import PRELUDE
from use_receipt import read_use
from map_replay import BASE
from r5_test import reject

PRE=PRELUDE[:PRELUDE.index('mod apple {')]
LAB=r'''
mod lab218 {
    use std::sync::OnceLock;
    #[derive(Clone,Copy)] pub(super) struct Stats {pub gen:u64,pub seq:u64,pub library:u8}
    #[derive(Clone, Copy)] pub(super) enum Lib {Hardware=1}
    struct Frozen {sha:&'static str}
    static FROZEN:[OnceLock<Frozen>;2]=[OnceLock::new(),OnceLock::new()];
    fn lib_sha(_:u8)->&'static str {"SHA"}
    struct Close {closed:bool}
    static CLOSE:std::sync::Mutex<Close>=std::sync::Mutex::new(Close{closed:false});
    pub(super) fn close(){CLOSE.lock().unwrap().closed=true;}
    pub(super) fn build()->Stats {
        let guard=build_begin();
        let seq=next_programs_seq();
        let _=FROZEN[1].set(Frozen{sha:lib_sha(1)});
        let gen=constructed(Lib::Hardware,seq);
        assert_eq!(gen,guard.gen());
        assert_eq!(gen,building_gen());
        Stats{gen,seq,library:1}
    }
    // REGISTRY
}
'''
RUST=r'''
mod render {
    use std::sync::mpsc::{channel,Receiver};
    use super::lab218::{self,Stats};
    struct CommandBufferRef; struct MetalDrawableRef; struct Object;
    // MODULE
    struct Scene {experiment218:Stats}
    impl Scene {
        fn display_queue(&mut self,_:&()) {assert!(self.experiment218.gen>0)}
        fn cancel_uploads(&mut self,_:&CommandBufferRef) {}
    }
    struct Gpu {
        // FIELD
        scene:Option<Scene>, q:()
    }
    impl Gpu {
        fn install(&mut self){
            match self.pending.try_recv(){
                // RECEIVE
                }
                _ => panic!()
            }
        }
        fn draw(&mut self, phase:u8) {
            let cmd=&CommandBufferRef;
            let drawable=&MetalDrawableRef;
            let scene=self.scene.as_mut().unwrap();
            lab218::note_use(&scene.experiment218);
            if phase==0 {
                // DROP
                return;
            }
            // ARM
            if let Some(t)=ticket219 { if phase==3 {t.presented(99,1.);t.complete(4);} }
            // COMMIT
            if let Some(t)=ticket219 {
                match phase {
                    1=>{t.complete(5);t.presented(99,0.);},
                    2=>{t.complete(4);t.presented(99,0.);},
                    3=>{},
                    4=>{t.complete(4);t.presented(99,2.);},
                    5=>{lab218::close();t.complete(4);t.presented(99,3.);},
                    _=>{}
                }
            }
        }
    }
    pub(super) fn exercise(){
        let has=|k:&str|std::env::args().any(|a|a==k);
        let (tx,pending)=channel();
        let (go,next)=channel();
        let (started,wait)=channel();
        let worker=std::thread::spawn(move || {
            let stats=lab218::build();
            assert_eq!(lab218::building_gen(),0);
            started.send(stats.gen).unwrap();
            next.recv().unwrap();
            let scene=Scene{experiment218:stats};
            // SEND
        });
        let old=wait.recv().unwrap();
        if has("overlap"){
            let newer=std::thread::spawn(lab218::build).join().unwrap();
            assert_ne!(old,newer.gen);
        }
        go.send(()).unwrap();
        worker.join().unwrap();
        assert_eq!(lab218::building_gen(),0);
        let mut gpu=Gpu{pending,scene:None,q:()};
        gpu.install();
        gpu.draw(0);
        gpu.draw(1);
        if has("late") {gpu.draw(5);return;}
        if has("pending") {gpu.draw(6);return;}
        gpu.draw(2);
        gpu.draw(3);
        gpu.draw(4);
        if has("unbound"){
            let a=lab218::build();
            assert_eq!(lab218::building_gen(),0);
            assert_eq!(lab218::constructed(lab218::Lib::Hardware,lab218::next_programs_seq()),0);
            let b=lab218::build();
            assert_eq!((a.gen,b.gen),(2,3));
            assert_eq!(lab218::building_gen(),0);
            assert_eq!(lab218::build_gen(),3);
            println!("{}",lab218::roster_json(3));
        }
    }
}
fn main(){render::exercise()}
'''


def main():
    lab=(HERE.parent/'C03/src/lab218_tail.rs').read_text()
    original=(HERE/'full'/U.RENDER).read_text()
    source=(HERE/'use/full'/U.RENDER).read_text()
    assert U.transform(original)==source and U.transform(source,True)==original
    reject(U.transform,source)
    reject(U.transform,original.replace('scene.display_queue(&self.q);',''))
    reject(U.transform,original.replace('cmd.commit();',''))
    reject(U.transform,(HERE/'opt-in'/U.RENDER).read_text())
    def between(start,end):
        i=source.index(start)
        return source[i:source.index(end,i)]
    program=PRE+LAB.replace('SHA',BASE[1])+RUST
    for key,part in {
        'REGISTRY':lab[lab.index('static PROGRAMS_SEQ:'):],
        'MODULE':U.MODULE.replace('fn complete(self','pub(super) fn complete(self')
            .replace('fn presented(self','pub(super) fn presented(self')
            .replace('drawable:unsafe { msg_send![drawable,drawableID] }','drawable:99'),
        'FIELD':U.EDITS[0][1],
        'RECEIVE':between('Ok((s, _build219))','changed = true').replace('#[cfg(target_os = "ios")]',''),
        'DROP':U.EDITS[4][1],
        'ARM':U.EDITS[5][1].split('cmd.present_drawable')[0],
        'COMMIT':U.EDITS[6][1].split('// Track')[0],
        'SEND':U.EDITS[1][1]
    }.items():
        program=program.replace('// '+key,part)
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as temp,mock.object(U,'D',Path(temp)):
        home=Path(temp)
        root=home/'work/clone'
        path=root/U.RENDER
        path.parent.mkdir(parents=True)
        path.write_text(original)
        (root/U.LAB).write_text('wrong revision')
        reject(U.apply,root)
        (root/U.LAB).write_text(lab)
        U.apply(root)
        assert path.read_text()==source
        reject(U.apply,root)
        U.revert(root)
        assert path.read_text()==original
        src=home/'probe.rs'
        src.write_text(program)
        env=dict(os.environ,TMPDIR=temp,HOME=temp,CLANG_MODULE_CACHE_PATH=str(home/'clang'))
        subprocess.run([Path(FMT).with_name('rustc'),'--edition','2021',src,'-o',home/'probe'],env=env,check=True)
        def run(*args):
            return subprocess.run([home/'probe',*args],check=True,env=env,capture_output=True)
        for mode in [[],['--diag219','load']]:
            assert not run(*mode).stderr
        for flag in ('--duo','--map-cut219','--meter-recover','--gp219'):
            assert b'Duo219 ticket' not in run('--diag219','use',flag).stderr
        clean=run('--diag219','use').stderr
        print(clean.decode())
        assert clean.count(b'Duo219 use ')==clean.count(b'"gpu":"failed"')==1
        assert clean.count(b'Duo219 presented ')==1 and clean.count(b'"presented":0')==2
        report=read_use(clean,0)
        assert report['successful_epochs']==[3,4] and report['zero_epochs']==[1,2] and report['failed_epochs']==[1]
        # A positive callback from a failed command and a zero from a success
        # must not be joined as one displayed epoch, even with the same instance.
        mixed=clean.split(b'Duo219 ticket {"epoch":3')[0]
        lines=mixed.splitlines(True)
        ix=next(i for i,x in enumerate(lines) if b'"phase":"presented"' in x)
        lines[ix]=lines[ix].replace(b'"value":0',b'"value":1')
        lines[ix+1]=next(x for x in clean.splitlines(True) if x.startswith(b'Duo219 presented '))
        assert read_use(b''.join(lines),0)['successful_epochs']==[]
        print('Failed + positive and completed + zero on adjacent epochs cannot combine')
        for bad in [clean[:-1],clean+clean,clean.replace(b'"observed":99',b'"observed":88',1),
                    clean.replace(b'"epoch":1',b'"epoch":4',1),clean.replace(b'"value":4',b'"value":5',1),
                    clean+b'Duo219 stale use after close\n',clean+b'Duo219 unbound {}\n',
                    clean.replace(b'"presented_s":1',b'"presented_s":3'),
                    clean.replace(b'"gpu":"failed"',b'"gpu":"completed"')]:
            reject(read_use,bad,0)
        reject(read_use,clean,2)
        for flag in ('late','pending','overlap','unbound'):
            result=run('--diag219','use',flag)
            raw=result.stderr
            reject(read_use,raw,0)
            if flag=='late':
                assert raw.count(b'Duo219 stale')==2 and b'Duo219 use ' not in raw
            elif flag=='overlap':
                assert b'"gen":1,"latest_started":2' in raw
            elif flag=='unbound':
                assert b'Duo219 unbound ' in raw and json.loads(result.stdout)==dict(gen=3,instances=[dict(seq=4,library=1,sha=BASE[1])])
            print(flag,'rejected')
    print('CPU only. Failed first completion, zero present, retry, both callbacks before submit, EOF and out-of-scope controls OK.')


if __name__=='__main__':
    main()
