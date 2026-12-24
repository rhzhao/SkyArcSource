// CPU comparison of 218 inputs and archived 220 rows. No device or renderer.
#![allow(dead_code)]
use glam::{Mat4, Quat, Vec3, Vec4};
use std::{
    io::{Read, Write},
    ops::Range,
};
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

struct District {
    tiles: Vec<Tile>,
    table: va::Page,
    width: u32,
    sources: std::collections::HashMap<u32, u32>,
}
fn build(mut m: Mesh, page: usize) -> District {
    m.cluster(0);
    let short = m.vertices.len() <= 65536;
    let width = if short { 2 } else { 4 };
    let n = m.indices.len() as u32;
    let table = va::Page::build(
        &m.vertices,
        &m.indices,
        &m.scenery,
        page as u64,
        short,
        va::shore,
    )
    .unwrap();
    assert!(table.matches(
        &m.scenery,
        n,
        page as u64,
        width,
        [
            m.vertices.len() as u64 * 24,
            u64::from(n) * u64::from(width)
        ]
    ));
    for mode in [va::Mode::Split, va::Mode::Observe, va::Mode::Cull] {
        let witness = if mode == va::Mode::Observe { 4 } else { width };
        assert!(va::layout(page, m.scenery.len(), n, width, witness, mode));
        assert!(!va::layout(
            page,
            m.scenery.len(),
            n - 3,
            width,
            witness,
            mode
        ));
        assert!(!va::layout(
            page,
            m.scenery.len(),
            n,
            width,
            6 - witness,
            mode
        ));
        assert!(!va::layout(
            page,
            m.scenery.len(),
            n,
            6 - width,
            witness,
            mode
        ));
    }
    let mut sources = std::collections::HashMap::new();
    let mut seen = vec![false; m.vertices.len()];
    let mut cursor = 0;
    let mut runs = 0;
    assert!(table.visit(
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
            let mut vertices = 0;
            for &i in &m.indices[cursor as usize..(cursor + r.count) as usize] {
                if !std::mem::replace(&mut seen[i as usize], true) {
                    vertices += 1;
                }
                let p = Vec3::from(m.vertices[i as usize].p);
                low = low.min(p);
                high = high.max(p);
            }
            assert_eq!(r.bounds, [low.x, low.y, low.z, high.x, high.y, high.z]);
            assert!(sources.insert(cursor, vertices).is_none());
            cursor += r.count;
            runs += 1;
        }
    ));
    assert_eq!(cursor, n);
    assert!(seen.iter().all(|v| *v));
    println!(
        "page={page} vertices={} indices={n} parents={} logical={runs} width={width}",
        m.vertices.len(),
        m.scenery.len()
    );
    District {
        tiles: m.scenery,
        table,
        width,
        sources,
    }
}

struct Rows {
    input: std::io::BufReader<std::fs::File>,
    line: String,
    rows: u32,
    candidates: u32,
}
impl Rows {
    fn open(name: &str) -> Self {
        use std::io::BufRead;
        let mut input =
            std::io::BufReader::new(std::fs::File::open(std::env::var_os(name).unwrap()).unwrap());
        let mut line = String::new();
        input.read_line(&mut line).unwrap();
        assert_eq!(
            line.trim_end(),
            "serial,slot,page,tile,parent,end,first,count,plane,samples,generation"
        );
        Self {
            input,
            line,
            rows: 0,
            candidates: 0,
        }
    }
    fn compare(&mut self, expected: [u64; 9]) {
        use std::io::BufRead;
        self.line.clear();
        assert!(self.input.read_line(&mut self.line).unwrap() > 0);
        let mut items = self
            .line
            .trim_end()
            .split(',')
            .map(|s| s.parse::<u64>().unwrap());
        for x in expected {
            assert_eq!(items.next(), Some(x), "{}", self.line);
        }
        let samples = items.next().unwrap();
        if expected[8] != 0 {
            assert_eq!(samples, 0);
            assert_ne!(expected[2], 3);
            self.candidates += 1;
        }
        assert_eq!(items.next(), Some(expected[2]));
        assert_eq!(items.next(), None);
        self.rows += 1;
    }
    fn finish(mut self) {
        use std::io::BufRead;
        assert_eq!(self.input.read_line(&mut self.line).unwrap(), 0);
        assert_eq!((self.rows, self.candidates), (4947864, 302665));
    }
}

