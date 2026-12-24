//! Fewer triangles where the city is far away.
//!
//! Every page carries coarser and coarser versions of itself in small pieces.
//! Pieces that always appear and vanish together form a batch. A batch is
//! drawn once its group, the step that made it, is accurate enough from here,
//! until the next group is as well. All index lists stay where they are, a
//! frame only chooses which ranges of them to draw. Nothing is copied and
//! nothing that the GPU reads ever changes, so frames in flight are safe.
//!
//! Vertices are shared with the shipping meshes. The few that only exist in
//! coarser versions follow behind them in the same buffer.
use super::{geometry::Geometry, render::shared};
use glam::{Vec3, Vec4};
use foreign_types::ForeignType;
use metal::*;
use sky_lod::footprint::Governor;
use std::{cell::{Cell, RefCell}, io::{BufRead, Read}, path::PathBuf, sync::{atomic::{AtomicBool, Ordering::Relaxed}, mpsc}, time::Instant};

const MAGIC: &[u8; 8] = b"SKYFAR03";
pub(super) const NONE: u32 = u32::MAX;
/// Automatic: main view triangles to stay below, and tolerance in pixels.
const TARGET: f32 = 3.0e6;
const RANGE: [f32; 2] = [0.5, 1.];
/// Lit windows are small and bright, and at night there is time to spare.
const NIGHT: f32 = 0.5;
/// Trials, captures and gauges measure the shipping meshes and nothing else:
/// no file is opened, no room is made, no thread runs. Set before the scene.
pub(super) static WANTED: AtomicBool = AtomicBool::new(true);
/// How many pages are unpacked at a time. A phone is busy enough.
const THREADS: usize = if cfg!(target_os = "ios") { 2 } else { 4 };
/// The mirror may deviate this much more, in its own pixels: waves blur it.
/// Over 21 views by day, dusk and night, with and without ray tracing, the mean
/// error grew by less than 0.01 of 255 steps.
const REFLECTED: f32 = 2.;
#[cfg(all(test, target_os = "macos"))]
thread_local! {
    pub(super) static TRIED: Cell<Option<f32>> = const { Cell::new(None) };
    /// Send everything in the mirror through the clipping pipelines.
    pub(super) static CLIPPED: Cell<bool> = const { Cell::new(false) };
}
#[cfg(all(test, target_os = "macos"))]
fn reflected() -> f32 {
    TRIED.get().unwrap_or(REFLECTED)
}
#[cfg(not(all(test, target_os = "macos")))]
fn reflected() -> f32 {
    REFLECTED
}
/// Near plane. Nothing is judged closer than this.
const NEAR: f32 = 0.55;

