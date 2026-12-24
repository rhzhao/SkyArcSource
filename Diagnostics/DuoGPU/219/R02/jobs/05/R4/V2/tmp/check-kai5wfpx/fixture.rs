// Frozen 01, 02 short page and 08 packets, CPU only. A diagnostic of eligibility and
// slot mapping, not a view-dependent occlusion or performance measurement.
#![allow(dead_code)]
use glam::Vec3;
mod archive;
use std::collections::BTreeMap;
extern crate self as sky_world;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/src218/crates/sky-world/src/kovik.rs"]
pub mod kovik;
mod world {
    pub struct Vertex {
        pub p: [f32; 3],
        pub part: f32,
        pub paint: [f32; 4],
    }
    #[derive(Clone)]
    pub struct Tile {
        pub id: usize,
        pub center: glam::Vec3,
        pub radius: f32,
        pub reach: f32,
        pub far: std::ops::Range<u32>,
    }
    pub struct Mesh {
        pub vertices: Vec<Vertex>,
        pub scenery: Vec<Tile>,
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
mod blocks219;
mod indirect;
mod v219;
use world::{Mesh, Tile, Vertex};

mod geometry {
    use super::{v219, Mesh};
    pub struct Page {
        pub facade: bool,
        pub hiz_solid219: super::hiz219::Targets219,
        len: u32,
        pub generation: u64,
        main: u32,
    }
    impl Page {
        fn generation219(&self) -> u64 {
            self.generation
        }
        fn main_index_bytes219(&self) -> u32 {
            self.main
        }
        fn index_bytes219(&self) -> u32 {
            4
        }
        fn cuts219(&self) -> Option<()> {
            Some(())
        }
        pub fn mask(
            m: &Mesh,
            facade: bool,
            generation219: u64,
            cuts219: Option<&super::v219::Page>,
        ) -> Self {
            
        let hiz_solid219 = if let Some(page) = cuts219.as_ref().filter(|_| facade && super::hiz219::enabled()) {
            // C04 can split a long structure into smaller pieces, all
            // carrying the original water/ribbon/ground veto. Never promote
            // a locally dry piece of a wet structure. Linear ordered scan.
            let mut vetoes = page.hiz_veto219().peekable();
            let odd_short = m.vertices.len() <= 65536 && m.scenery.iter().any(|t| t.far.start % 2 != 0);
            super::hiz219::Targets219::build(generation219, m.indices.len(), odd_short, |tri| {
                let first = (tri*3) as u32;
                while vetoes.peek().is_some_and(|r| r.end <= first) { vetoes.next(); }
                if vetoes.peek().is_some_and(|r| r.contains(&first)) { return false; }
                m.indices[tri*3..tri*3+3].iter().all(|&i| m.vertices.get(i as usize).is_some_and(|v| {
                    if !super::hiz219::target(v.part, v.paint[3]) || !v.p.iter().all(|x| x.is_finite()) {
                        return false;
                    }
                    let level = sky_world::kovik::stage(v.p[0] as f64, v.p[2] as f64)
                        .unwrap_or(0.).max(0.);
                    // Preserve both exact and V1-rounded waterline vetoes.
                    v.p[1] > v219::shore(v.p[0], v.p[2]) && (v.p[1] as f64) > level + 1.
                }))
            })
        } else {
            Default::default()
        };

            Self {
                facade,
                generation: generation219,
                main: if m.vertices.len() <= 65536 { 2 } else { 4 },
                len: m.indices.len() as u32,
                hiz_solid219,
            }
        }
        
