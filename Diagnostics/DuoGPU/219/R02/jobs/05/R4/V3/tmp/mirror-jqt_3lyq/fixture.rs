// CPU comparison of 218 inputs and archived 220 rows. No device or renderer.
#![allow(dead_code)]
use glam::{Mat4, Quat, Vec3, Vec4};
use std::{
    io::{Read, Write},
    ops::Range,
};
mod mirror_parent; mod mirror_crop; mod v3 { pub mod audit; pub mod v1; } use v3::audit;
mod world {
    pub const SPAN:f32=sky_world::HALF_EXTENT as f32;
    pub const NODES:usize=sky_world::relief::NODES;
    pub mod survey {
        use super::{Tile,Mesh,Vertex,Range};
fn static_dry(v: &Vertex) -> bool {
    v.p[1] > 1.0
        && matches!(
            v.part,
            0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.
        )
}

/// Store a flag per source range. Terrain and scenery can have the same
/// first index, so the first index alone is not a safe identifier.
pub(crate) struct MirrorFlags {
    pub(crate) tiles: Box<[bool]>,
    pub(crate) scenery: Box<[bool]>,
}
impl MirrorFlags {
    pub(crate) fn new(m: &Mesh, facade: bool) -> Self {
        // Check source positions before packing. Moving models, lamps and
        // ray-only exclusions keep the original clip. A one-metre margin
        // avoids roundoff where interpolated positions meet sea level.
        let classify = |t: &Tile| {
            // Preserve early-depth behaviour for distance-limited coplanar
            // details on mixed pages. These can flicker in moving mirrors.
            (facade || !m.tiles.is_empty() || t.reach == f32::INFINITY)
                && !t.far.is_empty()
                && m.indices[t.far.start as usize..t.far.end as usize]
                    .iter()
                    .all(|&i| static_dry(&m.vertices[i as usize]))
        };
        Self {
            tiles: m.tiles.iter().map(classify).collect(),
            scenery: m.scenery.iter().map(classify).collect(),
        }
    }
}

/// Coalesce only adjacent ranges with the same clip state. Changing their
/// order changes which fragment wins an equal depth test.
pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (tile, &dry) in tiles.iter().zip(flags) {
        if tile.far.is_empty() || !visible(tile) {
            continue;
        }
        if let Some((mode, ix)) = &mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end = tile.far.end;
                continue;
            }
        }
        if let Some((prev, ix)) = pending.replace((dry, tile.far.clone())) {
            draw(prev, ix);
        }
    }
    if let Some((mode, ix)) = pending {
        draw(mode, ix);
    }
}

}

    use super::*;
    pub struct Tile {
        pub center: Vec3,
        pub radius: f32,
        pub reach: f32,
        pub id: usize,
        pub far: Range<u32>,
    }
    pub struct Vertex {
        pub p: [f32; 3],
        pub part: f32,
        pub paint: [f32; 4],
    }
    #[derive(Default)]
    pub struct Mesh { pub tiles:Vec<Tile>,
        pub vertices: Vec<Vertex>,
        pub indices: Vec<u32>,
        pub scenery: Vec<Tile>,
    }
    impl Mesh {
            pub fn cluster(&mut self, first: usize) {
        // Group complete city instances by projected size. Restore the
        // facade tag before the GPU sees it. Roads never use a short range.
        let mut bins = std::collections::HashMap::with_capacity(520);
        let tag = |part: f32| {
            if (3.51..=3.53).contains(&part) {
                ((part - 3.5) * 100.).round() as usize
            } else {
                0
            }
        };
        for tri in self.indices.split_off(first).chunks_exact(3) {
            let v = &self.vertices[tri[0] as usize];
            let key = (
                tag(v.part),
                (v.p[0] / 448.).floor() as i32,
                (v.p[2] / 448.).floor() as i32,
            );
            bins.entry(key)
                .or_insert_with(Vec::new)
                .extend_from_slice(tri);
        }
        let mut bins: Vec<_> = bins.into_iter().collect();
        bins.sort_unstable_by_key(|(key, _)| *key);
        for ((detail, _, _), indices) in bins {
            let start = self.indices.len();
            self.indices.extend(indices);
            self.sector(start, None, 0.);
            self.scenery.last_mut().unwrap().reach = [f32::INFINITY, 2500., 5000., 10000.][detail];
        }
        for v in &mut self.vertices {
            if tag(v.part) > 0 {
                v.part = 3.5;
            }
        }
    }
    pub fn sector(&mut self, start: usize, pivot: Option<Vec3>, padding: f32) {
        if self.indices.len() == start {
            return;
        }
        let mut lo = Vec3::splat(f32::MAX);
        let mut hi = Vec3::splat(f32::MIN);
        let mut extent = 0f32;
        for i in &self.indices[start..] {
            let p = Vec3::from(self.vertices[*i as usize].p);
            lo = lo.min(p);
            hi = hi.max(p);
            extent = extent.max(p.length_squared());
        }
        let (center, radius) = if let Some(hub) = pivot {
            (hub, extent.sqrt())
        } else {
            ((lo + hi) * 0.5, (hi - lo).length() * 0.5)
        };
        self.scenery.push(Tile {
            center,
            radius: radius + padding + 0.05,
            reach: f32::INFINITY,
            id: self.scenery.len(),
            far: start as u32..self.indices.len() as u32,
        });
    }

    }
}
use world::{Mesh, Tile, Vertex};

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

