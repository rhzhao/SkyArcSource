// NC5 · dispatch-boundary negative control (decision R2/F4: JF4-R2-03 vertex
// early cull deferred because a split alone changed the device image).
// Any submission that is not A, or not A trimmed only at draw ends, must be
// caught by C04 R3 vs_draws/digest/trimmed_from. Read-only include of the R3
// file; nothing here ships. Build: rustc --test (see report.md).
#![allow(dead_code)]
mod world {
    use std::ops::Range;
    #[derive(Clone, Copy)]
    pub struct Vertex { pub p: [f32; 3], pub n: [f32; 3], pub paint: [f32; 4], pub part: f32 }
    pub struct Tile { pub center: glam::Vec3, pub radius: f32, pub reach: f32, pub id: usize, pub far: std::ops::Range<u32> }
    pub type R = Range<u32>;
}
#[path = "../../../R3/C04/src/c04b219.rs"]
mod c04b219;
use c04b219::*;
use world::{Tile, Vertex};

fn street(n: usize) -> (Vec<Vertex>, Vec<u32>) {
    let (mut vs, mut ix) = (vec![], vec![]);
    for b in 0..n {
        let x = b as f32 * 11.;
        let i = vs.len() as u32;
        for (dx, dz) in [(0., 0.), (8., 0.), (8., 8.), (0., 8.)] {
            vs.push(Vertex { p: [x + dx, 15., dz], n: [0.6, -0.8, 0.], paint: [0.5, 0.5, 0.5, 1.], part: 3.5 });
        }
        ix.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    (vs, ix)
}
fn tile(far: std::ops::Range<u32>) -> Tile {
    Tile { center: glam::Vec3::ZERO, radius: 1., reach: f32::INFINITY, id: 0, far }
}

#[test]
fn any_non_a_submission_is_detected() {
    let (vs, ix) = street(600);
    let n = ix.len() as u32;
    let tiles = vec![tile(0..1200), tile(1200..2400), tile(2400..n)];
    let t = table(&vs, &ix, &tiles, DEFAULT, 1, shore).unwrap();
    let sel = [0, 1, 2];
    let a = vs_draws(&t, &tiles, &sel).unwrap();
    assert_eq!(a, vec![0..n]);
    // Logical runs exist, so a physical split would be possible...
    let runs: Vec<_> = t.samples().map(|(_, r)| r.ix.clone()).collect();
    assert!(runs.len() > 3);
    // ...but every variant that changes a draw boundary inside A is caught.
    let split = runs.clone(); // VS-R1 style: one draw per run
    assert_ne!(digest(&split), digest(&a));
    assert!(!trimmed_from(&a, &split));
    let mid = vec![0..runs[1].start, runs[2].start..n]; // hole in the middle
    assert!(!trimmed_from(&a, &mid));
    let reorder = vec![1200..n, 0..1200];
    assert!(!trimmed_from(&a, &reorder));
    let unaligned = vec![1..n];
    assert!(!trimmed_from(&a, &unaligned));
    assert!(!trimmed_from_aligned(&a, &[runs[0].end + 3..n], true) || (runs[0].end + 3) % 2 == 0);
    // Allowed: trim at the ends only.
    let ends = vec![runs[0].end..runs[runs.len() - 2].end];
    assert!(trimmed_from(&a, &ends));
    // A wrong layout never yields a submission.
    let other = vec![tile(0..1206), tile(1206..2400), tile(2400..n)];
    assert!(vs_draws(&t, &other, &sel).is_err());
}
