"""census.rs = frozen 231 A2 census front end (raster, camera) + reflection hit classifier below. CPU only."""
from pathlib import Path
s=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A2/glass/census.rs').read_text()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(a,s.count(a)); s=s.replace(a,b)
rep('fn frame(t:f32,tris:&[Tri],nz:&Noise,sun:Vec3,tag:&str)->String{','fn frame(t:f32,tris:&[Tri],bvh:&Bvh)->String{')
a=s.index(' const K:usize=13;'); b=s.index('fn main(){')
s=s[:a]+r'''
 let h=sky_world::relief::grid();let bed=|x:f32,z:f32|{let n=NODES;let e=(n-1) as f32;let u=(x*(e/49152.)+0.5*e).clamp(0.,e-0.001);let v=(z*(e/49152.)+0.5*e).clamp(0.,e-0.001);
  let i=v as usize*n+u as usize;let (a,b,c,d)=(h[i],h[i+1],h[i+n],h[i+n+1]);let (x,y)=(u.fract(),v.fract());if x+y>1.{d+(c-d)*(1.-x)+(b-d)*(1.-y)}else{a+(b-a)*x+(c-a)*y}};
 let mut c=[0u64;15];let day=Vec3::from(DAY).normalize();let dusk=Vec3::from(LOW).normalize();
 for y in 0..H{for x in 0..W{let o=y*W+x;if id[o]==u32::MAX{continue}let q=&tris[id[o] as usize];if ![32,37,59,63].contains(&q.k){continue}
  let g=(q.b-q.a).cross(q.c-q.a).normalize_or_zero();if g==Vec3::ZERO{continue}
  let hit=|xx:f32,yy:f32|{let d=ray(xx,yy);abs_eye+d*((q.a-abs_eye).dot(g)/d.dot(g))};
  let p=hit(x as f32,y as f32);let e=(p-abs_eye).normalize();
  let mut n=if q.sent{if g.dot(p-abs_eye)<=0.{g}else{-g}}else{q.n};if q.k==59&&n.dot(p-abs_eye)>0.{n=-n}
  let (qx,qy)=((x&!1) as f32,(y&!1) as f32);let (xf,yf)=(x as f32,y as f32);
  let fp=((hit(qx+1.,yf)-hit(qx,yf)).abs()+(hit(xf,qy+1.)-hit(xf,qy)).abs()).length().max(0.01);
  let r=e-2.*n.dot(e)*n;let dist=(p-abs_eye).length();
  c[0]+=1; if ss(-0.04,0.06,r.y)==0.{c[1]+=1}                     // 0 glass, 1 window_sky weight exactly 0
  if dist>=3200.{continue} c[2]+=1;                                // 2 traced
  let o=p+(if n.dot(r)>0.{n}else{-n})*0.11;
  let reach=500.+600.*(1.-ss(650.,2450.,dist));let mut d=12600f32;let mut cityd=None;
  if let Some((t,i))=bvh.hit(tris,o,r,0.11,reach){d=t;cityd=Some(i);c[3]+=1;     // 3 city found
   let w=&tris[i];let f=(w.b-w.a).cross(w.c-w.a).normalize_or_zero();
   if f.y.abs()<0.5{c[4]+=1;                                       // 4 city wall (sky_from evaluated)
    let f=if f.dot(r)>0.{-f}else{f};let q=o+r*t;let uv=[(q.x*f.z-q.z*f.x)/3.4,q.y/3.65].map(|v|(v-v.floor()-0.5f32).abs());
    let band=(1.-ss(0.245,0.351,uv[0]))*(1.-ss(0.232,0.37,uv[1]));let s=ss(0.48,2.7,fp*(1.+t/dist.max(12.)));
    let z=band+(0.35-band)*s==0.;if z{c[5]+=1}let v=r-2.*f.dot(r)*f;if z||v.y<=0.&&v.dot(day)<=0.{c[12]+=1}if z||v.y<=0.&&v.dot(dusk)<=0.{c[13]+=1}}}                           // 5 glazing weight exactly 0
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
'''+s[b:]
a=s.index(' if let Some(c)=std::env::var_os("CONTROL")'); b=s.index(' eprintln!("triangles')
s=s[:a]+s[b:]
a=s.index(' let nz=Noise(seed())'); s=s[:a]+r''' let bvh=Bvh::new(&tris);eprintln!("bvh {}",bvh.no.len());
 let ts:Vec<f32>=std::env::args().skip(1).map(|s|s.parse().unwrap()).collect();
 let next=std::sync::atomic::AtomicUsize::new(0);let out=std::sync::Mutex::new(vec![String::new();ts.len()]);
 std::thread::scope(|s|{for _ in 0..6{s.spawn(||loop{let i=next.fetch_add(1,std::sync::atomic::Ordering::Relaxed);if i>=ts.len(){break}let r=frame(ts[i],&tris,&bvh);out.lock().unwrap()[i]=r;});}});
 println!("t,glass,sky0,traced,city,city_wall,glazing0,terrain,terrain_over_city,submerged,bed_le0,none,down,wall_plain_day,wall_plain_dusk,terrain_core");
 for l in out.into_inner().unwrap(){println!("{l}")}
}
'''
Path(__file__).with_name('census.rs').write_text(s)
