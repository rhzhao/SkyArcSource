//! SKY261_C6_LOD. First-corner attributes for the clusters of B1, main view
//! only. One file: the index assembly, its proof, the shader and the pipelines.
//!
//! A face of the city has one normal, material and colour. With `flat` they
//! come from the first corner, so the other two may read any vertex at their
//! place. `assemble` lets them, inside one cluster and only among the vertices
//! that this cluster reads already. Therefore nothing else changes: clusters,
//! spheres, errors and with them every level; the order of the triangles; the
//! vertex buffer; the original stream of shadow, mirror and fallback; the
//! capacity. No cluster gets wider numbers, so B1's budget holds.
//!
//! WARM   An occupied pane that A3T may own (material 37, u > 0.103) keeps its
//!        three numbers, and nobody borrows them: A3T's mask is by number.
//! ROAD   u and v run along the face: all three corners keep their own bytes.
//! FACE   Everything else. One corner is bound to its own bytes.
//! A triangle that is none of these, or an A3T this file does not know: the
//! whole batch stays as B1 made it and is drawn with B1's pipeline.
use super::{Data, Draw, Frame, Scene};
use wgpu as w;

/// Written by `apply.py --fixed MODE`. A release build has no other switch.
const FIXED: Option<&str> = None;
const NONE: u32 = u32::MAX;
const PLACES: usize = 1024;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(in crate::gpu) enum Mode {
    /// The first corner as B1 has it.
    First,
    /// The triangle starts at the corner that serves most neighbours. Same
    /// corners, same winding.
    Turn,
}
impl Mode {
    fn parse(s: &str) -> Option<Self> {
        match s {
            "first" => Some(Self::First),
            "turn" => Some(Self::Turn),
            _ => None,
        }
    }
}
fn wanted() -> Option<Result<Mode, String>> {
    let name = FIXED.map(str::to_string);
    // The same six words for off as everywhere in C. The assessment program can
    // also switch a fixed tree off, for both sides of a comparison.
    #[cfg(test)]
    let name = std::env::var("SKY261_C6_LOD").ok().or(name);
    let name = name?;
    if ["", "0", "off", "base", "false", "none"].contains(&name.trim().to_ascii_lowercase().as_str()) {
        return None;
    }
    Some(Mode::parse(&name).ok_or(format!("unknown mode {name}")))
}

pub(in crate::gpu) type V = [u32; 6];
fn vertex(v: &[u8], i: u32) -> Option<V> {
    let b = v.get(i as usize * 24..i as usize * 24 + 24)?;
    Some(std::array::from_fn(|k| u32::from_le_bytes([b[4 * k], b[4 * k + 1], b[4 * k + 2], b[4 * k + 3]])))
}
fn material(v: &V) -> i8 {
    (v[3] >> 24) as i8
}
/// The very words of `a3t_owner_vs`.
fn warm(v: &V) -> bool {
    material(v) == 37 && f32::from_bits(v[4]) > 0.103
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(in crate::gpu) enum Kind {
    Warm,
    Road,
    Face,
}
/// Which rule holds for a triangle. An error: it cannot be drawn flat.
pub(in crate::gpu) fn kind(c: [&V; 3]) -> Result<Kind, &'static str> {
    if c.iter().any(|v| warm(v)) {
        if !c.iter().all(|v| warm(v)) { return Err("a pane with a corner of another kind"); }
        // Its numbers stay, but the shader reads its first corner as well.
        return if c.iter().all(|v| v[3..] == c[0][3..]) { Ok(Kind::Warm) } else { Err("a pane whose attributes are not constant") };
    }
    if (24..=27).contains(&material(c[0])) {
        let same = c.iter().all(|v| v[3] == c[0][3] && v[5] >> 16 == c[0][5] >> 16);
        return if same { Ok(Kind::Road) } else { Err("a road with several normals, materials or widths") };
    }
    if c.iter().all(|v| v[3..] == c[0][3..]) { Ok(Kind::Face) } else { Err("a face whose attributes are not constant") }
}

/// Sums over clusters: what the vertex stage can be asked for.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(in crate::gpu) struct Report {
    pub triangles: usize,
    pub warm: usize,
    pub roads: usize,
    pub turned: usize,
    pub vertices: [usize; 2],
}

