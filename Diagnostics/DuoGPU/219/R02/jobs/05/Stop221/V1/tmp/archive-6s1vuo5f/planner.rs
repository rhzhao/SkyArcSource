// Host CPU only. Read the archived 221c planner and original subset() unchanged.
// A VO row can describe a proposed interval. It cannot certify the output image.
#![allow(dead_code, unused_variables)]
use glam::{Mat4, Quat, Vec3, Vec4};
use std::{
    cell::RefCell,
    fs::File,
    io::{BufRead, BufReader, BufWriter, Write},
    ops::Range,
};
mod route;
mod v219;
mod world {
    use super::*;
    use bytemuck::Pod;
    use flate2::read::ZlibDecoder;
    use std::io::Read;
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
        pub n: [f32; 3],
    }
    #[derive(Default)]
    pub struct Mesh {
        pub scenery: Vec<Tile>,
        pub indices: Vec<u32>,
        pub vertices: Vec<Vertex>,
        pub casters: Range<u32>,
    }
    include!("cluster.rs");
    include!("pack.rs");
    pub fn decode(data: &[u8], mut emit: impl FnMut(Mesh)) {
        append_city(&mut Mesh::default(), false, data, Some(&mut emit))
    }
}
use route::Pose;
use world::Tile;
include!("camera.rs");

struct Geometry;
type Encoder = RefCell<Vec<Range<u32>>>;
impl Geometry {
    fn draw(&self, e: &Encoder, r: Range<u32>) {
        if !r.is_empty() {
            e.borrow_mut().push(r)
        }
    }
}
include!("select.rs");
struct District {
    tiles: Vec<Tile>,
    table: v219::Page,
    width: u32,
    len: u32,
}
fn build(m: world::Mesh, page: usize) -> District {
    let short = m.vertices.len() <= 65536;
    let width = if short { 2 } else { 4 };
    let len = m.indices.len() as u32;
    let table = v219::Page::build(
        &m.vertices,
        &m.indices,
        &m.scenery,
        page as u64,
        short,
        v219::shore,
    )
    .unwrap();
    assert!(table.matches(
        &m.scenery,
        len,
        page as u64,
        width,
        [m.vertices.len() as u64 * 24, len as u64 * width as u64]
    ));
    for mode in [v219::Mode::Observe, v219::Mode::Cull] {
        let witness = if mode == v219::Mode::Observe {
            4
        } else {
            width
        };
        assert!(v219::layout(
            page,
            m.scenery.len(),
            len,
            width,
            witness,
            mode
        ));
    }
    District {
        tiles: m.scenery,
        table,
        width,
        len,
    }
}
struct Account {
    file: BufReader<File>,
    raw: String,
}
impl Account {
    fn open(name: &str) -> Self {
        let mut file = BufReader::new(File::open(name).unwrap());
        let mut raw = String::new();
        file.read_line(&mut raw).unwrap();
        assert_eq!(
            raw.trim_end(),
            "serial,slot,page,tile,parent,end,first,count,plane,samples,generation"
        );
        Self { file, raw }
    }
    fn take(&mut self, expected: [u64; 9]) -> (u32, u32, bool) {
        self.raw.clear();
        assert!(self.file.read_line(&mut self.raw).unwrap() > 0);
        let mut row = self
            .raw
            .trim_end()
            .split(',')
            .map(|s| s.parse::<u64>().unwrap());
        let raw: [u64; 9] = std::array::from_fn(|_| row.next().unwrap());
        assert_eq!(raw, expected, "{}", self.raw);
        let hits = row.next().unwrap();
        assert!(hits <= 1536 * 1081 * (expected[7] / 3));
        if expected[8] != 0 {
            assert_eq!(hits, 0);
            assert_ne!(expected[2], 3)
        }
        assert_eq!(row.next(), Some(expected[2])); // These archives use generation = page.
        assert!(row.next().is_none());
        (raw[6] as u32, raw[7] as u32, raw[8] != 0)
    }
}