fn replay(city: &[District]) {
    use va::{Counts, Mode};
    assert_eq!(va::FROZEN, v3_core::FROZEN);
    assert_eq!(city.len(), 22);
    let mut archives = [Rows::open("DAY"), Rows::open("DUSK")];
    let mut edges = va::Edges::new(true);
    let mut page_impact = [[0u64; 9]; 22];
    let mut boundaries = std::io::BufWriter::new(std::fs::File::create_new("changed.csv").unwrap());
    writeln!(
        boundaries,
        "serial,page,draw,original_first,original_end,v_first,v_end,kind"
    )
    .unwrap();
    let mut csv = std::fs::File::create_new("trace.csv").unwrap();
    let mut cross = std::fs::File::create_new("cpu_v3_summary.csv").unwrap();
    writeln!(csv,"serial,parents,draw_A,logical,tris,edge_runs,edge_tris,draw_V,whole,prefix,suffix,both,unaligned,source_vertices,omitted_source_vertices,omitted_index_bytes").unwrap();
    writeln!(
        cross,
        "serial,pages,parents,draws,uploads,parent_hash,a_hash"
    )
    .unwrap();
    let mut csv_v1 = std::fs::File::create_new("cpu-v1.csv").unwrap();
    for k in 0..690 {
        let serial = k + 1;
        let p = at((k as f32 - 60.) / 30.);
        let (eye, vp) = camera(p, 2853. / 2007.);
        let view = va::View::new(&vp.to_cols_array(), &p.p.extend(0.).to_array()).unwrap();
        let clip = planes(vp);
        let picked = |t: &Tile| {
            let c = t.center - p.p;
            clip.iter().all(|s| s.dot(c.extend(1.)) >= -t.radius)
                && t.center.distance_squared(p.p + eye) <= (t.reach + t.radius).powi(2)
        };
        let mut vs = va::Frame::default();
        let mut vo = va::Frame::default();
        let mut summary = v3_core::Summary::default();
        // Non-compact survey is outside this fixture. It is never culled.
        vs.check(0, 4, 0, &[], |_| false, None).unwrap();
        vo.check(0, 4, 0, &[], |_| false, None).unwrap();
        summary.page(0, 0, 4, std::iter::empty()).unwrap();
        edges.begin().unwrap();
        let mut counts = Counts::default();
        let mut slot = 0u64;
        let (mut source, mut omitted, mut bytes) = (0u64, 0u64, 0u64);
        let mut original = Vec::new();
        let mut truth = Vec::new();
        for (j, d) in city.iter().enumerate() {
            let page = j + 1;
            let entries = d
                .tiles
                .iter()
                .enumerate()
                .filter(|(_, t)| picked(t))
                .map(|(i, t)| (i, t.far.clone(), t.reach.to_bits()));
            let base = summary.page(page, page as u64, d.width, entries).unwrap();
            let split = d
                .table
                .audit(page, &d.tiles, Mode::Split, &view, picked, &mut vs)
                .unwrap();
            let observe = d
                .table
                .audit(page, &d.tiles, Mode::Observe, &view, picked, &mut vo)
                .unwrap();
            let mut visits = 0usize;
            let candidate = edges
                .plan(page, &d.table, &d.tiles, &view, |t| {
                    visits += 1;
                    picked(t)
                })
                .unwrap();
            assert_eq!(visits, d.tiles.len());
            assert_eq!(
                split,
                Counts {
                    rejected: 0,
                    triangles: 0,
                    ..observe
                }
            );
            assert_eq!(observe, candidate);
            counts.add(observe).unwrap();
            let tally = &mut page_impact[j];
            tally[0] += base.len() as u64;
            tally[2] += u64::from(candidate.batches);
            tally[3] += u64::from(candidate.rejected);
            tally[4] += candidate.selected;
            tally[5] += candidate.triangles;
            tally[8] += candidate.triangles * 3 * u64::from(d.width);
            bytes += candidate.triangles * 3 * u64::from(d.width);
            let mut kept: Vec<Range<u32>> = vec![];
            assert!(d
                .table
                .visit(page, &d.tiles, Some(&view), picked, |parent, r| {
                    let expected = [
                        serial,
                        slot,
                        page as u64,
                        r.tile as u64,
                        parent.start as u64,
                        parent.end as u64,
                        r.first as u64,
                        r.count as u64,
                        r.plane as u64,
                    ];
                    for a in &mut archives {
                        a.compare(expected);
                    }
                    let vertices = u64::from(d.sources[&r.first]);
                    source += vertices;
                    tally[6] += vertices;
                    if r.plane != 0 {
                        omitted += vertices;
                        tally[7] += vertices;
                    }
                    slot += 1;
                    if r.plane == 0 {
                        match kept.last_mut() {
                            Some(prev) if prev.end == r.first => prev.end += r.count,
                            _ => kept.push(r.first..r.first + r.count),
                        }
                    }
                }));
            original.push(base);
            truth.push(kept);
        }
        assert!(edges.complete(&counts));
        assert!(vs.valid(&Counts {
            rejected: 0,
            triangles: 0,
            ..counts
        }));
        assert!(vo.valid(&counts));
        assert_eq!(slot, u64::from(counts.batches));
        assert_eq!(slot == 0, serial >= 652);
        let (mut whole, mut prefix, mut suffix, mut both, mut odd, mut calls) = (0, 0, 0, 0, 0, 0);
        assert_eq!(edges.pages().count(), 22);
        for (j, sub) in edges.pages().enumerate() {
            assert_eq!(sub, truth[j]);
            let mut out = sub.iter().peekable();
            page_impact[j][1] += sub.len() as u64;
            for (idx, a) in original[j].iter().enumerate() {
                let page = j + 1;
                if j == 2 && a.start % 2 != 0 {
                    odd += 1;
                }
                let Some(ix) = out.next_if(|r| r.start < a.end) else {
                    writeln!(
                        boundaries,
                        "{serial},{page},{idx},{},{},,,whole",
                        a.start, a.end
                    )
                    .unwrap();
                    whole += 1;
                    continue;
                };
                assert!(ix.start >= a.start && ix.end <= a.end && !ix.is_empty());
                assert_eq!((ix.start % 3, ix.end % 3), (0, 0));
                if j == 2 {
                    assert_eq!(ix, a);
                }
                calls += 1;
                if ix != a {
                    let kind = if ix.start == a.start {
                        "suffix"
                    } else if ix.end == a.end {
                        "prefix"
                    } else {
                        "both"
                    };
                    writeln!(
                        boundaries,
                        "{serial},{page},{idx},{},{},{},{},{kind}",
                        a.start, a.end, ix.start, ix.end
                    )
                    .unwrap();
                }
                match (ix.start != a.start, ix.end != a.end) {
                    (true, false) => prefix += 1,
                    (false, true) => suffix += 1,
                    (true, true) => both += 1,
                    _ => {}
                }
            }
            assert_eq!(out.next(), None);
        }
        assert_eq!(calls + whole, summary.draws);
        va::offline_row(
            &mut csv_v1,
            serial as usize,
            va::Receipt::new(vo, counts, Mode::Observe),
        );
        writeln!(
            cross,
            "{serial},{},{},{},{:016x},{:016x},{:016x}",
            summary.pages,
            summary.parents,
            summary.draws,
            summary.uploads,
            summary.parent_hash,
            summary.a_hash
        )
        .unwrap();
        writeln!(
            csv,
            "{serial},{},{},{slot},{},{},{},{calls},{whole},{prefix},{suffix},{both},{odd},{source},{omitted},{bytes}",
            summary.parents, summary.draws, counts.selected, counts.rejected, counts.triangles
        )
        .unwrap();
    }
    let mut impact = std::fs::File::create_new("by-page.csv").unwrap();
    writeln!(impact,"page,parents,indices,width,segments,draw_A,draw_V,logical,proposals,triangles,omit_triangles,source_vertices,omit_vertices,omit_index_bytes").unwrap();
    for (j, values) in page_impact.iter().enumerate() {
        let p = &city[j];
        write!(
            impact,
            "{},{},{},{},{}",
            j + 1,
            p.tiles.len(),
            va::FROZEN[j].1,
            p.width,
            p.sources.len()
        )
        .unwrap();
        for x in values {
            write!(impact, ",{}", x).unwrap();
        }
        writeln!(impact).unwrap();
    }
    for archive in archives {
        archive.finish();
    }
    println!("Both 220 captures: 4,947,864 exact slot matches per period, 302,665 zero-winning proposals, every V range matches coalesced VO retained slots.");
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