/// One vertex of the cluster at hand.
#[derive(Clone, Copy)]
struct Local {
    id: u32,
    data: V,
    place: u16,
    /// The next one at the same place.
    next: u16,
    bound: bool,
    came: u32,
    used: bool,
}
const END: u16 = u16::MAX;
/// Tables for one cluster after another. One `Work` per thread.
pub(in crate::gpu) struct Work {
    /// The number of the next cluster. An entry of another one counts as empty.
    serial: u32,
    /// Hash table of numbers: cluster, number, local vertex. An index stream of
    /// one cluster fits, whatever the size of the batch.
    ids: Vec<(u32, u32, u16)>,
    /// Hash table of places: cluster, first local vertex.
    table: Vec<(u32, u16)>,
    local: Vec<Local>,
    corners: Vec<u16>,
    kinds: Vec<Kind>,
    votes: Vec<u16>,
}
impl Work {
    pub(in crate::gpu) fn new() -> Self {
        Self { serial: 0, ids: vec![(NONE, 0, 0); PLACES], table: vec![(NONE, 0); PLACES], local: vec![], corners: vec![], kinds: vec![], votes: vec![] }
    }
    /// One cluster: `old` are its corners, `new` gets the assembled ones, proven.
    /// `v` is only read. The numbers in `new` are some of those in `old`, so a
    /// caller that wants to drop vertices can renumber afterwards. On an error
    /// `new` and `report` are worth nothing.
    pub(in crate::gpu) fn run(&mut self, v: &[u8], old: &[u32], new: &mut [u32], mode: Mode, report: &mut Report) -> Result<(), &'static str> {
        // 128 triangles are what the tables and `turn` have room for.
        if old.len() % 3 != 0 || !(3..=384).contains(&old.len()) || new.len() != old.len() {
            return Err("not the corners of one cluster");
        }
        if self.serial == NONE { *self = Self::new(); }
        let n = self.serial;
        self.serial += 1;
        self.read(n, v, old)?;
        self.assemble(new, mode, report);
        prove(v, old, new)
    }
    /// Reads cluster `n` into the tables.
    fn read(&mut self, n: u32, v: &[u8], ix: &[u32]) -> Result<(), &'static str> {
        self.local.clear();
        self.corners.clear();
        self.kinds.clear();
        for &i in ix {
            let mut slot = i.wrapping_mul(0x9e37_79b1) as usize >> 22;
            while self.ids[slot].0 == n && self.ids[slot].1 != i {
                slot = (slot + 1) % PLACES;
            }
            if self.ids[slot].0 != n {
                self.ids[slot] = (n, i, self.local.len() as u16);
                let data = vertex(v, i).ok_or("an index outside the batch")?;
                let mut at = data[..3].iter().fold(0u32, |h, &x| (h.rotate_left(5) ^ x).wrapping_mul(0x9e37_79b1)) as usize >> 22;
                let me = self.local.len() as u16;
                // At most 384 of 1024 places are taken.
                let (place, next) = loop {
                    let (owner, head) = self.table[at];
                    if owner != n {
                        self.table[at] = (n, me);
                        break (at as u16, END);
                    }
                    if self.local[head as usize].data[..3] == data[..3] {
                        self.table[at].1 = me;
                        break (at as u16, head);
                    }
                    at = (at + 1) % PLACES;
                };
                self.local.push(Local { id: i, data, place, next, bound: false, came: 0, used: false });
            }
            self.corners.push(self.ids[slot].2);
        }
        for t in self.corners.chunks_exact(3) {
            self.kinds.push(kind([0, 1, 2].map(|k| &self.local[t[k] as usize].data))?);
        }
        Ok(())
    }
    /// All local vertices at the place of `l`.
    fn around(&self, l: u16) -> impl Iterator<Item = u16> + '_ {
        let mut at = self.table[self.local[l as usize].place as usize].1;
        std::iter::from_fn(move || {
            let me = (at != END).then_some(at)?;
            at = self.local[me as usize].next;
            Some(me)
        })
    }
    fn assemble(&mut self, ix: &mut [u32], mode: Mode, report: &mut Report) {
        let mut turn = [0u8; 128];
        // Equal bytes get one number first. Panes keep theirs.
        for (t, k) in self.kinds.iter().enumerate() {
            report.warm += usize::from(*k == Kind::Warm);
            report.roads += usize::from(*k == Kind::Road);
            if *k != Kind::Warm {
                for c in &mut self.corners[3 * t..3 * t + 3] {
                    let me = &self.local[*c as usize];
                    let mut at = self.table[me.place as usize].1;
                    while at != END {
                        let o = &self.local[at as usize];
                        if o.data == me.data { *c = (*c).min(at); }
                        at = o.next;
                    }
                }
            }
        }
        // 1. Which vertices have to be there for their own bytes?
        for (t, k) in self.kinds.iter().enumerate() {
            if *k != Kind::Face || mode == Mode::First {
                let n = if *k == Kind::Face { 1 } else { 3 };
                self.corners[3 * t..3 * t + n].iter().for_each(|&c| self.local[c as usize].bound = true);
            }
        }
        if mode == Mode::Turn {
            self.votes.clear();
            self.votes.resize(self.local.len(), 0);
            let faces: Vec<_> = (0..self.kinds.len()).filter(|&t| self.kinds[t] == Kind::Face).collect();
            for &t in &faces {
                self.corners[3 * t..3 * t + 3].iter().for_each(|&c| self.votes[c as usize] += 1);
            }
            for &t in &faces {
                let c = [0, 1, 2].map(|k| self.corners[3 * t + k]);
                let k = (0..3).find(|&k| self.local[c[k] as usize].bound).unwrap_or_else(|| {
                    // Most neighbours; then a place that needs a vertex anyway;
                    // then B1's own first corner.
                    let worth = |k: usize| (self.votes[c[k] as usize], !self.around(c[k]).any(|o| self.local[o as usize].bound), 3 - k);
                    (0..3).max_by_key(|&k| worth(k)).unwrap()
                });
                self.local[c[k] as usize].bound = true;
                turn[t] = k as u8;
                report.turned += usize::from(k > 0);
            }
        }
        // 2. The other corners: a bound vertex at their place, best one that is
        // still at hand, or else one for all of them.
        let mut clock = 16u32;
        for (t, k) in self.kinds.iter().enumerate() {
            let c = [0, 1, 2].map(|j| self.corners[3 * t + (turn[t] as usize + j) % 3]);
            for (j, &own) in c.iter().enumerate() {
                let mut pick = own;
                if *k == Kind::Face && j > 0 {
                    let mut best = None;
                    let mut at = self.table[self.local[own as usize].place as usize].1;
                    while at != END {
                        let o = &self.local[at as usize];
                        if (o.bound || o.used) && !warm(&o.data) {
                            let hot = o.used && clock - o.came < 16;
                            let worth = (hot, o.bound && !o.used, o.came, std::cmp::Reverse(at));
                            if best.is_none_or(|(b, _)| worth > b) { best = Some((worth, at)); }
                        }
                        at = o.next;
                    }
                    pick = best.map_or(own, |b| b.1);
                }
                let l = &mut self.local[pick as usize];
                if !l.used || clock - l.came >= 16 {
                    clock += 1;
                    l.came = clock;
                }
                l.used = true;
                ix[3 * t + j] = l.id;
            }
        }
        report.triangles += self.kinds.len();
        report.vertices[0] += self.local.len();
        report.vertices[1] += self.local.iter().filter(|l| l.used).count();
    }
}