#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub(super) enum Detail {
    /// The shipping meshes.
    #[default]
    Off,
    /// Allowed deviation in rendered pixels.
    Fixed(f32),
    /// Chosen every frame from the number of triangles.
    Auto,
}
impl Detail {
    /// Menu order, also what is remembered between starts.
    pub const ALL: [(Self, &'static str); 4] = [(Self::Auto, "自动"), (Self::Fixed(0.5), "精细 0.5 像素"), (Self::Fixed(1.), "标准 1 像素"), (Self::Off, "关闭")];
    pub fn number(self) -> usize {
        Self::ALL.iter().position(|d| d.0 == self).unwrap_or(0)
    }
}

/// Chosen together: made by group `down`, replaced by group `up`.
#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable, Debug, PartialEq)]
pub(super) struct Batch {
    pub sphere: [f32; 4],
    pub down: u32,
    pub up: u32,
    /// First cluster and how many.
    pub first: u32,
    pub n: u32,
}
/// One page as it is stored.
#[derive(Default)]
pub(super) struct Pack {
    pub page: u32,
    /// The shipping mesh that this was made from, to the last bit.
    pub vertices: u32,
    pub indices: u32,
    pub crc: [u32; 2],
    /// Sphere at which the error is judged, and the error in metres.
    pub groups: Vec<[f32; 5]>,
    /// Entirely above the water first. `dry` of them.
    pub batches: Vec<Batch>,
    pub dry: u32,
    /// Bounds, and one past the last triangle.
    pub clusters: Vec<([f32; 4], u32)>,
    pub stride: u32,
    pub extra: Vec<u8>,
    pub index: Vec<u32>,
}
/// Of places, normals, colours and materials, and of the triangles. The phone
/// and the Mac build the same city to the last bit.
pub(super) fn crc(vertices: &[crate::world::Vertex], indices: &[u32]) -> [u32; 2] {
    [bytemuck::cast_slice(vertices), bytemuck::cast_slice(indices)].map(|b| {
        let mut c = flate2::Crc::new();
        c.update(b);
        c.sum()
    })
}
const HEAD: usize = 8 + 12 * 4;
impl Pack {
    /// Head in the clear, the rest deflated. Neighbouring indices are close,
    /// so their differences take one or two bytes.
    #[cfg(any(test, target_os = "macos"))]
    pub fn write(&self) -> Vec<u8> {
        let mut out = MAGIC.to_vec();
        for n in [self.page, self.vertices, self.indices, self.crc[0], self.crc[1], self.groups.len() as u32,
            self.batches.len() as u32, self.dry, self.clusters.len() as u32, self.stride, (self.extra.len() / self.stride as usize) as u32, self.index.len() as u32] {
            out.extend(n.to_le_bytes());
        }
        let mut body: Vec<u8> = vec![];
        body.extend(bytemuck::cast_slice::<_, u8>(&self.groups));
        body.extend(bytemuck::cast_slice::<_, u8>(&self.batches));
        for (s, end) in &self.clusters {
            body.extend(bytemuck::bytes_of(s));
            body.extend(end.to_le_bytes());
        }
        // Column by column, equal bytes meet.
        let stride = self.stride as usize;
        for k in 0..stride {
            body.extend(self.extra.iter().skip(k).step_by(stride));
        }
        let mut last = 0u32;
        for &i in &self.index {
            let d = i.wrapping_sub(last) as i32;
            last = i;
            let mut z = ((d << 1) ^ (d >> 31)) as u32;
            while z >= 128 {
                body.push(z as u8 | 128);
                z >>= 7;
            }
            body.push(z as u8);
        }
        let mut e = flate2::write::DeflateEncoder::new(out, flate2::Compression::new(8));
        std::io::Write::write_all(&mut e, &body).unwrap();
        e.finish().unwrap()
    }
}
/// The head of a file that belongs to a mesh of this scene. The rest stays on
/// disk until somebody wants to see it.
pub(super) struct Sealed {
    path: PathBuf,
    n: [usize; 12],
}
impl Sealed {
    pub fn open(path: PathBuf) -> Option<Self> {
        let mut head = [0; HEAD];
        let mut f = std::fs::File::open(&path).ok()?;
        f.read_exact(&mut head).ok()?;
        let n = Self::parse(&head, f.metadata().ok()?.len())?;
        Some(Self { path, n })
    }
    fn parse(head: &[u8; HEAD], bytes: u64) -> Option<[usize; 12]> {
        if &head[..8] != MAGIC {
            return None;
        }
        let n: [usize; 12] = std::array::from_fn(|k| u32::from_le_bytes(head[8 + k * 4..12 + k * 4].try_into().unwrap()) as usize);
        let [_, vertices, _, _, _, groups, batches, dry, clusters, stride, more, indices] = n;
        // Deflate packs a thousandfold at best. No room is made for more.
        let body = [(groups, 20), (batches, 32), (clusters, 20), (more, stride), (indices, 1)]
            .iter()
            .try_fold(0usize, |sum, &(n, size)| sum.checked_add(n.checked_mul(size)?))?;
        (vertices > 0 && body as u64 / 1032 <= bytes && matches!(stride, 24 | 28) && batches > 0 && dry <= batches && batches <= clusters && indices % 3 == 0)
            .then_some(n)
    }
    /// Room for vertices that the shipping mesh does not have.
    pub fn extra(&self) -> u64 {
        (self.n[9] * self.n[10]) as u64
    }
    /// Whatever was edited, moved or painted since the file was made: this
    /// page stays with its own mesh until there is a new file.
    pub fn matches(&self, page: usize, vertices: &[crate::world::Vertex], indices: &[u32]) -> bool {
        self.n[..3] == [page, vertices.len(), indices.len()] && self.n[3..5] == crc(vertices, indices).map(|c| c as usize)
    }
    /// None when the file is damaged. Reads as it goes: besides what it
    /// returns only one column of the vertices is ever in memory.
    pub fn unpack(&self, extra: &mut [u8], index: &mut [u32]) -> Option<Shape> {
        let mut f = std::fs::File::open(&self.path).ok()?;
        std::io::Seek::seek(&mut f, std::io::SeekFrom::Start(HEAD as u64)).ok()?;
        unpack(&self.n, std::io::BufReader::with_capacity(1 << 16, f), extra, index)
    }
}
/// Groups, batches and clusters.
type Shape = (Vec<[f32; 5]>, Vec<Batch>, Vec<([f32; 4], u32)>);
fn unpack(n: &[usize; 12], packed: impl BufRead, extra: &mut [u8], index: &mut [u32]) -> Option<Shape> {
    let [_, vertices, _, _, _, groups, batches, _, clusters, stride, more, indices] = *n;
    assert!(extra.len() == stride * more && index.len() == indices);
    let mut body = std::io::BufReader::with_capacity(1 << 16, flate2::bufread::DeflateDecoder::new(packed));
    fn rows<T: bytemuck::Pod>(body: &mut impl Read, n: usize) -> Option<Vec<T>> {
        let mut v = vec![T::zeroed(); n];
        body.read_exact(bytemuck::cast_slice_mut(&mut v)).ok()?;
        Some(v)
    }
    let g: Vec<[f32; 5]> = rows(&mut body, groups)?;
    let b: Vec<Batch> = rows(&mut body, batches)?;
    let c: Vec<([f32; 4], u32)> = rows::<[u32; 5]>(&mut body, clusters)?
        .into_iter()
        .map(|[x, y, z, r, end]| ([x, y, z, r].map(f32::from_bits), end))
        .collect();
    let mut column = vec![0u8; more];
    for k in 0..stride {
        body.read_exact(&mut column).ok()?;
        for (v, &b) in column.iter().enumerate() {
            extra[v * stride + k] = b;
        }
    }
    let mut last = 0u32;
    let mut done = 0;
    let (mut z, mut shift) = (0u32, 0);
    loop {
        let some = body.fill_buf().ok()?;
        if some.is_empty() {
            break;
        }
        let n = some.len();
        for &b in some {
            z |= u32::from(b & 127) << shift;
            if b >= 128 {
                shift += 7;
                if shift > 28 { return None; }
                continue;
            }
            last = last.wrapping_add((z >> 1) ^ (z & 1).wrapping_neg());
            *index.get_mut(done)? = last;
            done += 1;
            (z, shift) = (0, 0);
        }
        body.consume(n);
    }
    // Nothing the GPU follows may lead outside, and nothing is left out:
    // batch after batch, cluster after cluster, triangle after triangle.
    let mut next = 0;
    let good = done == indices
        && shift == 0
        && index.iter().all(|&i| (i as usize) < vertices + more)
        && c[0].1 > 0
        && c.windows(2).all(|w| w[0].1 < w[1].1)
        && c.last().map_or(0, |c| c.1 as usize) * 3 == indices
        && b.iter().all(|b| {
            let follows = b.first as usize == next && b.n > 0;
            next += b.n as usize;
            follows && [b.down, b.up].iter().all(|&g| g == NONE || (g as usize) < groups)
        })
        && next == clusters;
    good.then_some((g, b, c))
}

pub(super) struct Page {
    /// Which page of the city.
    page: usize,
    /// The vertices it was unpacked for. With any others it is not drawn.
    v: Buffer,
    index: Buffer,
    groups: Vec<[f32; 5]>,
    batches: Vec<Batch>,
    dry: usize,
    clusters: Vec<([f32; 4], u32)>,
}
impl Page {
    fn fits(&self, m: &Geometry) -> bool {
        self.v.as_ptr() == m.v.as_ptr()
    }
    fn triangles(&self, first: u32, end: u32) -> [u32; 2] {
        [if first == 0 { 0 } else { self.clusters[first as usize - 1].1 }, self.clusters[end as usize - 1].1]
    }
}

/// What a view can see and how sharply.
pub(super) struct Eye<'a> {
    /// Of the render target, relative to `origin`.
    pub sides: &'a [Vec4; 4],
    pub origin: Vec3,
    /// Where the picture is taken from. Below the water for the mirror.
    pub at: Vec3,
    /// Nothing further from `centre` than this is drawn.
    pub centre: Vec3,
    pub cutoff: f32,
    /// Pixels per metre at one metre distance.
    pub scale: f32,
}
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub(super) struct Tally {
    pub triangles: u32,
    pub draws: u32,
    pub micros: f32,
}
/// Kept from frame to frame, so that choosing allocates nothing.
#[derive(Default)]
struct Work {
    coarse: Vec<bool>,
    /// Ranges to draw, in triangles.
    runs: Vec<[u32; 2]>,
}
/// Does the page draw this at all, and is all of it in sight?
#[derive(PartialEq, Clone, Copy)]
enum Seen {
    Out,
    Partly,
    All,
}
impl Eye<'_> {
    fn sees(&self, s: &[f32; 4]) -> Seen {
        let c = Vec3::new(s[0], s[1], s[2]);
        if (c - self.centre).length_squared() > (self.cutoff + s[3]).powi(2) {
            return Seen::Out;
        }
        let c = (c - self.origin).extend(1.);
        let mut all = Seen::All;
        for side in self.sides {
            let d = side.dot(c);
            if d < -s[3] {
                return Seen::Out;
            }
            if d < s[3] {
                all = Seen::Partly;
            }
        }
        all
    }
}

