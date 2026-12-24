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

// ===== O01 correctness entry, appended after `standalone`. =====
// Correctness only: no timing columns, and nothing here runs inside a flight.
// `standalone`, its kernels, sizes, orders and parameters are untouched. The extra MSL is behind
// `#if defined(METER_CHECK)`, which only this test defines, so the timing library is unchanged.
// Every round: poison every output element on the CPU, dispatch, read back every element and every
// lane, compare against host references computed independently of GPU arithmetic.
use std::collections::HashMap;
const CHECK_BOUND:f32=2.36;
const CHECK_BIAS:f32=0.11;
const CHECK_TOL:f64=1e-5;
const CHECK_STD:[[f32;2];3]=[[0.02,0.02],[0.98,0.02],[0.5,0.98]];
const CHECK_ALT:[[f32;2];3]=[[0.06,0.04],[0.97,0.10],[0.44,0.97]];
// Non-upward rays per cell kind must see this many faces within [bias, bound].
const CHECK_KIND_FACES:[usize;10]=[0,1,2,3,3,3,2,1,2,0];
const CHECK_KIND_NAMES:[&str;10]=["empty","single","dup2","dup3","depth3","narrow","coplanar","biasBelow","biasAbove","far"];

#[derive(Clone,Copy,PartialEq,Debug)]
enum CheckQuery{Any,Closest,Narrow}
#[derive(Clone,Copy,PartialEq,Debug)]
enum CheckKind{Writes,Alu,Contiguous,Scattered,Texlin,Texrand,Trace(bool,CheckQuery),Layers(bool)}
#[derive(Clone,Copy)]
struct CheckTri{p:[[f32;2];3],z:f32}
struct CheckJob{label:String,kind:CheckKind,n:usize,words:usize,pipe:ComputePipelineState,dst:Buffer}

#[derive(Default)]
struct Tally{
 elements:u64,fail:u64,hits:u64,misses:u64,ties:u64,closest_high:u64,strict_low:u64,
 coplanar:u64,coplanar_low:u64,any_deeper:u64,bitexact:u64,max_abs:f64,max_ulp:u64,amb:u64,notes:Vec<String>,
}
impl Tally{
 fn bad(&mut self,msg:String){self.fail+=1;if self.notes.len()<16{self.notes.push(msg);}}
}

