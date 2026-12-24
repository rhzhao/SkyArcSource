"""One CPU input for the old and new menus. No app, clock, or platform objects."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile
import patch
from selfcheck import HERE, BIN, check

DRIVER = r'''
use std::sync::{Arc,atomic::{AtomicU64,Ordering}};
/*NOTICE*/
    fn attach(&self, _: (), out: [u32;2]) {
        let Some(epoch) = self.begin() else { return };
        let state = self.state.clone();
        let t=if std::env::args().any(|s|s=="confirm"){1.0}else{0.0};
        /*RECEIPT*/
        for stale in [0., 2., f64::INFINITY] {
            assert!(!Self::presented(&state,epoch,stale));
        }
    }
}
#[derive(Default, PartialEq, Copy, Clone)]
struct Vec2(u32,u32);
impl Vec2 {fn new(w:u32,h:u32)->Self{ Self(w,h) }}
#[derive(Default)]
struct Panel { notice:Option<Notice>, task:Option<()> }
#[derive(Default)]
struct Hud { pending:Option<()> }
#[derive(Default)]
struct Gpu {
    scene:Option<()>, ui:Hud, lost:bool, stream_ready:bool, draws:u32, shown:[u32;2],
}
struct View {map:bool}
impl Gpu {
    fn ready(&self)->bool{self.scene.is_some()}
    fn pump(&mut self)->bool{std::mem::take(&mut self.stream_ready)}
    fn draw(&mut self,out:[u32;2],v:View,session:Option<&()>,_:bool,_:Option<&mut ()>,
            meter_notice:Option<&Notice>)->bool{
        self.draws+=1;
        if std::mem::take(&mut self.lost) { return false; }
        let drawable=();
        /*HOOK*/
        self.shown=out;
        true
    }
}
#[derive(Default)]
struct Client {
    meter:Option<Panel>, gpu:Gpu, session:Option<()>, trial:Option<()>, verify:bool,
    size:Vec2, scale:u32, dirty:bool, redraw:bool
}
impl Client {
    fn meter_tick(&mut self)->bool{
        /*TICK*/
        let _=t;
        unreachable!()
    }
    fn tick(&mut self,w:u32,h:u32) {
        let scale=1;
        /*RESIZE*/
        if self.meter.is_some() && self.meter_tick() {return}
        let fly=false;
        /*GATE*/
        let out=[self.size.0,self.size.1];
        let v=View{map:false};
        /*DRAW*/
    }
}
pub fn test(){
    let mut c=Client::default();
    c.gpu.scene=Some(());
    c.meter=Some(Panel{notice:Some(Notice::default()),task:None});
    let state=c.meter.as_ref().unwrap().notice.as_ref().unwrap().state.clone();
    let confirmed=std::env::args().any(|s|s=="confirm");
    let fixed=std::env::args().any(|s|s=="R7" || s=="R8");
    for _ in 0..400 { c.tick(1200,800); }
    let terminal=state.load(Ordering::Acquire);
    if confirmed { assert_eq!(terminal&3,2); } else { assert_eq!(terminal,u64::MAX); }
    assert_eq!(c.gpu.draws,if confirmed{1}else{3});
    let before=c.gpu.draws;
    assert_eq!(c.gpu.shown,[1200,800]);
    assert!(!c.dirty && !c.redraw);
    c.gpu.lost=true;
    c.tick(800,1200);
    assert!(!c.dirty && c.redraw && !c.gpu.lost);
    assert_eq!(c.gpu.shown,[1200,800]);
    c.tick(800,1200);
    let after=c.gpu.draws;
    assert_eq!(after-before, if fixed {2}else{1});
    assert_eq!(c.gpu.shown, if fixed {[800,1200]} else {[1200,800]});
    for _ in 0..360 {
        c.tick(800,1200);
        assert_eq!(c.gpu.draws,after);
        assert!(!c.dirty && !c.redraw);
        assert_eq!(state.load(Ordering::Acquire),terminal);
    }
    let shown=c.gpu.shown;
    c.gpu.stream_ready=true;
    c.gpu.lost=true;
    c.tick(800,1200);
    assert!(c.redraw && !c.dirty && !c.gpu.stream_ready && !c.gpu.lost);
    c.tick(800,1200);
    let stream=c.gpu.draws;
    assert_eq!(stream-after,if fixed {2}else{1});
    for _ in 0..360 {
        c.tick(800,1200);
        assert_eq!(c.gpu.draws,stream);
        assert!(!c.dirty && !c.redraw);
        assert_eq!(state.load(Ordering::Acquire),terminal);
    }
    println!("CPU confirmed={confirmed} initial={before} resize_lost=1 retried={} shown={shown:?} idle360=0 stream_lost=1 stream_retried={} next_idle360=0",
        after-before-1,stream-after-1);
}
'''


def between(src, start, stop):
    a=src.index(start)
    return src[a:src.index(stop,a)]


def extract(root):
    meter=(root/'meter.rs').read_text()
    client=(root/'mod.rs').read_text()
    render=(root/'render.rs').read_text()
    parts={
        'NOTICE':between(meter,'#[derive(Default)]\npub(super) struct Notice','    pub(super) fn attach('),
        'RECEIPT':between(meter,'if Notice::presented(&state, epoch, t)', '\n        });'),
        'TICK':between(meter.split('fn meter_tick(&mut self) -> bool {',1)[1],
                       'let Some(m) = self.meter.as_mut()', '        let report = if'),
        'RESIZE':between(client,'if self.size != Vec2::new(w, h)', '        if self.preview.is_some_and'),
        'GATE':between(client,'if !self.dirty && !self.redraw && !fly','        if let Some(t) = self.trial'),
        'DRAW':between(client,'self.dirty = false;\n        self.redraw = !self.gpu.draw(', '        if self.redraw && fly'),
        'HOOK':between(render,'if let Some(notice) = meter_notice.filter', '        cmd.present_drawable('),
    }
    # Enable the menu argument in this CPU harness only.
    check(parts['DRAW'].count('#[cfg(target_os = "ios")]')==1,'missing ios parameter')
    parts['DRAW']=parts['DRAW'].replace('#[cfg(target_os = "ios")]','')
    source=DRIVER
    for key,value in parts.items():
        source=source.replace('/*'+key+'*/',value)
    return 'mod cpu {\n'+source+'}\nfn main(){cpu::test()}'


def verify():
    root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='R8-menu-'))
    for rev,folder in [('R6',patch.D/'reviews/R6/01/input/I1'),('R7',patch.D/'reviews/R7/01/input/I1'),('R8',HERE)]:
        code=extract(folder/'full'/patch.APPLE)
        check(code==extract(folder/'lean/full'/patch.APPLE),'lean/default menu logic mismatch')
        print(rev,'identical default/lean extracted harness sha256',sha256(code.encode()).hexdigest())
        binary=root/rev
        subprocess.run([BIN/'rustc','--edition','2021','-A','dead_code','-','-o',binary],
                       input=code.encode(),check=True)
        for mode,want in [('confirm','Duo meter menu ready presented=1.000000000 width=1200 height=800 worker=false'),
                          ('exhaust','Duo meter menu unconfirmed attempts=3 worker=false')]:
            result=subprocess.run([binary,rev,mode],text=True,capture_output=True)
            check(result.returncode==0 and result.stderr.splitlines()==[want],result.stderr)
            print(rev,result.stdout.strip(),'ready=',int(mode=='confirm'),'unconfirmed=',int(mode=='exhaust'))


if __name__=='__main__':
    verify()
