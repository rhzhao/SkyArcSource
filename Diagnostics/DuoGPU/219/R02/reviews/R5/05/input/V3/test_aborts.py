"""Inject actual precommit fallback branches into a CPU-only state fixture."""
import subprocess
import static_check as sc

def block(s, begin):
    at=s.index(begin)
    return s[at:s.index('return false;',at)+len('return false;')]

source=r'''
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
                // TARGET
            }
            // CANCEL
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
'''
def check():
    s=sc.plan(False)['render.rs']
    failure=block(s,'                eprintln!("Metal render target allocation failed')
    cancel=block(s,'            if let (Some(previous), Some(t)) = (traffic219')
    for snippet in (failure,cancel):
        assert all(k not in snippet for k in ('commit(','.finish(','postcommit','pending = Some'))
    (sc.OUT/'abort.rs').write_text(source.replace('// TARGET',failure).replace('// CANCEL',cancel))
    subprocess.run(['rustc','--edition','2021','abort.rs','-o','abort'],check=True,cwd=sc.OUT)
    subprocess.run([sc.OUT/'abort'],check=True,cwd=sc.OUT,capture_output=True)
    print('16 CPU early exits: A, VS, VO, VO proof x target/drawable x with/without scene')
if __name__=='__main__':check()
