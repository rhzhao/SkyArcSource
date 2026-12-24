from pathlib import Path as P
def mod(file,anchor,change):
 f=P('graphics/src/'+file)
 s=f.read_text()
 assert s.count(anchor)==1,(f,anchor)
 f.write_text(s.replace(anchor,change))
mod('gpu/tree_run.rs','    pub(crate) fn new(size:', '''    pub(crate) fn streaming(&self)->bool{self.renderer.as_ref().unwrap().map_pending()}
    pub(crate) fn evidence(&self)->String{
        format!("gpu={} renderer=Dev wgsl_software_queries=true streaming={} {}",self.gpu.name,self.streaming(), self.renderer.as_ref().unwrap().stats())
    }
    pub(crate) fn new(size:''')
mod('apple/tree_run.rs','    pub(crate) fn new(size:', '''    pub(crate) fn streaming(&self)->bool{self.scene.as_ref().unwrap().streaming()}
    pub(crate) fn new(size:''')
mod('apple/mod.rs','mod trial;', '''#[cfg(feature="tree-review")]
mod tree_review;
mod trial;''')
mod('apple/host.rs','    let events = EventLoop::new().expect("event loop");','''    #[cfg(all(feature="tree-review",target_os="macos"))]
    if let Some(trial)=super::tree_review::Trial::read() {
        return autoreleasepool(||trial.run());
    }
    let events = EventLoop::new().expect("event loop");
    #[cfg(all(feature="tree-review",target_os="ios"))]
    if let Some(trial)=super::tree_review::Trial::read() {
        return events.run_app(&mut TreeWindow { window:None, trial:Some(trial) }).expect("tree loop");
    }''')
