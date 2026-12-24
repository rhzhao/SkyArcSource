// CPU only. Projects the frozen facade pages and classifies curtain-wall fragments.
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/frozen.rs");
#[derive(Clone,Copy)] struct Span{lo:u32,hi:u32,k:u8}
type Identity=usize; struct Parent{id:usize,ix:Span}
impl PartialEq for Parent{fn eq(&self,_:&Self)->bool{true}} impl std::fmt::Debug for Parent{fn fmt(&self,_:&mut std::fmt::Formatter)->std::fmt::Result{Ok(())}}
struct Page{id:usize,tiles:Vec<Tile>} struct View{p:Vec3,eye:Vec3,clip:[Vec4;4]}
fn seed()->Vec<u8>{let mut r=723899u32;(0..65536).map(|_|{r=r.wrapping_mul(1664525).wrapping_add(1013904223);(r>>24) as u8}).collect()}
struct Noise(Vec<u8>);
impl Noise{
 fn at(&self,x:i32,y:i32)->(f32,f32){let i=(((y&255)*256)+(x&255)) as usize;(self.0[i] as f32/255.,self.0[(((i/256+17)%256)*256)+(i+37)%256] as f32/255.)}
 fn n3(&self,p:Vec3)->f32{let i=p.floor();let f=p-i;let a=f*f*(Vec3::splat(3.)-2.*f);
  let (x,y)=(i.x as i32+37*i.z as i32,i.y as i32+17*i.z as i32);
  let l=|a:f32,b:f32,t:f32|a+(b-a)*t;let (p,q,r,s)=(self.at(x,y),self.at(x+1,y),self.at(x,y+1),self.at(x+1,y+1));
  let u=l(l(p.0,q.0,a.x),l(r.0,s.0,a.x),a.y);let v=l(l(p.1,q.1,a.x),l(r.1,s.1,a.x),a.y);l(u,v,a.z)}}
