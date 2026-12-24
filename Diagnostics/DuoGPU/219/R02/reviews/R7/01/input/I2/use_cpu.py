"""Isolated CPU controls for the generated R7 render hook fragments and the actual C03 registry."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch as mock
import use_patch as U
from selftest import FMT,HERE

RUST=r'''
#![allow(dead_code)]
mod lab218 {
    use std::sync::OnceLock;
    #[derive(Clone, Copy)]
    pub(super) struct Stats {pub gen:u64,pub seq:u64,pub library:u8}
    fn lib_sha(_:u8)->&'static str {"mock"}
    // INSERT REGISTRY
}
mod render {
    use std::sync::mpsc::{channel,Receiver};
    use super::lab218::{self,Stats};
    struct Scene {experiment218:Stats}
    impl Scene {
        fn display_queue(&mut self,_:&()) {assert!(self.experiment218.gen>0)}
        fn cancel_uploads(&mut self,_:()) {}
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
        fn draw(&mut self, drawable:bool) {
            let cmd=();
            let scene=self.scene.as_mut().unwrap();
            lab218::note_use(&scene.experiment218);
            if !drawable {
                // DROP
                return;
            }
            // COMMIT
        }
    }
    pub(super) fn exercise(){
        let (tx,pending)=channel();
        let (go,next)=channel();
        let (started,wait)=channel();
        let worker=std::thread::spawn(move || {
            let gen=lab218::build_begin();
            let seq=lab218::next_programs_seq();
            started.send(gen).unwrap();
            next.recv().unwrap();
            let scene=Scene{experiment218:Stats{gen,seq,library:1}};
            // SEND
        });
        let old=wait.recv().unwrap();
        let newer=std::thread::spawn(lab218::build_begin).join().unwrap();
        assert_ne!(old,newer);
        go.send(()).unwrap();
        worker.join().unwrap();
        let mut gpu=Gpu{pending,scene:None,q:()};
        gpu.install();
        gpu.draw(false);
        gpu.draw(true);
        gpu.draw(true);
        gpu.scene.as_mut().unwrap().experiment218.seq=lab218::next_programs_seq();
        gpu.draw(true);
    }
}
fn main(){render::exercise()}
'''


def reject(fn,*args):
    try: fn(*args)
    except ValueError: return
    raise AssertionError('Unexpected acceptance')


def main():
    lab=(HERE.parent/'C03/src/lab218_tail.rs').read_text()
    original=(HERE/'full'/U.RENDER).read_text()
    source=(HERE/'use/full'/U.RENDER).read_text()
    assert U.transform(original)==source and U.transform(source,True)==original
    reject(U.transform,source)
    reject(U.transform,original.replace('scene.display_queue(&self.q);',''))
    reject(U.transform,original.replace('cmd.commit();',''))
    def between(start,end):
        i=source.index(start)
        return source[i:source.index(end,i)]
    program=RUST
    for key,part in {
        'REGISTRY':lab[lab.index('static PROGRAMS_SEQ:'):],
        'FIELD':U.EDITS[0][1],
        'RECEIVE':between('Ok((s, _build219))','changed = true').replace('#[cfg(target_os = "ios")]',''),
        'DROP':U.EDITS[4][1],
        'COMMIT':between('if let Some(scene) = &self.scene {\n            super::lab218::use_submitted','// Track only committed work;'),
        'SEND':U.EDITS[1][1]
    }.items():
        program=program.replace('// '+('INSERT ' if key=='REGISTRY' else '')+key,part)
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as temp, mock.object(U,'D',Path(temp)):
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
        for mode in [[],['--diag219','load'],['--diag219','use']]:
            lines=subprocess.run([home/'probe',*mode],check=True,env=env,stderr=subprocess.PIPE,text=True).stderr.splitlines()
            if 'use' not in mode:
                assert not lines
                continue
            records=[line.split(' ',2) for line in lines]
            assert [r[1] for r in records]==['installed','encoded','attempt','use','encoded','use']
            data=[json.loads(r[2]) for r in records]
            assert all(r['gen']==1 for r in data)
            assert data[2]['submitted'] is False and [r['seq'] for r in data[1:]]==[1,1,1,2,2]
            print('\n'.join(lines))
    print('Interleaved worker A/B, delivered A, lost first drawable, retry same instance, de-duplication, instance switch, off/load quiet. Stub scene and queue only.')


if __name__=='__main__':
    main()
