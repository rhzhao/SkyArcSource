//! Diagnostic only. Built in one Mac Dev test node, with SKY261_A4=1.
//! Record clustered source identities before upload. Observe the corresponding
//! renderer objects and its own culling closures at the main render pass.
use super::{Mesh, Tile};
use glam::{Mat4,Vec3};
use std::cell::RefCell;

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
struct Instance {
    slot:usize,id:usize,start:u32,end:u32,
    tier:u8,x:i32,z:i32,
}
thread_local! {
    static SLOTS:RefCell<Vec<Instance>>=const {RefCell::new(Vec::new())};
}
fn enabled()->bool{std::env::var("SKY261_A4").as_deref()==Ok("1")}
fn identify(m:&Mesh)->Option<Vec<Instance>> {
    let mut rows=Vec::with_capacity(6);
    for (slot,t) in m.scenery.iter().enumerate(){
        if !m.casters.contains(&t.far.start) {continue}
        let tier=if t.reach==2500. {1} else if t.reach==f32::INFINITY {0} else {continue};
        if t.far.end as usize>m.indices.len() || t.far.is_empty() || t.far.len()%3!=0 {return None}
        let first=m.vertices.get(*m.indices.get(t.far.start as usize)? as usize)?.p;
        let x=(first[0]/448.).floor() as i32;
        let z=(first[2]/448.).floor() as i32;
        if !matches!((x,z),(5,-9)|(5,-10)|(6,-6)) {continue}
        if rows.iter().any(|v:&Instance| (v.tier,v.x,v.z)==(tier,x,z)) {return None}
        rows.push(Instance{slot,id:t.id,start:t.far.start,end:t.far.end,tier,x,z});
    }
    (rows.len()==6).then_some(rows)
}
pub(super) fn snapshot(city:&Mesh){
    if !enabled(){return}
    let rows=identify(city).unwrap_or_default();
    if rows.is_empty(){eprintln!("SKY261_A4 invalid_snapshot")}
    SLOTS.with(|v| *v.borrow_mut()=rows);
}
#[allow(clippy::too_many_arguments)]
pub(super) fn observe(
    tiles:&[Tile], eye:Vec3, vp:Mat4, time:f32, visibility:f32, size:[u32;2], rays:bool,
    in_view:impl Fn(&Tile)->bool, near:impl Fn(&Tile)->bool,
){
    if !enabled(){return}
    let frame=((time*120.-2.)*0.25).round() as i32;
    let sx=vp.row(0).truncate().length();
    let sy=vp.row(1).truncate().length();
    let aspect=sy/sx;
    let vfov=2.*(1./sy).atan().to_degrees();
    SLOTS.with(|list|{
        let list=list.borrow();
        if list.len()!=6 {eprintln!("SKY261_A4 stale_count");return}
        for v in list.iter(){
            let Some(t)=tiles.get(v.slot) else {eprintln!("SKY261_A4 stale_slot");return};
            if (t.id,t.far.start,t.far.end)!=(v.id,v.start,v.end){
                eprintln!("SKY261_A4 stale_page");return
            }
            let [cx,cy,cz]=t.center.to_array();let [ex,ey,ez]=eye.to_array();
            let [width,height]=size;
            let (tier,x,z)=(v.tier,v.x,v.z);
            eprintln!("SKY261_A4 row frame={frame} time={time:.6} key={tier}/{x}/{z} id={} tri={} cx={cx:.6} cy={cy:.6} cz={cz:.6} r={:.6} reach={} near={} view={} ex={ex:.6} ey={ey:.6} ez={ez:.6} aspect={aspect:.7} vfov={vfov:.6} visibility={visibility} width={width} height={height} rays={}",
                t.id,t.far.len()/3,t.radius,t.reach,near(t) as u8,in_view(t) as u8,rays as u8);
        }
    });
}
