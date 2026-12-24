#![allow(dead_code)]
mod scene { include!("sea_proof.rs"); }
mod route { include!("route.rs"); }
fn main(){
  let relief=scene::sea_proof::Relief::new(sky_world::relief::grid());
  for (leg,t) in [(9usize,0.0f32),(9,2.0),(9,4.5)] {
    let pose=route::at(leg,t); let (eye,vp)=pose.camera(2853./2007.); let a=pose.p+eye;
    eprintln!("leg {leg} t {t} eye {a:?} floor {}", sky_world::relief::floor(a.x as f64,a.z as f64));
    let h=relief.hidden(vp,eye,a,f32::INFINITY); eprintln!("hidden {h}");
  }
}
