#![allow(dead_code,unused_imports,unexpected_cfgs)]
mod gpu { #[derive(Copy,Clone,Debug,PartialEq,Eq)] pub enum TimeOfDay {Day,Dusk,Sunset,Night} }
mod world; mod harbour; mod traffic;
mod studio { pub fn lake_mesh(_: &mut crate::world::Mesh){} pub fn append(_: &mut crate::world::Mesh){} }
use world::{Mesh,Vertex,lighting::Bake};use glam::Vec3;
use std::io::{BufWriter, Write};
include!("filter.rs");
fn emit(m:&Mesh,water:bool,f:&mut BufWriter<std::fs::File>) {
 for tri in m.indices[..if water{m.indices.len()}else{m.cut as usize}].chunks_exact(3) {
  let v=corners(m,tri).unwrap();if let Some(p)=solid(&v){
   if water && v[0].part!=7. {continue;}
   if p.iter().any(|q|(3550.0..6750.0).contains(&q.x)&&(-9300.0.. -5500.0).contains(&q.z)){
     let record=[p[0].x,p[0].y,p[0].z,p[1].x,p[1].y,p[1].z,p[2].x,p[2].y,p[2].z,v[0].part,v[0].paint[3],v[0].paint[1]];
     f.write_all(bytemuck::cast_slice(&record)).unwrap();
   }
  }
 }
}
fn main(){
 let mut stream=BufWriter::new(std::fs::File::create("fallfaces.bin").unwrap());
 let water=world::eastern_probe();emit(&water,true,&mut stream);
 for j in 14..=18 { for i in 27..=30 {
    let tile=world::detailed_map(j*world::SIDE+i,Bake::Survey,Some(127));emit(&tile,false,&mut stream);
 }}
}
