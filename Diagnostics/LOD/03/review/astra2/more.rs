#[test]
fn stale(){
 let mut p=strip();
 let idx=[0,1,2];
 p.crc=crc(&idx);
 let f=Sealed::parse(p.write()).unwrap();
 let mut v=vec![[0f32;11];5000];
 for (k,s) in p.samples.iter().enumerate(){v[k*SAMPLE][..3].copy_from_slice(s);}
 v[1][1]=-20.;
 assert!(f.matches(1,&v,&idx));
 assert!(f.unpack(|k| v[k][..3].try_into().unwrap(),&mut [0;48],&mut vec![0;p.index.len()]).is_some());
 println!("unsampled edit accepted");
}
#[test]
fn nobatches(){
 let mut p=strip();p.batches.clear();p.dry=0;
 let f=Sealed::parse(p.write()).unwrap();
 assert!(f.unpack(|k|p.samples[k/SAMPLE],&mut [0;48],&mut vec![0;p.index.len()]).is_some());
 println!("zero batches with indices accepted");
}
#[test]
fn logs(){
 use std::collections::BTreeMap;
 for tag in ["a","b","c","d"]{
 let data=std::fs::read_to_string(format!("../../runs/tb-{tag}/tour.csv")).unwrap();
 let mut groups=BTreeMap::new();
 for l in data.lines().skip(1){
 let f:Vec<_>=l.split(',').collect();
 if f[2]=="dauto"{groups.entry(f[0]).or_insert(vec![]).push((f[1].parse::<i32>().unwrap(),f[3].parse::<f32>().unwrap(),f[6].parse::<u64>().unwrap()));}
 }
 for (name,g) in groups{
 let mut gov=super::Governor::new(TARGET,RANGE);gov.tolerance=g[0].1;
 let mut mismatch=0;
 let ds:Vec<_>=g.windows(2).filter_map(|w|{
 if (gov.update(w[0].2)-w[1].1).abs()>0.00011{mismatch+=1;}
 (w[0].1!=w[1].1).then_some(w[0].1<w[1].1)
 }).collect();
 println!("{tag} {name} {} {:?} {:?} turns={} replay_mismatch={mismatch}",g.len(),g[0],g.last(),ds.windows(2).filter(|w|w[0]!=w[1]).count());
 }}
 let data=std::fs::read_to_string("../../runs/k1/blink.csv").unwrap();
 let mut map=BTreeMap::new();
 for l in data.lines().skip(1){let f:Vec<_>=l.split(',').collect();map.entry((f[0],f[1],f[3])).or_insert(BTreeMap::new()).insert(f[2],[4,5,6].map(|i|f[i].parse::<i64>().unwrap()));}
 for arm in ["d1","d0.5"]{
 for i in 0..3{
 let v:Vec<_>=map.values().map(|m|m[arm][i]-m[format!("{arm}c").as_str()][i]).collect();
 println!("{arm} col{i} N={} mean={} min={} max={} increases={} decreases={}",v.len(),v.iter().sum::<i64>() as f64/v.len() as f64,v.iter().min().unwrap(),v.iter().max().unwrap(),v.iter().filter(|&&x|x>0).count(),v.iter().filter(|&&x|x<0).count());
 }}
}
#[test]
fn package(){
 for page in 0..23{
 let bytes=std::fs::read(format!("../../packages/b232/iPhoneOS/SkyArc Apple.app/far/page{page:02}.far")).unwrap();
 assert!(bytes==std::fs::read(format!("../../data/far2/page{page:02}.far")).unwrap());
 let f=Sealed::parse(bytes).unwrap();assert!(f.n[6]>0);
 if page!=0{continue;}
 let raw=std::fs::read("../../data/pages/page00.bin").unwrap();
 let end=20+44*f.n[1];let orig:&[u32]=bytemuck::cast_slice(&raw[end..end+4*f.n[2]]);
 let mut v:Vec<[f32;11]>=bytemuck::cast_slice(&raw[20..end]).to_vec();
 let mut ix=vec![0;f.n[11]];let mut ex=vec![0;f.extra() as usize];
 let (_,b,c)=f.unpack(|k|v[k][..3].try_into().unwrap(),&mut ex,&mut ix).unwrap();
 let id=b[..f.n[7]].iter().filter(|b|b.down==NONE).flat_map(|b|{
 let a=b.first as usize;let start=if a==0{0}else{c[a-1].1};
 &ix[3*start as usize..3*c[a+b.n as usize-1].1 as usize]
 }).map(|&i|i as usize).find(|&i|i<v.len()&&i%SAMPLE!=0).unwrap();
 let old=v[id][1];v[id][1]=-20.;
 assert!(f.matches(0,&v,orig));assert!(f.unpack(|k|v[k][..3].try_into().unwrap(),&mut ex,&mut ix).is_some());
 println!("page00 dry leaf vertex {id} height {old} -> -20 still accepted");
 }
 println!("23 package files equal far2, all batch tables nonempty");
}
#[test]
fn header(){
 let mut bytes=std::fs::read("../../data/far2/page00.far").unwrap();
 bytes[8+4*10+3]^=128;
 let f=Sealed::parse(bytes).unwrap();
 println!("one bit in more gives extra={} before body validation",f.extra());
}
#[test]
fn switching(){
 let mut d=Control{pages:vec![()],governor:super::Governor::new(TARGET,RANGE).into(),learning:false.into(),learnt:0.into(),tolerance:0f32.into(),last:Default::default()};
 assert_eq!(d.begin(Detail::Auto),Some(1.));d.finish(5_000_000,true);d.finish(6_000_000,false);
 assert_eq!(d.begin(Detail::Off),None);
 for _ in 0..60{assert_eq!(d.begin(Detail::Fixed(0.5)),Some(0.5));d.finish(1_000_000,false);}
 let t=d.begin(Detail::Auto).unwrap();assert!(t>1.);
 d.finish(0,false);assert_eq!(d.begin(Detail::Auto),Some(t));
 d.finish(1_000_000,false);assert!(d.begin(Detail::Auto).unwrap()<t);
 println!("first auto after 60 fixed frames {t}, prior Auto sample retained");
}
