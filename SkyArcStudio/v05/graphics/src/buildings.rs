// Per-vertex site ownership is used only in Studio. Triangle order changes in cluster().
use super::{Mesh,Vec3};
use glam::Vec2;
use std::{collections::HashMap,sync::OnceLock};
pub type Changes=HashMap<u32,Change>;
#[derive(Clone,Copy,Debug)]
pub struct Change { pub origin:Vec3,pub delta:Vec3,pub angle:f32,pub height:f32,pub finish:u8 }
impl Change {
 pub fn turn(self,p:Vec3)->Vec3 {
  let a=Vec2::from_angle(self.angle).rotate(Vec2::new(p.x,p.z));
  Vec3::new(a.x,p.y*self.height,a.y)
 }
 pub fn point(self,p:Vec3)->Vec3 { self.origin+self.delta+self.turn(p-self.origin) }
 pub fn color(self,c:&mut [f32;4]) {
  let k=c[3].floor() as i32;
  if self.finish==1 {
   if matches!(k,32|37){c[3]=49.}else if (1..=5).contains(&k){c[3]=k as f32+0.375;}
  }else if self.finish>=2 && matches!(k,0..=5|38|43|44|45){
   let lum=(c[0]*0.3+c[1]*0.6+c[2]*0.1).max(0.015);
   let tint=match self.finish {2=>[1.32,1.07,0.76],3=>[0.67,0.87,1.12],_=>[1.46,0.52,0.32]};
   for j in 0..3 {c[j]=(lum*tint[j]).min(1.);}
  }
 }
}
pub fn ids(s:&str)->Vec<u32>{s.lines().map(|r|r.parse().unwrap()).collect()}
pub fn parts()->&'static HashMap<u32,u32>{
 static PARTS:OnceLock<HashMap<u32,u32>>=OnceLock::new();
 PARTS.get_or_init(||include_str!("parts05.csv").lines().map(|r|{
  let (a,b)=r.split_once(',').unwrap();(a.parse().unwrap(),b.parse().unwrap())
 }).collect())
}
pub fn lookup(name:&str,x:f32,z:f32)->u32{
 static SITES:OnceLock<HashMap<String,u32>>=OnceLock::new();
 let table=SITES.get_or_init(|| include_str!("sites05.csv").lines().map(|r|{
  let mut a=r.split(',');let i=a.next().unwrap().parse().unwrap();(a.next().unwrap().to_string(),i)
 }).collect());
 table.get(&format!("{name}@{x:.2}/{z:.2}")).copied().unwrap_or(0)
}
pub fn edit(id:u32)->Option<Change>{crate::studio::building_change(id)}
impl Mesh {
 pub(crate) fn mark(&mut self,start:usize,id:u32){
  if id==0 || self.vertices.len()==start{return}
  if crate::studio::launch().is_none(){
   self.owners.resize(self.vertices.len(),0);
   self.owners[start..].fill(id);
  }else if let Some(c)=edit(id){
   for v in &mut self.vertices[start..] {
    v.p=c.point(v.p.into()).to_array();
    if v.n!=[0.6,-0.8,0.] {let mut n=Vec3::from(v.n);n.y/=c.height*c.height;v.n=c.turn(n).normalize_or_zero().to_array();}
    c.color(&mut v.paint);
   }
  }
 }
 pub(crate) fn adjust_shells(&mut self,start:usize,id:u32){
  if let Some(c)=edit(id){
   for s in &mut self.shells[start..]{
    s.center=c.point(s.center);s.extent.y*=c.height;
    s.axis=Vec2::from_angle(c.angle).rotate(s.axis);
   }
  }
 }
}