/// Is every corner of `new` allowed to stand where one of `old` stood? Asked of
/// the finished numbers, with nothing from `Work`.
pub(in crate::gpu) fn prove(v: &[u8], old: &[u32], new: &[u32]) -> Result<(), &'static str> {
    let ends = |ix: &[u32]| ix.iter().fold([NONE, 0], |[l, h], &i| [l.min(i), h.max(i)]);
    let ([a, b], [c, d]) = (ends(old), ends(new));
    if old.len() != new.len() || c < a || d > b {
        return Err("a cluster reaches further than before");
    }
    let read = |t: &[u32]| -> Option<[V; 3]> { Some([vertex(v, t[0])?, vertex(v, t[1])?, vertex(v, t[2])?]) };
    for (o, n) in old.chunks_exact(3).zip(new.chunks_exact(3)) {
        let (Some(a), Some(b)) = (read(o), read(n)) else { return Err("an index outside the batch") };
        let ok = match kind([&a[0], &a[1], &a[2]])? {
            Kind::Warm => o == n,
            Kind::Road => a == b,
            // From one of its corners on, in the same direction, and with the
            // face's own attributes on the first. No pane lends a corner.
            Kind::Face => b[0][3..] == a[0][3..]
                && !b.iter().any(warm)
                && (0..3).any(|s| (0..3).all(|k| b[k][..3] == a[(s + k) % 3][..3])),
        };
        if !ok { return Err("a corner reads the wrong vertex"); }
    }
    Ok(())
}
/// `clusters`: first triangle and triangles of each, one behind the other. On an
/// error `ix` is what it was.
pub(in crate::gpu) fn rewrite(v: &[u8], ix: &mut Vec<u32>, clusters: &[(u32, u32)], mode: Mode, threads: usize) -> Result<Report, &'static str> {
    if v.len() % 24 != 0 || ix.len() % 3 != 0 {
        return Err("not triangles of 24 byte vertices");
    }
    // B4 packs no cluster whose lowest number is 2^24 or more. Ours can be
    // higher than B1's, so stay where that cannot matter.
    if v.len() / 24 > 1 << 24 {
        return Err("more vertices than B4 packs");
    }
    let mut end = 0u32;
    for &(first, count) in clusters {
        if first != end || !(1..=128).contains(&count) { return Err("cluster gap, overlap or size"); }
        end = end.checked_add(count).ok_or("cluster range")?;
    }
    if end as usize * 3 != ix.len() { return Err("corners outside of every cluster"); }
    // Clusters have nothing to do with each other: any number of threads makes
    // the same stream.
    let mut new = vec![0u32; ix.len()];
    let (old, share) = (&ix[..], clusters.len().div_ceil(threads.max(1)).max(1));
    let done: Vec<Result<Report, &'static str>> = std::thread::scope(|s| {
        let mut rest = &mut new[..];
        let jobs: Vec<_> = clusters.chunks(share).map(|part| {
            let from = part[0].0 as usize * 3;
            let n: usize = part.iter().map(|c| c.1 as usize * 3).sum();
            let (mine, tail) = std::mem::take(&mut rest).split_at_mut(n);
            rest = tail;
            let mut job = move || {
                let (mut work, mut report) = (Work::new(), Report::default());
                for &(first, count) in part {
                    let r = first as usize * 3..(first + count) as usize * 3;
                    let new = &mut mine[r.start - from..r.end - from];
                    work.run(v, &old[r], new, mode, &mut report)?;
                }
                Ok(report)
            };
            if threads > 1 { Err(s.spawn(job)) } else { Ok(job()) }
        }).collect();
        jobs.into_iter().map(|j| j.unwrap_or_else(|t| t.join().unwrap_or(Err("a thread stopped")))).collect()
    });
    let mut report = Report::default();
    for r in done {
        let r = r?;
        report.triangles += r.triangles;
        report.warm += r.warm;
        report.roads += r.roads;
        report.turned += r.turned;
        report.vertices = [report.vertices[0] + r.vertices[0], report.vertices[1] + r.vertices[1]];
    }
    *ix = new;
    Ok(report)
}

