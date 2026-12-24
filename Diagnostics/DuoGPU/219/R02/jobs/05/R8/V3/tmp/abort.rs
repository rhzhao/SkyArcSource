
#![allow(unused)]
mod lab218 {
    #[derive(Clone,Copy,PartialEq,Debug)]pub enum Arm{A,VO,VS}
    pub fn arm()->Arm{crate::ARM.with(|s|s.get())}
}
use lab218::Arm;
std::thread_local!{
 static ARM:std::cell::Cell<Arm>=const{std::cell::Cell::new(Arm::A)};
 static PROBE:std::cell::Cell<bool>=const{std::cell::Cell::new(false)};
}
mod v3{pub fn launched()->bool{crate::PROBE.with(|s|s.get())}}
mod render {
    #[derive(Default)]struct Scene{canceled:bool,invalidated:bool}
    impl Scene {
        fn cancel_uploads(&mut self,_:()){ self.canceled=true; }
        fn invalidate_shadows(&mut self){ self.invalidated=true; }
    }
    struct Trial{nora_stats:usize, interrupted:bool}
    impl Trial{fn interrupt(&mut self){self.interrupted=true}}
    #[derive(Default)]struct Renderer{scene:Option<Scene>,failed:bool,aborted:Option<&'static str>}
    impl Renderer{
        fn abort_v3(&mut self,why:&'static str){assert!(self.aborted.replace(why).is_none())}
        fn reject(&mut self,mut trial:Option<&mut Trial>,target:bool,traffic219:Option<usize>)->bool {
            let cmd=();
            let input=();
            if target{
                                eprintln!("Metal render target allocation failed {input:?}");
                if super::v3::launched() {
                    self.abort_v3("render target allocation failed");
                }
                // V1 target failure in fixed diagnostics.
                if matches!(super::lab218::arm(), super::lab218::Arm::VS | super::lab218::Arm::VO) {
                    if let Some(t) = trial.as_mut() { t.interrupt(); }
                }
                self.failed = true;
                return false;
            }
                        if let (Some(previous), Some(t)) = (traffic219, trial.as_mut()) {
                t.nora_stats = previous;
            }
            if let Some(scene) = &mut self.scene {
                scene.cancel_uploads(cmd);
                scene.invalidate_shadows();
            }
            if super::v3::launched() {
                self.abort_v3("drawable canceled before submission");
                if let Some(t) = trial.as_mut() { t.interrupt(); }
            }
            return false;
        }
    }
    pub fn test(){
        use super::Arm::*;
        for (arm,probe) in [(A,false),(VO,false),(VS,false),(VO,true)]{
            super::ARM.with(|s|s.set(arm));
            super::PROBE.with(|s|s.set(probe));
            for target in [false,true]{
                for scene in [false,true]{
                    let mut t=Trial{nora_stats:9,interrupted:false};
                    let mut r=Renderer{scene:scene.then(Scene::default),..Default::default()};
                    let touched=scene && arm!=A && !target;
                    assert!(!r.reject(Some(&mut t),target,touched.then_some(3)));
                    assert_eq!(t.nora_stats,if touched{3}else{9});
                    assert_eq!(t.interrupted,probe || (target && arm!=A));
                    assert_eq!(r.failed,target);
                    assert_eq!(r.aborted.is_some(),probe);
                    if let Some(s)=r.scene {
                        assert_eq!((s.canceled,s.invalidated),(!target,!target));
                    }
                }
            }
        }
    }
}
fn main(){render::test()}
