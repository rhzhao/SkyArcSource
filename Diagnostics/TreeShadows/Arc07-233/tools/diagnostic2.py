from pathlib import Path
import re,shutil
D=Path(__file__).resolve().parents[1]
for d in ['work','control']:
 root=D/d/'graphics'/'src'
 for kind,folder in [('apple','apple'),('dev','gpu')]:
  shutil.copyfile(D/'jobs'/kind/'rev2/tree_run.rs',root/folder/'tree_run.rs')
 p=root/'apple/mod.rs'
 p.write_text(p.read_text().replace('\nmod tree_review;', '\npub(crate) mod tree_review;'))
 p=root/'apple/tree_run.rs'
 s=p.read_text().replace('fn submit() -> MutexGuard', 'pub(crate) fn submit() -> MutexGuard')
 p.write_text(s)
 p=root/'gpu/tree_run.rs'
 s=p.read_text().replace('let submitted = track_submission(|| {','let _busy = crate::apple::tree_run::submit();\n    let submitted = track_submission(|| {')
 s=s.replace('let uploads = scope.spawn(move || {','let done = done; // close before scope joins, even on unwind\n        let uploads = scope.spawn(move || {')
 p.write_text(s)
 p=root/'apple/tree_review.rs'
 s=p.read_text().replace('pub(super) static CANCELLED','pub(crate) static CANCELLED')
 s=s.replace('Session::new(0, true)','Session::new(10, true)')
 s=s.replace('eye_y,eye_z"','eye_y,eye_z,library"')
 s=s.replace('let (wall, gpu, streaming) = match','let (wall, gpu, streaming, library) = match').replace('(w, g, a.streaming())','(w, g, a.streaming(), a.library())').replace('(w, g, d.streaming())','(w, g, d.streaming(), 0u8)').replace('(wall, gpu, streaming)\n','(wall, gpu, streaming, library)\n').replace('let (wall, gpu, pending) = render','let (wall, gpu, pending, library) = render')
 s=s.replace('{},{}","', '{},{}","').replace('{gpu:.6},{},{},{},{},{},{},{},{}",','{gpu:.6},{},{},{},{},{},{},{},{},{library}",')
 s=s.replace('fs::write(dir.join("complete.txt"), &record).unwrap();', '''assert!(!CANCELLED.load(Ordering::Acquire), "suspended");
        let temp=dir.join("complete.part");
        let mut file=File::create_new(&temp).unwrap();
        file.write_all(record.as_bytes()).unwrap();
        file.sync_all().unwrap();
        drop(file);
        fs::rename(temp,dir.join("complete.txt")).unwrap();''')
 s=s.replace('writer.finish().unwrap();','writer.finish().unwrap();\n    File::open(path).unwrap().sync_all().unwrap();')
 # Optional Mac-only round trip after the four paired photos. No additional phone work.
 s=s.replace('        shots.sync_all().unwrap();','''        #[cfg(target_os = "macos")]
        if std::env::var_os("TREE_RETURN").is_some() {
            let far=lookout(Vec3::new(-8600.,900.,-5600.),Vec3::new(-8400.,260.,-6000.));
            for cam in [far,views[1].1] {
                let (eye,vp)=cam;
                autoreleasepool(|| match &mut backend {
                    Backend::Apple(a)=>{a.render(&still,eye,vp,true);a.render(&still,eye,vp,true); assert!(!a.streaming());},
                    Backend::Dev(a)=>{for _ in 0..2 {assert!(a.render(&still,eye,vp,true).0.is_finite());} assert!(!a.streaming());},
                })
            }
            let id=61+u8::from(self.native)+2*self.period;
            let pixels=autoreleasepool(||match &mut backend{Backend::Apple(a)=>a.rgba(),Backend::Dev(a)=>a.rgba()});
            save(&dir.join(format!("{id:02}-return.png")),&pixels);
        }
        shots.sync_all().unwrap();''')
 p.write_text(s)
 p=root/'apple/host.rs'
 s=p.read_text().replace('TreeWindow { window:None, trial:Some(trial) }','TreeWindow { trial:Some(trial), ..Default::default() }')
 s=s[:s.index('struct TreeWindow {')]+'''#[derive(Default)]
struct TreeWindow {
    stage: Option<Stage>,
    awake: Awake,
    trial: Option<super::tree_review::Trial>,
    worker: Option<std::thread::JoinHandle<bool>>,
}
#[cfg(all(feature="tree-review",target_os="ios"))]
impl TreeWindow {
    fn status(&self, message:&std::ffi::CStr) {
        let Some(stage) = self.stage.as_ref() else {return};
        // UIKit main thread. The label's parent retains it for this launch.
        unsafe {
            let view=stage.view;
            let bounds:Rect=msg_send![view,bounds];
            let label:Id=msg_send![class!(UILabel),new];
            let text:Id=msg_send![class!(NSString),stringWithUTF8String:message.as_ptr()];
            let white:Id=msg_send![class!(UIColor),whiteColor];
            let bg:Id=msg_send![class!(UIColor),blackColor];
            let _:()=msg_send![label,setFrame:bounds];
            let _:()=msg_send![label,setAutoresizingMask:18usize];
            let _:()=msg_send![label,setTextAlignment:1isize];
            let _:()=msg_send![label,setTextColor:white];
            let _:()=msg_send![label,setBackgroundColor:bg];
            let _:()=msg_send![label,setText:text];
            let _:()=msg_send![view,addSubview:label];
            let _:()=msg_send![label, release];
        }
    }
}
#[cfg(all(feature="tree-review",target_os="ios"))]
impl ApplicationHandler for TreeWindow {
    fn resumed(&mut self, el: &ActiveEventLoop) {
        if let Some(stage)=self.stage.as_mut(){stage.fit();}
        let Some(trial)=self.trial.take() else {return};
        self.awake.set(true);
        self.stage=Some(Stage::open(el));
        let description=std::ffi::CString::new(format!("SkyArc    ·    Arc07    /    {}    ·    正在对照渲染，请保持前台",trial.name)).unwrap();
        self.status(&description);
        self.worker=Some(std::thread::Builder::new().name("Arc07 comparison".into()).stack_size(12*1024*1024)
            .spawn(move || {
                let label=trial.name.clone();
                let ok=std::panic::catch_unwind(move || autoreleasepool(||trial.run())).is_ok();
                if !ok {
                    let dir=std::path::PathBuf::from(std::env::var_os("HOME").unwrap()).join("Documents/SkyTrials").join(&label);
                    let _=std::fs::write(dir.join("error.txt"), "Interrupted. Discard trial.");
                    eprintln!("Tree233 failed {label}");
                }
                ok
            }).expect("trial worker"));
    }
    fn about_to_wait(&mut self, el:&ActiveEventLoop) {
        if self.worker.as_ref().is_some_and(|t|t.is_finished()) {
            let ok=self.worker.take().unwrap().join().unwrap_or(false);
            self.awake.set(false);
            self.status(if ok {c"SkyArc    ·    Arc07    /    采样完成，正在导出"} else {c"SkyArc    ·    Arc07    /    采样已中断"});
        }
        el.set_control_flow(if self.worker.is_some(){ControlFlow::WaitUntil(Instant::now()+Duration::from_millis(500))}else{ControlFlow::Wait});
    }
    fn suspended(&mut self,_:&ActiveEventLoop) {
        super::tree_review::CANCELLED.store(true,Ordering::Release);
        self.awake.set(false);
        super::tree_run::drain();
    }
    fn window_event(&mut self,_:&ActiveEventLoop,_:WindowId,event:WindowEvent) {
        if matches!(event,WindowEvent::Resized(_)|WindowEvent::ScaleFactorChanged{..}) {
            if let Some(stage)=self.stage.as_mut(){stage.fit();}
        }
    }
}
'''
 p.write_text(s)
