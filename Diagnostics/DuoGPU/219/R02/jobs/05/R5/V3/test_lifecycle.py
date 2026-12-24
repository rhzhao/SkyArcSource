"""CPU-only CLI/IO tests. Extract production gates, open, fail, and Drop.
The isolated fixture has no Metal or application code. V-B writes its header
through a stub so we can inject failure in the file opened immediately after it.
"""
import os
from pathlib import Path
import subprocess
import tempfile

import static_check


def source(vb,merge):
    s=static_check.plan(vb,merge)['v3.rs']
    pre=s[s.index('pub(super) struct Probe'):s.index('// The PSO comes from')]
    gates=s[s.index('impl Drop for Probe'):s.index('    #[allow(clippy::too_many_arguments)]')]
    fail=s[s.index('    pub(super) fn fail('):s.index('fn record_controls(')]
    return '''#![allow(unused)]
mod lab218{pub fn seal()->String{String::from("unit")}}
mod v3 {
use std::{fs::File,io::{Write,BufWriter},path::PathBuf,sync::{atomic::{AtomicBool,Ordering},OnceLock}};
const FRAMES:u32=690;
type Page=();
type Pending=();
pub(super) struct DeviceRef;
mod audit{pub type Evidence=bool;}
mod close {#[path="'''+str(static_check.J/'V3/tail_io.rs')+'''"] pub(super) mod tail;}
#[derive(PartialEq)]
enum Arm{A,VO}
fn arm()->Arm { if std::env::args().any(|x|x=="VO"){Arm::VO}else{Arm::A} }
mod vb{
    pub(super) struct State;
    impl State{
        pub(super) fn new(_:&super::DeviceRef,dir:&std::path::Path)->Result<Self,String>{
            std::fs::File::create_new(dir.join("v3.vb.csv")).map_err(super::io)?;
            Ok(Self)
        }
        pub(super) fn flush(&mut self){}
    }
}
'''+pre+gates+fail+'''
}
fn main(){
    let args:Vec<_>=std::env::args().collect();
    let ok=v3::init(&args,true);
    let test=&args[1];
    if test=="disabled"{assert!(ok && !v3::requested());return;}
    if test=="reject" ||test=="used"{assert!(!ok && !v3::requested());return;}
    assert!(ok && v3::requested());
    if test=="early" {v3::abort("background before scene");return;}
    if test=="partial" {
        std::fs::File::create_new("v3.groups.csv").unwrap();
        assert!(v3::Probe::open(&v3::DeviceRef).is_none());
        assert!(!v3::requested());
        return;
    }
    let mut p=v3::Probe::open(&v3::DeviceRef).unwrap();
    if test=="interrupt"{p.fail("background");}
    drop(p);
    assert!(!v3::requested());
    assert!(v3::Probe::open(&v3::DeviceRef).is_none());
}
'''


def run(vb,merge=False):
    root=Path(tempfile.mkdtemp(dir=static_check.OUT,prefix='lifecycle-'))
    code=root/'cli.rs'
    code.write_text(source(vb,merge))
    exe=root/'cpu'
    subprocess.run(['rustc','--edition','2021',str(code),'-o',str(exe)],check=True)
    common=['--duo','nora-stages','--experiment219','VO']
    proof=['--v3-proof']
    both=proof+['--v3-hiz']
    valid=both if vb else proof
    cases=[('reject',common+['--v3-hiz']),('reject',common+proof*2),
           ('reject',common+both+['--v3-hiz']),('reject',common[:-1]+['A']+valid),
           ('reject',['--duo','nora']+common[2:]+valid),
           ('disabled',common),('used',common+valid),('early',common+valid),
           ('partial',common+valid),('interrupt',common+valid),('drop',common+valid)]
    if not vb: cases.append(('reject',common+both))
    for i,(kind,flags) in enumerate(cases):
        label=f'fixture-{i}'
        work=root/'Documents/SkyTrials'/label
        work.mkdir(parents=True)
        if kind=='used':(work/'unchanged').write_text('previous')
        r=subprocess.run([str(exe),kind,'--run',label,*flags],cwd=work,env=dict(os.environ,HOME=str(root)),
                         check=True,capture_output=True,text=True)
        assert (work/'v3.invalid').exists()==(kind not in ('disabled','used')),kind
        assert not (work/'v3.seal').exists()
        if kind=='used': assert list(work.iterdir())==[work/'unchanged']
        if kind in ('partial','interrupt','drop'):
            assert (work/'v3.vb.csv').exists()==vb
            assert (work/'v3.pages.csv').exists()
        if kind in ('interrupt','drop'):
            assert (work/'v3.merge.csv').exists()==merge
        if kind=='interrupt':
            assert 'background' in (work/'v3.invalid').read_text()
            assert (work/'v3.rows.csv').read_text().startswith('serial,slot')
        if kind=='drop':assert 'probe dropped' in (work/'v3.invalid').read_text()
    print('VB' if vb else 'VM' if merge else 'VA',len(cases),'CPU gate/partial IO/abort/Drop cases passed')


if __name__=='__main__':
    run(False)
    run(True)
    run(False,True)
