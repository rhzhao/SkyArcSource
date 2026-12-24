//! LOD-01 laboratory hook. Test-only macOS copy, never part of a client.
//! Loads the hierarchies built by `lodlab build`, picks clusters per view on
//! the CPU and draws them with the engine's own, unchanged pipelines.
use super::render::{buffer, shared};
use crate::world::{
    survey::{FacadeVertex, SurveyVertex},
    Mesh, Vertex,
};
use glam::{Mat4, Vec3, Vec4};
use metal::*;
use sky_lod::{
    city::{self, Ground},
    dag::{self,parallel, Cluster, Eye, Group, Sphere},
    footprint::Lens,
    simplify::MOVED,
    vec::V3,
};
use std::{cell::RefCell, collections::HashMap, hash::BuildHasherDefault, io::Write, rc::Rc};
use std::sync::{atomic::{AtomicBool, Ordering::Relaxed}, Arc, Mutex};

/// One page as the loader made it, kept for the builder.
struct Raw {
    id: usize,
    v: Arc<Vec<Vertex>>,
    i: Vec<u32>,
}
/// Store the depth of colour passes, for `lod01_hidden` only.
pub(super) static KEEP_DEPTH: AtomicBool = AtomicBool::new(false);
static KEEP: AtomicBool = AtomicBool::new(false);
static RAW: Mutex<Vec<Arc<Raw>>> = Mutex::new(vec![]);

/// Raw page: magic, counts, 44-byte vertices, u32 indices, tiles.
pub(super) fn dump(page: usize, m: &Mesh) {
    if KEEP.load(Relaxed) {
        RAW.lock().unwrap().push(Arc::new(Raw { id: page, v: Arc::new(m.vertices.clone()), i: m.indices.clone() }));
    }
    let Some(dir) = std::env::var_os("LOD_DUMP") else { return };
    let path = std::path::Path::new(&dir).join(format!("page{page:02}.bin"));
    let mut f = std::io::BufWriter::new(std::fs::File::create(path).unwrap());
    f.write_all(b"SKYPAGE1").unwrap();
    for n in [m.vertices.len(), m.indices.len(), m.scenery.len()] {
        f.write_all(&(n as u32).to_le_bytes()).unwrap();
    }
    f.write_all(bytemuck::cast_slice(&m.vertices)).unwrap();
    f.write_all(bytemuck::cast_slice(&m.indices)).unwrap();
    for t in &m.scenery {
        for v in [t.center.x, t.center.y, t.center.z, t.radius, t.reach] {
            f.write_all(&v.to_le_bytes()).unwrap();
        }
        for v in [t.far.start, t.far.end] {
            f.write_all(&v.to_le_bytes()).unwrap();
        }
    }
}

/// Unaligned bytes to values.
fn collect<T: bytemuck::Pod>(b: &[u8]) -> Vec<T> {
    b.chunks_exact(std::mem::size_of::<T>()).map(bytemuck::pod_read_unaligned).collect()
}