/// A group replaces what it was made from where its error is at most the
/// tolerance: beyond the distance `error * gain`. Every group is asked once,
/// so what it made and what it replaced never appear together.
/// Returns where the runs that reach below the water begin.
fn choose(p: &Page, eye: &Eye, gain: f32, work: &mut Work) -> usize {
    work.runs.clear();
    work.coarse.clear();
    work.coarse.extend(p.groups.iter().map(|g| {
        let d = [g[0] - eye.at.x, g[1] - eye.at.y, g[2] - eye.at.z];
        let away = ((d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt() - g[3]).max(NEAR);
        g[4] * gain <= away
    }));
    let Work { coarse, runs } = work;
    let coarse = |g: u32| coarse[g as usize];
    let mut wet = 0;
    for (k, half) in [&p.batches[..p.dry], &p.batches[p.dry..]].into_iter().enumerate() {
        wet = if k == 0 { 0 } else { runs.len() };
        for b in half {
            if (b.down != NONE && !coarse(b.down)) || (b.up != NONE && coarse(b.up)) {
                continue;
            }
            let mut add = |first: u32, end: u32| {
                let r = p.triangles(first, end);
                match runs[wet..].last_mut() {
                    Some(l) if l[1] == r[0] => l[1] = r[1],
                    _ => runs.push(r),
                }
            };
            match eye.sees(&b.sphere) {
                Seen::Out => {}
                Seen::All => add(b.first, b.first + b.n),
                Seen::Partly => {
                    for c in b.first..b.first + b.n {
                        if eye.sees(&p.clusters[c as usize].0) != Seen::Out {
                            add(c, c + 1);
                        }
                    }
                }
            }
        }
    }
    wet
}

/// Unpacks on its own threads while the city is already drawn the shipping
/// way, and not before somebody wants to see it. A page changes over between
/// two frames, when all of it is there.
pub(super) struct Distant {
    pages: Vec<Page>,
    device: Device,
    /// Not begun yet.
    waiting: Vec<Job>,
    /// The last frame asked for it.
    on: bool,
    arriving: Option<mpsc::Receiver<Option<Page>>>,
    pub expected: usize,
    governor: RefCell<Governor>,
    work: RefCell<Work>,
    last: Cell<[Tally; 2]>,
    tolerance: Cell<f32>,
    /// This frame follows the automatic tolerance, and what the last such
    /// frame drew in the main view.
    learning: Cell<bool>,
    pub(super) learnt: Cell<u32>,
}
/// For the screen.
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub(super) struct Readout {
    pub gpu_ms: f32,
    /// 0 while everything is drawn the shipping way.
    pub tolerance: f32,
    /// City triangles, main view and mirror.
    pub triangles: u32,
    /// Pages unpacked, and how many there will be.
    pub ready: usize,
    pub expected: usize,
    /// Asked for by the last frame.
    pub on: bool,
}
pub(super) struct Job {
    pub page: usize,
    pub file: Sealed,
    pub v: Buffer,
    pub stride: usize,
    /// Bytes of the shipping vertices.
    pub shipping: usize,
}
fn unpack_page(d: &DeviceRef, j: &Job) -> Option<Page> {
    let extra = j.file.extra() as usize;
    // Without room behind the vertices the page stays as it is.
    if j.stride != j.file.n[9] || j.shipping != j.stride * j.file.n[1] || j.shipping + extra > j.v.length() as usize {
        return None;
    }
    let index = shared(d, (j.file.n[11].max(1) * 4) as u64).ok()?;
    let base = j.v.contents().cast::<u8>();
    // SAFETY: only this thread knows `index`, and no draw reaches behind the
    // shipping vertices before the page is handed over.
    let (more, list) = unsafe {
        (std::slice::from_raw_parts_mut(base.add(j.shipping), extra), std::slice::from_raw_parts_mut(index.contents().cast::<u32>(), j.file.n[11]))
    };
    let (groups, batches, clusters) = j.file.unpack(more, list)?;
    Some(Page { page: j.page, v: j.v.clone(), index, groups, batches, dry: j.file.n[7], clusters })
}
impl Distant {
    /// The file for one page of the city, if the package has one.
    pub fn sealed(page: usize) -> Option<Sealed> {
        if !WANTED.load(Relaxed) {
            return None;
        }
        let elsewhere = cfg!(target_os = "macos").then(|| std::env::var_os("SKYARC_FAR")).flatten().filter(|s| !s.is_empty());
        let dir = elsewhere.map(PathBuf::from).or_else(|| {
            let exe = std::env::current_exe().ok()?;
            let dir = exe.parent()?;
            Some(if cfg!(target_os = "macos") { dir.join("../Resources/far") } else { dir.join("far") })
        })?;
        Sealed::open(dir.join(format!("page{page:02}.far")))
    }
    pub fn new(d: &DeviceRef, waiting: Vec<Job>) -> Self {
        Self {
            pages: vec![], device: d.to_owned(), expected: waiting.len(), waiting, on: false, arriving: None,
            governor: Governor::new(TARGET, RANGE).into(), work: Default::default(), last: Default::default(), tolerance: 0f32.into(), learning: false.into(), learnt: 0.into(),
        }
    }
    fn start(&mut self) {
        let (tx, rx) = mpsc::channel();
        let jobs = std::sync::Arc::new(std::sync::Mutex::new(std::mem::take(&mut self.waiting)));
        for _ in 0..THREADS.min(self.expected) {
            let (tx, jobs, d) = (tx.clone(), jobs.clone(), self.device.clone());
            // Fewer threads take longer, without any the city stays as it is.
            let _ = std::thread::Builder::new()
                .name("skyarc-distant".into())
                .spawn(move || loop {
                    let Some(j) = jobs.lock().unwrap().pop() else { break };
                    if tx.send(unpack_page(&d, &j)).is_err() {
                        break;
                    }
                });
        }
        self.arriving = Some(rx);
    }
    /// Between frames. True when there is something new to see. Pages of the
    /// city that were uploaded again since are let go.
    pub fn poll(&mut self, city: &[Geometry]) -> bool {
        self.pages.retain(|p| city.get(p.page).is_some_and(|m| p.fits(m)));
        let before = self.pages.len();
        while let Some(rx) = &self.arriving {
            match rx.try_recv() {
                Ok(Some(p)) => self.pages.push(p),
                Ok(None) => eprintln!("SkyArc far city: a page does not fit this mesh"),
                Err(mpsc::TryRecvError::Empty) => break,
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.pages.sort_by_key(|p| p.page);
                    eprintln!("SkyArc far city: {} of {} pages, {:.0} MB", self.pages.len(), self.expected,
                        self.pages.iter().map(|p| p.index.length()).sum::<u64>() as f64 / 1e6);
                    self.arriving = None;
                }
            }
        }
        self.on && self.pages.len() > before
    }
    /// Threads are at work.
    pub fn busy(&self) -> bool {
        self.arriving.is_some()
    }
    /// Another flight: what was learnt over the sea does not hold downtown.
    pub fn forget(&self) {
        self.governor.replace(Governor::new(TARGET, RANGE));
        self.learnt.take();
    }
    #[cfg(all(test, target_os = "macos"))]
    pub fn wait(&mut self, city: &[Geometry]) {
        if !self.waiting.is_empty() {
            self.start();
        }
        while self.busy() {
            self.poll(city);
            std::thread::yield_now();
        }
    }
    /// Drawn from here, so not the shipping way. A page of the city that was
    /// uploaded again goes back to the shipping way at once.
    pub fn has(&self, page: usize, m: &Geometry) -> bool {
        self.pages.iter().any(|p| p.page == page && p.fits(m))
    }
    /// Main and mirror of the last frame.
    pub fn tally(&self) -> [Tally; 2] {
        self.last.get()
    }
    pub fn readout(&self) -> Readout {
        let [a, b] = self.tally();
        Readout { gpu_ms: 0., tolerance: self.tolerance(), triangles: a.triangles + b.triangles, ready: self.pages.len(), expected: if self.busy() || !self.waiting.is_empty() { self.expected } else { self.pages.len() }, on: self.on }
    }
    /// Tolerance of this frame. Call once per frame, before drawing.
    pub fn begin(&mut self, detail: Detail, night: bool) -> Option<f32> {
        self.last.take();
        self.on = detail != Detail::Off;
        if self.on && !self.waiting.is_empty() {
            self.start();
        }
        let t = self.steer(detail, if night { NIGHT } else { RANGE[1] });
        self.tolerance.set(t.unwrap_or(0.));
        t
    }
    /// In use, 0 while everything is drawn the shipping way.
    pub fn tolerance(&self) -> f32 {
        self.tolerance.get()
    }
    fn steer(&self, detail: Detail, most: f32) -> Option<f32> {
        // What was seen before a change of setting says nothing afterwards.
        if detail != Detail::Auto {
            self.learnt.take();
            self.learning.take();
        }
        if self.pages.is_empty() {
            return None;
        }
        match detail {
            Detail::Off => None,
            Detail::Fixed(t) => Some(t),
            Detail::Auto => {
                // It learns from its own frames only.
                let (mut g, last) = (self.governor.borrow_mut(), self.learnt.take());
                self.learning.set(true);
                g.range[1] = most;
                g.tolerance = g.tolerance.min(most);
                Some(if last > 0 { g.update(last.into()) } else { g.tolerance })
            }
        }
    }
    /// `pipe` sets the pipeline for (facade vertices, no clipping needed).
    pub fn draw(&self, e: &RenderCommandEncoderRef, city: &[Geometry], eye: &Eye, tolerance: f32, mirror: bool, pipe: impl Fn(bool, bool)) {
        let now = Instant::now();
        let tolerance = if mirror { tolerance * reflected() } else { tolerance };
        let mut work = self.work.borrow_mut();
        let mut t = Tally::default();
        for p in &self.pages {
            let Some(m) = city.get(p.page).filter(|m| p.fits(m)) else { continue };
            let wet = choose(p, eye, eye.scale / tolerance, &mut work);
            if work.runs.is_empty() {
                continue;
            }
            e.set_vertex_buffer(0, Some(&m.v), 0);
            #[cfg(all(test, target_os = "macos"))]
            let wet = if mirror && CLIPPED.get() { 0 } else { wet };
            let (dry, below) = work.runs.split_at(wet);
            for (runs, clear) in [(dry, true), (below, false)] {
                if runs.is_empty() {
                    continue;
                }
                if clear || mirror || dry.is_empty() {
                    pipe(m.facade, clear || !mirror);
                }
                for r in runs {
                    t.triangles += r[1] - r[0];
                    e.draw_indexed_primitives(MTLPrimitiveType::Triangle, u64::from(r[1] - r[0]) * 3, MTLIndexType::UInt32, &p.index, u64::from(r[0]) * 12);
                }
                t.draws += runs.len() as u32;
            }
        }
        t.micros = now.elapsed().as_secs_f32() * 1e6;
        // Half a city says nothing about the whole.
        if !mirror && self.learning.take() && !self.busy() {
            self.learnt.set(t.triangles);
        }
        let mut last = self.last.get();
        last[usize::from(mirror)] = t;
        self.last.set(last);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Three levels over a strip of ground: 8 groups of 2 clusters are made
    /// into 4, those into 2, those into 1.
    fn strip() -> Pack {
        let mut p = Pack { stride: 24, vertices: 5000, indices: 3, crc: [7, 8], page: 1, ..Default::default() };
        let sphere = |a: f32, b: f32| [(a + b) * 50., 0., 0., (b - a) * 50. + 1.];
        // Group k of level l covers 2^l..: its error doubles each level.
        let group = |l: u32, k: u32| (0..l).map(|l| 8 >> l).sum::<u32>() + k;
        for l in 0..4u32 {
            for k in 0..8 >> l {
                let (a, b) = ((k << l) as f32, ((k + 1) << l) as f32);
                let s = sphere(a, b);
                p.groups.push([s[0], 0., 0., s[3] * (1. + l as f32 * 0.1), 0.1 * 2f32.powi(l as i32)]);
            }
        }
        for l in 0..5u32 {
            let n = (16 >> l).max(1);
            for k in 0..n {
                let w = 8. / n as f32;
                let (a, b) = (k as f32 * w, (k + 1) as f32 * w);
                let down = if l == 0 { NONE } else { group(l - 1, k * ((8 >> (l - 1)) as u32) / n) };
                let up = if l == 4 { NONE } else { group(l, k * (8 >> l) / n) };
                p.batches.push(Batch { sphere: sphere(a, b), down, up, first: p.clusters.len() as u32, n: 1 });
                p.index.extend([l, k, 0]);
                p.clusters.push((sphere(a, b), p.index.len() as u32 / 3));
            }
        }
        p.dry = p.batches.len() as u32;
        p.extra = (0..48).collect();
        p
    }
    fn page(p: &Pack) -> Page {
        let d = Device::system_default().unwrap();
        Page { page: 1, v: shared(&d, 64).unwrap(), index: shared(&d, 64).unwrap(), groups: p.groups.clone(), batches: p.batches.clone(), dry: p.dry as usize, clusters: p.clusters.clone() }
    }
    const ALL: [Vec4; 4] = [Vec4::new(0., 0., 0., 1e9); 4];

    /// From everywhere, at any tolerance, every piece of ground is drawn once.
    #[test]
    fn covers_the_ground_once() {
        let (p, mut w) = (strip(), Work::default());
        let q = page(&p);
        let mut levels = std::collections::BTreeSet::new();
        for step in 0..200 {
            let at = Vec3::new(step as f32 * 40. - 3000., 5., 0.);
            for tolerance in [0.01, 0.3, 1., 5., 1e6] {
                let eye = Eye { sides: &ALL, origin: at, at, centre: at, cutoff: f32::INFINITY, scale: 1500. };
                assert_eq!(choose(&q, &eye, 1500. / tolerance, &mut w), w.runs.len());
                let mut ground = [0u32; 32];
                for r in &w.runs {
                    assert!(r[0] < r[1]);
                    for t in r[0]..r[1] {
                        let [l, k] = [p.index[t as usize * 3], p.index[t as usize * 3 + 1]];
                        levels.insert(l);
                        let n = 32 / (16 >> l).max(1) as usize;
                        ground[k as usize * n..(k as usize + 1) * n].iter_mut().for_each(|g| *g += 1);
                    }
                }
                assert_eq!(ground, [1; 32], "{at} {tolerance}");
                // Runs that touch are one draw.
                assert!(w.runs.windows(2).all(|r| r[0][1] < r[1][0]));
            }
        }
        assert_eq!(levels.len(), 5);
    }
    /// Beside, behind and beyond the view nothing is drawn, and nothing is
    /// joined across the water line.
    #[test]
    fn leaves_out_what_is_not_in_sight() {
        let (mut p, mut w) = (strip(), Work::default());
        let right = [Vec4::new(1., 0., 0., 0.), ALL[0], ALL[0], ALL[0]];
        let see = |p: &Pack, w: &mut Work, sides: &[Vec4; 4], cutoff: f32| {
            let at = Vec3::new(400., 0., 0.);
            let wet = choose(&page(p), &Eye { sides, origin: at, at, centre: at, cutoff, scale: 1500. }, 1e9, w);
            (wet, w.runs.iter().map(|r| r[1] - r[0]).sum::<u32>(), w.runs.len())
        };
        let (_, all, one) = see(&p, &mut w, &ALL, f32::INFINITY);
        assert_eq!((all, one), (16, 1));
        let (_, half, _) = see(&p, &mut w, &right, f32::INFINITY);
        assert!((8..=9).contains(&half), "{half}");
        let (_, near, _) = see(&p, &mut w, &ALL, 60.);
        assert!((2..=4).contains(&near), "{near}");
        p.dry = 6;
        let (wet, n, runs) = see(&p, &mut w, &ALL, f32::INFINITY);
        assert_eq!((wet, n, runs), (1, 16, 2));
    }
    fn head(b: &[u8]) -> Option<[usize; 12]> {
        Sealed::parse(b.get(..HEAD)?.try_into().unwrap(), b.len() as u64)
    }
    /// What comes back is what was written. A damaged file or one of another
    /// city never reaches the GPU.
    #[test]
    fn only_whole_and_fitting_files_open() {
        let p = strip();
        let bytes = p.write();
        let open = |b: &[u8]| {
            let n = head(b)?;
            if n != head(&bytes).unwrap() { return None; }
            let (mut e, mut i) = (vec![0; n[9] * n[10]], vec![0; n[11]]);
            unpack(&n, &b[HEAD..], &mut e, &mut i).map(|o| (o, e, i))
        };
        let ((g, b, c), e, i) = open(&bytes).unwrap();
        assert!(g == p.groups && b == p.batches && c == p.clusters && e == p.extra && i == p.index);
        for n in 0..bytes.len() { assert!(open(&bytes[..n]).is_none(), "cut at {n}"); }
        let mut wrong = strip();
        wrong.index[4] = 5002; // two extra vertices: 5001 is the last
        assert!(open(&wrong.write()).is_none());
        wrong.index[4] = 5001;
        assert!(open(&wrong.write()).is_some());
        wrong.batches[3].up = 99;
        assert!(open(&wrong.write()).is_none());
        let mut wrong = strip();
        wrong.batches[3].n = 0;
        assert!(open(&wrong.write()).is_none(), "nothing to draw");
        let mut wrong = strip();
        wrong.batches[3].first += 1;
        assert!(open(&wrong.write()).is_none(), "a cluster twice, another never");
        let mut wrong = strip();
        wrong.clusters[4].1 = wrong.clusters[3].1;
        assert!(open(&wrong.write()).is_none(), "a cluster without triangles");
        let mut wrong = strip();
        wrong.batches.clear();
        wrong.dry = 0;
        assert!(head(&wrong.write()).is_none(), "a page without anything to draw");
        // The highest bit of every number in the head.
        for k in 5..12 {
            let mut b = bytes.clone();
            b[8 + k * 4 + 3] ^= 128;
            assert!(head(&b).is_none(), "asks for too much, {k}");
        }
    }
    /// One vertex moved under water, one repainted, one triangle turned: the
    /// file is of another city.
    #[test]
    fn any_edit_leaves_the_old_file_behind() {
        let mut v = vec![<crate::world::Vertex as bytemuck::Zeroable>::zeroed(); 4000];
        for (k, v) in v.iter_mut().enumerate() { v.p = [k as f32, 20., 0.]; }
        let mut i: Vec<u32> = (0..3999).collect();
        let mut p = strip();
        (p.vertices, p.indices, p.crc) = (4000, 3999, crc(&v, &i));
        let f = Sealed { path: PathBuf::new(), n: head(&p.write()).unwrap() };
        assert!(f.matches(1, &v, &i) && !f.matches(2, &v, &i));
        v[1234].p[1] = -20.;
        assert!(!f.matches(1, &v, &i));
        v[1234].p[1] = 20.;
        v[77].paint[3] = 1.;
        assert!(!f.matches(1, &v, &i));
        v[77].paint[3] = 0.;
        i.swap(5, 6);
        assert!(!f.matches(1, &v, &i));
        i.swap(5, 6);
        assert!(f.matches(1, &v, &i) && !f.matches(1, &v[..3999], &i));
    }
}
