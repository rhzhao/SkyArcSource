#![allow(dead_code,unused_imports,unexpected_cfgs)]
mod gpu { #[derive(Copy,Clone,Debug,PartialEq,Eq)] pub enum TimeOfDay {Day,Dusk,Sunset,Night} }
mod world; mod harbour; mod traffic;
mod studio { pub fn lake_mesh(_: &mut crate::world::Mesh){} pub fn append(_: &mut crate::world::Mesh){} }
use world::{Mesh,Vertex,lighting::Bake};
use glam::Vec3;
use std::io::{BufWriter, Write};
include!("filter.rs");
fn main(){
 let mut fs=BufWriter::new(std::fs::File::create("opaque.bin").unwrap());
 let mut all=BufWriter::new(std::fs::File::create("unlimited.bin").unwrap());
 let mut mask=BufWriter::new(std::fs::File::create("volumes.bin").unwrap());
 let mut vis=BufWriter::new(std::fs::File::create("faces.bin").unwrap());
 let mut count=[0usize;4];let mut nt=0;let mut pages=0;
 let mut emit=|m:&Mesh, terrain:bool|{
  let mut ranges:Vec<_>=m.scenery.iter().map(|q|(q.far.start,q.far.end,class_of(q.reach))).filter(|r|r.2!=0).collect();
  ranges.sort_unstable_by_key(|r|r.0);let mut cur=0;
  let idx=if terrain{m.cut as usize}else{0};
  for (n,tri) in m.indices[idx..].chunks_exact(3).enumerate(){
    let first=(3*n)as u32;
    while cur<ranges.len()&&ranges[cur].1<=first{cur+=1;}
    let cl=if terrain{0}else{match ranges.get(cur){Some(&(a,b,c)) if(a..b).contains(&first)=>c,_=>0}};
    let Some(v)=corners(m,tri) else{continue};
    let Some(p)=solid(&v)else{continue};
    let s=v[0].part;let k=v[0].paint[3];
    let record=[p[0].x,p[0].y,p[0].z,p[1].x,p[1].y,p[1].z,p[2].x,p[2].y,p[2].z,s,k,cl as f32];
    if !terrain && p.iter().any(|a|(-3500.0..6100.0).contains(&a.x)&&(-4800.0..850.0).contains(&a.z)) {
     vis.write_all(bytemuck::cast_slice(&record)).unwrap();
    }
    if terrain {
      if !rock(s)||p.iter().all(|q| q.y< -9.) {continue}
    }else if building_surface(&v,p).is_none(){continue}
    count[cl]+=1;all.write_all(bytemuck::cast_slice(&record)).unwrap();
    if cl<2 {fs.write_all(bytemuck::cast_slice(&record)).unwrap();}
  }
  if !terrain{nt+=m.indices.len()/3;pages+=1}
 };
 let mut m=world::map_settlements(true,Bake::Survey,Some(127));
 world::kovik::districts(&mut m,|p|emit(&p,false));
 emit(&m,false); drop(m);
 let (land,_)=world::terrain_for(Bake::Survey);emit(&land,true);drop(land);drop(emit);
 println!("pages={pages} triangles={nt} classes={count:?}");
 let mut m=world::map_settlements(true,Bake::Sunset,Some(127));world::kovik::districts(&mut m,|_|{});
 world::export_shells(&m,&mut mask);
 let day=world::map_settlements(true,Bake::Sun(true),Some(127));
 let mut day=day;
 world::kovik::districts(&mut day,|_|{});
 let g=day.reflection_grid();
 let mut dayfile=BufWriter::new(std::fs::File::create("grid_day.bin").unwrap());
 dayfile.write_all(bytemuck::cast_slice(&g)).unwrap();
 let mut tiles=BufWriter::new(std::fs::File::create("tiles.bin").unwrap());
 for i in [22,23] {
  for j in [25,26] {
   let tile=world::detailed_map(i*world::SIDE+j,Bake::Survey,Some(127));
   for tri in tile.indices[..tile.cut as usize].chunks_exact(3) {
    if let Some(v)=corners(&tile,tri) {if let Some(p)=solid(&v) {
      let record=[p[0].x,p[0].y,p[0].z,p[1].x,p[1].y,p[1].z,p[2].x,p[2].y,p[2].z,v[0].part,v[0].paint[3],-1.];
      tiles.write_all(bytemuck::cast_slice(&record)).unwrap();
    }}
   }
  }
 }
 let grid=m.reflection_grid();
 let mut blocks=BufWriter::new(std::fs::File::create("grid.bin").unwrap());blocks.write_all(bytemuck::cast_slice(&grid)).unwrap();
}