/// One page as stored on disk, before any GPU format.
struct Source {
    vertices: Arc<Vec<Vertex>>,
    clusters: Vec<Cluster>,
    /// Vertex ids, u32::MAX face = three source vertices.
    tris: Vec<[u32; 4]>,
    /// The same when fully changed into the coarser level.
    next: Vec<[u32; 4]>,
    spots: Vec<[f32; 3]>,
    groups: Vec<Group>,
    positions: Vec<[f32; 3]>,
    sample: Vec<u32>,
    /// Colours of the last faces in `sample`.
    tints: Vec<[f32; 3]>,
}
impl Source {
    /// First part that differs, bit for bit where it reaches the GPU.
    fn differs(&self, o: &Self) -> Option<&'static str> {
        let v = |s: &Self| bytemuck::cast_slice::<Vertex, u8>(&s.vertices).to_vec();
        [
            (v(self) == v(o), "vertices"),
            (self.tris == o.tris, "triangles"),
            (self.next == o.next, "changes"),
            (self.clusters == o.clusters, "clusters"),
            (self.groups == o.groups, "groups"),
            (self.spots == o.spots, "spots"),
            (self.tints == o.tints, "tints"),
            (self.positions == o.positions, "positions"),
            (self.sample == o.sample, "samples"),
        ]
        .into_iter()
        .find_map(|(same, name)| (!same).then_some(name))
    }
    /// The same data without any file: straight from the loader's mesh.
    fn build(raw: &Raw, ground: &Ground, threads: usize) -> Self {
        let v: &[[f32; 11]] = bytemuck::cast_slice(&raw.v);
        let height = |x: f32, z: f32| ground.height(x, z);
        let around = |lo, hi, out: &mut Vec<[V3; 3]>| ground.near(lo, hi, out);
        let n = city::input(v, &raw.i, Some(&height));
        let page = dag::Page { positions: &n.positions, corners: &n.corners, face: &n.face, faces: &n.faces, around: Some(&around) };
        let d = dag::build(&page, threads, Default::default());
        let tri = |t: &sky_lod::simplify::Tri| {
            let s = n.sample.get(t.face as usize).copied().unwrap_or(0);
            if s & city::FIXED != 0 {
                let k = (s & !city::FIXED) as usize * 3;
                [raw.i[k], raw.i[k + 1], raw.i[k + 2], u32::MAX]
            } else {
                [t.v[0], t.v[1], t.v[2], t.face]
            }
        };
        let mut sample = n.sample.clone();
        sample.extend(d.base.iter().map(|&b| n.sample[b as usize]));
        Self {
            tris: d.tris.iter().map(tri).collect(),
            next: d.next.iter().map(|t| [t.v[0], t.v[1], t.v[2], t.face]).collect(),
            vertices: raw.v.clone(),
            clusters: d.clusters,
            spots: d.spots,
            groups: d.groups,
            tints: d.tints.iter().map(|t| t.rgb).collect(),
            positions: n.positions,
            sample,
        }
    }
    fn load(id: usize) -> Self {
        let root = std::path::PathBuf::from(std::env::var("LOD_DATA").expect("LOD_DATA"));
        let raw = std::fs::read(root.join(format!("pages/page{id:02}.bin"))).unwrap();
        assert_eq!(&raw[..8], b"SKYPAGE1");
        let u = |b: &[u8], o: usize| u32::from_le_bytes(b[o..o + 4].try_into().unwrap());
        let nv = u(&raw, 8) as usize;
        let vertices = Arc::new(collect::<Vertex>(&raw[20..20 + nv * 44]));
        let b = std::fs::read(root.join(format!("lod/page{id:02}.lod"))).unwrap();
        assert_eq!(&b[..8], b"SKYLOD04");
        let n: [usize; 9] = std::array::from_fn(|k| u(&b, 8 + 4 * k) as usize);
        assert_eq!(n[5], id);
        let f = |o: usize| f32::from_bits(u(&b, o));
        let s = |o: usize| Sphere { c: [f(o), f(o + 4), f(o + 8)], r: f(o + 12) };
        let clusters = (0..n[0])
            .map(|k| {
                let o = 44 + k * 76;
                Cluster {
                    bounds: s(o),
                    own: s(o + 16),
                    parent: s(o + 32),
                    error: f(o + 48),
                    parent_error: f(o + 52),
                    first: u(&b, o + 56),
                    count: u(&b, o + 60),
                    level: u(&b, o + 64),
                    up: u(&b, o + 68),
                    down: u(&b, o + 72),
                }
            })
            .collect();
        let mut o = 44 + n[0] * 76;
        let tris = collect(&b[o..o + n[1] * 16]);
        o += n[1] * 16;
        let next = collect(&b[o..o + n[1] * 16]);
        o += n[1] * 16;
        let groups = (0..n[7]).map(|k| { let o = o + k * 24; Group { sphere: s(o), error: f(o + 16), start: f(o + 20) } }).collect();
        o += n[7] * 24;
        let spots = collect(&b[o..o + n[8] * 12]);
        o += n[8] * 12;
        let positions = collect(&b[o..o + n[2] * 12]);
        o += n[2] * 12;
        let mut sample: Vec<u32> = collect(&b[o..o + n[3] * 4]);
        o += n[3] * 4;
        let extra: Vec<(u32, [f32; 3])> = collect::<[u32; 4]>(&b[o..o + n[6] * 16])
            .into_iter()
            .map(|t| (t[0], [t[1], t[2], t[3]].map(f32::from_bits)))
            .collect();
        assert_eq!(b.len(), o + n[6] * 16);
        let tints = extra.iter().map(|t| t.1).collect();
        sample.extend(extra.iter().map(|t| t.0));
        Self { tints, vertices, clusters, tris, next, spots, groups, positions, sample }
    }
    fn rgb(&self, face: u32) -> [f32; 3] {
        match (face as usize).checked_sub(self.sample.len() - self.tints.len()) {
            Some(c) => self.tints[c],
            None => self.vertices[self.sample[face as usize] as usize].paint[..3].try_into().unwrap(),
        }
    }
    /// Colour a face takes on, packed for [`Morph`]. 0 when it keeps its own.
    fn goal(&self, from: u32, to: u32) -> u32 {
        let (a, b) = (self.rgb(from), self.rgb(to));
        if from == to || a == b {
            return 0;
        }
        let q = b.map(|c| ((c.max(0.).sqrt() * 64.).round() as u32).min(127));
        q[0] | q[1] << 7 | q[2] << 14 | 1 << 21
    }
    fn corners(&self, t: &[u32; 4]) -> [Vertex; 3] {
        [0, 1, 2].map(|k| {
            if t[3] == u32::MAX {
                self.vertices[t[k] as usize]
            } else {
                let mut v = self.vertices[self.sample[t[3] as usize] as usize];
                if let Some(c) = (t[3] as usize).checked_sub(self.sample.len() - self.tints.len()) {
                    v.paint[..3].copy_from_slice(&self.tints[c]);
                }
                Vertex { p: self.positions[t[k] as usize], ..v }
            }
        })
    }
}

