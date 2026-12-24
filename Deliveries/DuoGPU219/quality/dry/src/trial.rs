//! Replay of the two terrain callbacks against the frozen 222 packet.
#[path = "alternate.rs"]
#[allow(dead_code)]
mod dyn219;
use dyn219::*;

fn real() -> (Vec<u8>, Vec<[f32; 4]>) {
    let raw = std::fs::read(std::env::var("DYN219_RAW06").expect("DYN219_RAW06")).unwrap();
    let l = std::fs::read(std::env::var("DYN219_LIGHTS06").expect("DYN219_LIGHTS06")).unwrap();
    let lights = l
        .chunks_exact(16)
        .map(|c| {
            std::array::from_fn(|i| f32::from_le_bytes(c[i * 4..i * 4 + 4].try_into().unwrap()))
        })
        .collect();
    (raw, lights)
}
#[allow(dead_code)] fn terrain() -> Terrain {
    Terrain {
        ground: sky_world::ground,
        water: sky_world::water,
    }
}
fn u32at(b: &[u8], p: &mut usize) -> u32 {
    let v = u32::from_le_bytes(b[*p..*p + 4].try_into().unwrap());
    *p += 4;
    v
}
fn f32s<const N: usize>(b: &[u8], p: &mut usize) -> [f32; N] {
    std::array::from_fn(|_| f32::from_bits(u32at(b, p)))
}
/// Replays append_city for packet 5: decode, face(), end_packet(), shells, lamps.
fn replay(d: &mut Dyn219, b: &[u8]) -> (Vec<Face>, Vec<[f32; 12]>) {
    let mut p = 8;
    let n = u32at(b, &mut p);
    p += 8;
    let (mut out, mut tmp) = (vec![], vec![]);
    d.begin_packet(PACKET);
    for j in 0..n {
        let h = &b[p..p + 6];
        let mut f = Face {
            n: h[0],
            detail: h[1],
            k: h[2],
            rgb: [h[3], h[4], h[5]],
            q: [[0.; 3]; 4],
            ribbon: [0.; 3],
        };
        p += 6;
        for i in 0..f.n as usize {
            f.q[i] = f32s(b, &mut p);
        }
        if (24..=27).contains(&f.k) {
            f.ribbon = f32s(b, &mut p);
        }
        d.face(j, f, &mut tmp);
        out.append(&mut tmp);
    }
    d.end_packet(&mut tmp);
    out.append(&mut tmp);
    let ns = u32at(b, &mut p);
    let mut shells: Vec<[f32; 12]> = (0..ns).map(|_| f32s(b, &mut p)).collect();
    d.shells(PACKET, &mut shells);
    let nl = u32at(b, &mut p);
    let lamps: Vec<[f32; 4]> = (0..nl).map(|_| f32s(b, &mut p)).collect();
    d.lamps(PACKET, &lamps);
    (out, shells)
}
fn run(
    mode: Mode,
    t: Terrain,
    existing: &[[f32; 12]],
    raw: &[u8],
) -> (Report, Vec<Face>, Vec<[f32; 12]>, Vec<View>) {
    let (_, lights) = real();
    let mut d = Dyn219::new(mode);
    d.prescan(&mut &raw[..], &lights, existing, t);
    let (o, s) = replay(&mut d, raw);
    let r = d.finish();
    for l in &r.lines {
        println!("{l}");
    }
    let v = d.views();
    (r, o, s, v)
}


fn supervised_terrain() -> Terrain { Terrain { ground: sky_world::relief::surface, water: sky_world::water } }


fn main(){
 let (raw,_)=real();
 let g=supervised_terrain();
 let buf=std::fs::read("others.raw").unwrap();
 let mut pos=0;
 let others:Vec<[f32;12]>=(0..buf.len()/48).map(|_|f32s(&buf,&mut pos)).collect();
 assert_eq!(others.len(),2039);
 for off in [NEAR,FAR]{
 let p=destination(g,off,&others).unwrap();
 let mut obstacle=shell_f32();obstacle[0]+=p[0];obstacle[2]+=p[2];
 assert!(destination(g,off,&[obstacle]).is_err());
 }
 let (r,b,s,v)=run(Mode::Base,g,&others,&raw);
 assert!(r.ok&&v.len()==6);
 for m in [Mode::Remove,Mode::Move,Mode::Undo,Mode::Redo,Mode::Rebuild,Mode::Paint,Mode::Reject]{
   let (x,f,h,z)=run(m,g,&others,&raw);
   assert!(x.ok&&v==z);
   if matches!(m,Mode::Undo|Mode::Reject){assert!(f==b&&h==s);}else{assert!(f!=b);}
   if m==Mode::Redo {
    let (a,fb,hb,zb)=run(Mode::Move,g,&others,&raw);assert!(a.ok&&fb==f&&hb==h&&zb==z);
   }
   eprintln!("{m:?} checks={} base_exact={} faces={} shells={}",x.ok,f==b&&h==s,f.len(),h.len());
 }
 eprintln!("All 8 operations with 2039 other district shells as the overlap list. No settlement input.");
}
