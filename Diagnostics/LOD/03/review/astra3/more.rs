#[test]
fn package(){
 for page in 0..PAGES{
 let bytes=std::fs::read(format!("../../packages/b232/iPhoneOS/SkyArc Apple.app/far/page{page:02}.far")).unwrap();
 assert!(bytes==std::fs::read(format!("../../data/far3/page{page:02}.far")).unwrap());
 assert!(Sealed::parse(std::fs::read(format!("../../data/far2/page{page:02}.far")).unwrap()).is_none());
 let f=Sealed::parse(bytes).unwrap();
 let raw=std::fs::read(format!("../../data/pages/page{page:02}.bin")).unwrap();
 let n:&[u32]=bytemuck::cast_slice(&raw[8..20]);
 let end=20+44*n[0] as usize;
 let orig:&[u32]=bytemuck::cast_slice(&raw[end..end+4*n[1] as usize]);
 let v:&[[f32;11]]=bytemuck::cast_slice(&raw[20..end]);
 assert!(f.matches(page,v,orig)); assert!(!f.matches((page+1)%23,v,orig));
 let mut ix=vec![0;f.n[11]];let mut ex=vec![0;f.extra() as usize];
 let (_,b,c)=f.unpack(&mut ex,&mut ix).unwrap();
 println!("page{page:02} OK stride={} batches={} dry={} clusters={} extra={} idx={}",f.n[9],b.len(),f.n[7],c.len(),ex.len(),ix.len());
 if page==0{
 let mut v=v.to_vec();
 let old=v[744911][1]; v[744911][1]=-20.;assert!(!f.matches(page,&v,orig));v[744911][1]=old;
 for i in 0..11{let t=v[744911][i];v[744911][i]=f32::from_bits(t.to_bits()^1);assert!(!f.matches(page,&v,orig));v[744911][i]=t;}
 let mut idx=orig.to_vec();idx[1]^=1;assert!(!f.matches(page,&v,&idx));
 for bit in [31,28,25,24] {let mut bytes=f.bytes.clone();bytes[48+bit/8]^=1<<(bit%8);println!("more flip {bit} accepted extra={:?}",Sealed::parse(bytes).filter(|s|s.matches(page,&v,orig)).map(|s|s.extra()));}
 let mut bytes=f.bytes.clone();bytes[36]^=1;
 if let Some(s)=Sealed::parse(bytes){println!("dry flip {} => {} matches={} unpack={}",f.n[7],s.n[7],s.matches(page,&v,orig),s.unpack(&mut ex,&mut ix).is_some());}
 }
 }
}
#[test]
fn switching(){
 let d=Control{pages:vec![()],governor:super::Governor::new(TARGET,RANGE).into(),learning:false.into(),learnt:0.into(),tolerance:0f32.into(),last:Default::default()};
 assert_eq!(d.begin(Detail::Auto),Some(1.));d.finish(5_000_000,true);d.finish(6_000_000,false);
 assert_eq!(d.begin(Detail::Off),None);
 for _ in 0..60{assert_eq!(d.begin(Detail::Fixed(0.5)),Some(0.5));d.finish(1_000_000,false);}
 let t=d.begin(Detail::Auto).unwrap();assert_eq!(t,1.);
 d.finish(0,false);assert_eq!(d.begin(Detail::Auto),Some(t));
 d.finish(1_000_000,false);assert!(d.begin(Detail::Auto).unwrap()<t);
 println!("first auto after 60 fixed frames {t}, prior Auto sample discarded");
}
#[test]
fn errors(){
 for (s,cap,calls,result) in [(100,100,vec![100],Ok((200,100))),(100,0,vec![100,0],Ok((100,0))),(100,-1,vec![100,0],Err(())),(0,-1,vec![0],Err(()))]{
 let mut seen=vec![];
 assert_eq!(retry(s,|n|{seen.push(n);if n as i64<=cap{Ok(100+n)}else{Err(())}}),result);
 assert_eq!(seen,calls);
 }
}
#[test]
fn direct_switches(){
 for detail in [Detail::Off,Detail::Fixed(1.)]{
 let d=Control{pages:vec![()],governor:super::Governor::new(TARGET,RANGE).into(),learning:false.into(),learnt:0.into(),tolerance:0f32.into(),last:Default::default()};
 d.begin(Detail::Auto);d.finish(6_000_000,false);d.begin(detail);
 assert!(!d.learning.get());assert_eq!(d.learnt.get(),0);assert_eq!(d.begin(Detail::Auto),Some(1.));
 }
}