#[derive(Default)]
struct Span {
    tiles: Vec<(usize, Range<u32>)>,
    first_slot: usize,
    slots: usize,
    proposals: usize,
    kept: Option<Range<u32>>,
    next: u32,
}
impl Span {
    fn record(
        &mut self,
        tile: usize,
        parent: Range<u32>,
        slot: usize,
        first: u32,
        n: u32,
        omit: bool,
    ) {
        if self.slots == 0 {
            self.first_slot = slot;
            self.next = parent.start;
        }
        if self.tiles.last().map(|x| x.0) != Some(tile) {
            if let Some((i, r)) = self.tiles.last() {
                assert_eq!((*i + 1, r.end), (tile, parent.start));
            }
            assert_eq!(first, parent.start);
            self.tiles.push((tile, parent.clone()));
        }
        assert_eq!(self.tiles.last().unwrap().1, parent);
        assert_eq!(self.next, first);
        assert!(n > 0 && first % 3 == 0 && n % 3 == 0 && first + n <= parent.end);
        self.next += n;
        self.slots += 1;
        if omit {
            self.proposals += 1;
        } else if let Some(r) = self.kept.as_mut() {
            assert_eq!(r.end, first, "interior cut");
            r.end += n;
        } else {
            self.kept = Some(first..first + n);
        }
    }
    fn output(&self, src: &Range<u32>, prefix: &str, out: &mut impl Write) {
        let (start_tile, a) = self.tiles.first().unwrap();
        let (last_tile, b) = self.tiles.last().unwrap();
        assert_eq!(a.start..b.end, *src);
        assert_eq!(self.next, src.end);
        let mut whole = 0;
        let mut whole_ix = 0;
        let (mut partial_head, mut partial_tail) = (0, 0);
        let mut short = 0;
        let mut double = 0;
        for (_, t) in &self.tiles {
            if let Some(k) = &self.kept {
                let l = t.start.max(k.start);
                let r = t.end.min(k.end);
                if l < r {
                    partial_head += l - t.start;
                    partial_tail += t.end - r;
                    short += usize::from(l != t.start || r != t.end);
                    double += usize::from(l != t.start && r != t.end);
                    continue;
                }
            }
            whole += 1;
            whole_ix += t.end - t.start;
        }
        let (l, r) = self.kept.as_ref().map_or((0, 0), |k| (k.start, k.end));
        assert_eq!(
            src.end - src.start - (r - l),
            whole_ix + partial_head + partial_tail
        );
        let bounds = self
            .tiles
            .iter()
            .map(|(_, t)| t.end.to_string())
            .collect::<Vec<_>>()
            .join("|");
        writeln!(out,"{prefix},{start_tile},{last_tile},{},{},{},{},{},{l},{r},{whole},{whole_ix},{partial_head},{partial_tail},{short},{double},{bounds}",self.first_slot,self.slots,self.proposals,src.start,src.end).unwrap();
    }
}
fn main() {
    let argv: Vec<_> = std::env::args().skip(1).collect();
    assert_eq!(argv.len(), 10);
    let mut books = [Account::open(&argv[0]), Account::open(&argv[1])];
    let mut city = Vec::new();
    for path in &argv[2..] {
        world::decode(&std::fs::read(path).unwrap(), |m| {
            city.push(build(m, city.len() + 1))
        });
    }
    assert_eq!(city.len(), 22);
    let mut ranges = BufWriter::new(File::create_new("ranges.csv").unwrap());
    writeln!(ranges,"basis,serial,page,width,draw,tile0,tile1,first_slot,slots,proposals,a_first,a_end,keep_first,keep_end,whole_parents,whole_ix,partial_head_ix,partial_tail_ix,partial_parents,both_parents,parent_ends").unwrap();
    let mut pages = BufWriter::new(File::create_new("pages.csv").unwrap());
    writeln!(pages,"basis,serial,page,parents,indices,main_width,selected,draws,planned,batches,candidates,tris,candidate_tris").unwrap();
    let mut edges = v219::Edges::new(true);
    for (basis, n) in [("fixed_model", 14usize), ("vo_model", 690)] {
        for serial in 1..=n {
            let aspect = 2853. / 2007.;
            let (s, (eye, vp)) = if basis == "fixed_model" {
                let leg = serial - 1;
                let p = route::at(leg, route::LEGS[leg].photo);
                (p, p.camera(aspect))
            } else {
                let p = at((serial as f32 - 61.) / 30.);
                (p, camera(p, aspect))
            };
            let absolute = s.p + eye;
            let clip = planes(vp);
            let cutoff = f32::INFINITY;
            let selected = include!("gates.rs");
            let view = v219::View::new(&vp.to_cols_array(), &s.p.extend(0.).to_array()).unwrap();
            edges.begin().unwrap();
            let mut total = v219::Counts::default();
            let mut slot = 0;
            let mut kept_by_page = Vec::new();
            for (i, d) in city.iter().enumerate() {
                let page = i + 1;
                let encoder = Encoder::default();
                subset(&Geometry, &encoder, &d.tiles, selected);
                let original = encoder.into_inner();
                let counts = edges
                    .plan(page, &d.table, &d.tiles, &view, selected)
                    .unwrap();
                total.add(counts).unwrap();
                let mut parts: Vec<Span> = (0..original.len()).map(|_| Span::default()).collect();
                let mut j = 0;
                assert!(d
                    .table
                    .visit(page, &d.tiles, Some(&view), selected, |parent, r| {
                        let mut item = (r.first, r.count, r.plane != 0);
                        if basis == "vo_model" {
                            let summary = [
                                serial as u64,
                                slot as u64,
                                page as u64,
                                r.tile as u64,
                                parent.start as u64,
                                parent.end as u64,
                                r.first as u64,
                                r.count as u64,
                                r.plane as u64,
                            ];
                            for book in &mut books {
                                item = book.take(summary)
                            }
                        }
                        if item.0 >= original[j].end {
                            j += 1
                        }
                        assert!(parent.start >= original[j].start && parent.end <= original[j].end);
                        parts[j].record(r.tile, parent, slot, item.0, item.1, item.2);
                        slot += 1;
                    }));
                let kept: Vec<_> = parts.iter().filter_map(|p| p.kept.clone()).collect();
                if page == 3 {
                    assert_eq!(original, kept)
                }
                let selected_count = parts.iter().map(|p| p.tiles.len()).sum::<usize>();
                let sum_a = original.iter().map(|ix| ix.len() as u64).sum::<u64>();
                let sum_k = kept.iter().map(|ix| ix.len() as u64).sum::<u64>();
                assert_eq!(counts.selected * 3, sum_a);
                assert_eq!(counts.triangles * 3, sum_a - sum_k);
                assert_eq!(
                    counts.rejected as usize,
                    parts.iter().map(|p| p.proposals).sum::<usize>()
                );
                writeln!(
                    pages,
                    "{basis},{serial},{page},{},{},{},{selected_count},{},{},{},{},{},{}",
                    d.tiles.len(),
                    d.len,
                    d.width,
                    original.len(),
                    kept.len(),
                    counts.batches,
                    counts.rejected,
                    counts.selected,
                    counts.triangles
                )
                .unwrap();
                for (k, (src, part)) in original.iter().zip(&parts).enumerate() {
                    part.output(
                        src,
                        &format!("{basis},{serial},{page},{},{}", d.width, k + 1),
                        &mut ranges,
                    );
                }
                kept_by_page.push(kept);
            }
            assert_eq!(slot, total.batches as usize);
            assert!(edges.complete(&total));
            assert!(edges.pages().eq(kept_by_page.iter().map(Vec::as_slice)));
        }
    }
    for mut book in books {
        assert!(book.file.fill_buf().unwrap().is_empty());
    }
    pages.flush().unwrap();
    ranges.flush().unwrap();
}
