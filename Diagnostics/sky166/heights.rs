fn main(){
  let a:Vec<i32>=std::env::args().skip(1).map(|v|v.parse().unwrap()).collect();
  for z in (a[2]..=a[3]).step_by(a[4] as usize) {
  print!("{z:6} ");
  for x in (a[0]..=a[1]).step_by(a[4] as usize){
  let h=sky_world::relief::surface(x as f64,z as f64);
  let w=sky_world::water(x as f64,z as f64);
  if w>=h {print!("{:>4}",if w>0.0 {"L"} else {"."});} else {print!("{:4}",h.round() as i32);}
  }println!();}}
