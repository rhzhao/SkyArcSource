//! Offline candidate search using district packets of the archived 222 build.
//! Read-only with respect to all asset and scene sources. See RUN.md for limitations.
#[path = "dyn219.rs"]
#[allow(dead_code)]
mod dyn219;

use dyn219::*;
use std::fs;

fn word(raw: &[u8], pos: &mut usize) -> u32 {
    *pos += 4;
    u32::from_le_bytes(raw[*pos - 4..*pos].try_into().unwrap())
}
fn point<const N: usize>(raw: &[u8], pos: &mut usize) -> [f32; N] {
    std::array::from_fn(|_| f32::from_bits(word(raw, pos)))
}
fn ragged<const N: usize>(raw: &[u8], pos: &mut usize) -> Vec<[f32; N]> {
    let n = word(raw, pos);
    (0..n).map(|_| point(raw, pos)).collect()
}

fn main(){
 let s=shell_f32();
 let mut occ=vec![];
 let mut own=vec![];
 let mut extra=vec![];
 let mut trees=vec![];
 let mut others=vec![];
 let sites=[[0.,0.],[80.,-72.],[-16.,-496.]];
    for packet in 1..=8 {
        let b = fs::read(format!("{packet:02}.bin")).unwrap();
        assert_eq!(&b[..8], b"KOVIK005");
        let mut pos = 8;
        let count = word(&b, &mut pos);
        pos += 8;
        for id in 0..count {
            let (m, k) = (b[pos], b[pos + 2]);
            pos += 6;
            assert!(m == 3 || m == 4);
            let mut lo = [f32::INFINITY; 2];
            let mut hi = [f32::NEG_INFINITY; 2];
            let start=pos; for _ in 0..m {
                let [x, _, z] = point::<3>(&b, &mut pos);
                assert!(x.is_finite() && z.is_finite());
                lo[0] = lo[0].min(x);
                lo[1] = lo[1].min(z);
                hi[0] = hi[0].max(x);
                hi[1] = hi[1].max(z);
            }
            if (24..=27).contains(&k) {
                pos += 12;
            }

 let mine=packet==6 && (FIRST..=LAST).contains(&id);
 if !mine && !sites.iter().any(|p|lo[0]<=s[0]+p[0]+160.&&hi[0]>=s[0]+p[0]-160.&&lo[1]<=s[2]+p[1]+160.&&hi[1]>=s[2]+p[1]-160.){continue;}
 let dest=if mine{&mut own}else if NOT_STRUCT.contains(&k){&mut extra}else{&mut occ};
 dest.extend_from_slice(&b[start..start+36]);
 if m==4{
  dest.extend_from_slice(&b[start..start+12]);
  dest.extend_from_slice(&b[start+24..start+48]);
 }
 }
 for (j,q) in ragged::<12>(&b,&mut pos).into_iter().enumerate(){
 if packet==6 && j==SHELL_INDEX {continue;}
 for v in q{others.extend_from_slice(&v.to_le_bytes());}
 }
 let _lamps=ragged::<4>(&b,&mut pos);
 for q in ragged::<9>(&b,&mut pos){for v in q{trees.extend_from_slice(&v.to_le_bytes());}}
 assert_eq!(pos,b.len());
 }
 assert_eq!(own.len(),3245*36);
 fs::write("others.raw",others).unwrap();
 fs::write("trees.raw",trees).unwrap();
 for (name,mut buf) in [("occ",occ),("own",own),("extra",extra)]{
 assert_eq!(buf.len()%36,0);
 let n=(buf.len()/36) as u32;
 let mut b=n.to_le_bytes().to_vec(); b.append(&mut buf);
 fs::write(format!("{name}.raw"),b).unwrap();
 println!("{name} {n}");
 }
}
