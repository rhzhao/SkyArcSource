//! Standalone diagnostics only. No interaction with the flight command stream.
use super::Rays;
use metal::*;
use objc::{msg_send,sel,sel_impl};
use std::{env,io::Write,path::PathBuf, time::Instant};
const N:usize=1<<18;
const MAX:usize=1<<22;
const ITERS:u32=256;
fn heat()->isize{unsafe{
 let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo),processInfo];
 msg_send![info,thermalState]
}}
fn addr(i:usize,n:usize)->usize{((i as u32).wrapping_mul(2654435761).wrapping_add(0x3abc91) as usize)&(n-1)}
fn verify(label:&str,n:usize,out:&BufferRef,src:&[[u32;4]])->(u64,usize,f64,f32){
 if matches!(label,"empty"|"nop"){return(0,0,0.,0.)}
 let vals=unsafe{std::slice::from_raw_parts(out.contents().cast::<[u32;4]>(),n)};
 let mut hits=0;
 let mut sum=0.0;
 let mut worst=0.0f32;
 let mut sig:u64=0x8e0539ac;
 for (i,v) in vals.iter().copied().enumerate(){
   sig=sig.wrapping_mul(1099511628211)^((v[0] as u64)<<32|v[1] as u64)^((v[2] as u64)<<13|v[3] as u64);
   match label{
    "writes"=>assert_eq!(v,[i as u32,i as u32+1,i as u32+2,i as u32+3]),
    "alu"=>{
     let y=v.map(f32::from_bits);
     assert!(y.into_iter().all(|z|z.is_finite() && z>=0.0 && z<=1.6));
     if i%239==0 {
      let mut x=src[i].map(|q|(q&0xffff) as f32/65536.);
      for _ in 0..ITERS{x=[x[1].mul_add(0.99891,0.001117),x[2].mul_add(0.99875,0.001391),x[3].mul_add(0.99831,0.001709),x[0].mul_add(0.99901,0.000793)];}
      for j in 0..4{worst=worst.max((y[j]-x[j]).abs());}
     }
    },
    "contiguous"|"texlin"=>assert_eq!(v,src[i]),
    "scattered"|"texrand"=>assert_eq!(v,src[addr(i,n)]),
    _=>{
     let j=if label.ends_with("Spread"){addr(i,N)}else{i};
     let c=j&4095;
     let yes=(c%64 + c/64)%2==0;
     assert_eq!(v[3],i as u32);assert_eq!(v[1]!=u32::MAX,yes,"{label} {i}");
     if yes{
      let index=(c/2) as u32;
      if label.starts_with("narrow") {assert_eq!(v[1],index*2,"tie");}
      else {assert_eq!(v[1]/2,index);}
      let d=f32::from_bits(v[0]);
      let expected=-2./f32::from_bits(v[2]);
      assert!(d.is_finite() && expected>1.99 && expected<2.36);
      worst=worst.max((d-expected).abs());hits+=1;sum+=d as f64;
     }
    }
   }
 }
 assert!(worst<0.00001,"{label} {worst}");
 if hits!=0{assert_eq!(hits,n/2)}
 (sig,hits,sum,worst)
}
#[test]
#[ignore]
fn standalone(){
 let path=PathBuf::from(env::var_os("METRICS").unwrap());
 let mut file=std::io::BufWriter::new(std::fs::OpenOptions::new().write(true).create_new(true).open(path.join("samples.csv")).unwrap());
 let repeats=env::var("BATCHES").ok().map(|s|s.parse::<usize>().unwrap()).unwrap_or(6);
 writeln!(file,"block,order,slot,test,n,loops,reads,writes,thermal0,thermal1,gpu_start,gpu_end,gpu_ms,submit_us,submit_to_complete_ms,host_verified,signature,hits,sum_hit_m,max_error,allocated").unwrap();
 objc::rc::autoreleasepool(||{
 let d=Device::system_default().unwrap();
 let q=d.new_command_queue();
 let setup=Instant::now();
 let mut tris=Vec::new();
 for z in 0..64 {for x in 0..64{
  if (x+z)%2==1{continue;}
  let u=x as f32;let v=z as f32;
  for _ in 0..2 {tris.extend([[u+0.02,v+0.02,0.],[u+0.98,v+0.02,0.],[u+0.5,v+0.98,0.]]);}
 }}
 let geo=Rays::build(&d,&q,&Default::default(),&tris).unwrap();
 let seed=0x1c104217u32;
 let src:Vec<[u32;4]>=(0..MAX as u32).map(|i|[i^seed,i.wrapping_mul(73),i.rotate_right(11),i.wrapping_mul(0x9e3779b9).wrapping_add(seed)]).collect();
 let source=d.new_buffer_with_data(src.as_ptr().cast(),(MAX*16) as _,MTLResourceOptions::StorageModeShared);
 let td=TextureDescriptor::new();td.set_width(1024);td.set_height((MAX/1024) as u64);td.set_pixel_format(MTLPixelFormat::RGBA32Uint);td.set_usage(MTLTextureUsage::ShaderRead);td.set_storage_mode(MTLStorageMode::Shared);
 let tex=d.new_texture(&td);
 tex.replace_region(MTLRegion::new_2d(0,0,1024,(MAX/1024) as u64),0,src.as_ptr().cast(),16384);
 let shader=std::fs::read_to_string(env::var("METER_MSL").unwrap()).unwrap();
 let lib=d.new_library_with_source(&shader,&CompileOptions::new()).unwrap();
 let mut tests=vec![("empty",0),("nop",1),("nop",N),("writes",N),("alu",N)];
 for size in [1<<16,MAX]{for op in ["contiguous","scattered","texlin","texrand"]{tests.push((op,size));}}
 for op in ["anyCoherent","closestCoherent","narrowCoherent","anySpread","closestSpread","narrowSpread"]{tests.push((op,N));}
 let jobs=tests.iter().map(|&(name,n)|{
  let f=lib.get_function(if name=="empty"{"nop"}else{name},None).unwrap();
  let p=d.new_compute_pipeline_state_with_function(&f).unwrap();
  let target=d.new_buffer((n.max(1)*16) as u64,MTLResourceOptions::StorageModeShared);
  (p,target)
 }).collect::<Vec<_>>();
 eprintln!("{} triangles={} size={} setup={:?} tiers={}",d.name(),geo.triangles(),d.current_allocated_size(),setup.elapsed(),heat());
 let mut checks=std::collections::HashMap::new();
 let isolated=env::var("METER_ISOLATED").as_deref()==Ok("1");
 let run=|t:usize|{
   let(name,n)=tests[t]; let(ref p,ref dst)=jobs[t];
   let cb=q.new_command_buffer(); let h=heat();
   let ts=Instant::now();
   if name!="empty"{
    let e=cb.new_compute_command_encoder();e.set_compute_pipeline_state(p);
    if name!="nop" {e.set_buffer(0,Some(dst),0);}
    if name=="alu"||name=="contiguous"||name=="scattered"{e.set_buffer(1,Some(&source),0);}
    if name=="texlin"||name=="texrand"{e.set_texture(0,Some(&tex));}
    if name.ends_with("Spread")||name.ends_with("Coherent"){e.set_acceleration_structure(2,Some(&geo.structure));}
    if matches!(name,"alu"|"scattered"|"texrand"){
       let arg=if name=="alu"{ITERS}else{n as u32};e.set_bytes(3,4,(&arg as *const u32).cast());
    }
    e.dispatch_threads(MTLSize::new(n as u64,1,1),MTLSize::new(128.min(n as u64),1,1));e.end_encoding();
   }
   cb.commit();
   let elapsed=ts.elapsed().as_secs_f64()*1e6;
   let done=if isolated {cb.wait_until_completed();Some((ts.elapsed().as_secs_f64()*1e3, heat()))}else{None};
   (cb.to_owned(),ts,elapsed,h,done)
 };
 for block in -1..(repeats as i32){
   let turns=if block<0{"W"}else if block%2==0{"ABBA"}else{"BAAB"};
   for (slot,dir) in turns.chars().enumerate(){
    objc::rc::autoreleasepool(||{
     let mut ids=(0..tests.len()).collect::<Vec<_>>();
     if dir=='B'{ids.reverse();}
     // Paired submit modes use identical kernels, ordering and outputs.
     let commands=ids.iter().copied().map(run).collect::<Vec<_>>();
     let mut times=Vec::new();
     for (cb,start,_,_,done) in &commands{
       cb.wait_until_completed();
       let (endms,t1)=done.unwrap_or_else(||(start.elapsed().as_secs_f64()*1e3,heat()));
       assert_eq!(cb.status(),MTLCommandBufferStatus::Completed);
       let cb:&CommandBufferRef=cb; let (a,b):(f64,f64)=unsafe{(msg_send![cb,GPUStartTime],msg_send![cb,GPUEndTime])};
       assert!(b>=a);times.push((a,b,endms,t1));
     }
     for (k,&idx) in ids.iter().enumerate(){
      let(name,n)=tests[idx];let(a,b,wall,h1)=times[k];let(_,_,submit,h,_)=&commands[k];
      let chk=verify(name,n,&jobs[idx].1,&src);
      if let Some(prev)=checks.insert((name,n),chk.0){
       if !name.starts_with("any") && !name.starts_with("closest"){assert_eq!(prev,chk.0,"{name}");}
      }
      let ray=name.ends_with("Coherent")||name.ends_with("Spread");
      let bytes=if matches!(name,"nop"|"empty"){0}else{n*16};
      let reads=if ray||name=="writes"{0}else{bytes};
      writeln!(file,"{block},{turns},{slot},{name},{n},{},{reads},{bytes},{h},{h1},{a:.9},{b:.9},{:.9},{submit:.6},{wall:.6},{},{:016x},{},{:.8},{:.9},{}",if name=="alu"{ITERS}else{1},(b-a)*1e3,usize::from(bytes>0),chk.0,chk.1,chk.2,chk.3,d.current_allocated_size()).unwrap();
     }
     file.flush().unwrap();
    });
   }
 }
 });
}