/// The batches, by their first page, that need the shader below.
#[derive(Default)]
pub(super) struct Owners(Vec<usize>);
impl Owners {
    /// Between B1's last look at a batch and its upload. A3T has read the panes
    /// by then, and we leave them alone.
    pub(super) fn assemble(&mut self, owner: usize, data: &mut Data) {
        self.0.retain(|&o| o != owner);
        let Some(mode) = wanted() else { return };
        #[cfg(test)]
        let clock = std::time::Instant::now();
        let made = mode.and_then(|mode| {
            if !MASK_KNOWN { return Err("another A3T, run apply.py of C6 again".into()); }
            let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(4));
            let clusters: Vec<_> = data.clusters.iter().map(|c| (c.first, c.count)).collect();
            rewrite(&data.vertices, &mut data.indices, &clusters, mode, threads).map_err(String::from)
        });
        match made {
            Ok(_report) => {
                self.0.push(owner);
                // For the receipts, also of a run without any trace.
                #[cfg(test)]
                eprintln!("C6L on owner={owner} {_report:?} {:?}", clock.elapsed());
            }
            Err(why) => eprintln!("C6L off owner={owner}: {why}"),
        }
    }
}
impl Scene {
    pub(in crate::gpu) fn c6_lod(&self) -> bool {
        !self.c6_lod.0.is_empty()
    }
}
impl Frame<'_> {
    /// Does this place draw one of our streams in this frame?
    pub(in crate::gpu) fn c6_lod(&self, scene: Option<&Scene>, id: usize) -> bool {
        matches!(self.draws.get(id), Some(Draw::Page(..))) && scene.is_some_and(|s| s.c6_lod.0.contains(&id))
    }
}