use audit::{Parent, Proof, Run, Snapshot};
use mirror_parent::{visit, Covered, Epoch, Key, Page, Upload, View};
#[derive(Clone, Copy)]
struct Uniforms {
    vp: [f32; 16],
    inv: [f32; 16],
    eye: [f32; 4],
    origin: [f32; 4],
}
impl Uniforms {
        pub fn mirror(&self) -> Self {
        let y = self.origin[1];
        let reflect =
            Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let vp = Mat4::from_cols_array(&self.vp) * reflect;
        let mut rev = *self;
        rev.vp = vp.to_cols_array();
        rev.inv = vp.inverse().to_cols_array();
        rev.eye[1] = -2. * y - self.eye[1];
        rev.origin[3] = 1.;
        rev
    }
}
struct District {
    upload: Upload,
    page: Page,
    tiles: Vec<Tile>,
    flags: Box<[bool]>,
}
fn build(mut m: Mesh, page: usize) -> District {
    m.cluster(0);
    let flags = world::survey::MirrorFlags::new(&m, true).scenery;
    let width = if m.vertices.len() <= 65536 { 2 } else { 4 };
    // CPU object identities only. No Metal resources.
    let upload = Upload {
        page,
        generation: page as u64,
        vertices: 2 * page,
        indices: 2 * page + 1,
        vertex_bytes: m.vertices.len() as u64 * 24,
        index_bytes: m.indices.len() as u64 * width as u64,
        width,
    };
    let table = Page::build(upload, &m.vertices, &m.indices, &m.scenery, &flags).unwrap();
    assert!(Page::build(
        Upload {
            generation: 0,
            ..upload
        },
        &m.vertices,
        &m.indices,
        &m.scenery,
        &flags
    )
    .is_none());
    District {
        upload,
        tiles: m.scenery,
        flags,
        page: table,
    }
}
fn replay(city: &[District]) {
    mirror_parent::adversarial();
    assert_eq!(city.len(), 22);
    let n = city.iter().map(|p| p.tiles.len()).sum::<usize>();
    let dry = city
        .iter()
        .flat_map(|p| p.flags.iter())
        .filter(|&&f| f)
        .count();
    assert_eq!((n, dry), (455, 432));
    let cover = mirror_crop::Cover::new(sky_world::relief::grid());
    let size = mirror_size([1536, 1081]);
    let mut rects = Vec::new();
    let mut report = std::fs::File::create_new("mirror.csv").unwrap();
    writeln!(report,"serial,window,rects,selected_parents,original_runs,triangles,kept_runs,proposed_parents,proposed_draws,proposed_tris,covered_parents,side_parents").unwrap();
    let mut active = 0;
    for (window, first) in [("port", 247), ("dome", 319)] {
        let mut sums = [0usize; 8];
        for serial in first..first + 30 {
            let s = at((serial as f32 - 61.) / 30.);
            let (eye, vp) = camera(s, 2853. / 2007.);
            let absolute = s.p + eye;
            let rev = Uniforms {
                vp: vp.to_cols_array(),
                inv: [0.; 16],
                origin: s.p.extend(0.).to_array(),
                eye: eye.extend(0.).to_array(),
            }
            .mirror();
            let sides = planes(Mat4::from_cols_array(&rev.vp));
            let cutoff = f32::INFINITY;
                    let visible = |sides: &[Vec4; 4], tile: &Tile| {
            let c = tile.center - s.p;
            (c - eye).length_squared() <= (cutoff + tile.radius).powi(2)
                && sides
                    .iter()
                    .all(|side| side.dot(c.extend(1.)) >= -tile.radius)
        };
        let range = |tile: &Tile, ratio: f32| {
            tile.center.distance_squared(absolute) <= (tile.reach * ratio + tile.radius).powi(2)
        };

            let _rows = cover.mask(vp, eye, absolute, false, false, size, cutoff, &mut rects);
            let epoch = Epoch {
                serial,
                scene: 1,
                terrain: 1,
                water: 1,
                light: 1,
                material: 1,
            };
            let context = || Covered {
                epoch,
                cover_inputs: [1, 1],
                rev: rev.vp,
                origin: rev.origin,
                local_eye: eye,
                size,
                cutoff,
                encoded: &rects,
                all_groups: true,
                mask_enabled: true,
            };
            let (original_stamp, view) = v3::v1::snapshot(context()).unwrap();
            let mut ledger = v3::v1::Ledger::default();
            assert!(View::new(Covered {
                origin: s.p.extend(0.).to_array(),
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                all_groups: false,
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                cover_inputs: [1, 2],
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                mask_enabled: false,
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                encoded: &[],
                ..context()
            })
            .is_none());
            assert!(View::new(Covered {
                rev: [f32::NAN; 16],
                ..context()
            })
            .is_none());
            let (mut parents, mut original, mut skips, mut kept) =
                (Vec::new(), Vec::new(), Vec::new(), Vec::new());
            let mut covered = 0;
            for d in city {
                let key = d.upload;
                let run = |dry, ix| Run {
                    page: key.page,
                    upload: key.generation,
                    dry,
                    ix,
                };
                let selected = |t: &Tile| visible(&sides, t) && range(t, 0.18);
                let parent = |tile: usize| Parent {
                    tile,
                    draw: run(d.flags[tile], d.tiles[tile].far.clone()),
                };
                parents.extend(
                    d.tiles
                        .iter()
                        .enumerate()
                        .filter(|(_, t)| selected(t))
                        .map(|(i, _)| parent(i)),
                );
                let mut a = Vec::new();
                world::survey::mirror_runs(&d.tiles, &d.flags, selected, |dry, ix| {
                    a.push(run(dry, ix))
                });
                for k in [Key::default(), Key::Observe, Key::WholeRuns] {
                    let mut calls = Vec::new();
                    visit(&d.page, key, &d.tiles, &d.flags, &view, epoch, k, |draw| {
                        if k != Key::WholeRuns {
                            assert!(draw.submit);
                        }
                        if k == Key::Full {
                            assert!(!draw.proposal);
                        }
                        if key.page == 3 {
                            assert!(!draw.proposal);
                        }
                        calls.push(run(draw.dry, draw.ix.clone()));
                        if k == Key::Observe {
                            ledger
                                .observe(key, &d.tiles, &d.flags, draw.clone())
                                .unwrap();
                        }
                        if k == Key::Observe && draw.proposal {
                            covered += draw.covered;
                            skips.extend(draw.parents.map(parent));
                        }
                        if k == Key::WholeRuns && draw.submit {
                            kept.push(run(draw.dry, draw.ix));
                        }
                    })
                    .unwrap();
                    assert_eq!(a, calls, "range, order or mode drift");
                }
                original.extend(a);
                let bad = |u, epoch, flags: &[bool]| {
                    assert!(visit(
                        &d.page,
                        u,
                        &d.tiles,
                        flags,
                        &view,
                        epoch,
                        Key::WholeRuns,
                        |_| panic!("emitted stale draw")
                    )
                    .is_err());
                };
                bad(Upload { vertices: 0, ..key }, epoch, &d.flags);
                bad(
                    Upload {
                        generation: 0,
                        ..key
                    },
                    epoch,
                    &d.flags,
                );
                bad(
                    key,
                    Epoch {
                        serial: serial + 1,
                        ..epoch
                    },
                    &d.flags,
                );
                bad(
                    key,
                    Epoch {
                        material: 2,
                        ..epoch
                    },
                    &d.flags,
                );
                let mut flags = d.flags.clone();
                flags[0] = !flags[0];
                bad(key, epoch, &flags);
            }
            let triangles = |runs: &[Run]| runs.iter().map(|r| r.ix.len() / 3).sum::<usize>();
            let total = triangles(&original);
            let cut = total - triangles(&kept);
            let groups = original.len() - kept.len();
            assert_eq!(
                cut,
                skips.iter().map(|p| p.draw.ix.len() / 3).sum::<usize>()
            );
            writeln!(
                report,
                "{serial},{window},{},{},{},{total},{},{},{groups},{cut},{covered},{}",
                rects.len(),
                parents.len(),
                original.len(),
                kept.len(),
                skips.len(),
                skips.len() - covered
            )
            .unwrap();
            for (x, count) in sums.iter_mut().zip([
                original.len(),
                total,
                kept.len(),
                groups,
                skips.len(),
                cut,
                covered,
                skips.len() - covered,
            ]) {
                *x += count;
            }
            if !skips.is_empty() {
                active += 1;
                let stamp = Snapshot {
                    serial,
                    content: 1,
                    material: 1,
                    lighting: 1,
                    cover_generation: 1,
                    water: 1,
                    eye: eye.to_array().map(f32::to_bits),
                    cutoff: cutoff.to_bits(),
                    size,
                    reflected_vp: rev.vp.map(f32::to_bits),
                    origin: rev.origin.map(f32::to_bits),
                    rects: rects.iter().map(|r| r.map(f32::to_bits)).collect(),
                    mask_active: true,
                };
                // V3 order/coverage preflight only. No synthetic sample or image proof.
                assert_eq!(stamp, original_stamp);
                ledger
                    .join(&original, &kept, stamp.clone(), &original_stamp)
                    .unwrap();
                Proof::new(stamp, parents, &original, &skips, &kept).unwrap();
            } else {
                assert_eq!(kept, original);
            }
        }
        println!("{window} 30 poses A_draws={} A_tris={} kept_draws={} proposed_draws={} proposed_parents={} proposed_tris={} covered={} sides={}",
        sums[0],sums[1],sums[2],sums[3],sums[4],sums[5],sums[6],sums[7]);
    }
    println!("mirror static compact 455 parents / 432 dry, same order, stale input rejection on 60 poses, {active} frames with proposed whole runs accepted by V3 CPU plan checker");
}
fn main() {
    let mut city = Vec::new();
    let mut stream = std::io::stdin().lock();
    let mut page = 0;
    for _ in 1..=8 {
        let mut header = [0u8; 8];
        stream.read_exact(&mut header).unwrap();
        let mut raw = vec![0; u64::from_le_bytes(header) as usize];
        stream.read_exact(&mut raw).unwrap();
        assert_eq!(&raw[..8], b"KOVIK005");
        let read = |i: usize| u32::from_le_bytes(raw[i..i + 4].try_into().unwrap());
        let mut ptr = 20;
        let mut m = Mesh::default();
        let mut counts = (0, 0);
        for _ in 0..read(8) {
            if m.vertices.len() >= 1_000_000 {
                page += 1;
                city.push(build(std::mem::take(&mut m), page));
            }
            let (n, level, k) = (raw[ptr], raw[ptr + 1], raw[ptr + 2]);
            assert!((3..=4).contains(&n) && level <= 3 && k <= 127);
            let i = m.vertices.len() as u32;
            ptr += 6;
            for _ in 0..n {
                let p = [0, 4, 8].map(|j| f32::from_bits(read(ptr + j)));
                ptr += 12;
                m.vertices.push(Vertex {
                    p,
                    part: [3.5, 3.51, 3.52, 3.53][level as usize],
                    paint: [0., 0., 0., k as f32],
                });
            }
            if (24..=27).contains(&k) {
                ptr += 12;
            }
            m.indices.extend([i, i + 1, i + 2]);
            if n == 4 {
                m.indices.extend([i, i + 2, i + 3]);
            }
            counts.0 += n as u32;
            counts.1 += 3 * (n as u32 - 2);
        }
        assert_eq!(counts, (read(12), read(16)));
        page += 1;
        city.push(build(m, page));
    }
    replay(&city);
}
