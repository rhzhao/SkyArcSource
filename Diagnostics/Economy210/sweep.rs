#[test]
#[ignore = "sea receiver temporal counterexample; no time samples"]
fn eco210_sweep() {
 use super::route;
 use std::{fs,io::Write};
 let dir=std::path::PathBuf::from(std::env::var("ECO").unwrap());
 fs::create_dir_all(&dir).unwrap();
 let mut out=fs::File::create(dir.join("delta.csv")).unwrap();
 writeln!(out,"id,arm,k,t,mask,nomirror,pixels,gt8,peak,self_pixels,self_peak").unwrap();
 objc::rc::autoreleasepool(||{
  let d=Device::system_default().unwrap();
  let q=d.new_command_queue();
  let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
  assert!(scene.supports_rt() && super::mobile_profile());
  let target=Targets::new(&d,[1536,1081]).unwrap();
  for id in [6usize,10,20,24] {
   let leg=(id-1)%14;
   for arm in ['B','R'] {
    let mut f=Session::new(10,true);
    let mut buf=vec![vec![0u8;1536*1081*4];3];
    let steps=if leg==9 {150} else {10};
    for k in 0..steps {
     let local=route::LEGS[leg].seconds*(k as f32)/(steps as f32);
     route::fly(&mut f,leg,local);
     let (eye,vp)=route::at(leg,local).camera(2853./2007.);
     let v=View{eye,vp,pose:f.sample(),camera:0,period:((id-1)/14) as u8,quality:1,preview:false,map:false,rays:arm=='B'};
     let mut masks=[0u8;3];
     for j in 0..3 {
      objc::rc::autoreleasepool(||{
       scene.eco_off=j==1;
       let cmd=q.new_command_buffer();
       scene.encode(&d,cmd,&target,&v,Some(&f),true);
       assert!(!scene.streaming());
       masks[j]=scene.eco_mask;
       let read=SampledFrame::take(&d,cmd,&target,&dir,id as u32,k);
       cmd.commit();cmd.wait_until_completed();
       assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
       read.texture.get_bytes(buf[j].as_mut_ptr().cast(),1536*4,MTLRegion::new_2d(0,0,1536,1081),0);
      });
     }
     let dif=|a:usize| {
      let mut p=0;let mut gt=0;let mut peak=0;
      if buf[0]!=buf[a] {
       for (u,v) in buf[0].chunks_exact(4).zip(buf[a].chunks_exact(4)){
        let m=u[0].abs_diff(v[0]).max(u[1].abs_diff(v[1])).max(u[2].abs_diff(v[2]));
        peak=peak.max(m);p+=i32::from(m>0);gt+=i32::from(m>8);
       }
      } (p,gt,peak)
     };
     let (p,g,m)=dif(1);let (s,_,sm)=dif(2);
     writeln!(out,"{id:02},{arm},{k},{local:.6},{},{},{p},{g},{m},{s},{sm}",masks[0],masks[1]).unwrap();
    }
   }
   eprintln!("sweep {id:02} ok");
  }
 });
}
