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
    let center = (hi + lo) * 0.5;
    let radius = (hi - lo).length() * 0.5 + 0.05;
    let mut stats = [(0, 0); 3];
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
        assert_eq!(r.len(), usize::from(selected));
        if !selected {
            continue;
        }
        let proposed = r[0].outside;
        stats[0].0 += 1;
        stats[0].1 += usize::from(proposed);
        for (k, window) in [(1, 247..277), (2, 319..349)] {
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
    println!("survey fixture {source:?} vertices={} triangles={} selected/marked all,port,dome={stats:?}",m.vertices.len(),m.indices.len()/3);
}

fn main() {
    check(lake(), Source::BaseCity, 0);
    for (i, j) in [(25, 20), (25, 21), (25, 22), (26, 20), (26, 21), (26, 22)] {
        let id = j * SIDE + i;
        let m = fine(id);
        if m.cut > 0 {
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
