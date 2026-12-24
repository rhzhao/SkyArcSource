//! C05 R4dyn · real-data test of dyn219.rs: the decompressed atlas152/06 of
//! dev221c, its lights and the real sky_world terrain (CPU only).
//!   rustc --edition 2021 -O --test --extern sky_world=tmp/libsky_world.rlib dynamic/tools/real_test.rs -o tmp/real_test
//!   DYN219_RAW06=tmp/raw06.bin DYN219_LIGHTS06=<src>/graphics/assets/atlas152/06.lights tmp/real_test --test-threads 1 --nocapture

#[path = "../dyn219.rs"]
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

#[test]
fn eight_modes_on_the_real_packet() {
    let (raw, _) = real();
    let (b, bo, bs, bv) = run(Mode::Base, terrain(), &[], &raw);
    assert!(b.ok);
    let mut moved = None;
    for m in [
        Mode::Remove,
        Mode::Move,
        Mode::Rebuild,
        Mode::Paint,
        Mode::Undo,
        Mode::Reject,
        Mode::Redo,
    ] {
        let (r, o, s, v) = run(m, terrain(), &[], &raw);
        assert!(r.ok, "{m:?}: {:#?}", r.lines);
        assert_eq!(v, bv, "{m:?}: views must equal base views");
        match m {
            Mode::Remove => assert_eq!((o.len(), s.len()), (bo.len() - 1626, bs.len() - 1)),
            Mode::Move => {
                assert_eq!(o.iter().zip(&bo).filter(|(a, b)| a != b).count(), 1626);
                moved = Some((o, s));
            }
            Mode::Redo => {
                let (mo, ms) = moved.clone().expect("move ran first");
                assert_eq!(o, mo, "redo equals move bit for bit");
                assert_eq!(s, ms);
            }
            Mode::Undo | Mode::Reject => {
                assert_eq!(o, bo, "{m:?} equals base");
                assert_eq!(s, bs);
            }
            Mode::Rebuild => assert_eq!((o.len(), s.len()), (bo.len(), bs.len())),
            Mode::Paint => assert_eq!(o.len(), bo.len()),
            Mode::Base => {}
        }
    }
}

#[test]
fn refusals_keep_old_and_views() {
    let (raw, _) = real();
    let (_, bo, bs, bv) = run(Mode::Base, terrain(), &[], &raw);
    // Wet everywhere.
    fn g(_: f64, _: f64) -> f64 {
        0.0
    }
    fn w(_: f64, _: f64) -> f64 {
        10.0
    }
    for m in [Mode::Move, Mode::Rebuild, Mode::Redo, Mode::Undo] {
        let (r, o, s, v) = run(
            m,
            Terrain {
                ground: g,
                water: w,
            },
            &[],
            &raw,
        );
        assert!(!r.ok && o == bo && s == bs && v == bv, "{m:?}");
    }
    // Terrain that drifted by 1 cm: the frozen Δy no longer matches.
    fn g2(x: f64, z: f64) -> f64 {
        sky_world::ground(x, z) + if x > 2000. { 0.01 } else { 0.0 }
    }
    let (r, o, _, v) = run(
        Mode::Rebuild,
        Terrain {
            ground: g2,
            water: sky_world::water,
        },
        &[],
        &raw,
    );
    assert!(
        !r.ok && r.lines.iter().any(|l| l.contains("differs from frozen")) && o == bo && v == bv
    );
    // A settlement shell at the near site.
    let mut blk = [0f32; 12];
    blk[0] = 1882.3;
    blk[2] = -2608.6;
    blk[3] = 5.;
    blk[5] = 5.;
    let (r, o, _, _) = run(Mode::Move, terrain(), &[blk], &raw);
    assert!(!r.ok && o == bo);
    // A corrupted K06-340 byte is refused before decode.
    let mut bad = raw.clone();
    let mut p = 20;
    for _ in 0..FIRST + 7 {
        p += 6
            + 12 * bad[p] as usize
            + if (24..=27).contains(&bad[p + 2]) {
                12
            } else {
                0
            };
    }
    bad[p + 9] ^= 1;
    let (lights, mut d) = (real().1, Dyn219::new(Mode::Remove));
    assert!(!d.prescan(&mut &bad[..], &lights, &[], terrain()));
}