fn ss(a:f32,b:f32,x:f32)->f32{let t=((x-a)/(b-a)).clamp(0.,1.);t*t*(3.-2.*t)}
const DAY:[f32;3]=[0.63,0.92,0.42];const LOW:[f32;3]=[-0.46,0.162,-1.];
struct Tri{a:Vec3,b:Vec3,c:Vec3,n:Vec3,k:u8,sent:bool}
const W:usize=1536;const H:usize=1081;
fn frame(t:f32,tris:&[Tri],nz:&Noise,sun:Vec3,tag:&str)->String{
 let pose=at(t);let (eye,vp)=camera(pose,2853./2007.);let vp=vp;
 let mut z=vec![0f32;W*H];let mut id=vec![u32::MAX;W*H];
 for (i,q) in tris.iter().enumerate(){
  let v=[q.a,q.b,q.c].map(|p|vp*(p-pose.p).extend(1.));
  if v.iter().all(|c|c.w<0.55)||v.iter().all(|c|c.x>c.w)||v.iter().all(|c|c.x< -c.w)||v.iter().all(|c|c.y>c.w)||v.iter().all(|c|c.y< -c.w){continue}
  // near clip
  let mut poly:Vec<Vec4>=Vec::with_capacity(4);
  for j in 0..3{let (a,b)=(v[j],v[(j+1)%3]);let (da,db)=(a.w-0.55,b.w-0.55);if da>=0.{poly.push(a)} if (da>=0.)!=(db>=0.){poly.push(a+(b-a)*(da/(da-db)))}}
  for j in 1..poly.len().saturating_sub(1){
   let s=[poly[0],poly[j],poly[j+1]].map(|c|((c.x/c.w*0.5+0.5) as f64*W as f64,(0.5-c.y/c.w*0.5) as f64*H as f64,(c.z/c.w) as f64));
   let area=(s[1].0-s[0].0)*(s[2].1-s[0].1)-(s[2].0-s[0].0)*(s[1].1-s[0].1);if area==0.{continue}
   let x0=s.iter().map(|p|p.0).fold(f64::MAX,f64::min).max(0.).floor() as usize;let x1=(s.iter().map(|p|p.0).fold(f64::MIN,f64::max).min(W as f64).ceil().max(0.)) as usize;
   let y0=s.iter().map(|p|p.1).fold(f64::MAX,f64::min).max(0.).floor() as usize;let y1=(s.iter().map(|p|p.1).fold(f64::MIN,f64::max).min(H as f64).ceil().max(0.)) as usize;
   for y in y0..y1{for x in x0..x1{let (px,py)=(x as f64+0.5,y as f64+0.5);
    let e=|a:usize,b:usize|((s[b].0-s[a].0)*(py-s[a].1)-(px-s[a].0)*(s[b].1-s[a].1))/area;
    let (w0,w1,w2)=(e(1,2),e(2,0),e(0,1));if w0>=0.&&w1>=0.&&w2>=0.{let d=(w0*s[0].2+w1*s[1].2+w2*s[2].2) as f32;let o=y*W+x;if d>z[o]{z[o]=d;id[o]=i as u32}}}}
  }}
 let inv=vp.inverse();let abs_eye=pose.p+eye;
 let ray=|x:f32,y:f32|{let h=inv*Vec4::new((x+0.5)/W as f32*2.-1.,1.-(y+0.5)/H as f32*2.,0.5,1.);(h.truncate()/h.w-eye).normalize()};
 const K:usize=13;let mut c=[0u64;K];let mut mat=[0u64;256];let mut city=0u64;
 let mut m=vec![0u16;W*H];
 for y in 0..H{for x in 0..W{let o=y*W+x;if id[o]==u32::MAX{continue}city+=1;let q=&tris[id[o] as usize];mat[q.k as usize]+=1;
  if ![32,37,59,63].contains(&q.k){continue}
  let g=(q.b-q.a).cross(q.c-q.a).normalize_or_zero();if g==Vec3::ZERO{continue}
  let hit=|xx:f32,yy:f32|{let d=ray(xx,yy);abs_eye+d*((q.a-abs_eye).dot(g)/d.dot(g))};
  let p=hit(x as f32,y as f32);let e=(p-abs_eye).normalize();
  let mut n=if q.sent{if g.dot(p-abs_eye)<=0.{g}else{-g}}else{q.n};if q.k==59&&n.dot(p-abs_eye)>0.{n=-n}
  let (qx,qy)=((x&!1) as f32,(y&!1) as f32);let (xf,yf)=(x as f32,y as f32);
  let fw=(hit(qx+1.,yf)-hit(qx,yf)).abs()+(hit(xf,qy+1.)-hit(xf,qy)).abs();let fp=fw.length().max(0.01);
  let r=e-2.*n.dot(e)*n;let dist=(p-abs_eye).length();
  let ndl=n.dot(sun);let x20=r.dot(sun).clamp(0.,1.);let blend=ss(-0.04,0.06,r.y);
  let mut b=1u16;                                   // 0 glass
  if blend==0.{b|=2}                                // 1 sky weight zero (S01)
  if r.y>0.025{b|=4}                                // 2 cloud evaluated
  if x20==0.{b|=8}                                  // 3 all solar lobes zero
  if ndl<=0.{b|=16}                                 // 4 unlit face
  if ndl<=0.||blend==0.{b|=32}                      // 5 spec weight exactly zero
  if q.k!=37&&q.k!=59&&fp>=0.56{b|=64}              // 6 mullion weight zero (S02 mullion)
  if dist<3200.{b|=128}                             // 7 fires scene ray
  if r.y>0.025{let w=p+r*((2450.-p.y)/r.y).max(1.);let sh=(w.y-2560.)*0.00034;
   let dr=Vec3::new(9.6+sh*5.,0.25,-3.2)*t.max(0.);let u=(w+dr)*Vec3::new(0.00037,0.00064,0.00037)+Vec3::new(0.,42.,3.81);
   let (a,bb,cc)=(nz.n3(u),nz.n3(u*2.16),nz.n3(u*4.48));let ms=0.59*a+0.26*bb+0.125*cc;
   if ms<=0.43{b|=256}                              // 8 cloud weight exactly zero
   if 0.59*a+0.26*bb+0.125<=0.4295{b|=512}          // 9 pair bound proves zero: saves 1 of 3 reads
   if 0.59*a+0.26+0.125<=0.4295{b|=1024}            // 10 first bound: saves 2 of 3
  }
  if b&32!=0&&b&8==0{b|=2048}                       // 11 spec zero while its pow base is non-zero
  if blend!=0.&&x20==0.{b|=4096}                    // 12 solar lobes zero, sky needed (outside S01)
  m[o]=b;for j in 0..K{if b>>j&1==1{c[j]+=1}}
 }}
 if std::env::var_os("MASK").is_some()&&tag=="day"{let mut v=format!("P6 {W} {H} 255\n").into_bytes();for o in 0..W*H{let p=if id[o]==u32::MAX{[0,0,0]}else if m[o]&1==1{[0,200,255]}else{let k=tris[id[o] as usize].k;[60+k,60+k,60+k]};v.extend(p)}std::fs::write(format!("tmp/mask-{t:.1}.ppm"),v).unwrap();}
 // Helper lanes: one 2x2 quad is shaded per (quad, triangle) with at least one visible pixel.
 let (mut qa,mut va,mut qg,mut vg,mut full)=(0u64,0u64,0u64,0u64,0u64);
 for y in (0..H).step_by(2){for x in (0..W).step_by(2){let mut t=[u32::MAX;4];let mut n=[0u8;4];let mut u=0;
  for (dx,dy) in [(0,0),(1,0),(0,1),(1,1)]{let (xx,yy)=(x+dx,y+dy);if xx>=W||yy>=H{continue}let i=id[yy*W+xx];if i==u32::MAX{continue}
   if let Some(j)=t[..u].iter().position(|v|*v==i){n[j]+=1}else{t[u]=i;n[u]=1;u+=1}}
  for j in 0..u{qa+=1;va+=n[j] as u64;if [32,37,59,63].contains(&tris[t[j] as usize].k){qg+=1;vg+=n[j] as u64;if n[j]==4{full+=1}}}}}
 // 8x4 pixel blocks as a stand-in for SIMD coherence: every glass fragment in the block agrees
 let mut co=[0u64;K];let mut gb=0u64;
 for y in (0..H).step_by(4){for x in (0..W).step_by(8){let mut and=!0u16;let mut g=0u64;for yy in y..(y+4).min(H){for xx in x..(x+8).min(W){let b=m[yy*W+xx];if b&1==1{and&=b;g+=1}}}if g>0{gb+=1;for j in 0..K{if and>>j&1==1{co[j]+=g}}}}}
 let top:Vec<String>={let mut v:Vec<_>=(0..256).filter(|k|mat[*k]>0).map(|k|(mat[k],k)).collect();v.sort_by(|a,b|b.cmp(a));v.iter().take(8).map(|(n,k)|format!("{k}:{n}")).collect()};
 format!("{tag},{t:.3},{city},{},{},{},{qa},{va},{qg},{vg},{full},{}",c.map(|v|v.to_string()).join(","),co.map(|v|v.to_string()).join(","),gb,top.join(" "))
}
fn main(){
 let mut tris=vec![];
 for p in PACKS{let b=std::fs::read(p).unwrap();let mut s=Mesh::default();
  append_city(&mut s,false,&b,Some(&mut |m:Mesh|{for t in m.indices.chunks_exact(3){let v=[0,1,2].map(|j|&m.vertices[t[j] as usize]);
   let q=FacadeVertex::encode(v[0]);let n=Vec3::new(q.normal_material[0] as f32,q.normal_material[1] as f32,q.normal_material[2] as f32);
   tris.push(Tri{a:v[0].p.into(),b:v[1].p.into(),c:v[2].p.into(),sent:n==Vec3::ZERO,n:n.normalize_or_zero(),k:v[0].paint[3] as u8})}}))}
 if let Some(c)=std::env::var_os("CONTROL"){ // planes 200 m ahead of the camera, tagged 32
  let t=8.8f32;let p=at(t);let (eye,vp)=camera(p,2853./2007.);let inv=vp.inverse();let e=p.p+eye;
  let at_px=|x:f32,y:f32|{let h=inv*Vec4::new(x/W as f32*2.-1.,1.-y/H as f32*2.,0.5,1.);let d=(h.truncate()/h.w-eye).normalize();let f=(-eye).normalize();e+d*(200./d.dot(f))};
  tris.clear();let mut quad=|x0:f32,y0:f32,x1:f32,y1:f32|{let v=[at_px(x0,y0),at_px(x1,y0),at_px(x1,y1),at_px(x0,y1)];for i in [[0,1,2],[0,2,3]]{tris.push(Tri{a:v[i[0]],b:v[i[1]],c:v[i[2]],n:Vec3::ZERO,k:32,sent:true})}};
  match c.to_str().unwrap(){"full"=>quad(-2000.,-2000.,4000.,4000.),"rect"=>quad(100.,100.,164.,164.),"odd"=>quad(101.,101.,163.,163.),
   "dots"=>for y in (0..400).step_by(4){for x in (0..400).step_by(4){quad(x as f32+0.1,y as f32+0.1,x as f32+0.9,y as f32+0.9)}},_=>panic!()}}
 eprintln!("triangles {}",tris.len());
 let nz=Noise(seed());let args:Vec<String>=std::env::args().collect();
 let day=Vec3::from(DAY).normalize();let dusk=Vec3::from(LOW).normalize();
 let ts:Vec<f32>=args[1..].iter().map(|s|s.parse().unwrap()).collect();
 let job:Vec<(f32,Vec3,&str)>=ts.iter().flat_map(|&t|[(t,day,"day"),(t,dusk,"dusk")]).collect();
 let next=std::sync::atomic::AtomicUsize::new(0);let out=std::sync::Mutex::new(vec![String::new();job.len()]);
 std::thread::scope(|s|{for _ in 0..6{s.spawn(||loop{let i=next.fetch_add(1,std::sync::atomic::Ordering::Relaxed);if i>=job.len(){break}let (t,d,g)=job[i];let r=frame(t,&tris,&nz,d,g);out.lock().unwrap()[i]=r;});}});
 let k=["glass","sky0","cloud","lobe0","unlit","spec0","mull0","ray","cloud0","pair","first","spec0_only","lobe0_new"];
 println!("period,t,facade,{},{},glass_blocks,quads_all,vis_all,quads_glass,vis_glass,full_glass,top",k.join(","),k.map(|s|format!("blk_{s}")).join(","));
 for l in out.into_inner().unwrap(){println!("{l}")}
}
