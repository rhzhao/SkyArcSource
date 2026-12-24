#![allow(dead_code)]
include!("core.rs");
fn u(b:&[u8],i:usize)->usize{u32::from_le_bytes(b[i..i+4].try_into().unwrap()) as usize}
fn xyz(b:&[u8],i:usize)->[f32;3]{std::array::from_fn(|j|f32::from_bits(u(b,i+j*4) as u32))}
fn pos(s:&[f32])->Vec3{Vec3::new(s[0],s[1],s[2])}
fn check(page:usize){
 let root=std::env::var("B").unwrap()+"/data";
 let raw=std::fs::read(format!("{root}/pages/page{page:02}.bin")).unwrap();
 let file=Sealed::parse(std::fs::read(format!("{root}/far2/page{page:02}.far")).unwrap()).unwrap();
 let [_,nv,ni,_,ns,ng,nb,dry,nc,stride,more,nix]=file.n;
 let start=20+44*nv;
 assert_eq!((nv,ni,ns,stride),(u(&raw,8),u(&raw,12),nv.div_ceil(997),if page==0{28}else{24}));
 let v=bytemuck::cast_slice(&raw[20..start]);let orig=bytemuck::cast_slice(&raw[start..start+ni*4]);
 assert!(file.matches(page,v,orig)&&!file.matches(page+1,v,orig));
 assert!(orig.iter().all(|&k|(k as usize)<nv));
 let mut ex=vec![0;stride*more];let mut ix=vec![0;nix];
 let (groups,batches,clusters)=file.unpack(|k|xyz(&raw,20+44*k),&mut ex,&mut ix).unwrap();
 let p=Page{page,v:(),index:(),groups,batches,dry,clusters};
 let mut limited=0;let mut ids=std::collections::HashSet::new();
 for t in raw[start+ni*4..].chunks_exact(28){if f32::from_bits(u(t,16) as u32).is_finite(){limited+=1;for f in orig[u(t,20)..u(t,24)].chunks_exact(3){ids.insert([f[0],f[1],f[2]]);}}}
 let mut fixed_dry=0;let mut n=0;let mut leaf=0;let mut tris=0;let mut inc=vec![0;ng];let mut out=vec![0;ng];
 for (j,b) in p.batches.iter().enumerate(){
 assert_eq!(b.first,n);assert!(b.n>0);n+=b.n;
 if b.up!=NONE{inc[b.up as usize]+=1;}
 if b.down!=NONE{out[b.down as usize]+=1;}
 if b.down!=NONE&&b.up!=NONE{let a=p.groups[b.down as usize];let z=p.groups[b.up as usize];assert!(b.down<b.up&&a[4]<z[4]&&pos(&a).distance(pos(&z))+a[3]<=z[3]);}
 for k in b.first..n{
 let (s,end)=p.clusters[k as usize];assert!(end>tris);
 assert!(pos(&s).distance(pos(&b.sphere))+s[3]<=b.sphere[3]+0.002);
 if b.down==NONE{leaf+=end-tris;}
 for f in ix[tris as usize*3..end as usize*3].chunks_exact(3){
 if j<dry&&b.down==NONE&&ids.contains(&[f[0],f[1],f[2]]){fixed_dry+=1;}
 for &id in f{let i=id as usize;let a=if i<nv{xyz(&raw,20+44*i)}else{xyz(&ex,(i-nv)*stride)};
 assert!(Vec3::from(a).distance(pos(&s))<=s[3]+0.002);if j<dry{assert!(a[1]>1.);}}
 }tris=end;
 }}
 assert_eq!(n as usize,nc);assert!(inc.iter().chain(&out).all(|&v|v>0));
 println!("page {page} raw {} leaf {leaf} groups {ng} batches {nb} limited {limited} limited_exact_dry {fixed_dry} extra {} index {}",ni/3,ex.len(),nix*4);
 // Compare the multiset of all oriented triangles, including duplicate positions.
 let mut dictionary=std::collections::HashMap::new();
 let canon:Vec<u32>=(0..nv+more).map(|i|{
 let a=if i<nv{xyz(&raw,20+44*i)}else{xyz(&ex,(i-nv)*stride)};
 let next=dictionary.len() as u32;*dictionary.entry(a.map(|x|(x+0.).to_bits())).or_insert(next)}).collect();
 drop(dictionary);
 let key=|f:&[u32]|[0,1,2].map(|k|canon[f[k]as usize]);
 let mut reference:Vec<_>=orig.chunks_exact(3).map(key).collect();
 let mut fine=Vec::new();
 for b in &p.batches{if b.down==NONE{let [l,h]=p.triangles(b.first,b.first+b.n);fine.extend(ix[l as usize*3..h as usize*3].chunks_exact(3).map(key));}}
 reference.sort_unstable();fine.sort_unstable();assert!(reference==fine);
 if page==3{
 let mut bad=Sealed::parse(file.bytes.clone()).unwrap();
 let beyond=(nv+more).div_ceil(SAMPLE);
 bad.bytes[24..28].copy_from_slice(&((beyond+1)as u32).to_le_bytes());
 let bad=Sealed::parse(bad.bytes).unwrap();assert!(bad.matches(page,v,orig));
 let seen=std::cell::Cell::new(0);
 let _=bad.unpack(|k|{seen.set(k);if k<nv{xyz(&raw,20+k*44)}else{[f32::NAN;3]}},&mut ex,&mut ix);
 println!("guarded probe nv {nv} more {more} ns {ns} requested {} byte_limit {} offset {}",seen.get(),(nv+more)*stride,seen.get()*stride);
 for cut in [0,55,56,file.bytes.len()/2,file.bytes.len()-1]{let ok=Sealed::parse(file.bytes[..cut].to_vec()).is_some_and(|f|f.unpack(|k|xyz(&raw,20+k*44),&mut ex,&mut ix).is_some());println!("length {cut} / {} accepted {ok}",file.bytes.len());}
 }
 let mut w=Work::default();
 for test in 0..96{
 let a=pos(&p.batches[(test*997)%nb].sphere);
 let at=match test%12{0=>Vec3::splat(f32::NAN),1=>Vec3::splat(f32::MAX),2=>Vec3::splat(f32::INFINITY),_=>a+Vec3::new(22.,test as f32*11.,-383.)};
 let sides=if test<48{[Vec4::W;4]}else{[Vec4::X,-Vec4::Z,Vec4::Y+Vec4::W*50.,Vec4::W]};
 let e=Eye{sides:&sides,origin:a,at,centre:a,cutoff:if test<64{f32::INFINITY}else{450.},scale:900.};
 let gain=[1800.,900.,600.,450.,300.,0.,f32::NAN,f32::INFINITY][test/12];
 let split=choose(&p,&e,gain,&mut w);
 let mut got=vec![0;nc];
 let mut cursor=0;
 for (i,&[l,h]) in w.runs.iter().enumerate(){
 assert!(l<h);if i!=0&&i!=split{assert!(w.runs[i-1][1]<l);}
 while cursor<nc&&p.clusters[cursor].1<=l{cursor+=1;}
 assert_eq!(if cursor==0{0}else{p.clusters[cursor-1].1},l);
 while cursor<nc&&p.clusters[cursor].1<=h{got[cursor]=if i<split{1}else{2};cursor+=1;}
 assert_eq!(p.clusters[cursor-1].1,h);}
 // Propagate whether every incoming path is already covered. At each transition
 // either all incoming paths are consumed or all flow through to replacements.
 let mut open=vec![true;ng];
 for (j,b) in p.batches.iter().enumerate(){
 let active=b.down==NONE||w.coarse[b.down as usize];
 let pass=b.up!=NONE&&w.coarse[b.up as usize];assert!(!pass||active);
 if b.up!=NONE{open[b.up as usize]&=active;}
 for k in b.first as usize..(b.first+b.n) as usize{
 let s=p.clusters[k].0;
 let inside=sides.iter().all(|q|q.dot((pos(&s)-a).extend(1.))>=-s[3])&&pos(&s).distance_squared(a)<=(e.cutoff+s[3]).powi(2);
 let draw=got[k]!=0;
 if draw{assert_eq!(got[k],if j<dry{1}else{2});assert!(active&&!pass);}
 if inside{assert_eq!(draw,active&&!pass);}
 }}
 for i in 0..ng{assert!(!w.coarse[i]||open[i]);}
 }
}
fn malformed(){
 use std::io::Write;
 let mut h=MAGIC.to_vec();for q in [0,1,3,crc(&[0;3]),2,0,1,1,1,28,0,3]{h.extend(q.to_le_bytes());}
 let mut b=vec![0;24+32+20+3];b[40..48].fill(255);b[72]=1;
 let mut enc=flate2::write::DeflateEncoder::new(h,Default::default());enc.write_all(&b).unwrap();
 let f=Sealed::parse(enc.finish().unwrap()).unwrap();assert!(f.matches(0,&[[0.;11]],&[0;3]));
 let seen=std::cell::Cell::new(0);
 let (groups,batches,clusters)=f.unpack(|k|{seen.set(k);[0.;3]},&mut [],&mut [0;3]).unwrap();
 let p=Page{page:0,v:(),index:(),groups,batches,dry:1,clusters};
 let eye=Eye{sides:&[Vec4::W;4],at:Vec3::ZERO,centre:Vec3::ZERO,origin:Vec3::ZERO,scale:1.,cutoff:100.};
 let panic=std::panic::catch_unwind(||choose(&p,&eye,1.,&mut Work::default())).is_err();
 println!("synthetic accepted nv=1 callback={} empty_batch_panic={panic}",seen.get());assert!(panic);
}
fn gov(){
 let mut g=Governor::new(3e6,[0.5,1.5]);
 for x in [9000000,0,1,9000000,3000000]{for _ in 0..600{if x!=0{g.update(x);}}println!("governor {x} -> {}",g.tolerance);}
 let mut flips=0; let mut last=false;
 for i in 0..3000{let high=g.tolerance<1.;if i>1000&&last!=high{flips+=1;}last=high;g.update(if high{4500000}else{1500000});}
 println!("step 4.5M/1.5M flips after warmup {flips} end {}",g.tolerance);
}
fn main(){malformed();gov();for i in 0..23{check(i);}println!("PASS");}
