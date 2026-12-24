//! Replay of the two terrain callbacks against the frozen 222 packet.
#[path = "graphics/src/world/dyn219.rs"]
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
fn terrain() -> Terrain {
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

fn main() {
    let (raw, _) = real();
    let a=terrain();
    let corrected=supervised_terrain();
    assert!(destination(corrected,[0.,0.],&[]).is_ok());
    assert!(destination(corrected,[0.,0.],&[shell_f32()]).is_err());
    assert!(destination(corrected,[f32::NAN,0.],&[]).is_err());
    for bad in [f64::NAN,f64::INFINITY,f64::NEG_INFINITY] {
        let cb: fn(f64,f64)->f64=if bad.is_nan(){|_,_| f64::NAN} else if bad>0. { |_,_| f64::INFINITY } else { |_,_| f64::NEG_INFINITY };
        assert!(destination(Terrain{ground:cb,..corrected},[0.,0.],&[]).is_err());
        assert!(destination(Terrain{water:cb,..corrected},[0.,0.],&[]).is_err());
    }
    for xz in [NEAR,FAR] {
        assert_eq!(destination(a,xz,&[]).unwrap()[1].to_bits(),0);
        let why=destination(corrected,xz,&[]).unwrap_err();
        assert!(why.ends_with("wet"));
        eprintln!("Offset {xz:?}: legacy accepted, corrected {why}");
    }
    let (base,bo,bs,bv)=run(Mode::Base,a,&[],&raw);
    assert!(base.ok);
    for m in [Mode::Base,Mode::Remove,Mode::Move,Mode::Undo,Mode::Redo,Mode::Rebuild,Mode::Paint,Mode::Reject] {
        let (old,of,os,ov)=run(m,a,&[],&raw);
        let (now,nf,ns,nv)=run(m,corrected,&[],&raw);
        assert!(old.ok);
        let denied=matches!(m,Mode::Move|Mode::Undo|Mode::Redo|Mode::Rebuild);
        assert_ne!(denied,now.ok);
        assert_eq!(nv,bv);
        assert_eq!(ov,bv);
        if denied {
            assert!(now.lines.iter().any(|s|s.contains("wet")));
            assert!(nf==bo && ns==bs);
        }else{
            assert!(nf==of && ns==os);
        }
        eprintln!("{m:?}: old_ok={} new_ok={} equals_base={} faces={} shells={}",old.ok,now.ok,nf==bo && ns==bs,nf.len(),ns.len());
    }
}