pub(in crate::gpu) const FS: &str = "c6_lod_fs";
const PLAIN: &str = "c6_lod_vs";
pub(in crate::gpu) const MASKED: &str = "c6_lod_owner_vs";
pub(in crate::gpu) fn owns(entry: &str) -> bool {
    [FS, PLAIN, MASKED].contains(&entry)
}
/// A3T's test, letter by letter as its `format!` has it. Ours has to be the same.
const TEST: &str = "    if a.normal_material.w==37 && a.u>.103 {{
        let word=i>>5u;
        let first=a3t_mask[0];
        if word>=first && word-first<arrayLength(&a3t_mask)-1u {{
            if (a3t_mask[1u+word-first] & (1u << (i&31u)))!=0u {{
                s.clip=vec4f(0.,0.,-1.,1.);
            }}
        }}
    }}
";
const MASK_KNOWN: bool = has(include_bytes!("../a3t.rs"), TEST.as_bytes());
const fn has(text: &[u8], what: &[u8]) -> bool {
    let mut i = 0;
    while i + what.len() <= text.len() {
        let mut k = 0;
        while k < what.len() && text[i + k] == what[k] { k += 1; }
        if k == what.len() { return true; }
        i += 1;
    }
    false
}
const COMMON: &str = "
struct C6Lod{
 @invariant @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) @interpolate(flat) n:vec3f,
 @location(2) @interpolate(flat) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32,
 @location(5) road:vec2f
}
fn c6_lod_vertex(a:Facade)->C6Lod{
    let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
    let s=place(unpack_survey(packed));
    return C6Lod(s.clip,s.p,s.n,s.paint,s.local,s.part,s.paint.xy);
}
@vertex fn c6_lod_vs(a:Facade)->C6Lod{return c6_lod_vertex(a);}
// Roads and ribbons carry two values along the face. Occlusion is zero here,
// written with the part so that the compiler does not regroup what follows.
fn c6_lod_surface(s:C6Lod)->Surface{
    let along=s.paint.w>=24. && s.paint.w<=27.;
    return Surface(s.clip,s.p,s.n,vec4f(select(s.paint.xy,s.road,along),s.paint.zw),s.local,s.part,vec2f(s.part-3.5));
}
";
const DAY: &str = "@fragment fn c6_lod_fs(s:C6Lod)->@location(0) vec4f{var f=c6_lod_surface(s);f.part=3.5;return tagged(f,s.part);}\n";
const NIGHT: &str = "@fragment fn c6_lod_fs(s:C6Lod)->@location(0) vec4f{return landscape(c6_lod_surface(s));}\n";
/// `scene`: what the shipping pages are built from, after A3T. `masked`: A3T has
/// declared its mask in it.
pub(in crate::gpu) fn source(scene: &str, night_only: bool, masked: bool) -> String {
    let mut out = if night_only { scene.to_owned() } else { crate::gpu::pages::source(scene) };
    out += COMMON;
    if masked {
        out += "@vertex fn c6_lod_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->C6Lod{\n    var s=c6_lod_vertex(a);\n";
        out += &TEST.replace("{{", "{").replace("}}", "}");
        out += "    return s;\n}\n";
    }
    out + if night_only { NIGHT } else { DAY }
}
pub(in crate::gpu) struct Pipes {
    plain: w::RenderPipeline,
    masked: Option<w::RenderPipeline>,
}
impl Pipes {
    pub(in crate::gpu) fn new(masked: bool, make: impl Fn(&str) -> w::RenderPipeline) -> Self {
        Self { plain: make(PLAIN), masked: masked.then(|| make(MASKED)) }
    }
    /// `masked`: A3T has just bound its mask for this place.
    pub(in crate::gpu) fn set(&self, masked: bool, p: &mut w::RenderPass<'_>) {
        p.set_pipeline(self.masked.as_ref().filter(|_| masked).unwrap_or(&self.plain));
    }
}
