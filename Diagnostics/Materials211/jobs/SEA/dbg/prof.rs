#![allow(dead_code)]
mod scene { include!("../harness/sea_proof.rs"); }
use glam::*;
fn main(){
  let r=scene::sea_proof::Relief::new(sky_world::relief::grid());
  let eye=Vec3::new(-8145.0205, 823.4848, 4413.6807);
  let v=Vec3::new(0.9936032, -0.024929404, -0.2763257).normalize();
  let mut t=0.; let mut first=None;
  while t<40000. { let p=eye+v*t; let g=sky_world::relief::coarse(p.x as f64,p.z as f64);
    let lb=r.lowest(Vec2::new(p.x,p.z)-1.,Vec2::new(p.x,p.z)+1.);
    if first.is_none() && p.y<g { first=Some(t); }
    if (t as i32)%1000==0 || (p.y<g+30. && p.y>g-60.) { println!("t={t:.0} x={:.0} z={:.0} ray={:.1} coarse={:.1} lb={:.1} water={:.1}",p.x,p.z,p.y,g,lb, sky_world::water(p.x as f64,p.z as f64)); }
    t+=50.; }
  println!("first below coarse at {first:?}");
}
