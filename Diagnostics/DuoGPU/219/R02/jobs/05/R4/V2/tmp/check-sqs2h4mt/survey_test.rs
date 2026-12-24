//! Position-only, local CPU fixture. No draw capture, real residency or claims
//! about which tiles ran on any device. The source blocks are cut from 221c.
#![allow(dead_code)]
use glam::{Mat4, Quat, Vec3, Vec4};
#[path = "batches219.rs"]
mod batch;
use batch::*;
#[derive(Clone, Copy)]
pub struct Pose {
    p: Vec3,
    v: Vec3,
    q: Quat,
    bank: f32,
    yaw: f32,
    pitch: f32,
}
include!("flight.rs");

const SPAN: f32 = 24576.;
const SIDE: usize = 48;
const NODES: usize = SIDE * 64 + 1;
#[derive(Default)]
struct Vertex {
    p: [f32; 3],
    n: [f32; 3],
    paint: [f32; 4],
    part: f32,
}
#[derive(Default)]
struct Mesh {
    vertices: Vec<Vertex>,
    indices: Vec<u32>,
    cut: u32,
}
fn terrain_vertex(_: (), x: f32, z: f32) -> Vertex {
    // sample_post uses the exact lattice node before any full grid exists.
    Vertex {
        p: [x, sky_world::relief::coast_post(x, z), z],
        ..Default::default()
    }
}
fn fine(id: usize) -> Mesh {
    let bake = ();
    let mut m = Mesh::default();
    include!("fine.inc");
    m
}
// Translate the original global lattice indices to the same tile's
// local 65x65 nodes. Preserve every triangle and its winding, including
// cascade diagonals and edge midpoints. This is not a captured upload.
fn ridge(id: usize, terrain: &Mesh) -> Mesh {
    let (i, j) = (id % SIDE, id / SIDE);
    let x = i as f32 * 1024. - SPAN;
    let z = j as f32 * 1024. - SPAN;
    let mut m = Mesh::default();
    include!("ridge.inc");
    let offset = (j * 64 * NODES + i * 64) as u32;
    for k in &mut m.indices {
        let index = (*k - offset) as usize;
        let (row, col) = (index / NODES, index % NODES);
        assert!(row <= 64 && col <= 64);
        *k = (row * 65 + col) as u32;
    }
    for v in &terrain.vertices[..65 * 65] {
        m.vertices.push(Vertex {
            p: v.p,
            ..Default::default()
        });
    }
    m
}
fn lake() -> Mesh {
    let mut m = Mesh::default();
    include!("lake.inc");
    m
}
fn check(m: Mesh, source: Source, id: usize) {
    let fine = matches!(source, Source::Fine { .. });
    let stride = if fine { 44 } else { 28 };
    let mut raw = vec![0u8; stride * m.vertices.len()];
    let mut lo = Vec3::splat(f32::INFINITY);
    let mut hi = Vec3::splat(f32::NEG_INFINITY);
    for (v, d) in m.vertices.iter().zip(raw.chunks_exact_mut(stride)) {
        lo = lo.min(v.p.into());
        hi = hi.max(v.p.into());
        for i in 0..3 {
            d[i * 4..i * 4 + 4].copy_from_slice(&v.p[i].to_le_bytes());
        }
        if fine {
            d[40..].copy_from_slice(&v.part.to_le_bytes());
        } else {
            d[15] = v.part as u8;
        }
    }
    let short = m.vertices.len() <= 65536;
    let bytes: Vec<u8> = if short {
        m.indices
            .iter()
            .flat_map(|&i| u16::try_from(i).unwrap().to_le_bytes())
            .collect()
    } else {
        m.indices.iter().flat_map(|i| i.to_le_bytes()).collect()
    };
    let parents = [0..m.indices.len() as u32];
    let key = Key {
        world: 1,
        upload: (id + 1) as u64,
        source,
        width: if short { 2 } else { 4 },
    };
    let u = Upload {
        key,
        vertices: &raw,
        indices: &bytes,
        parents: &parents,
    };
    let t = Table::build(u).unwrap();
    let (center, radius) = if source == Source::BaseCity {
        ((hi + lo) * 0.5, (hi - lo).length() * 0.5 + 0.05)
    } else {
        // Use the same original ridge sphere for both LOD scenarios.
        let (low, high) = m.vertices[..65 * 65]
            .iter()
            .fold((5000f32, -300f32), |(l, h), v| {
                (l.min(v.p[1]), h.max(v.p[1]))
            });
        assert!(high >= -9.);
        (
            Vec3::new(lo.x + 512., (high + low) * 0.5, lo.z + 512.),
            790. + (high - low) * 0.5,
        )
    };
    if source == Source::BaseCity {
        // Force two independent positive/negative controls: Nora's
        // coarse gate alone can exclude the entire distant lake.
        let (_, vp) = camera(
            Pose {
                yaw: 0.,
                pitch: 0.,
                ..at(0.)
            },
            2853. / 2007.,
        );
        for dx in [0., 15000.] {
            let eye = center + Vec3::new(dx, 0., 9000.);
            let r = t
                .observe(
                    u,
                    Frame {
                        world: 1,
                        serial: 1,
                        selection_serial: 1,
                        matrix_serial: 1,
                        original_main: true,
                        library: 2,
                        period: 0,
                        vp: vp.to_cols_array(),
                        origin: eye.extend(0.).to_array(),
                        selected: &[true],
                        draws: &parents,
                    },
                )
                .unwrap();
            assert_eq!(r[0].outside, dx != 0.);
            if dx != 0. {
                for &k in &m.indices {
                    let c = vp * (Vec3::from(m.vertices[k as usize].p) - eye).extend(1.);
                    assert!(c.w > c.z && c.x < -c.w);
                }
            }
        }
        println!("lake forced centered and lateral views OK");
    }
    let mut stats = [(0, 0); 4];
    for serial in 1..=690 {
        let p = at((serial as f32 - 61.) / 30.);
        let (_, vp) = camera(p, 2853. / 2007.);
        let selected = planes(vp)
            .iter()
            .all(|a| a.dot((center - p.p).extend(1.)) >= -radius);
        let f = Frame {
            world: 1,
            serial,
            selection_serial: serial,
            matrix_serial: serial,
            original_main: true,
            library: 2,
            period: 0,
            vp: vp.to_cols_array(),
            origin: p.p.extend(0.).to_array(),
            selected: &[selected],
            draws: if selected { &parents } else { &[] },
        };
        let r = t.observe(u, f).unwrap();
        for (period, library) in [(1, 3), (0, 1), (1, 1)] {
            assert_eq!(
                r,
                t.observe(
                    u,
                    Frame {
                        period,
                        library,
                        ..f
                    }
                )
                .unwrap()
            );
        }
        assert_eq!(r.len(), usize::from(selected));
        if !selected {
            continue;
        }
        let proposed = r[0].outside;
        stats[0].0 += 1;
        stats[0].1 += usize::from(proposed);
        for (k, window) in [(1, 247..277), (2, 319..349), (3, 550..580)] {
            if window.contains(&serial) {
                stats[k].0 += 1;
                stats[k].1 += usize::from(proposed);
            }
        }
        if proposed {
            // Independent f32 transform for every original index of a mark.
            let mut sides = 15u8;
            for &i in &m.indices {
                let v = vp * (Vec3::from(m.vertices[i as usize].p) - p.p).extend(1.);
                assert!(v.w > v.z && v.z > 0.);
                sides &= u8::from(v.x < -v.w)
                    | u8::from(v.x > v.w) << 1
                    | u8::from(v.y < -v.w) << 2
                    | u8::from(v.y > v.w) << 3;
            }
            assert_ne!(sides, 0);
        }
    }
    println!("survey fixture {source:?} id={id} vertices={} triangles={} selected/marked all,port,dome,east={stats:?}",m.vertices.len(),m.indices.len()/3);
}

fn main() {
    check(lake(), Source::BaseCity, 0);
    for (i, j) in [
        (25, 20),
        (25, 21),
        (25, 22),
        (26, 20),
        (26, 21),
        (26, 22),
        (27, 18),
        (27, 19),
    ] {
        let id = j * SIDE + i;
        let m = fine(id);
        if m.cut > 0 {
            check(ridge(id, &m), Source::RidgeTiles, id);
            let cut = m.cut;
            check(
                m,
                Source::Fine {
                    tile: id as u32,
                    cut,
                },
                id,
            );
        }
    }
}
