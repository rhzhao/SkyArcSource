// CPU forensic replay of immutable 218 packet data. No raster backend or device.
// The capture neighbourhood probe is an approximation, never a pixel oracle.
#![allow(dead_code)]
use glam::{Mat4, Quat, Vec2, Vec3, Vec4};
use std::{
    io::{Read, Write},
    ops::Range,
};
#[path = "r1.rs"]
mod r1;
mod v3_core;
#[path = "v219.rs"]
mod va;
mod world {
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
    pub struct Mesh {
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

struct Sample {
    p: Pose,
    eye: Vec3,
    vp: Mat4,
    planes: [Vec4; 4],
    view: va::View,
    audit: va::Frame,
    split: va::Frame,
    v3: v3_core::Summary,
    old_runs: u32,
    fallback_draws: u32,
    odd_starts: u32,
    old_tris: u64,
    parents: u32,
    original: u32,
    new_runs: u32,
    new_tris: u64,
    edge_tris: u64,
    edge_runs: u32,
}
impl Sample {
    fn new(k: usize) -> Self {
        let p = at((k as f32 - 60.) / 30.);
        let (eye, vp) = camera(p, 2853. / 2007.);
        let view = va::View::new(&vp.to_cols_array(), &p.p.extend(0.).to_array()).unwrap();
        let mut split = va::Frame::default();
        let mut v3 = v3_core::Summary::default();
        v3.page(0, 0, 4, std::iter::empty()).unwrap();
        split.check(0, 4, 0, &[], |_| false, None);
        let mut audit = va::Frame::default();
        audit.check(0, 4, 0, &[], |_| false, None); // the base survey is outside the compact stream
        Self {
            p,
            eye,
            vp,
            planes: planes(vp),
            view,
            audit,
            split,
            v3,
            old_runs: 0,
            fallback_draws: 0,
            odd_starts: 0,
            old_tris: 0,
            parents: 0,
            original: 0,
            new_runs: 0,
            new_tris: 0,
            edge_tris: 0,
            edge_runs: 0,
        }
    }
    fn picked(&self, t: &Tile) -> bool {
        let c = t.center - self.p.p;
        // Clear-weather Nora. The distance gate is infinite at visibility 0.
        self.planes.iter().all(|s| s.dot(c.extend(1.)) >= -t.radius)
            && t.center.distance_squared(self.p.p + self.eye) <= (t.reach + t.radius).powi(2)
    }
}

#[derive(Default, Clone)]
struct Hit {
    inv_w: f32,
    page: usize,
    tile: usize,
    ix: usize,
    mat: u8,
    base: Range<u32>,
    old: Range<u32>,
    p: [Vec3; 3],
    screen: [Vec2; 3],
    inv: Vec3,
}
fn bary(point: Vec2, [a, b, c]: [Vec2; 3]) -> Vec3 {
    let det = (b - a).perp_dot(c - a);
    let y = (point - a).perp_dot(c - a) / det;
    let z = (b - a).perp_dot(point - a) / det;
    Vec3::new(1. - y - z, y, z)
}
impl Hit {
    fn interpolate(&self, point: Vec2, alt: bool) -> (Vec3, f32) {
        let w = bary(point, self.screen) * self.inv;
        let [a, b, c] = self.p;
        let k = self.mat as f32;
        if alt {
            let w = w / ((w.z + w.y) + w.x);
            (c + (a - c) * w.x + (b - c) * w.y, k)
        } else {
            let sum = (w.x + w.y) + w.z;
            (
                ((a * w.x + b * w.y) + c * w.z) / sum,
                ((k * w.x + k * w.y) + k * w.z) / sum,
            )
        }
    }
    fn derivative(&self, p: Vec2, alt: bool) -> (Vec3, f32, f32) {
        let sample = |x: Vec2| self.interpolate(x, alt).0;
        let x = (p.x.floor() as i32 & !1) as f32 + 0.5;
        let y = (p.y.floor() as i32 & !1) as f32 + 0.5;
        let dx = sample(Vec2::new(x + 1., p.y)) - sample(Vec2::new(x, p.y));
        let dy = sample(Vec2::new(p.x, y + 1.)) - sample(Vec2::new(p.x, y));
        let mut normal = dy.cross(dx).normalize_or_zero();
        let (v, mat) = self.interpolate(p, alt);
        if normal.dot(-v) < 0. {
            normal = -normal;
        }
        (normal, (dx.abs() + dy.abs()).length().max(0.01), mat)
    }
}

struct Pixel {
    shot: usize,
    x: u32,
    y: u32,
    internal: Vec2,
    hits: Vec<Hit>,
}
impl Pixel {
    fn new(shot: usize, x: u32, y: u32) -> Self {
        let internal = ((Vec2::new(x as f32, y as f32) + Vec2::splat(0.5))
            * Vec2::new(1536. / 2853., 1081. / 2007.))
        .floor()
            + Vec2::splat(0.5);
        Self {
            shot,
            x,
            y,
            internal,
            hits: vec![Hit::default(); 25],
        }
    }
    fn sample(&self, id: usize) -> Vec2 {
        self.internal + Vec2::new((id % 5) as f32 - 2., (id / 5) as f32 - 2.)
    }
    fn scan(&mut self, m: &Mesh, page: usize, s: &Sample, old: Option<&r1::Page>) {
        let parent = |t: &Tile| s.picked(t);
        let mut origins = Vec::<Range<u32>>::new();
        for t in m.scenery.iter().filter(|t| parent(t)) {
            if let Some(p) = origins.last_mut().filter(|p| p.end == t.far.start) {
                p.end = t.far.end;
            } else {
                origins.push(t.far.clone());
            }
        }
        let mut legacy = Vec::new();
        if let Some(old) = old {
            old.visit(page, &m.scenery, None, parent, |_, r| {
                legacy.push(r.first..r.first + r.count)
            });
        } else {
            legacy = origins.clone();
        }
        let lo = self.internal - Vec2::splat(2.);
        let hi = self.internal + Vec2::splat(2.);
        for (tile, t) in m.scenery.iter().enumerate().filter(|(_, t)| parent(t)) {
            for ix in (t.far.start as usize..t.far.end as usize).step_by(3) {
                let vs = [0, 1, 2].map(|j| &m.vertices[m.indices[ix + j] as usize]);
                let pos = vs.map(|v| Vec3::from(v.p) - s.p.p);
                let q = pos.map(|p| s.vp * p.extend(1.));
                if q.iter().any(|p| p.w <= 0.55) {
                    continue;
                }
                let screen =
                    q.map(|a| Vec2::new(768. * (1. + a.x / a.w), 540.5 * (1. - a.y / a.w)));
                let min = screen[0].min(screen[1]).min(screen[2]);
                let max = screen[0].max(screen[1]).max(screen[2]);
                if min.cmpgt(hi).any() || max.cmplt(lo).any() {
                    continue;
                }
                let inv = Vec3::from(q.map(|p| p.w.recip()));
                for id in 0..25 {
                    let p = self.sample(id);
                    if min.cmpgt(p).any() || max.cmplt(p).any() {
                        continue;
                    }
                    let weights = bary(p, screen);
                    if !weights.is_finite() || weights.min_element() < 0. {
                        continue;
                    }
                    let inv_w = weights.dot(inv);
                    if inv_w < self.hits[id].inv_w {
                        continue;
                    }
                    self.hits[id] = Hit {
                        inv_w,
                        page,
                        tile,
                        ix,
                        mat: vs[0].paint[3] as u8,
                        base: origins
                            .iter()
                            .find(|r| r.contains(&(ix as u32)))
                            .unwrap()
                            .clone(),
                        old: legacy
                            .iter()
                            .find(|r| r.contains(&(ix as u32)))
                            .unwrap()
                            .clone(),
                        p: pos.map(|p| p - s.eye),
                        screen,
                        inv,
                    };
                }
            }
        }
    }
    fn write(&self, out: &mut std::fs::File) {
        let mut hits = 0;
        for (id, h) in self.hits.iter().enumerate() {
            if h.page == 0 {
                continue;
            }
            hits += 1;
            let p = self.sample(id);
            let (n1, f1, k1) = h.derivative(p, false);
            let (n2, f2, k2) = h.derivative(p, true);
            // Hold the incoming direction fixed to isolate the normal contribution.
            let incoming = h.interpolate(p, true).0.normalize();
            let reflected = |n: Vec3| incoming - 2. * incoming.dot(n) * n;
            let delta = (reflected(n1) - reflected(n2)).length();
            writeln!(
                out,
                "{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
                self.shot,
                self.x,
                self.y,
                id,
                p.x,
                p.y,
                h.page,
                h.tile,
                h.ix,
                h.mat,
                h.base.start,
                h.base.end,
                h.old.start,
                h.old.end,
                1. / h.inv_w,
                (n1 - n2).length(),
                f1,
                f2,
                k1,
                k2,
                k1.round(),
                k2.round(),
                u8::from(!(54..=60).contains(&h.mat)),
                delta
            )
            .unwrap();
        }
        println!(
            "peak shot={} output=({},{}), internal={:?} compact-only hits={hits}/25",
            self.shot, self.x, self.y, self.internal
        );
    }
}

fn page_check(mut m: Mesh, page: usize, samples: &mut [Sample], pixels: &mut [Pixel]) {
    m.cluster(0);
    let old = r1::Page::build(&m.vertices, &m.indices, &m.scenery);
    let short = m.vertices.len() <= 65536;
    assert_eq!(old.is_none(), page == 3);
    let table = va::Page::build(
        &m.vertices,
        &m.indices,
        &m.scenery,
        page as u64,
        short,
        |x, z| {
            sky_world::kovik::stage(x.into(), z.into())
                .unwrap_or(0.)
                .max(0.) as f32
                + 1.
        },
    )
    .unwrap();
    let mut cursor = 0;
    let mut runs = 0;
    table.visit(
        page,
        &m.scenery,
        None,
        |_| true,
        |parent, r| {
            assert_eq!(cursor, r.first);
            assert_eq!(parent, m.scenery[r.tile].far);
            assert_eq!(r.plane, 0);
            let mut low = Vec3::splat(f32::INFINITY);
            let mut high = Vec3::splat(-f32::INFINITY);
            for &i in &m.indices[cursor as usize..(cursor + r.count) as usize] {
                let v = &m.vertices[i as usize];
                let p = Vec3::from(v.p);
                low = low.min(p);
                high = high.max(p);
            }
            assert_eq!(r.bounds, [low.x, low.y, low.z, high.x, high.y, high.z]);
            cursor += r.count;
            runs += 1;
        },
    );
    assert_eq!(cursor as usize, m.indices.len());
    println!(
        "page {page:02}: vertices={} indices={} parents={} logical={} width={} witness_width=4",
        m.vertices.len(),
        m.indices.len(),
        m.scenery.len(),
        runs,
        if short { 2 } else { 4 }
    );
    for s in samples.iter_mut() {
        let chosen: Vec<bool> = m.scenery.iter().map(|t| s.picked(t)).collect();
        let picked = |t: &Tile| chosen[t.id];
        let mut last = None;
        for t in m.scenery.iter().filter(|t| picked(t)) {
            s.parents += 1;
            s.original += u32::from(last != Some(t.far.start));
            last = Some(t.far.end);
        }
        let mut legacy: Vec<Range<u32>> = Vec::new();
        if let Some(old) = old.as_ref() {
            old.visit(page, &m.scenery, None, picked, |_, r| {
                if let Some(last) = legacy.last_mut().filter(|a| a.end == r.first) {
                    last.end = r.first + r.count;
                } else {
                    legacy.push(r.first..r.first + r.count);
                }
                s.old_runs += 1;
                s.old_tris += u64::from(r.count / 3);
            });
        }
        let entries = m
            .scenery
            .iter()
            .enumerate()
            .filter(|(_, t)| picked(t))
            .map(|(i, t)| (i, t.far.clone(), t.reach.to_bits()));
        let original =
            s.v3.page(page, page as u64, if short { 2 } else { 4 }, entries)
                .unwrap();
        if old.is_some() {
            assert_eq!(legacy, original, "R1 range disagreement");
        } else {
            s.fallback_draws += original.len() as u32;
        }
        if short {
            s.odd_starts += original.iter().filter(|r| r.start % 2 != 0).count() as u32;
        }
        let vs = table.submit(
            page,
            &m.scenery,
            va::Mode::Split,
            &s.view,
            picked,
            &mut s.split,
            |_| panic!("unexpected VS physical draw"),
        );
        let c = table.submit(
            page,
            &m.scenery,
            va::Mode::Observe,
            &s.view,
            picked,
            &mut s.audit,
            |_| panic!("unexpected VO draw"),
        );
        assert_eq!(
            (vs.batches, vs.selected, vs.rejected, vs.triangles),
            (c.batches, c.selected, 0, 0)
        );
        s.new_runs += c.batches;
        s.new_tris += c.selected;
        s.edge_tris += c.triangles;
        s.edge_runs += c.rejected;
    }
    for point in pixels {
        point.scan(&m, page, &samples[point.shot - 1], old.as_ref());
    }
}
fn main() {
    let mut samples: Vec<_> = (0..690).map(Sample::new).collect();
    let mut pixels = vec![
        Pixel::new(211, 699, 784),
        Pixel::new(325, 1847, 665),
        Pixel::new(490, 2083, 608),
        Pixel::new(565, 608, 756),
        Pixel::new(211, 1499, 444),
        Pixel::new(325, 1113, 509),
        Pixel::new(490, 1797, 551),
    ];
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
                page_check(std::mem::take(&mut m), page, &mut samples, &mut pixels);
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
        page_check(m, page, &mut samples, &mut pixels);
    }
    assert_eq!(page, 22);
    println!("R1 merged ranges match selected A, physical compact calls incl fallback={} odd A starts={}",
        samples.iter().map(|s|s.old_runs+s.fallback_draws).sum::<u32>(),
        samples.iter().map(|s|s.odd_starts).sum::<u32>());
    let mut csv = std::fs::File::create_new("trace.csv").unwrap();
    writeln!(
        csv,
        "serial,r1_runs,r1_tris,parents,draw_A,logical,tris,edge_runs,edge_tris"
    )
    .unwrap();
    let mut cross = std::fs::File::create_new("cpu_v3_summary.csv").unwrap();
    writeln!(
        cross,
        "serial,pages,parents,draws,uploads,parent_hash,a_hash"
    )
    .unwrap();
    for (i, s) in samples.iter().enumerate() {
        assert!(s.audit.finish(
            va::Mode::Observe,
            s.new_runs,
            s.edge_runs,
            s.new_tris,
            s.edge_tris
        ));
        let a = &s.v3;
        assert_eq!(
            (a.pages, a.parents, a.draws),
            (23, s.parents as usize, s.original as usize)
        );
        writeln!(
            cross,
            "{},{},{},{},{:016x},{:016x},{:016x}",
            i + 1,
            a.pages,
            a.parents,
            a.draws,
            a.uploads,
            a.parent_hash,
            a.a_hash
        )
        .unwrap();
        writeln!(
            csv,
            "{},{},{},{},{},{},{},{},{}",
            i + 1,
            s.old_runs,
            s.old_tris,
            s.parents,
            s.original,
            s.new_runs,
            s.new_tris,
            s.edge_runs,
            s.edge_tris
        )
        .unwrap();
    }
    let mut hits = std::fs::File::create_new("peak.csv").unwrap();
    writeln!(hits,"serial,out_x,out_y,cell,x,y,page,tile,first,material,a_start,a_end,r1_start,r1_end,distance_z,dnormal,fp_1,fp_2,k1,k2,rint1,rint2,uses_dnormal,dray").unwrap();
    for p in pixels {
        p.write(&mut hits);
    }
}
