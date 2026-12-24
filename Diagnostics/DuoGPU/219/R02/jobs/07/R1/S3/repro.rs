//! Integration fixture for the owner. No GPU, no clock, no package hooks.
//! Keep in the R1 job tree. Not part of patch.py.
#![allow(dead_code)]
mod index;
#[path = "../P1/layout.rs"]
mod layout;
#[path = "../C02/light07.rs"]
mod light07;
#[path = "../S2/lower.rs"]
mod lower;
#[path = "../S1/upper.rs"]
mod upper;

use layout::*;

fn main() -> Result<(), Fault> {
    let view = View::new([0., 0.6, 0.8], [0.; 3], [40, 8], 1., 1.).unwrap();
    let mut dir = DirBuf::new(&view, 17, 3, 1, 3)?;
    let mut pool = PoolBuf::new(1)?;
    let policy = Policy { min_gain: 0. };
    let mut dirty = Dirty::default();
    let ticket = Ticket {
        snapshot: 17,
        epoch: 3,
    };
    // Submit four pages from one strip. Leave the fifth unbuilt.
    let r = Rect {
        x0: 0,
        y0: 0,
        x1: 32,
        y1: 8,
    };
    let mut hi = [EMPTY[0]; 256];
    let mut lo = [EMPTY[1]; 256];
    for y in 0..8 {
        hi[32 * y + 8..32 * y + 16].fill(20.);
        lo[32 * y + 8..32 * y + 16].fill(18.);
    }
    hi[32 * 7 + 23] = 30.;
    lo[32 * 7 + 23] = 29.;
    hi[24] = 40.;
    index::index_strip(
        ticket, r, &hi, &lo, &mut dir, &mut pool, &policy, &mut dirty,
    )?;
    let a = dir.get(0);
    assert_eq!(
        (a.seal, [a.hi, a.lo], a.page),
        (State::Empty as u32, EMPTY, 0)
    );
    let b = dir.get(1);
    assert_eq!(
        (b.seal, b.hi, b.lo, b.page),
        (State::Cover as u32, 20., 18., 0)
    );
    let c = dir.get(2);
    assert_eq!(
        (c.seal & 3, c.page, c.hi, c.lo),
        (State::Upper as u32, 1, 30., f32::NEG_INFINITY)
    );
    assert_eq!(pool.words[..4], [c.seal >> 2, 2, u32::MAX, u32::MAX]);
    assert_eq!(pool.words[4 + 2 * 63], 30f32.to_bits());
    let d = dir.get(3);
    assert_eq!(
        (d.seal, d.page, d.hi, dirty.dropped),
        (State::Upper as u32, 0, 40., 1)
    );
    assert_eq!(dir.get(4).seal & 3, State::Unknown as u32);
    // The original worker had the same light and AS, but a different epoch.
    let last = Rect {
        x0: 32,
        y0: 0,
        x1: 40,
        y1: 8,
    };
    let mut h = [0.; 64];
    let mut l = [0.; 64];
    let tris = [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]];
    let old = index::prepare(&view, &tris, last, &mut h, &mut l, 17, 2, || true)?;
    assert_eq!(
        old.commit(&mut dir, &mut pool, &policy, &mut dirty),
        Err(Fault::Snapshot)
    );
    assert_eq!(dir.get(4).seal & 3, State::Unknown as u32);
    Ok(())
}
