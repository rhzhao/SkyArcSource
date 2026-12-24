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
fn frame(t:f32,tris:&[Tri],bvh:&Bvh)->String{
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

 let h=sky_world::relief::grid();let bed=|x:f32,z:f32|{let n=NODES;let e=(n-1) as f32;let u=(x*(e/49152.)+0.5*e).clamp(0.,e-0.001);let v=(z*(e/49152.)+0.5*e).clamp(0.,e-0.001);
  let i=v as usize*n+u as usize;let (a,b,c,d)=(h[i],h[i+1],h[i+n],h[i+n+1]);let (x,y)=(u.fract(),v.fract());if x+y>1.{d+(c-d)*(1.-x)+(b-d)*(1.-y)}else{a+(b-a)*x+(c-a)*y}};
 let mut c=[0u64;25];let day=Vec3::from(DAY).normalize();let dusk=Vec3::from(LOW).normalize();
 for y in 0..H{for x in 0..W{let o=y*W+x;if id[o]==u32::MAX{continue}let q=&tris[id[o] as usize];if ![32,37,59,63].contains(&q.k){continue}
  let g=(q.b-q.a).cross(q.c-q.a).normalize_or_zero();if g==Vec3::ZERO{continue}
  let hit=|xx:f32,yy:f32|{let d=ray(xx,yy);abs_eye+d*((q.a-abs_eye).dot(g)/d.dot(g))};
  let p=hit(x as f32,y as f32);let e=(p-abs_eye).normalize();
  let mut n=if q.sent{if g.dot(p-abs_eye)<=0.{g}else{-g}}else{q.n};if q.k==59&&n.dot(p-abs_eye)>0.{n=-n}
  let (qx,qy)=((x&!1) as f32,(y&!1) as f32);let (xf,yf)=(x as f32,y as f32);
  let fp=((hit(qx+1.,yf)-hit(qx,yf)).abs()+(hit(xf,qy+1.)-hit(xf,qy)).abs()).length().max(0.01);
  let r=e-2.*n.dot(e)*n;let dist=(p-abs_eye).length();
  c[0]+=1; if ss(-0.04,0.06,r.y)==0.{c[1]+=1}else{if n.dot(day)<=0.{c[15]+=1}if n.dot(dusk)<=0.{c[16]+=1}}if fp>=0.57{c[17]+=1}                     // 0 glass, 1 window_sky weight exactly 0
  if dist>=3200.{continue} c[2]+=1;                                // 2 traced
  let o=p+(if n.dot(r)>0.{n}else{-n})*0.11;
  let reach=500.+600.*(1.-ss(650.,2450.,dist));let mut d=12600f32;let mut cityd=None;
  if let Some((t,i))=bvh.hit(tris,o,r,0.11,reach){d=t;cityd=Some(i);c[3]+=1;     // 3 city found
   let w=&tris[i];let f=(w.b-w.a).cross(w.c-w.a).normalize_or_zero();
   if f.y.abs()<0.5{c[4]+=1;                                       // 4 city wall (sky_from evaluated)
    let f=if f.dot(r)>0.{-f}else{f};let q=o+r*t;let uv=[(q.x*f.z-q.z*f.x)/3.4,q.y/3.65].map(|v|(v-v.floor()-0.5f32).abs());
    let band=(1.-ss(0.245,0.351,uv[0]))*(1.-ss(0.232,0.37,uv[1]));let s=ss(0.48,2.7,fp*(1.+t/dist.max(12.)));
    let z=band+(0.35-band)*s==0.;if z{c[5]+=1}let v=r-2.*f.dot(r)*f;if v.y<=0.{c[18]+=1}let mut j=19;for s in [day,dusk]{let q=v.dot(s);if q<=0.{c[j]+=1}else if q<=0.8{c[j+1]+=1}else if q<=0.96{c[j+2]+=1}j+=3}
    if z||v.y<=0.&&v.dot(day)<=0.{c[12]+=1}if z||v.y<=0.&&v.dot(dusk)<=0.{c[13]+=1}}}                           // 5 glazing weight exactly 0
  let mut land=None;
  if r.y<=0.78&&d>6.{let mut t=6f32;while t<d{let q=o+r*t;if r.y>0.&&q.y>2600.{break}let b=bed(q.x,q.z);
    if q.y<=b&&b>= -9.{let (mut a,mut z)=((t-4.).max(6.),t);for _ in 0..12{let m=0.5*(a+z);let q=o+r*m;if q.y<=bed(q.x,q.z){z=m}else{a=m}}land=Some(z);break}t+=4.}}
  if let Some(t)=land{c[6]+=1;if cityd.is_some(){c[7]+=1}          // 6 terrain wins, 7 of those had paid for a city hit
   let q=o+r*t;let b=bed(q.x,q.z);if b<0.2{c[8]+=1}                // 8 submerged: shade fully replaced
   if b<=0.{c[9]+=1}
   let u=((q.x-2160.)/1730.).hypot((q.z+2430.)/3370.);if b>0.2&&b<90.&&ss(0.71,1.22,u)==0.{c[14]+=1}}
  if land.is_none()&&cityd.is_none(){c[10]+=1}                     // 10 nothing hit
  if r.y<=0.{c[11]+=1}
 }}
 format!("{t:.3},{}",c[..].iter().map(|v|v.to_string()).collect::<Vec<_>>().join(","))
}
const NODES:usize=sky_world::relief::NODES;
struct Node{lo:Vec3,hi:Vec3,a:u32,n:u32}
struct Bvh{ix:Vec<u32>,no:Vec<Node>}
impl Bvh{
 fn new(t:&[Tri])->Self{let mut ix:Vec<u32>=(0..t.len() as u32).filter(|i|{let k=t[*i as usize].k;!((24..=28).contains(&k)||[31,51,52,47,46].contains(&k))}).collect();
  let cen:Vec<Vec3>=t.iter().map(|q|(q.a+q.b+q.c)/3.).collect();let mut no=vec![Node{lo:Vec3::ZERO,hi:Vec3::ZERO,a:0,n:0}];let mut st=vec![(0usize,0usize,ix.len())];
  while let Some((k,a,b))=st.pop(){let (mut lo,mut hi)=(Vec3::MAX,Vec3::MIN);let (mut cl,mut ch)=(Vec3::MAX,Vec3::MIN);
   for &i in &ix[a..b]{let q=&t[i as usize];lo=lo.min(q.a).min(q.b).min(q.c);hi=hi.max(q.a).max(q.b).max(q.c);let c=cen[i as usize];cl=cl.min(c);ch=ch.max(c)}
   no[k].lo=lo;no[k].hi=hi;if b-a<=4||cl==ch{no[k].a=a as u32;no[k].n=(b-a) as u32;continue}
   let e=ch-cl;let ax=if e.x>=e.y&&e.x>=e.z{0}else if e.y>=e.z{1}else{2};let m=(a+b)/2;ix[a..b].select_nth_unstable_by(m-a,|p,q|cen[*p as usize][ax].total_cmp(&cen[*q as usize][ax]));
   let c=no.len();no.push(Node{lo,hi,a:0,n:0});no.push(Node{lo,hi,a:0,n:0});no[k].a=c as u32;no[k].n=0;st.push((c,a,m));st.push((c+1,m,b));}
  Bvh{ix,no}}
 fn hit(&self,t:&[Tri],o:Vec3,r:Vec3,lo:f32,hi:f32)->Option<(f32,usize)>{let inv=r.recip();let mut best=hi;let mut w=None;let mut st=vec![0u32];
  while let Some(k)=st.pop(){let n=&self.no[k as usize];let a=(n.lo-o)*inv;let b=(n.hi-o)*inv;let t0=a.min(b).max_element().max(lo);let t1=a.max(b).min_element().min(best);if !(t0<=t1*1.00001){continue}
   if n.n==0{st.push(n.a);st.push(n.a+1);continue}
   for &i in &self.ix[n.a as usize..(n.a+n.n) as usize]{let q=&t[i as usize];let (e1,e2)=(q.b-q.a,q.c-q.a);let h=r.cross(e2);let d=e1.dot(h);if d==0.{continue}let f=1./d;let s=o-q.a;let u=f*s.dot(h);if !(0. ..=1.).contains(&u){continue}
    let q2=s.cross(e1);let v=f*r.dot(q2);if v<0.||u+v>1.{continue}let x=f*e2.dot(q2);if x>=lo&&x<best{best=x;w=Some(i as usize)}}}
  w.map(|i|(best,i))}
}
fn main(){
 let mut tris=vec![];
 for p in PACKS{let b=std::fs::read(p).unwrap();let mut s=Mesh::default();
  append_city(&mut s,false,&b,Some(&mut |m:Mesh|{for t in m.indices.chunks_exact(3){let v=[0,1,2].map(|j|&m.vertices[t[j] as usize]);
   let q=FacadeVertex::encode(v[0]);let n=Vec3::new(q.normal_material[0] as f32,q.normal_material[1] as f32,q.normal_material[2] as f32);
   tris.push(Tri{a:v[0].p.into(),b:v[1].p.into(),c:v[2].p.into(),sent:n==Vec3::ZERO,n:n.normalize_or_zero(),k:v[0].paint[3] as u8})}}))}
 eprintln!("triangles {}",tris.len());
 let bvh=Bvh::new(&tris);eprintln!("bvh {}",bvh.no.len());
 let ts:Vec<f32>=std::env::args().skip(1).map(|s|s.parse().unwrap()).collect();
 let next=std::sync::atomic::AtomicUsize::new(0);let out=std::sync::Mutex::new(vec![String::new();ts.len()]);
 std::thread::scope(|s|{for _ in 0..6{s.spawn(||loop{let i=next.fetch_add(1,std::sync::atomic::Ordering::Relaxed);if i>=ts.len(){break}let r=frame(ts[i],&tris,&bvh);out.lock().unwrap()[i]=r;});}});
 println!("t,glass,sky0,traced,city,city_wall,glazing0,terrain,terrain_over_city,submerged,bed_le0,none,down,wall_plain_day,wall_plain_dusk,terrain_core,sky_backlit_day,sky_backlit_dusk,joint_faded,wall_dome0,wall_sun0_day,wall_sun80_day,wall_sun96_day,wall_sun0_dusk,wall_sun80_dusk,wall_sun96_dusk");
 for l in out.into_inner().unwrap(){println!("{l}")}
}
