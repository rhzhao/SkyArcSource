pub(crate) static CANCELLED: std::sync::atomic::AtomicBool=std::sync::atomic::AtomicBool::new(false);
use crate::session::Session;
use glam::{Vec3,Mat4};
use std::{fs::{self,File},io::Write,path::Path,env};
use super::tree_run::Backend;
use super::route::nora;
const SIZE:[u32;2]=[1536,1081];
const ASPECT:f32=1536./1081.;
fn save(path:&Path, data:&[u8]){
 assert_eq!(data.len(),SIZE[0] as usize*SIZE[1] as usize*4);
 let mut enc=png::Encoder::new(std::io::BufWriter::new(File::create_new(path).unwrap()),SIZE[0],SIZE[1]);
 enc.set_color(png::ColorType::Rgba);enc.set_depth(png::BitDepth::Eight);enc.set_compression(png::Compression::Fast);
 let mut img=enc.write_header().unwrap();img.write_image_data(data).unwrap();img.finish().unwrap();
}
fn look(from:Vec3,to:Vec3,p:Vec3)->(Vec3,Mat4){
 let eye=from-p;
 let proj=Mat4::perspective_infinite_reverse_rh(39f32.to_radians(),ASPECT,0.55);
 (eye,proj*Mat4::look_at_rh(eye,to-p,Vec3::Y))
}
fn render(b:&mut Backend,s:&Session,cam:(Vec3,Mat4),settle:bool)->(f64,f64){
 let result=b.render(s,cam.0,cam.1,settle);
 assert!(result.0.is_finite()&&result.0>0.);
 result
}
#[test]
#[ignore]
fn shadow235(){
 let root=std::path::PathBuf::from(env::var_os("SHOT_ROOT").unwrap());
 let stage=env::var("SHOT_STAGE").unwrap();
 let period=env::var("SHOT_PERIOD").unwrap();
 let selection=env::var("SHOT_VIEWS").unwrap_or_default();
 let flight=env::var_os("SHOT_FLIGHT").is_some();
 let period_id=match period.as_str(){"day"=>0,"dusk"=>1,_=>panic!()};
 fs::create_dir(&root).unwrap();
 let time=std::time::Instant::now();
 let mut b=Backend::new(SIZE,period_id);
 if stage=="repeated" {
  use crate::world::lighting::{heights,horizon,Bake};
  let heights = heights();
  let pack=horizon::build(heights,Bake::Sun(period_id==0));
  if period_id==0 {fs::write(root.join("height.bin"),bytemuck::cast_slice(heights)).unwrap();}
  fs::write(root.join("horizon.bin"),bytemuck::cast_slice(&pack)).unwrap();
 }
 eprintln!("scene build {:.2}s {}",time.elapsed().as_secs_f64(),b.evidence());
 let mut flightlog=File::create_new(root.join("flight.csv")).unwrap();
 writeln!(flightlog,"frame,t,wall_ms,gpu_ms,stream,x,y,z").unwrap();
 if flight{
   let mut s=Session::new(10,true);
   let start=nora::camera(nora::fly(&mut s,7.8),ASPECT);
   for j in 0..8{render(&mut b,&s,start,j==0);}
   for k in 0..=60{
     let t=7.8+k as f32/30.;
     let cam=nora::camera(nora::fly(&mut s,t),ASPECT);
     let (wall,gpu)=render(&mut b,&s,cam,false);
     let p=s.sample().p;
     writeln!(flightlog,"{k},{t:.6},{wall:.6},{gpu:.6},{},{},{},{}",u8::from(b.streaming()),p.x,p.y,p.z).unwrap();
   }
   flightlog.sync_all().unwrap();
 }
 let mut s=Session::new(10,true);
 let nora=nora::camera(nora::fly(&mut s,8.8),ASPECT);
 let plan=fs::read_to_string(env::var_os("SHOT_PLAN").unwrap()).unwrap();
 let mut pose=File::create_new(root.join("photos.csv")).unwrap();
 writeln!(pose,"id,view,time,world_x,world_y,world_z,view_projection").unwrap();
 for line in plan.lines().skip(1){
    let f:Vec<_>=line.split(',').collect();
    if f[4]!=stage||f[5]!=period||f.len()<12||!selection.is_empty()&&!selection.split(',').any(|a|a==f[3]){continue;}
    let v:Vec<f32>=f[6..].iter().map(|q|q.parse().unwrap()).collect();
    let live;
    let session=match f[3]{
      "parked"|"departure"=>{live=stop_and_fly(f[3]=="departure");&live}
      _=>&s,
    };
    let cam=match f[3]{
      "parked"|"departure"=>session.sample().camera(0,0.,ASPECT),
      "nora"=>nora,
      _=>look(Vec3::from_slice(&v),Vec3::from_slice(&v[3..]),session.sample().p),
    };
    let world=session.sample().p+cam.0;
    eprintln!("capturing {} {} {:?}",f[0],f[3],world);
    for _ in 0..2{render(&mut b,session,cam,true);}
    assert!(!b.streaming());
    let data=b.rgba();
    save(&root.join(f[1]),&data);
    if stage=="repeated" {
       b.refresh();
       render(&mut b,session,cam,true);
       let forced=b.rgba();
       let count=data.chunks_exact(4).zip(forced.chunks_exact(4)).filter(|(x,y)|x!=y).count();
       let max=data.iter().zip(&forced).map(|(a,b)|a.abs_diff(*b)).max().unwrap();
       eprintln!("cache comparison {} {count} {max}",f[3]);
    }
    let cols=cam.1.to_cols_array().iter().map(|f|format!("{f:.8}")).collect::<Vec<_>>().join(" ");
    writeln!(pose,"{},{},{},{},{},{},{cols}",f[0],f[3],session.sample().time,world.x,world.y,world.z).unwrap();
 }
 let count=env::var("MOTION").ok().and_then(|s|s.parse::<usize>().ok()).unwrap_or(0);
 if count>0{
   let mut s=Session::new(10,true);
   for i in 0..count{
     let t=8.8+i as f32/30.;
     let _=super::route::nora::fly(&mut s,t);
     let cam=look(Vec3::new(-3165.,60.,6040.),Vec3::new(-3100.,5.,5980.),s.sample().p);
     render(&mut b,&s,cam,i==0);
     let num=401+2*i+period_id as usize;
     save(&root.join(format!("{num:02}-motion-{period}.png")),&b.rgba());
   }
 }
 pose.sync_all().unwrap();eprintln!("complete {}",b.evidence());
 fs::write(root.join("complete.txt"),b.evidence()).unwrap();
}
fn stop_and_fly(fly:bool)->Session{
 use sky_sim::PilotInput;
 let mut s=Session::new(2,true);
 for i in 0..120*60{
    s.tick(PilotInput{throttle_rate:if i>=470{-0.45}else{0.},wheel_brake:i>=470,air_brake:i>=470,..Default::default()});
    assert!(!s.finished());
    if s.parked(){break;}
 }
 assert!(s.parked());
 let fixed=s.sample().p;
 for _ in 0..120*120 {s.tick(Default::default());}
 assert_eq!(s.sample().p.x,fixed.x);assert_eq!(s.sample().p.z,fixed.z);
 if fly {
    s.throttle_target=Some(1.2);
    for _ in 0..120*50 {
       let f=s.cur();
       let pull=f.extra[6]>85. && f.extra[9]<0.14;
       s.tick(PilotInput{keys:[i8::from(pull),0,0],..Default::default()});
       assert!(!s.finished());
       if s.cur().extra[7]>30.{break;}
    }
    assert!(!s.parked() && s.cur().extra[7]>30.);
 }
 s
}
