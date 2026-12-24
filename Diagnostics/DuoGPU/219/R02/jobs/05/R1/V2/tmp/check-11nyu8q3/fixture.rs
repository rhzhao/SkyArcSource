// Single frozen harbour packet, CPU only. A diagnostic of eligibility and
// slot mapping, not a view-dependent occlusion or performance measurement.
#![allow(dead_code)]
use std::collections::BTreeMap;
mod world {
    pub struct Vertex {
        pub p: [f32; 3],
        pub part: f32,
        pub paint: [f32; 4],
    }
    pub struct Tile {
        pub far: std::ops::Range<u32>,
    }
    pub struct Mesh {
        pub vertices: Vec<Vertex>,
        pub indices: Vec<u32>,
    }
}
#[path = "hiz_math.rs"]
mod math;
mod hiz219 {
    pub use super::math::*;
    pub fn enabled() -> bool {
        true
    }
}
mod indirect;
mod v219;
use world::{Mesh, Tile, Vertex};

mod geometry {
    use super::Mesh;
    pub struct Page {
        pub facade: bool,
        pub hiz_solid219: Vec<bool>,
    }
    impl Page {
        pub fn mask(m: &Mesh, facade: bool) -> Self {
            
        let hiz_solid219 = if facade && super::hiz219::enabled() && m.indices.len() % 3 == 0 {
            m.indices.chunks_exact(3).map(|tri| {
                let Some(a) = m.vertices.get(tri[0] as usize) else { return false };
                let k = a.paint[3];
                tri.iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    super::hiz219::solid(v.part, v.paint[3]) && v.paint[3] == k
                        && v.p.iter().all(|x| x.is_finite())
                }))
            }).collect::<Vec<bool>>()
        } else {
            Vec::new()
        };

            Self {
                facade,
                hiz_solid219,
            }
        }
        
    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        super::hiz219::Query {
            bounds,
            opaque_static: self.facade && super::hiz219::trusted(&self.hiz_solid219, first, count),
        }
    }

    }
}
fn main() {
    let data = std::fs::read("08.bin").unwrap();
    assert_eq!(&data[..8], b"KOVIK005");
    let word = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap());
    let (n, nv, ni) = (word(8), word(12), word(16));
    assert!(nv < 1_000_000);
    let mut m = Mesh {
        vertices: Vec::new(),
        indices: Vec::new(),
    };
    let mut bins = BTreeMap::new();
    let mut p = 20;
    for _ in 0..n {
        let (points, detail, k) = (data[p], data[p + 1], data[p + 2]);
        assert!((3..=4).contains(&points) && detail <= 3);
        p += 6;
        let i = m.vertices.len() as u32;
        for _ in 0..points {
            let xyz = std::array::from_fn(|axis| f32::from_bits(word(p + axis * 4)));
            // World::cluster resets all four LOD tags to part 3.5.
            m.vertices.push(Vertex {
                p: xyz,
                part: 3.5,
                paint: [0., 0., 0., k as f32],
            });
            p += 12;
        }
        if (24..=27).contains(&k) {
            p += 12;
        }
        let [x, _, z] = m.vertices[i as usize].p;
        let bin = bins
            .entry((detail, (x / 448.).floor() as i32, (z / 448.).floor() as i32))
            .or_insert_with(Vec::new);
        bin.extend([i, i + 1, i + 2]);
        if points == 4 {
            bin.extend([i, i + 2, i + 3]);
        }
    }
    let mut tiles = Vec::new();
    for bucket in bins.into_values() {
        let first = m.indices.len() as u32;
        m.indices.extend(bucket);
        tiles.push(Tile {
            far: first..m.indices.len() as u32,
        });
    }
    assert_eq!(
        (m.vertices.len(), m.indices.len()),
        (nv as usize, ni as usize)
    );
    let v1 = v219::Page::build(&m.vertices, &m.indices, &tiles).unwrap();
    let page = geometry::Page::mask(&m, true);
    let (mut count, mut trusted, mut covered, mut tris) = (0, 0, 0, 0);
    let mut sample = None;
    v1.visit(
        8,
        &tiles,
        None,
        |_| true,
        |parent, r| {
            assert_eq!(r.first, covered);
            assert!(parent.contains(&r.first));
            let q = page.hiz_query219(r.first, r.count, r.bounds);
            let ids = &m.indices[r.first as usize..(r.first + r.count) as usize];
            let expected = ids
                .iter()
                .all(|&i| matches!(m.vertices[i as usize].paint[3] as u8,33..=35|38..=45|60|64));
            assert_eq!(q.opaque_static, expected);
            if q.opaque_static {
                trusted += 1;
                tris += r.count / 3;
                sample.get_or_insert(r);
            }
            covered += r.count;
            count += 1;
        },
    );
    assert_eq!(covered, ni);
    println!("218 atlas154/08: {n} faces, {} parent tiles, {count} V1 slots, {trusted} material-eligible ({tris} triangles), all slots checked",tiles.len());
    // Replace one material with glass on an eligible slot; rebuild the
    // page, do not carry its allowlist to the replacement.
    let r = sample.expect("no solid fixture slot");
    let idx = m.indices[r.first as usize] as usize;
    let old = m.vertices[idx].paint[3];
    m.vertices[idx].paint[3] = 32.;
    let e = geometry::Page::mask(&m, true);
    assert!(!e.hiz_query219(r.first, r.count, r.bounds).opaque_static);
    m.vertices[idx].paint[3] = old;
    assert!(
        geometry::Page::mask(&m, true)
            .hiz_query219(r.first, r.count, r.bounds)
            .opaque_static
    );
    println!(
        "fixture tile={} first={} count={} material={} -> 32 -> {}: admitted, kept, admitted",
        r.tile, r.first, r.count, old, old
    );
    // ABI bridge for positive/negative rows at the same V3 slot.
    let a = indirect::full(r.first, r.count);
    let mut b = a;
    b[0] = 0;
    let s = [7, 8, 9, 10];
    for bit in [0, 1] {
        let far = if bit == 1 { 0.75 } else { 0.25 };
        let row = hiz219::Row {
            stamp: s,
            meta: [1, bit, if bit == 1 { 1 } else { 6 }, 2],
            z: [0.25, far, far / 32768., 0.],
        };
        assert!(hiz219::validate(
            &row,
            &[0, 0, 1, 1, 0, 32, 2, 0.25_f32.to_bits()],
            s,
            1
        ));
        assert!(indirect::verify(
            s,
            s,
            1,
            row.meta,
            row.z,
            true,
            a,
            a,
            if bit == 1 { b } else { a },
            0,
            0
        )
        .is_ok());
        assert!(indirect::verify(
            s,
            s,
            1,
            row.meta,
            row.z,
            true,
            a,
            a,
            if bit == 1 { a } else { b },
            0,
            0
        )
        .is_err());
    }
}
