use std::{fs,collections::BTreeMap};
fn u(b:&[u8],o:usize)->u32{u32::from_le_bytes(b[o..o+4].try_into().unwrap())}
fn f(b:&[u8],o:usize)->f32{f32::from_bits(u(b,o))}
fn main(){
let mut bad=0;let mut max=0f32;let mut dark=0;let mut changes=BTreeMap::new();let mut frac=BTreeMap::new();let mut panes=BTreeMap::new();let(mut groups,mut clusters,mut down,mut snap)=(0,0,0,0);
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
{ for j in 0..nt{let x=44+76*nc+16*j;let src=u(&b,x+12);let dst=u(&b,x+12+16*nt);
if src==u32::MAX||dst==u32::MAX{continue}
let pos=|x:usize,h:usize|{let i=u(&b,x);f(&b,go+24*ng+12*(if i>=1<<31{(i-(1<<31)) as usize}else{ns+i as usize})+4*h)};
for c in 0..3 {let mut d=0.;let mut e=0.;for h in 0..3{let z=pos(x+16*nt+c*4,h)-pos(x+c*4,h);d+=z*z;let y=half(z);let r=if y&32767==0{0.}else{f32::from_bits((((y&32767) as u32)<<13)+(112<<23))};e+=(z.abs()-r).powi(2);}if e.sqrt()>d.sqrt()/2048.{bad+=1;max=max.max(e.sqrt());}}
if src==dst{continue}let k=mat(src as usize);let l=mat(dst as usize);
if l==37.||l==37.25||l==59.{let i=dst as usize;let red=if i<nf{f(&v,20+44*u(&b,a-4*nf+4*i) as usize+24)}else{f(&b,a+16*(i-nf)+4)};
if red<=0.103 && (red.sqrt()*64.).round()>=21.{dark+=1;}}
if k.round()==l.round() && k!=l && (k.fract()==0.25||l.fract()==0.25){*changes.entry((k.to_string(),l.to_string())).or_insert(0)+=1;}
}}
for i in 0..na{let o=a+i*16;let j=20+44*u(&b,o) as usize;let k=f(&v,j+36);if k==37.||k==59.||k==37.25{let r=f(&b,o+4);*panes.entry((k.to_string(),(r.sqrt()*64.).round() as i32)).or_insert(0)+=1;}}
}println!("bad={bad} max={max} dark={dark} {changes:?}");println!("{clusters} {groups} {down} {snap}\n{frac:?}\n{panes:?}");}
fn half(x: f32) -> u16 {
    let b = x.to_bits();
    let sign = (b >> 16 & 0x8000) as u16;
    let e = (b >> 23 & 255) as i32 - 112;
    if e <= 0 {
        return sign;
    }
    let m = (b & 0x7f_ffff) + 0x1000;
    let v = ((e as u32) << 10) + (m >> 13);
    sign | v.min(0x7bff) as u16
}
