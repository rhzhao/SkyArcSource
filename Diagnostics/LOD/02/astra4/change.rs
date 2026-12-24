use std::{fs,collections::BTreeMap};
fn u(b:&[u8],o:usize)->u32{u32::from_le_bytes(b[o..o+4].try_into().unwrap())}
fn f(b:&[u8],o:usize)->f32{f32::from_bits(u(b,o))}
fn main(){
let mut changes=BTreeMap::new();let mut frac=BTreeMap::new();let mut panes=BTreeMap::new();let(mut groups,mut clusters,mut down,mut snap)=(0,0,0,0);
for id in 0..23{
let v=fs::read(format!("../main/data/pages/page{id:02}.bin")).unwrap();
for i in 0..u(&v,8) as usize{let o=20+i*44;let k=f(&v,o+36);if k.fract()!=0.{*frac.entry((id,f(&v,o+40).to_string(),k.to_string())).or_insert(0)+=1;}}
let b=fs::read(format!("../main/data/lod/page{id:02}.lod")).unwrap();assert_eq!(&b[..8],b"SKYLOD04");
let [nc,nt,np,nf,_,page,na,ng,ns]=std::array::from_fn(|i|u(&b,8+i*4) as usize);assert_eq!(page,id);
groups+=ng;clusters+=nc;
for i in 0..nc{let o=44+76*i;let d=u(&b,o+72);if u(&b,o+64)>0{assert!((d as usize)<ng);down+=1;}else{assert_eq!(d,u32::MAX);}}
let go=44+76*nc+32*nt;
for i in 0..ng{let x=f(&b,go+24*i+20);assert!(x>=0.8&&x<=1.);if x==1.{snap+=1;}}
let a=go+24*ng+12*(ns+np)+4*nf;assert_eq!(a+16*na,b.len());

let mat=|j:usize|{let idx=u(&b,if j<nf{a-4*nf+4*j}else{a+16*(j-nf)});f(&v,20+idx as usize*44+36)};
if id==0 { for j in 0..nt{let x=44+76*nc+16*j;let src=u(&b,x+12);let dst=u(&b,x+12+16*nt);
if src==u32::MAX||dst==u32::MAX||src==dst{continue}
let k=mat(src as usize);let l=mat(dst as usize);
if k.round()==l.round() && k!=l && (k.fract()==0.25||l.fract()==0.25){*changes.entry((k.to_string(),l.to_string())).or_insert(0)+=1;}
}}
for i in 0..na{let o=a+i*16;let j=20+44*u(&b,o) as usize;let k=f(&v,j+36);if k==37.||k==59.||k==37.25{let r=f(&b,o+4);*panes.entry((k.to_string(),(r.sqrt()*64.).round() as i32)).or_insert(0)+=1;}}
}println!("{changes:?}");println!("{clusters} {groups} {down} {snap}\n{frac:?}\n{panes:?}");}