/// Where a vertex goes while its group changes. 12 bytes beside the vertex.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Hash, bytemuck::Pod, bytemuck::Zeroable, Default)]
struct Morph {
    /// Half floats, metres.
    step: [u16; 3],
    /// Slot in the table of groups, 0 for one that never changes.
    group: u16,
    /// Three times 7 bits of display colour in 1/64, bit 21 = used.
    tint: u32,
}
/// Nearest half float. Below 6e-5 it becomes zero.
fn half(x: f32) -> u16 {
    let b = x.to_bits();
    let sign = (b >> 16 & 0x8000) as u16;
    let e = (b >> 23 & 255) as i32 - 112;
    if e <= 0 {
        return sign;
    }
    let m = (b & 0x7f_ffff) + 0x1000;
    let v = ((e as u32) << 10) + (m >> 13);
    sign | v.min(0x7bff) as u16
}
/// The engine's own vertex functions for the city, reading [`Morph`] first.
/// Everything after that, and every fragment function, is the shipping text.
pub(super) fn morph_source(src: &str) -> String {
    let mut s = src.to_string();
    let mut change = |from: &str, to: &str| {
        assert_eq!(s.matches(from).count(), 1, "{from}");
        s = s.replacen(from, to, 1);
    };
    change("struct MeshIn {", "struct LodMorph { metal::packed_half3 step; ushort group; uint tint; };\nstruct MeshIn {");
    for name in ["facade_vs", "settlement_vs"] {
        let head = format!("vertex {name}Output {name}(\n");
        let at = src.find(&head).expect(name);
        let end = at + src[at..].find("\n}\n").unwrap();
        let old = &src[at..end];
        let line = old.lines().find(|l| l.trim_start().starts_with("MeshIn ") && l.contains("unpack_survey(")).expect("vertex");
        let var = line.trim_start().trim_start_matches("MeshIn ").split(' ').next().unwrap();
        let new = old
            .replacen("[[stage_in]]\n", "[[stage_in]]\n, uint lod_id [[vertex_id]]\n, device const LodMorph* lod_morph [[buffer(28)]]\n, device const float* lod_amount [[buffer(29)]]\n", 1)
            .replacen(line, &format!("{line}
    LodMorph lod_m = lod_morph[lod_id];
    float lod_t = lod_amount[lod_m.group];
    {var}.p += metal::float3(lod_m.step) * lod_t;
    if (lod_m.tint != 0u) {{
        metal::float3 lod_b = metal::float3(metal::uint3(lod_m.tint, lod_m.tint >> 7, lod_m.tint >> 14) & 127u) / 64.;
        metal::float3 lod_c = metal::mix(metal::sqrt(metal::max({var}.c.xyz, 0.)), lod_b, lod_t);
        {var}.c.xyz = metal::select({var}.c.xyz, lod_c * lod_c, lod_t > 0.);
    }}"), 1);
        assert!(new.len() > old.len() + 400);
        change(old, &new);
    }
    s
}

#[derive(Default)]
struct Mix(u64);
impl std::hash::Hasher for Mix {
    fn finish(&self) -> u64 {
        self.0 ^ (self.0 >> 29)
    }
    fn write(&mut self, b: &[u8]) {
        for c in b.chunks(8) {
            let mut w = [0; 8];
            w[..c.len()].copy_from_slice(c);
            self.0 = (self.0.rotate_left(23) ^ u64::from_le_bytes(w)).wrapping_mul(0x9E37_79B9_7F4A_7C15);
        }
    }
}

struct Page {
    id: usize,
    /// Start of its index lists and of its group slots on the GPU.
    base: u32,
    slot: u32,
    v: Buffer,
    /// One [`Morph`] per vertex.
    m: Buffer,
    groups: Vec<Group>,
    facade: bool,
    clusters: Vec<Cluster>,
    /// Entirely above the water and static, as `MirrorFlags` decides per tile.
    dry: Vec<bool>,
    ix: Vec<u32>,
}
impl Page {
    /// The same page with other records.
    fn with(&self, clusters: Vec<Cluster>, groups: Vec<Group>) -> Self {
        Self { id: self.id, base: self.base, slot: self.slot, v: self.v.clone(), m: self.m.clone(), groups, facade: self.facade, clusters, dry: self.dry.clone(), ix: self.ix.clone() }
    }
    fn place(&self, vertex: u32) -> [f32; 3] {
        let stride = if self.facade { 24 } else { 28 };
        assert!((u64::from(vertex) + 1) * stride <= self.v.length());
        // SAFETY: in bounds, the buffer never changes, three f32 come first.
        unsafe { self.v.contents().cast::<u8>().add(vertex as usize * stride as usize).cast::<[f32; 3]>().read_unaligned() }
    }
    /// Any thread. Nothing is visible before `Gpu::publish`. None when there
    /// is no room: the page then stays on the shipping path.
    fn new(d: &DeviceRef, id: usize, s: &Source, store: &gpu::Store) -> Option<Self> {
        let first = store.groups(s.groups.len())?;
        let page = Self::at(d, id, s, store, first);
        if page.is_none() {
            store.ungroup(first, s.groups.len());
        }
        page
    }
    fn at(d: &DeviceRef, id: usize, s: &Source, store: &gpu::Store, first: u32) -> Option<Self> {
        let facade = id != 0;
        let mut map: HashMap<[u8; 40], u32, BuildHasherDefault<Mix>> = HashMap::default();
        let mut bytes = Vec::<u8>::new();
        let mut moves = Vec::<Morph>::new();
        let mut up = vec![0u16; s.tris.len()];
        for c in s.clusters.iter().filter(|c| c.up != u32::MAX) {
            up[c.first as usize..(c.first + c.count) as usize].fill((first + c.up) as u16);
        }
        let stride = if facade { 24 } else { 28 };
        let mut ix = Vec::with_capacity(s.tris.len() * 3);
        for ((t, next), group) in s.tris.iter().zip(&s.next).zip(up) {
            for (k, v) in s.corners(t).into_iter().enumerate() {
                let mut key = [0; 40];
                if facade {
                    key[..24].copy_from_slice(bytemuck::bytes_of(&FacadeVertex::encode(&v)));
                } else {
                    key[..28].copy_from_slice(bytemuck::bytes_of(&SurveyVertex::quantize(&v)));
                }
                let mut m = Morph::default();
                if group != 0 && t[3] != u32::MAX {
                    let end = if next[k] >= MOVED { s.spots[(next[k] - MOVED) as usize] } else { s.positions[next[k] as usize] };
                    m = Morph { step: std::array::from_fn(|i| half(end[i] - v.p[i])), group, tint: s.goal(t[3], next[3]) };
                    if m.step.iter().all(|h| h & 0x7fff == 0) && m.tint == 0 {
                        m = Morph::default(); // shared by neighbours of any group
                    }
                }
                key[28..].copy_from_slice(bytemuck::bytes_of(&m));
                let next = map.len() as u32;
                ix.push(*map.entry(key).or_insert_with(|| {
                    bytes.extend_from_slice(&key[..stride]);
                    moves.push(m);
                    next
                }));
            }
        }
        let mut clusters = s.clusters.clone();
        let dry: Vec<bool> = s
            .clusters
            .iter()
            .map(|c| {
                s.tris[c.first as usize..(c.first + c.count) as usize].iter().all(|t| {
                    s.corners(t).iter().all(|v| {
                        v.p[1] > 1. && matches!(v.part, 0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.)
                    })
                })
            })
            .collect();
        // Dry ones first, otherwise in build order. One draw per clip state.
        let mut order: Vec<usize> = (0..clusters.len()).collect();
        order.sort_by_key(|&i| !dry[i]);
        clusters = order.iter().map(|&i| clusters[i]).collect();

        let dry = order.iter().map(|&i| dry[i]).collect();
        // A page may have lost everything. Metal has no empty buffers.
        let filled = |b: &[u8]| buffer(d, if b.is_empty() { &[0; 64] } else { b });
        let m = filled(bytemuck::cast_slice(&moves))?;
        // Experiment: begin the change of shape later than the builder says.
        let late: f32 = std::env::var("LOD_EARLY").map_or(0., |v| v.parse().unwrap());
        let groups = s.groups.iter().map(|g| Group { start: g.start.max(late), ..*g }).collect();
        let v = filled(&bytes)?;
        // Last, so that nothing has to be given back after it.
        Some(Self { id, base: store.put(&ix)?, slot: first, v, m, groups, facade, clusters, dry, ix })
    }
}

#[derive(Default)]
struct Lod {
    pages: RefCell<Vec<Rc<Page>>>,
}
// Metal buffers may be created and handed over by any thread.
struct Send1<T>(T);
unsafe impl<T> Send for Send1<T> {}
unsafe impl<T> Sync for Send1<T> {}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Mode {
    /// Shipping behaviour.
    Today,
    /// Shipping meshes, but no detail is removed by distance.
    Full,
    /// Hierarchy with a tolerance in rendered pixels for main and mirror.
    /// Zero selects the untouched source triangles.
    Lod(f32, f32),
    /// The same choice made by compute shaders. True: shapes change
    /// gradually instead of switching.
    Gpu(f32, f32, bool),
}
impl Mode {
    fn parse(s: &str) -> Self {
        match s {
            // "norays" also turns the ray queries off, see `lod01_time`.
            "today" | "norays" => Self::Today,
            "full" => Self::Full,
            // The client's own path, see distant.rs.
            _ if s.starts_with('d') => Self::Today,
            _ if s.starts_with(['g', 'm']) => match Self::parse(&s[1..]) {
                Self::Lod(a, b) => Self::Gpu(a, b, s.starts_with('m')),
                _ => panic!("{s}"),
            },
            _ => match s.split_once('/') {
                Some((a, b)) => Self::Lod(a.parse().unwrap(), b.parse().unwrap()),
                None => Self::Lod(s.parse().unwrap(), s.parse().unwrap()),
            },
        }
    }
}
#[derive(Clone, Copy, Debug, Default)]
pub(super) struct Tally {
    pub clusters: u64,
    pub triangles: u64,
    pub ms: f64,
}
#[derive(Default)]
struct State {
    lod: Option<Rc<Lod>>,
    gpu: Option<Rc<gpu::Gpu>>,
    /// Added to the eye for the choice of clusters only.
    lag: Vec3,
    ring: Vec<Option<Buffer>>,
    turn: usize,
    last: [usize; 2],
    tally: [Tally; 2],
}
thread_local! {
    static STATE: RefCell<State> = RefCell::default();
    static CHOSEN: std::cell::Cell<Vec<(dag::Sphere, u32)>> = const { std::cell::Cell::new(vec![]) };
    static MODE: std::cell::Cell<Mode> = const { std::cell::Cell::new(Mode::Today) };
    static DETAIL: std::cell::Cell<super::distant::Detail> = const { std::cell::Cell::new(super::distant::Detail::Off) };
    static RAYS: std::cell::Cell<Option<f32>> = const { std::cell::Cell::new(None) };
}
/// Setting of the client's own path for an arm: "dauto", "d0.5", and "d0.5x2"
/// with another tolerance for the mirror.
fn detail(arm: &str) -> super::distant::Detail {
    use super::distant::Detail::*;
    let clip = arm.starts_with('d') && arm.ends_with('c');
    super::distant::CLIPPED.set(clip);
    let arm = if clip { &arm[..arm.len() - 1] } else { arm };
    let (arm, mirror) = arm.split_once('x').map_or((arm, None), |(a, m)| (a, Some(m.parse().unwrap())));
    super::distant::TRIED.set(mirror);
    match arm.strip_prefix('d') {
        None => Off,
        Some("auto") => Auto,
        Some(t) => Fixed(t.parse().unwrap()),
    }
}
fn turn(name: &str) {
    DETAIL.set(detail(name));
    set(Mode::parse(name));
}
fn set(mode: Mode) {
    STATE.with(|s| {
        let mut s = s.borrow_mut();
        MODE.set(mode);
        s.tally = Default::default();
    });
}
/// Draw with [`morph_source`] instead of the shipping vertex functions.
pub(super) fn morphing() -> bool {
    matches!(mode(), Mode::Gpu(_, _, true))
}
pub(super) fn mode() -> Mode {
    MODE.get()
}

/// Draws the whole city for one view. False: caller runs the shipping code.
#[allow(clippy::too_many_arguments)]
pub(super) fn draw(
    d: &DeviceRef,
    e: &RenderCommandEncoderRef,
    mirror: bool,
    vp: &Mat4,
    eye: Vec3,
    size: [u32; 2],
    seen: impl Fn(Vec3, f32) -> bool,
    pipe: impl Fn(bool, bool) -> *const RenderPipelineStateRef,
) -> bool {
    if let Mode::Gpu(..) = mode() {
        STATE.with(|s| {
            let s = s.borrow();
            s.gpu.as_ref().unwrap().draw(e, s.lod.as_ref().unwrap(), mirror, pipe);
        });
        return true;
    }
    let Mode::Lod(main, reflected) = mode() else { return false };
    let tau = if mirror { reflected } else { main };
    STATE.with(|s| {
        let mut s = s.borrow_mut();
        let lod = s.lod.clone().expect("hierarchy not loaded");
        let now = std::time::Instant::now();
        let lens = Lens {
            cot: vp.row(1).truncate().length(),
            width: size[0] as f32,
            pixels: size[1] as f32,
            output: size[1] as f32,
        };
        let eye = Eye {
            p: (eye + s.lag).to_array(),
            gain: if tau == 0. { f32::INFINITY } else { lens.scale() / tau },
            near: 0.55,
        };
        let takes = |c: &Cluster| eye.takes(c);
        // page, dry, first index, count
        let mut runs = vec![];
        let mut chosen: Vec<(usize, usize)> = vec![];
        let mut total = 0u64;
        let pages = lod.pages.borrow();
        for (n, page) in pages.iter().enumerate() {
            for dry in [true, false] {
                let first = total;
                for (k, c) in page.clusters.iter().enumerate() {
                    if page.dry[k] == dry && takes(c) && seen(Vec3::from(c.bounds.c), c.bounds.r) {
                        chosen.push((n, k));
                        total += u64::from(c.count) * 3;
                    }
                }
                if total > first {
                    runs.push((n, dry, first, total - first));
                }
            }
        }
        // Six buffers: three frames in flight, two views.
        if s.ring.is_empty() {
            s.ring.resize_with(6, || None);
        }
        let slot = s.turn % 6;
        s.turn += 1;
        let bytes = total.max(1) * 4;
        if s.ring[slot].as_ref().is_none_or(|b| b.length() < bytes) {
            s.ring[slot] = Some(shared(d, bytes * 5 / 4).unwrap());
        }
        if KEEP_DEPTH.load(Relaxed) && !mirror {
            CHOSEN.set(chosen.iter().map(|&(n, k)| (pages[n].clusters[k].bounds, pages[n].clusters[k].count)).collect());
        }
        let ib = s.ring[slot].as_ref().unwrap();
        // SAFETY: this slot is not read by any unfinished command buffer.
        let out = unsafe { std::slice::from_raw_parts_mut(ib.contents().cast::<u32>(), total as usize) };
        let mut o = 0;
        for &(n, k) in &chosen {
            let c = &pages[n].clusters[k];
            let src = &pages[n].ix[c.first as usize * 3..(c.first + c.count) as usize * 3];
            out[o..o + src.len()].copy_from_slice(src);
            o += src.len();
        }
        assert_eq!(o as u64, total);
        for (n, dry, first, count) in runs {
            let page = &pages[n];
            // SAFETY: the pipelines outlive this encoder.
            e.set_render_pipeline_state(unsafe { &*pipe(page.facade, dry || !mirror) });
            e.set_vertex_buffer(0, Some(&page.v), 0);
            e.draw_indexed_primitives(MTLPrimitiveType::Triangle, count, MTLIndexType::UInt32, ib, first * 4);
        }
        s.last[usize::from(mirror)] = slot;
        s.tally[usize::from(mirror)] =
            Tally { clusters: chosen.len() as u64, triangles: total / 3, ms: now.elapsed().as_secs_f64() * 1e3 };
        true
    })
}

/// Shipping path: count what its tile test lets through.
pub(super) fn count(mirror: bool, pass: bool, triangles: u32) -> bool {
    if pass {
        STATE.with(|s| s.borrow_mut().tally[usize::from(mirror)].triangles += u64::from(triangles));
    }
    pass
}
pub(super) fn ray_trial() -> bool {
    RAYS.get().is_some()
}
/// Compute part of [`Mode::Gpu`]. Call between encoders. The mirror entry is
/// None when no mirror is drawn this frame.
pub(super) fn select(cmd: &CommandBufferRef, origin: Vec3, main: (Mat4, Vec3, [u32; 2], [Vec4; 4]), mirror: Option<(Mat4, Vec3, [u32; 2], [Vec4; 4])>) {
    let Mode::Gpu(a, b, _) = mode() else { return };
    STATE.with(|s| {
        let s = s.borrow();
        let g = s.gpu.as_ref().unwrap();
        for (k, view, tau) in [(false, Some(main), a), (true, mirror, b)] {
            if let Some((vp, eye, size, sides)) = view {
                g.select(cmd, k, gpu::gain(&vp, size, tau), eye + s.lag, origin, &sides);
            }
        }
    });
}
/// Index lists of the last CPU and the last GPU choice, main view.
fn lists(mirror: bool) -> bool {
    STATE.with(|s| {
        let s = s.borrow();
        let k = usize::from(mirror);
        let n = s.tally[k].triangles as usize * 3;
        let a = s.ring[s.last[k]].as_ref().unwrap().contents().cast::<u32>();
        let b = s.gpu.as_ref().unwrap().indices(mirror);
        // SAFETY: both frames retired, both buffers hold at least n values.
        unsafe { std::slice::from_raw_parts(a, n) == std::slice::from_raw_parts(b, n) }
    })
}
/// What the last retired frame drew.
fn tally(mirrored: bool) -> [Tally; 2] {
    STATE.with(|s| {
        let s = s.borrow();
        match MODE.get() {
            Mode::Gpu(..) => {
                let g = s.gpu.as_ref().unwrap();
                [g.tally(false), if mirrored { g.tally(true) } else { Tally::default() }]
            }
            _ => s.tally,
        }
    })
}

/// Replaces a page of the static ray-tracing structure when an error is set.
pub(super) fn ray_mesh(page: usize) -> Option<Mesh> {
    let error = RAYS.get()?;
    let s = Source::load(page);
    let mut m = Mesh::default();
    for c in s.clusters.iter().filter(|c| c.error <= error && c.parent_error > error) {
        for t in &s.tris[c.first as usize..(c.first + c.count) as usize] {
            for v in s.corners(t) {
                m.indices.push(m.vertices.len() as u32);
                m.vertices.push(v);
            }
        }
    }
    Some(m)
}

/// Is this page drawn from its hierarchy? Otherwise the caller draws it the
/// shipping way, whatever the others do.
pub(super) fn ready(page: usize) -> bool {
    STATE.with(|s| s.borrow().lod.as_ref().is_some_and(|l| l.pages.borrow().iter().any(|p| p.id == page)))
}
fn open(d: &DeviceRef, triangles: u64) -> (Rc<Lod>, Rc<gpu::Gpu>) {
    let (lod, gpu) = (Rc::new(Lod::default()), Rc::new(gpu::Gpu::new(d, triangles)));
    STATE.with(|s| {
        let mut s = s.borrow_mut();
        s.lod = Some(lod.clone());
        s.gpu = Some(gpu.clone());
    });
    (lod, gpu)
}
fn report(lod: &Lod, what: &str, time: std::time::Duration) {
    let p = lod.pages.borrow();
    let sum = |f: &dyn Fn(&Page) -> u64| p.iter().map(|p| f(p)).sum::<u64>();
    eprintln!(
        "LOD {what}: pages {} clusters {} groups {} ({} switch at once) vertices {:.1} MB changes {:.1} MB indices {:.1} MB in {time:?}",
        p.len(), sum(&|p| p.clusters.len() as u64), sum(&|p| p.groups.len() as u64), sum(&|p| p.groups.iter().filter(|g| g.start >= dag::SNAP).count() as u64), sum(&|p| p.v.length()) as f64 / 1e6,
        sum(&|p| p.m.length()) as f64 / 1e6, sum(&|p| p.ix.len() as u64 * 4) as f64 / 1e6
    );
}
fn load(d: &DeviceRef) {
    let now = std::time::Instant::now();
    let ids: Vec<usize> = (0..23).collect();
    let sources = parallel(&ids, 12, |&i| Source::load(i));
    let (lod, gpu) = open(d, sources.iter().map(|s| s.tris.len() as u64).sum());
    let work: Vec<_> = ids.iter().zip(&sources).collect();
    let (device, store) = (Send1(d), gpu.store.clone());
    let device = &device;
    for p in parallel(&work, 12, |&(&i, s)| Send1(Page::new(device.0, i, s, &store).expect("room for all pages"))) {
        gpu.publish(&p.0);
        lod.pages.borrow_mut().push(Rc::new(p.0));
    }
    report(&lod, "loaded", now.elapsed());
}

#[test]
#[ignore = "writes the shipped city pages for the offline LOD laboratory"]
fn lod01_dump() {
    let mut city = crate::world::map_settlements(true, Default::default(), Some(127));
    let mut n = 0;
    crate::world::kovik::districts(&mut city, |m| {
        n += 1;
        dump(n, &m);
    });
    dump(0, &city);
    dump(99, &crate::world::terrain_for(Default::default()).0);
    eprintln!("{n} district pages, base {} triangles", city.indices.len() / 3);
}

/// Writes the hierarchies in the form that the client reads.
#[test]
#[ignore = "offline packer, no GPU"]
fn lod01_pack() {
    let out = std::path::PathBuf::from(std::env::var("LOD_FAR").unwrap());
    std::fs::create_dir_all(&out).unwrap();
    let pages: Vec<usize> = (0..23).collect();
    println!("page,shipping_vertices,extra_vertices,triangles,groups,batches,clusters,raw_mb,file_mb,by_level");
    let lines = parallel(&pages, 12, |&id| {
        let s = Source::load(id);
        let raw = raw_indices(id);
        let p = distill(id, &s, &raw);
        let bytes = p.write();
        // Read it back the way the client does.
        std::fs::write(out.join(format!("page{id:02}.far")), &bytes).unwrap();
        let f = super::distant::Sealed::open(out.join(format!("page{id:02}.far"))).unwrap();
        assert!(f.matches(id, &s.vertices, &raw));
        let (mut extra, mut index) = (vec![0; p.extra.len()], vec![0; p.index.len()]);
        let (g, b, c) = f.unpack(&mut extra, &mut index).unwrap();
        assert!(g == p.groups && b == p.batches && c == p.clusters && extra == p.extra && index == p.index);
        format!("{id},{},{},{},{},{},{},{:.2},{:.2}", p.vertices, p.extra.len() / p.stride as usize, p.index.len() / 3, p.groups.len(), p.batches.len(), p.clusters.len(),
            (p.index.len() * 4 + p.extra.len()) as f64 / 1e6, bytes.len() as f64 / 1e6)
    });
    for l in lines { println!("{l}"); }
}
fn raw_indices(id: usize) -> Vec<u32> {
    let root = std::path::PathBuf::from(std::env::var("LOD_DATA").expect("LOD_DATA"));
    let raw = std::fs::read(root.join(format!("pages/page{id:02}.bin"))).unwrap();
    let u = |o: usize| u32::from_le_bytes(raw[o..o + 4].try_into().unwrap()) as usize;
    collect(&raw[20 + u(8) * 44..][..u(12) * 4])
}
/// One page for the client: vertices that the shipping mesh has are taken
/// from there, and clusters that always switch together lie side by side.
fn distill(id: usize, s: &Source, raw: &[u32]) -> super::distant::Pack {
    use super::distant::{Batch, Pack, NONE};
    let facade = id != 0;
    let stride = if facade { 24 } else { 28 };
    let encode = |v: &Vertex| {
        let mut key = [0u8; 28];
        if facade {
            key[..24].copy_from_slice(bytemuck::bytes_of(&FacadeVertex::encode(v)));
        } else {
            key.copy_from_slice(bytemuck::bytes_of(&SurveyVertex::quantize(v)));
        }
        key
    };
    let mut map: HashMap<[u8; 28], u32, BuildHasherDefault<Mix>> = HashMap::with_capacity_and_hasher(s.vertices.len(), Default::default());
    for (k, v) in s.vertices.iter().enumerate() {
        map.entry(encode(v)).or_insert(k as u32);
    }
    let dry = |c: &Cluster| {
        s.tris[c.first as usize..(c.first + c.count) as usize].iter().all(|t| {
            s.corners(t).iter().all(|v| v.p[1] > 1. && matches!(v.part, 0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.))
        })
    };
    let spread = |v: f32, lo: f32, hi: f32| {
        let q = ((v - lo) / (hi - lo).max(1.) * 1023.) as u64;
        (0..10).fold(0, |n, b| n | (q >> b & 1) << (3 * b))
    };
    let (lo, hi) = s.clusters.iter().fold(([f32::MAX; 3], [f32::MIN; 3]), |(lo, hi), c| {
        (std::array::from_fn(|i| lo[i].min(c.bounds.c[i])), std::array::from_fn(|i| hi[i].max(c.bounds.c[i])))
    });
    let morton = |c: &Cluster| (0..3).map(|i| spread(c.bounds.c[i], lo[i], hi[i]) << i).sum::<u64>();
    let mut order: Vec<(bool, &Cluster)> = s.clusters.iter().filter(|c| c.count > 0).map(|c| (!dry(c), c)).collect();
    order.sort_by_key(|(wet, c)| (*wet, c.level, c.up, c.down, morton(c)));
    let mut p = Pack { page: id as u32, vertices: s.vertices.len() as u32, indices: raw.len() as u32, crc: super::distant::crc(&s.vertices, raw), stride: stride as u32, ..Default::default() };
    p.groups = s.groups.iter().map(|g| [g.sphere.c[0], g.sphere.c[1], g.sphere.c[2], g.sphere.r, g.error]).collect();
    let name = |g: u32| if g == u32::MAX { NONE } else { g };
    let mut k = 0;
    while k < order.len() {
        let (wet, c) = order[k];
        let n = order[k..].iter().take(BATCH).take_while(|(w, o)| (*w, o.level, o.up, o.down) == (wet, c.level, c.up, c.down)).count();
        let own: Vec<Sphere> = order[k..k + n].iter().map(|o| o.1.bounds).collect();
        p.batches.push(Batch { sphere: around(&own), down: name(c.down), up: name(c.up), first: k as u32, n: n as u32 });
        p.dry += u32::from(!wet);
        k += n;
    }
    let mut more = 0u32;
    for (_, c) in &order {
        // In the order of the shipping mesh neighbours have close numbers,
        // which makes the file smaller.
        let mut own: Vec<&[u32; 4]> = s.tris[c.first as usize..(c.first + c.count) as usize].iter().collect();
        own.sort_by_key(|t| if t[3] == u32::MAX { t[0] } else { s.sample[t[3] as usize] & !city::FIXED });
        for t in own {
            if t[3] == u32::MAX {
                p.index.extend(&t[..3]);
                continue;
            }
            for v in s.corners(t) {
                let key = encode(&v);
                let next = s.vertices.len() as u32 + more;
                p.index.push(*map.entry(key).or_insert_with(|| {
                    more += 1;
                    p.extra.extend(&key[..stride]);
                    next
                }));
            }
        }
        let b = c.bounds;
        p.clusters.push(([b.c[0], b.c[1], b.c[2], b.r], (p.index.len() / 3) as u32));
    }
    p
}
/// Clusters per batch at most. Larger sets never change over together with
/// anything, they are only too wide to be in sight as a whole.
const BATCH: usize = 16;
/// A sphere around spheres, slightly too large rather than too small.
fn around(own: &[Sphere]) -> [f32; 4] {
    let (lo, hi) = own.iter().fold(([f32::MAX; 3], [f32::MIN; 3]), |(lo, hi), s| {
        (std::array::from_fn(|i| lo[i].min(s.c[i] - s.r)), std::array::from_fn(|i| hi[i].max(s.c[i] + s.r)))
    });
    let c: [f32; 3] = std::array::from_fn(|i| (lo[i] + hi[i]) * 0.5);
    let r = own.iter().map(|s| (0..3).map(|i| (s.c[i] - c[i]).powi(2)).sum::<f32>().sqrt() + s.r).fold(0., f32::max);
    [c[0], c[1], c[2], r * 1.0001 + 1e-3]
}

#[path = "lod01_gpu.rs"]
mod gpu;
#[path = "lod01_live.rs"]
mod live;
#[path = "lod01_runs.rs"]
mod runs;