    pub(super) fn hiz_ready219(&self) -> bool {
        self.facade && self.cuts219().is_some()
            && self.hiz_solid219.widths_valid([self.main_index_bytes219(), self.index_bytes219()])
            && self.hiz_solid219.matches(self.generation219(), self.len)
    }

    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        self.hiz_solid219.query(if self.facade { self.generation219() } else { 0 },
            self.len, [self.main_index_bytes219(), self.index_bytes219()], first, count, bounds)
    }

    }
}
fn main() {
    let file = std::env::args().nth(1).unwrap();
    let page_id = match file.as_str() {
        "01.bin" => 1,
        "02.bin" => 3,
        "08.bin" => 22,
        _ => unreachable!(),
    };
    let data = std::fs::read(&file).unwrap();
    assert_eq!(&data[..8], b"KOVIK005");
    let word = |i| u32::from_le_bytes(data[i..i + 4].try_into().unwrap());
    let (n, nv, ni) = (word(8), word(12), word(16));
    assert!(nv < 1_000_000);
    let mut m = Mesh {
        vertices: Vec::new(),
        scenery: Vec::new(),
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
    for ((detail, _, _), bucket) in bins {
        let mut lo = Vec3::splat(f32::MAX);
        let mut hi = Vec3::splat(f32::MIN);
        for &i in &bucket {
            let p = Vec3::from(m.vertices[i as usize].p);
            lo = lo.min(p);
            hi = hi.max(p);
        }
        let first = m.indices.len() as u32;
        m.indices.extend(bucket);
        tiles.push(Tile {
            id: tiles.len(),
            center: (lo + hi) * 0.5,
            radius: (hi - lo).length() * 0.5 + 0.05,
            reach: [f32::INFINITY, 2500., 5000., 10000.][detail as usize],
            far: first..m.indices.len() as u32,
        });
    }
    assert_eq!(
        (m.vertices.len(), m.indices.len()),
        (nv as usize, ni as usize)
    );
    m.scenery = tiles.clone();
    let water = v219::shore;
    let short = nv <= 65536;
    assert_eq!(short, page_id == 3);
    let width = if short { 2 } else { 4 };
    if short {
        assert_eq!((nv, ni), (51762, 59772));
        let odd: Vec<_> = tiles
            .iter()
            .filter_map(|t| (t.far.start % 2 != 0).then_some(t.far.start))
            .collect();
        assert_eq!(odd, [44313, 48639]);
    }
    let upload = page_id as u64;
    let v1 = v219::Page::build(&m.vertices, &m.indices, &tiles, upload, short, water).unwrap();
    let mut logical = Vec::new();
    assert!(v1.matches(
        &tiles,
        ni,
        upload,
        width,
        [u64::from(nv) * 24, u64::from(ni) * u64::from(width)]
    ));
    assert!(!v1.matches(
        &tiles,
        ni,
        upload + 1,
        width,
        [u64::from(nv) * 24, u64::from(ni) * u64::from(width)]
    ));
    let (mut old_count, mut old_tris) = (0, 0);
    let mut page = geometry::Page::mask(&m, true, upload, Some(&v1));
    assert!(page.hiz_ready219());
    let (mut count, mut trusted, mut covered, mut tris) = (0, 0, 0, 0);
    let mut sample = None;
    let mut inherited = 0;
    assert!(v1.visit(
        page_id,
        &tiles,
        None,
        |_| true,
        |parent, r| {
            assert_eq!(r.first, covered);
            assert!(parent.contains(&r.first));
            let q = page.hiz_query219(r.first, r.count, r.bounds);
            let ids = &m.indices[r.first as usize..(r.first + r.count) as usize];
            let old = ids
                .iter()
                .all(|&i| matches!(m.vertices[i as usize].paint[3] as u8,33..=35|38..=45|60|64));
            if old {
                old_count += 1;
                old_tris += r.count / 3;
            }
            let expected = ids.iter().all(|&i| {
                let v = &m.vertices[i as usize];
                let [x, y, z] = v.p;
                !matches!(v.paint[3] as u8,24..=28|31|46|48|50..=52|65..=255)
                    && y > water(x, z)
                    && f64::from(y) > 1. + kovik::stage(x.into(), z.into()).unwrap_or(0.).max(0.)
            });
            assert_eq!(q.generation, upload);
            let veto = v1.hiz_veto219().any(|ix| ix.contains(&r.first));
            if expected && veto {
                inherited += 1;
            }
            assert_eq!(q.opaque_static, expected && !veto && !short);
            logical.push(blocks219::Run {
                ix: r.first..r.first + r.count,
                parent: r.tile,
                bounds: r.bounds,
                retain: veto || !expected,
            });
            if short {
                let input = math::Layout::new([1536, 1081])
                    .unwrap()
                    .project(&[0.; 16], &[0.; 4], q);
                assert_eq!(input, [0, 0, 0, 0, 0, 0, 0, 2]);
                let stamp = [7, 1, 1, 2];
                let row = math::Row {
                    stamp,
                    meta: [count, 0, 2, 0],
                    z: [0.; 4],
                };
                assert!(math::validate(&row, &input, stamp, count));
                let original = indirect::full(r.first, r.count);
                assert!(indirect::verify(
                    stamp, stamp, count, row.meta, row.z, false, original, original, original, 0, 0
                )
                .is_ok());
                assert!(indirect::verify_short(
                    page_id,
                    q.opaque_static,
                    row.meta,
                    row.z,
                    original,
                    original
                )
                .is_ok());
                assert!(
                    indirect::verify_short(page_id, true, row.meta, row.z, original, original)
                        .is_err()
                );
                let mut bad = original;
                bad[0] = 0;
                assert!(indirect::verify_short(
                    page_id,
                    q.opaque_static,
                    row.meta,
                    row.z,
                    original,
                    bad
                )
                .is_err());
                assert!(indirect::verify(
                    stamp, stamp, count, row.meta, row.z, false, original, original, bad, 0, 0
                )
                .is_err());
            }
            if q.opaque_static {
                trusted += 1;
                tris += r.count / 3;
                sample.get_or_insert(r);
            }
            covered += r.count;
            count += 1;
        },
    ));
    assert_eq!(covered, ni);
    if short {
        assert_eq!((count, trusted), (240, 0));
        assert_eq!(
            indirect::protected_slots(logical.iter().map(|_| (page_id, width, 4, false))).unwrap(),
            [0, count]
        );
        println!("page 3: all {count} original full-length indirect rows accepted; every target flip and zero-count mutation rejected");
    }
    println!("218 {file}: {n} faces, {} parent tiles, {count} R3 slots, old materials on R3 {old_count} slots ({old_tris} triangles), new {trusted} slots ({tris}/{} triangles), inherited_veto={inherited} bitmap {} B",tiles.len(),ni/3,if short {0} else {(ni/3).div_ceil(64)*8});
    {
        use blocks219::*;
        let parents: Vec<_> = tiles.iter().map(|t| t.far.clone()).collect();
        let content = data.iter().fold(0xcbf29ce484222325u64, |h, &b| {
            (h ^ u64::from(b)).wrapping_mul(1099511628211)
        });
        let key = Key {
            page: page_id as u32,
            generation: upload,
            content,
            vertices: nv,
            widths: [width, 4],
        };
        let table = Table::build(key, &parents, &m.indices, &logical, |i| {
            let v = m.vertices.get(i as usize)?;
            Some((
                v.p,
                math::target(v.part, v.paint[3]) && v.p[1] > water(v.p[0], v.p[2]),
            ))
        })
        .unwrap();
        archive::audit(&table, key, &tiles, &logical, ni);
        // Real geometry and index order, synthetic view and injected zero
        // counts solely for measuring the model's topology ceiling.
        let stamp = [2, 3, 4, 5];
        let samples: Vec<_> = logical
            .iter()
            .enumerate()
            .map(|(slot, r)| Sample {
                key,
                stamp,
                slot,
                global: slot,
                ix: r.ix.clone(),
                count: 0,
            })
            .collect();
        let selected = vec![true; parents.len()];
        let f = Frame {
            key,
            stamp,
            vp: [
                1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 0., 1., 0., 0., 1., 0.,
            ],
            origin: [32000., 0., -13000., 0.],
            selected: &selected,
            total: samples.len(),
            page_span: 0..samples.len(),
            protocol: blocks219::Protocol::IndexedR4,
            batches: vec![Batch {
                stamp: stamp,
                group: 0,
                first: 0,
                len: samples.len(),
                indexed: Some(1),
                ends: [1, 2],
            }],
            samples: &samples,
        };
        let all = table.monitor(&f, true).unwrap();
        assert_eq!((all.marked_blocks, all.marked_triangles), (0, 0));
        let r = table.monitor(&f, false).unwrap();
        assert_eq!(r.references, ni);
        assert_eq!(r.tested, logical.len());
        assert_eq!(r.selected_triangles, ni / 3);
        assert!(r.marked_triangles <= tris);
        println!("blocks page {page_id} synthetic view/zero samples: {} refs, {} links, {} blocks, {} cross-run, {} bytes mask, {} marked blocks, {} marked triangles",r.references,r.links,r.blocks,r.multi_run_blocks,r.mask_bytes,r.marked_blocks,r.marked_triangles);
        if short {
            assert_eq!((trusted, r.marked_triangles, r.marked_blocks), (0, 0, 0));
            return;
        }
    }
    // Replace one material with water on an eligible slot; rebuild the
    // page, do not carry its allowlist to the replacement.
    let r = sample.expect("no solid fixture slot");
    let idx = m.indices[r.first as usize] as usize;
    let old = m.vertices[idx].paint[3];
    page.generation = upload + 1;
    assert!(!page.hiz_ready219());
    assert_eq!(page.hiz_query219(r.first, r.count, r.bounds).generation, 0);
    let points = if m.indices.get(r.first as usize + 3) == Some(&(idx as u32)) {
        4
    } else {
        3
    };
    for (generation, k, admit) in [(upload + 1, 31., false), (upload + 2, old, true)] {
        for v in &mut m.vertices[idx..idx + points] {
            v.paint[3] = k;
        }
        let fresh =
            v219::Page::build(&m.vertices, &m.indices, &tiles, generation, false, water).unwrap();
        let e = geometry::Page::mask(&m, true, generation, Some(&fresh));
        let mut occurrences = 0;
        assert!(fresh.visit(
            page_id,
            &tiles,
            None,
            |_| true,
            |_, s| {
                if (s.first..s.first + s.count).contains(&r.first) {
                    let q = e.hiz_query219(s.first, s.count, s.bounds);
                    assert_eq!(q.generation, generation);
                    assert_eq!(q.opaque_static, admit);
                    occurrences += 1;
                }
            },
        ));
        assert_eq!(occurrences, 1);
    }
    println!(
        "fixture tile={} first={} count={} material={} -> 31 -> {}: admitted, kept, admitted",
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
