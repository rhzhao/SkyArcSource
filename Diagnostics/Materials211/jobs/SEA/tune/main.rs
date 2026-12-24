#![allow(dead_code)]
mod scene { include!("sea_proof.rs"); }
mod route { include!("route.rs"); }
fn main(){
  let relief=scene::sea_proof::Relief::new(sky_world::relief::grid());
  let mut tot=[0usize;14]; let mut us=[0f64;14]; let mut mx=[0f64;14];
  for leg in 0..14 { for k in 0..150 { let l=&route::LEGS[leg]; let t=l.seconds*k as f32/150.;
    let pose=route::at(leg,t); let (eye,vp)=pose.camera(2853./2007.); let a=pose.p+eye;
    let s=std::time::Instant::now(); let h=relief.hidden(vp,eye,a,f32::INFINITY); let e=s.elapsed().as_secs_f64()*1e6;
    tot[leg]+=h as usize; us[leg]+=e/150.; mx[leg]=mx[leg].max(e);} }
  println!("hidden {:?}\nmean_us {:?}\nmax_us {:?}", tot, us.map(|x|x.round()), mx.map(|x|x.round()));
}