fn mix64(mut z:u64)->u64{
 z=z.wrapping_add(0x9e3779b97f4a7c15);
 z=(z^(z>>30)).wrapping_mul(0xbf58476d1ce4e5b9);
 z=(z^(z>>27)).wrapping_mul(0x94d049bb133111eb);
 z^(z>>31)
}
// Four independent 64-bit chains, one per 32-bit lane. Each step feeds the whole lane (high half)
// and the element index (low half), so no bit field overlaps another.
fn sig256(vals:&[[u32;4]])->String{
 let mut h=[0x243f6a8885a308d3u64,0x13198a2e03707344,0xa4093822299f31d0,0x082efa98ec4e6c89];
 for (i,v) in vals.iter().enumerate(){
  for l in 0..4{h[l]=mix64(h[l]^(((v[l] as u64)<<32)|(i as u64&0xffff_ffff))).rotate_left(1+7*l as u32);}
 }
 for l in 0..4{h[l]=mix64(h[l]^vals.len() as u64);}
 format!("{:016x}{:016x}{:016x}{:016x}",h[0],h[1],h[2],h[3])
}
fn check_poison(round:u32,job:usize,w:usize,l:usize)->u32{
 (mix64(((round as u64)<<56)^((job as u64)<<48)^((w as u64)<<2)^l as u64)>>32) as u32
}
fn check_expected_mem(kind:CheckKind,i:usize,n:usize,src:&[[u32;4]])->[u32;4]{
 match kind{
  CheckKind::Writes=>{let x=i as u32;[x,x.wrapping_add(1),x.wrapping_add(2),x.wrapping_add(3)]},
  CheckKind::Contiguous|CheckKind::Texlin=>src[i],
  CheckKind::Scattered|CheckKind::Texrand=>src[addr(i,n)],
  _=>unreachable!(),
 }
}
fn check_alu_ref(s:[u32;4])->[f32;4]{
 let mut x=s.map(|q|(q&0xffff) as f32/65536.);
 for _ in 0..ITERS{x=[x[1].mul_add(0.99891,0.001117),x[2].mul_add(0.99875,0.001391),x[3].mul_add(0.99831,0.001709),x[0].mul_add(0.99901,0.000793)];}
 x
}
// Same soup as `standalone`: duplicated, identical triangles in the even cells of a 64x64 board.
fn check_original()->Vec<CheckTri>{
 let mut v=Vec::new();
 for z in 0..64u32{for x in 0..64u32{
  if (x+z)%2==1{continue;}
  let (u,w)=(x as f32,z as f32);
  for _ in 0..2{v.push(CheckTri{p:[[u+0.02,w+0.02],[u+0.98,w+0.02],[u+0.5,w+0.98]],z:0.0});}
 }}
 v
}
// Independent fixture. Cell kind = (cx+7cy)%10. Emission order sets primitive ids, so the nearest
// face is deliberately the highest id in depth3/narrow/biasAbove.
fn check_layers()->(Vec<CheckTri>,Vec<u8>){
 let mut v=Vec::new();
 let mut kinds=vec![0u8;4096];
 for cy in 0..64u32{for cx in 0..64u32{
  let kind=((cx+7*cy)%10) as u8;
  kinds[(cy*64+cx) as usize]=kind;
  let faces:Vec<([[f32;2];3],f32)>=match kind{
   0=>vec![],
   1=>vec![(CHECK_STD,0.)],
   2=>vec![(CHECK_STD,0.);2],
   3=>vec![(CHECK_STD,0.);3],
   4=>vec![(CHECK_STD,-0.3),(CHECK_STD,-0.15),(CHECK_STD,0.)],
   5=>vec![(CHECK_STD,-0.0025),(CHECK_STD,-0.0015),(CHECK_STD,0.)],
   6=>vec![(CHECK_STD,0.),(CHECK_ALT,0.)],
   7=>vec![(CHECK_STD,0.),(CHECK_STD,1.90)],
   8=>vec![(CHECK_STD,0.),(CHECK_STD,1.88)],
   _=>vec![(CHECK_STD,-0.40)],
  };
  for (shape,z) in faces{v.push(CheckTri{p:shape.map(|q|[cx as f32+q[0],cy as f32+q[1]]),z});}
 }}
 (v,kinds)
}
fn check_soup(t:&[CheckTri])->Vec<[f32;3]>{t.iter().flat_map(|t|t.p.map(|q|[q[0],q[1],t.z])).collect()}
fn check_grid(t:&[CheckTri])->HashMap<(i32,i32),Vec<u32>>{
 let mut g:HashMap<(i32,i32),Vec<u32>>=HashMap::new();
 for (k,t) in t.iter().enumerate(){
  let cx=((t.p[0][0]+t.p[1][0]+t.p[2][0])/3.0).floor() as i32;
  let cy=((t.p[0][1]+t.p[1][1]+t.p[2][1])/3.0).floor() as i32;
  g.entry((cx,cy)).or_default().push(k as u32);
 }
 g
}
fn check_zs(t:&[CheckTri])->Vec<f32>{
 let mut z:Vec<f32>=t.iter().map(|t|t.z).collect();
 z.sort_by(|a,b|a.total_cmp(b));z.dedup();z
}
// Signed distance to the nearest edge of a horizontal triangle, positive inside.
fn check_margin(t:&CheckTri,x:f64,y:f64)->f64{
 let p=t.p.map(|q|[q[0] as f64,q[1] as f64]);
 let area=(p[1][0]-p[0][0])*(p[2][1]-p[0][1])-(p[1][1]-p[0][1])*(p[2][0]-p[0][0]);
 let s=area.signum();
 let mut m=f64::INFINITY;
 for k in 0..3{
  let (a,b)=(p[k],p[(k+1)%3]);
  let (ex,ey)=(b[0]-a[0],b[1]-a[1]);
  m=m.min((ex*(y-a[1])-ey*(x-a[0]))*s/(ex*ex+ey*ey).sqrt());
 }
 m
}
// Host reference in f64 from the exact f32 inputs. Distances are parametric along the given
// direction, as Metal reports them. Faces within 1e-4 of an edge, the bias or the bound count as
// ambiguous; the fixtures are built so that none exist.
fn check_ref(tris:&[CheckTri],grid:&HashMap<(i32,i32),Vec<u32>>,zs:&[f32],o:[f64;3],d:[f64;3],bias:f64,bound:f64,amb:&mut u64)->Vec<(f64,u32)>{
 let mut out=Vec::new();
 if d[2]==0.0{return out;}
 for &zf in zs{
  let t=(zf as f64-o[2])/d[2];
  if !(t>0.0){continue;}
  let (px,py)=(o[0]+t*d[0],o[1]+t*d[1]);
  let (cx,cy)=(px.floor() as i32,py.floor() as i32);
  for gx in cx-1..=cx+1{for gy in cy-1..=cy+1{
   if let Some(list)=grid.get(&(gx,gy)){
    for &id in list{
     let tr=&tris[id as usize];
     if tr.z!=zf{continue;}
     let m=check_margin(tr,px,py);
     if m.abs()<1e-4{*amb+=1;continue;}
     if m<0.0{continue;}
     if (t-bias).abs()<1e-4||(t-bound).abs()<1e-4{*amb+=1;continue;}
     if t<bias||t>bound{continue;}
     out.push((t,id));
    }
   }
  }}
 }
 out.sort_by(|a,b|a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
 out
}
// Same arithmetic as `probe` in meter.metal, done on the host.
fn check_probe(i:u32,spread:bool)->([f64;3],[f64;3]){
 let j=if spread{addr(i as usize,N) as u32}else{i};
 let c=j&4095;
 let tx=(c&63) as f32+0.5+(((j>>12)&7) as f32-3.5)*0.024;
 let ty=(c>>6) as f32+0.5+(((j>>15)&7) as f32-3.5)*0.024;
 let (ox,oy)=if spread{((((j>>1)&15) as i32-7) as f32*0.089,(((j>>5)&15) as i32-7) as f32*0.089)}else{(0.05f32,0.15f32)};
 let (fx,fy)=(ox as f64,oy as f64);
 let l=(fx*fx+fy*fy+4.0).sqrt();
 ([(tx-ox) as f64,(ty-oy) as f64,2.0],[fx/l,fy/l,-2.0/l])
}
// Host-generated rays for checkTrace: [origin, bound] then [direction, bias]. j>>12==63 points up.
fn check_rays(spread:bool,kinds:&[u8])->(Vec<[f32;4]>,Vec<u8>){
 let mut r=Vec::with_capacity(2*N);
 let mut k=Vec::with_capacity(N);
 for i in 0..N as u32{
  let j=if spread{addr(i as usize,N) as u32}else{i};
  let c=j&4095;let s=j>>12;
  let h=mix64(j as u64^0x5eed0171) as u32;
  let tx=(c&63) as f32+0.5+((s&7) as f32-3.5)*0.016;
  let ty=(c>>6) as f32+0.40+(((s>>3)&7) as f32-3.5)*0.016;
  let (ox,oy)=if spread{(((h&15) as f32-7.5)*0.008,(((h>>4)&15) as f32-7.5)*0.008)}else{(0.03f32,0.05f32)};
  let l=(ox*ox+oy*oy+4.0f32).sqrt();
  let dz=if s==63{2.0/l}else{-2.0/l};
  r.push([tx-ox,ty-oy,2.0,CHECK_BOUND]);
  r.push([ox/l,oy/l,dz,CHECK_BIAS]);
  k.push(kinds[c as usize]);
 }
 (r,k)
}
// Judges one returned (distance bits, id). Misses must be the exact sentinel (bound, -1).
// Any: existence and membership only. Closest: nearest depth, any member of an equal-depth group.
// Narrow: nearest depth; lowest id only for strictly equal depth with identical vertices. Coplanar
// faces with different vertices may differ by an ulp in hardware distance, so only membership is
// enforced there and the low-id rate is reported.
fn check_judge(t:&mut Tally,tris:&[CheckTri],exp:&[(f64,u32)],q:CheckQuery,dist:u32,id:u32,label:&str,i:usize)->Option<u32>{
 if exp.is_empty(){
  if dist==CHECK_BOUND.to_bits()&&id==u32::MAX{t.misses+=1;}
  else{t.bad(format!("{label} {i} {q:?}: expected miss sentinel, got d={dist:#010x} id={id:#x}"));}
  return None;
 }
 let d=f32::from_bits(dist) as f64;
 if id==u32::MAX||!d.is_finite(){t.bad(format!("{label} {i} {q:?}: expected hit, got d={dist:#010x} id={id:#x}"));return None;}
 let tmin=exp[0].0;
 if let Some(next)=exp.iter().find(|e|e.0!=tmin){if next.0-tmin<1e-4{t.amb+=1;}}
 if q==CheckQuery::Any{
  match exp.iter().find(|e|e.1==id){
   Some(e)=>{
    let err=(d-e.0).abs();t.max_abs=t.max_abs.max(err);
    if !(err<=CHECK_TOL){t.bad(format!("{label} {i} Any: id {id} d={d} want {}",e.0));return None;}
    t.hits+=1;if e.0!=tmin{t.any_deeper+=1;}
   }
   None=>{t.bad(format!("{label} {i} Any: id {id} not among {:?}",exp));return None;}
  }
  return Some(id);
 }
 let tied:Vec<u32>=exp.iter().filter(|e|e.0==tmin).map(|e|e.1).collect();
 let err=(d-tmin).abs();t.max_abs=t.max_abs.max(err);
 if !tied.contains(&id)||!(err<=CHECK_TOL){t.bad(format!("{label} {i} {q:?}: id {id} d={d}, want {:?} at {tmin}",tied));return None;}
 t.hits+=1;
 if tied.len()>1{
  t.ties+=1;
  let low=*tied.iter().min().unwrap();
  let strict=tied.iter().all(|&k|tris[k as usize].p==tris[low as usize].p);
  if q==CheckQuery::Closest{if id!=low{t.closest_high+=1;}}
  else if strict{
   if id==low{t.strict_low+=1;}else{t.bad(format!("{label} {i} Narrow: equal-depth tie chose {id}, lowest {low}"));return None;}
  }else{t.coplanar+=1;if id==low{t.coplanar_low+=1;}}
 }
 Some(id)
}
fn check_mem(t:&mut Tally,kind:CheckKind,out:&[[u32;4]],n:usize,src:&[[u32;4]],label:&str){
 for (i,v) in out.iter().enumerate(){
  t.elements+=1;
  let e=check_expected_mem(kind,i,n,src);
  for l in 0..4{if v[l]==e[l]{t.bitexact+=1;}}
  if *v!=e{t.bad(format!("{label} {i}: {:08x?} != {:08x?}",v,e));}
 }
}
fn check_alu(t:&mut Tally,out:&[[u32;4]],reference:&[[f32;4]],label:&str){
 for (i,v) in out.iter().enumerate(){
  t.elements+=1;
  for l in 0..4{
   let (y,r)=(f32::from_bits(v[l]),reference[i][l]);
   if v[l]==r.to_bits(){t.bitexact+=1;}
   if !y.is_finite()||!(0.0..=1.6).contains(&y){t.bad(format!("{label} {i}.{l}: {:#010x} out of range",v[l]));continue;}
   let err=(y as f64-r as f64).abs();
   t.max_abs=t.max_abs.max(err);
   t.max_ulp=t.max_ulp.max((v[l] as i64-r.to_bits() as i64).unsigned_abs());
   if err>CHECK_TOL{t.bad(format!("{label} {i}.{l}: gpu {y:e} cpu {r:e}"));}
  }
 }
}
fn check_trace(t:&mut Tally,out:&[[u32;4]],exp:&[Vec<(f64,u32)>],dz:&[f64],tris:&[CheckTri],q:CheckQuery,label:&str){
 for (i,v) in out.iter().enumerate(){
  t.elements+=1;
  if v[3]!=i as u32{t.bad(format!("{label} {i}: index lane {:#x}",v[3]));continue;}
  let g=f32::from_bits(v[2]) as f64;
  // GPU dir.z against the host-normalised direction; fast-math normalize stays within a few ulps.
  if !((g-dz[i]).abs()<=2e-6){t.bad(format!("{label} {i}: dir.z {g} host {}",dz[i]));continue;}
  check_judge(t,tris,&exp[i],q,v[0],v[1],label,i);
 }
}
fn check_layer_out(ts:&mut [Tally],kind_of:&[u8],out:&[[u32;4]],exp:&[Vec<(f64,u32)>],rays:&[[f32;4]],tris:&[CheckTri],label:&str)->(u64,u64){
 let (mut ties,mut high)=(0u64,0u64);
 for i in 0..exp.len(){
  let t=&mut ts[kind_of[i] as usize];
  t.elements+=1;
  let (w0,w1)=(out[2*i],out[2*i+1]);
  if w1[3]!=i as u32||w1[2]!=rays[2*i+1][2].to_bits(){t.bad(format!("{label} {i}: echo {:#x} {:#010x}",w1[3],w1[2]));continue;}
  check_judge(t,tris,&exp[i],CheckQuery::Any,w0[0],w0[1],label,i);
  let c=check_judge(t,tris,&exp[i],CheckQuery::Closest,w0[2],w0[3],label,i);
  let r=check_judge(t,tris,&exp[i],CheckQuery::Narrow,w1[0],w1[1],label,i);
  if let (Some(ci),Some(_))=(c,r){
   let (dc,dr)=(f32::from_bits(w0[2]) as f64,f32::from_bits(w1[0]) as f64);
   if !(dr<=dc+1e-6){t.bad(format!("{label} {i}: narrow {dr} beyond closest {dc}"));}
   let tmin=exp[i][0].0;
   let tied:Vec<u32>=exp[i].iter().filter(|e|e.0==tmin).map(|e|e.1).collect();
   if tied.len()>1{ties+=1;if ci!=*tied.iter().min().unwrap(){high+=1;}}
  }
 }
 (ties,high)
}

#[test]
#[ignore]
fn correctness(){
 let path=PathBuf::from(env::var_os("METRICS").expect("METRICS"));
 let rounds=env::var("CHECK_ROUNDS").ok().map(|s|s.parse::<usize>().unwrap()).unwrap_or(4);
 assert!(rounds>=2,"CHECK_ROUNDS must be at least 2 for repeat checks");
 let open=|name:&str|std::io::BufWriter::new(std::fs::OpenOptions::new().write(true).create_new(true).open(path.join(name)).unwrap());
 let mut csv=open("check.csv");
 let mut notes=open("notes.txt");
 writeln!(csv,"round,mode,order,test,n,elements,lanes,failures,query_hits,query_misses,ties,closest_high,narrow_strict_low,coplanar,coplanar_low,any_deeper,bitexact_lanes,max_abs,max_ulp,repeat_diff,repeat_gated_diff,ambiguous,thermal0,thermal1,sig256").unwrap();
 let mut total_fail=0u64;
 let (mut tie_rays,mut tie_high)=(0u64,0u64);
 objc::rc::autoreleasepool(||{
  let d=Device::system_default().unwrap();
  let q=d.new_command_queue();
  let setup=Instant::now();
  // Fixtures and host references.
  let otris=check_original();
  let (ogrid,ozs)=(check_grid(&otris),check_zs(&otris));
  let geo=Rays::build(&d,&q,&Default::default(),&check_soup(&otris)).unwrap();
  let (ltris,kinds)=check_layers();
  let (lgrid,lzs)=(check_grid(&ltris),check_zs(&ltris));
  let geo2=Rays::build(&d,&q,&Default::default(),&check_soup(&ltris)).unwrap();
  assert_eq!(geo.triangles(),otris.len());
  assert_eq!(geo2.triangles(),ltris.len());
  let (bias,bound)=(CHECK_BIAS as f64,CHECK_BOUND as f64);
  let mut fixture=Tally::default();
  let mut oexp=Vec::new();let mut odz=Vec::new();
  for spread in [false,true]{
   let (mut e,mut z)=(Vec::with_capacity(N),Vec::with_capacity(N));
   for i in 0..N{
    let (o,dd)=check_probe(i as u32,spread);
    let r=check_ref(&otris,&ogrid,&ozs,o,dd,bias,bound,&mut fixture.amb);
    // Geometric reference against the board's design rule; disagreement means the reference is wrong.
    let j=if spread{addr(i,N)}else{i};let c=j&4095;
    let want:Vec<u32>=if (c%64+c/64)%2==0{vec![(c/2*2) as u32,(c/2*2+1) as u32]}else{vec![]};
    if r.iter().map(|x|x.1).collect::<Vec<_>>()!=want{fixture.bad(format!("original spread={spread} {i}: ref {:?} design {:?}",r,want));}
    e.push(r);z.push(dd[2]);
   }
   oexp.push(e);odz.push(z);
  }
  let mut lrays=Vec::new();let mut lkind=Vec::new();let mut lexp=Vec::new();
  for spread in [false,true]{
   let (r,k)=check_rays(spread,&kinds);
   let mut e=Vec::with_capacity(N);
   for i in 0..N{
    let (a,b)=(r[2*i],r[2*i+1]);
    let x=check_ref(&ltris,&lgrid,&lzs,[a[0] as f64,a[1] as f64,a[2] as f64],[b[0] as f64,b[1] as f64,b[2] as f64],b[3] as f64,a[3] as f64,&mut fixture.amb);
    let want=if b[2]>0.0{0}else{CHECK_KIND_FACES[k[i] as usize]};
    if x.len()!=want{fixture.bad(format!("layers spread={spread} {i} kind {}: {} faces, design {want}",k[i],x.len()));}
    e.push(x);
   }
   lrays.push(r);lkind.push(k);lexp.push(e);
  }
  if fixture.amb!=0{let a=fixture.amb;fixture.bad(format!("{a} ambiguous reference faces"));}
  let seed=0x1c104217u32;
  let src:Vec<[u32;4]>=(0..MAX as u32).map(|i|[i^seed,i.wrapping_mul(73),i.rotate_right(11),i.wrapping_mul(0x9e3779b9).wrapping_add(seed)]).collect();
  let alu_ref:Vec<[f32;4]>=src[..N].iter().map(|s|check_alu_ref(*s)).collect();
  let source=d.new_buffer_with_data(src.as_ptr().cast(),(MAX*16) as _,MTLResourceOptions::StorageModeShared);
  let td=TextureDescriptor::new();td.set_width(1024);td.set_height((MAX/1024) as u64);td.set_pixel_format(MTLPixelFormat::RGBA32Uint);td.set_usage(MTLTextureUsage::ShaderRead);td.set_storage_mode(MTLStorageMode::Shared);
  let tex=d.new_texture(&td);
  tex.replace_region(MTLRegion::new_2d(0,0,1024,(MAX/1024) as u64),0,src.as_ptr().cast(),16384);
  let rays_buf:Vec<Buffer>=lrays.iter().map(|r|d.new_buffer_with_data(r.as_ptr().cast(),(r.len()*16) as _,MTLResourceOptions::StorageModeShared)).collect();
  let shader=format!("#define METER_CHECK 1\n{}",std::fs::read_to_string(env::var("METER_MSL").expect("METER_MSL")).unwrap());
  let lib=d.new_library_with_source(&shader,&CompileOptions::new()).unwrap();
  let mut specs:Vec<(String,&str,CheckKind,usize)>=vec![("writes".into(),"writes",CheckKind::Writes,N),("alu".into(),"alu",CheckKind::Alu,N)];
  for size in [1usize<<16,MAX]{
   for (name,k) in [("contiguous",CheckKind::Contiguous),("scattered",CheckKind::Scattered),("texlin",CheckKind::Texlin),("texrand",CheckKind::Texrand)]{specs.push((format!("{name}{size}"),name,k,size));}
  }
  for (name,spread,qq) in [("anyCoherent",false,CheckQuery::Any),("closestCoherent",false,CheckQuery::Closest),("narrowCoherent",false,CheckQuery::Narrow),("anySpread",true,CheckQuery::Any),("closestSpread",true,CheckQuery::Closest),("narrowSpread",true,CheckQuery::Narrow)]{
   specs.push((name.into(),name,CheckKind::Trace(spread,qq),N));
  }
  specs.push(("checkTraceCoherent".into(),"checkTrace",CheckKind::Layers(false),N));
  specs.push(("checkTraceSpread".into(),"checkTrace",CheckKind::Layers(true),N));
  let jobs:Vec<CheckJob>=specs.into_iter().map(|(label,kernel,kind,n)|{
   let f=lib.get_function(kernel,None).unwrap();
   let pipe=d.new_compute_pipeline_state_with_function(&f).unwrap();
   let words=if matches!(kind,CheckKind::Layers(_)){2*n}else{n};
   let dst=d.new_buffer((words*16) as u64,MTLResourceOptions::StorageModeShared);
   CheckJob{label,kind,n,words,pipe,dst}
  }).collect();
  eprintln!("O01 correctness {} original={} layers={} rounds={} setup={:?} thermal={}",d.name(),otris.len(),ltris.len(),rounds,setup.elapsed(),heat());
  let mut emit=|csv:&mut std::io::BufWriter<std::fs::File>,notes:&mut std::io::BufWriter<std::fs::File>,head:&str,label:&str,n:usize,lanes:usize,t:&Tally,rep:&str,tail:&str|{
   writeln!(csv,"{head},{label},{n},{},{},{},{},{},{},{},{},{},{},{},{},{:.3e},{},{rep},{},{tail}",
    t.elements,t.elements*lanes as u64,t.fail,t.hits,t.misses,t.ties,t.closest_high,t.strict_low,t.coplanar,t.coplanar_low,t.any_deeper,t.bitexact,t.max_abs,t.max_ulp,t.amb).unwrap();
   for m in &t.notes{writeln!(notes,"{head},{label}: {m}").unwrap();}
   total_fail+=t.fail;
  };
  emit(&mut csv,&mut notes,"-1,setup,-","fixture",N,0,&fixture,"na,na","-,-,-");
  let encode=|job:&CheckJob|->CommandBuffer{
   let cb=q.new_command_buffer();
   let e=cb.new_compute_command_encoder();
   e.set_compute_pipeline_state(&job.pipe);
   e.set_buffer(0,Some(&job.dst),0);
   let nn=job.n as u32;
   match job.kind{
    CheckKind::Writes=>{},
    CheckKind::Alu=>{e.set_buffer(1,Some(&source),0);e.set_bytes(3,4,(&ITERS as *const u32).cast());},
    CheckKind::Contiguous=>{e.set_buffer(1,Some(&source),0);},
    CheckKind::Scattered=>{e.set_buffer(1,Some(&source),0);e.set_bytes(3,4,(&nn as *const u32).cast());},
    CheckKind::Texlin=>{e.set_texture(0,Some(&tex));},
    CheckKind::Texrand=>{e.set_texture(0,Some(&tex));e.set_bytes(3,4,(&nn as *const u32).cast());},
    CheckKind::Trace(..)=>{e.set_acceleration_structure(2,Some(&geo.structure));},
    CheckKind::Layers(spread)=>{
     let rays:&Buffer=&rays_buf[usize::from(spread)];
     e.set_buffer(1,Some(rays),0);
     e.set_acceleration_structure(2,Some(&geo2.structure));
    },
   }
   let tg=128u64.min(job.n as u64).min(job.pipe.max_total_threads_per_threadgroup());
   e.dispatch_threads(MTLSize::new(job.n as u64,1,1),MTLSize::new(tg,1,1));
   e.end_encoding();
   cb.commit();
   cb.to_owned()
  };
  let mut prev:HashMap<usize,Vec<[u32;4]>>=HashMap::new();
  let mut sigs:HashMap<usize,String>=HashMap::new();
  for round in 0..rounds{
   let order=['A','B','B','A'][round%4];
   let batched=round%2==0;
   let mode=if batched{"batched"}else{"isolated"};
   let mut ids:Vec<usize>=(0..jobs.len()).collect();
   if order=='B'{ids.reverse();}
   objc::rc::autoreleasepool(||{
    let h0=heat();
    // Poison every element of every target before anything is committed. Values can never pass:
    // memory lanes are the expected value with at least one bit flipped, float lanes are NaN,
    // id lanes are above every id and never the miss sentinel, index lanes never equal the index.
    for &k in &ids{
     let job=&jobs[k];
     let out=unsafe{std::slice::from_raw_parts_mut(job.dst.contents().cast::<[u32;4]>(),job.words)};
     for (w,v) in out.iter_mut().enumerate(){
      let pw=[0usize,1,2,3].map(|l|check_poison(round as u32,k,w,l));
      let nan=|x:u32|0x7fc0_0000|(x&0x003f_ffff);
      let badid=|x:u32|0x8000_0000|(x&0x7fff_fff0);
      *v=match job.kind{
       CheckKind::Alu=>pw.map(nan),
       CheckKind::Trace(..)=>[nan(pw[0]),badid(pw[1]),nan(pw[2]),(w as u32)^(pw[3]|1)],
       CheckKind::Layers(_)=>if w%2==0{[nan(pw[0]),badid(pw[1]),nan(pw[2]),badid(pw[3])]}else{[nan(pw[0]),badid(pw[1]),nan(pw[2]),((w/2) as u32)^(pw[3]|1)]},
       _=>{let e=check_expected_mem(job.kind,w,job.n,&src);[e[0]^(pw[0]|1),e[1]^(pw[1]|1),e[2]^(pw[2]|1),e[3]^(pw[3]|1)]},
      };
     }
    }
    let mut cbs=Vec::new();
    for &k in &ids{
     let cb=encode(&jobs[k]);
     if !batched{cb.wait_until_completed();}
     cbs.push((k,cb));
    }
    let mut status=HashMap::new();
    for (k,cb) in &cbs{cb.wait_until_completed();status.insert(*k,cb.status()==MTLCommandBufferStatus::Completed);}
    let h1=heat();
    let head=format!("{round},{mode},{order}");
    let tail=|sig:&str|format!("{h0},{h1},{sig}");
    for &k in &ids{
     let job=&jobs[k];
     let out=unsafe{std::slice::from_raw_parts(job.dst.contents().cast::<[u32;4]>(),job.words)};
     let sig=sig256(out);
     let mut t=Tally::default();
     if !status[&k]{t.bad(format!("command buffer did not complete"));}
     // Repeat: bitwise identity against the previous round. Gated where the result is fully
     // determined (memory, ALU, narrow, echo lanes); reported only for any/closest lanes.
     let keep=matches!(job.kind,CheckKind::Alu|CheckKind::Trace(..)|CheckKind::Layers(_));
     let (mut all,mut gated)=(0u64,0u64);
     if let Some(p)=prev.get(&k){
      for (w,(a,b)) in out.iter().zip(p.iter()).enumerate(){
       if a!=b{
        all+=1;
        let g=match job.kind{CheckKind::Trace(_,qq)=>qq==CheckQuery::Narrow,CheckKind::Layers(_)=>w%2==1,_=>true};
        if g{gated+=1;}
       }
      }
      if gated!=0{t.bad(format!("{gated} elements differ bitwise from round {}",round-1));}
     }else if !keep{
      if let Some(s)=sigs.get(&k){if *s!=sig{all=1;gated=1;t.bad(format!("signature changed {s} -> {sig}"));}}
     }
     let rep=if round==0{"na,na".to_string()}else{format!("{all},{gated}")};
     match job.kind{
      CheckKind::Alu=>check_alu(&mut t,out,&alu_ref,&job.label),
      CheckKind::Trace(spread,qq)=>{
       let s=usize::from(spread);
       check_trace(&mut t,out,&oexp[s],&odz[s],&otris,qq,&job.label);
       if qq==CheckQuery::Closest{tie_rays+=t.ties;tie_high+=t.closest_high;}
      },
      CheckKind::Layers(spread)=>{
       let s=usize::from(spread);
       let mut ts:Vec<Tally>=(0..10).map(|_|Tally::default()).collect();
       let (a,b)=check_layer_out(&mut ts,&lkind[s],out,&lexp[s],&lrays[s],&ltris,&job.label);
       tie_rays+=a;tie_high+=b;
       for (kk,tk) in ts.iter().enumerate(){emit(&mut csv,&mut notes,&head,&format!("{}:{}",job.label,CHECK_KIND_NAMES[kk]),job.n,8,tk,"-,-",&tail("-"));}
      },
      _=>check_mem(&mut t,job.kind,out,job.n,&src,&job.label),
     }
     let lanes=if matches!(job.kind,CheckKind::Layers(_)){8}else{4};
     emit(&mut csv,&mut notes,&head,&job.label,job.n,lanes,&t,&rep,&tail(&sig));
     if keep{prev.insert(k,out.to_vec());}
     sigs.insert(k,sig);
    }
    // Inputs must be untouched by every kernel.
    let mut t=Tally::default();
    let s=unsafe{std::slice::from_raw_parts(source.contents().cast::<[u32;4]>(),MAX)};
    if s!=&src[..]{t.bad("source buffer changed".into());}
    for (b,r) in rays_buf.iter().zip(lrays.iter()){
     let x=unsafe{std::slice::from_raw_parts(b.contents().cast::<[f32;4]>(),r.len())};
     if x.iter().zip(r.iter()).any(|(p,q)|p.map(f32::to_bits)!=q.map(f32::to_bits)){t.bad("ray buffer changed".into());}
    }
    t.elements=1;
    emit(&mut csv,&mut notes,&head,"inputs",MAX,0,&t,"-,-",&tail("-"));
    csv.flush().unwrap();notes.flush().unwrap();
   });
  }
  let mut back=vec![[0u32;4];MAX];
  tex.get_bytes(back.as_mut_ptr().cast(),16384,MTLRegion::new_2d(0,0,1024,(MAX/1024) as u64),0);
  let mut t=Tally::default();t.elements=MAX as u64;
  if back!=src{t.bad("texture contents changed".into());}
  emit(&mut csv,&mut notes,&format!("{rounds},end,-"),"texture",MAX,4,&t,"-,-","-,-,-");
  csv.flush().unwrap();notes.flush().unwrap();
 });
 // Observation, not a gate: whether hardware closest ever returned a higher id on an equal-depth tie.
 eprintln!("O01 equal-depth closest results {tie_rays}, higher id {tie_high}{}",if tie_rays>0&&tie_high==0{" (narrow tie loop never had to change the first hit)"}else{""});
 eprintln!("O01 correctness failures {total_fail}");
 assert!(total_fail==0,"O01 correctness failures {total_fail}; see check.csv and notes.txt");
}
