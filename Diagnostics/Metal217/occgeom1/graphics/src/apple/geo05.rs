//! GEO05 · bench/render031. Main-view static city geometry: order-preserving
//! frustum rejection of contiguous index segments inside each parent batch.
//!
//! SKYARC_GEO05         off (default) | observe | skip
//! SKYARC_GEO05_SEG     triangles per fine segment (default 2048, 16..=1048576)
//! SKYARC_GEO05_GROUP   fine segments per coarse group (default 8, 1..=4096)
//! SKYARC_GEO05_MINGAP  skip: an interior candidate run shorter than this many
//!                      triangles is drawn, so it does not split a draw
//!                      (default 1024, 0 = reject every proved run)
//! SKYARC_GEO05_QUERY   observe: 1 (default) adds a Counting visibility query
//!                      per candidate run; 0 keeps the original commands
//! SKYARC_GEO05_AUDIT   skip: candidate triangles re-verified per frame from
//!                      the GPU buffers (default 0)
//! SKYARC_GEO05_OUT     existing directory for CSV output (optional)
//!
//! Any unknown or out-of-range value turns the whole module off.
//!
//! off      Scene keeps the original loop verbatim. No table is built and no
//!          per-frame work is done.
//! observe  Nothing is skipped. Every candidate triangle is re-verified on the
//!          CPU vertex by vertex (clip = vp * (p - origin), the vertex
//!          function's own formula, from the bytes the GPU reads) and, with
//!          QUERY=1, drawn as its own command under a Counting visibility
//!          query. Any failing vertex test or any GPU sample is a
//!          misjudgement: stderr "GEO05 MISJUDGE", a MISJUDGE file, poisoned.
//! skip     Only segments proved outside one clip plane of this frame are
//!          omitted. A poisoned run (audit failure) returns to the original
//!          loop for the rest of the process.
//!
//! What is proved. A segment's bounds are the exact min/max of every vertex
//! position its indices reference, read from the shared Metal buffers the
//! main pass draws. If the whole box lies more than a margin outside one of
//! the six clip half-spaces (-w<=x<=w, -w<=y<=w, 0<=z<=w), every vertex of
//! every triangle is outside that half-space, so none produces a fragment,
//! whatever the depth state or submission order. The remaining triangles keep
//! their relative order; adjacent surviving ranges are merged as subset() does.
//!
//! Moving, swaying or footprint-scaled parts (place() branches 4, 6, 10..57,
//! 70..83, 87, 88), non-finite positions, bad indices and stale tables are
//! never proved: those segments or tiles are always drawn.
//!
//! Untouched: the parent tile gate (visible && range), district sunlight,
//! planar reflection, RT acceleration structures and hit tables, the city
//! initialisation pass, traffic, terrain, and every shader. Nothing here reads
//! a previous frame, a camera id, a period, a fixed location or a screen size.
use super::geometry::{Geometry, FACADE_STRIDE, SURVEY_STRIDE};
use crate::world::survey::{FacadeVertex, SurveyVertex};
use crate::world::Tile;
use glam::{Mat4, Vec3, Vec4};
use metal::{
    Buffer, BufferRef, CommandBuffer, CommandBufferRef, DeviceRef, MTLCommandBufferStatus,
    MTLResourceOptions, MTLVisibilityResultMode, RenderCommandEncoderRef,
};
use std::{
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    ops::Range,
    path::PathBuf,
    sync::OnceLock,
    time::{Duration, Instant},
};

// The byte layout read below is the one the vertex descriptors declare:
// Float3 position at 0, Char4 normal and class at 12 (class byte at 15).
const _: () = assert!(
    SURVEY_STRIDE == 28
        && FACADE_STRIDE == 24
        && std::mem::offset_of!(SurveyVertex, xyz) == 0
        && std::mem::offset_of!(SurveyVertex, normal_class) == 12
        && std::mem::offset_of!(FacadeVertex, xyz) == 0
);

// ---------------------------------------------------------------------------
// Configuration

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Mode {
    Off,
    Observe,
    Skip,
}

pub(super) const DEFAULT_SEG: u32 = 2048;
pub(super) const DEFAULT_GROUP: u32 = 8;
pub(super) const DEFAULT_MINGAP: u32 = 1024;

#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) struct Config {
    pub mode: Mode,
    pub seg: u32,
    pub group: u32,
    pub mingap: u32,
    pub query: bool,
    pub audit: u32,
    pub out: Option<PathBuf>,
}

fn number(
    get: &impl Fn(&str) -> Option<String>,
    key: &str,
    default: u32,
    lo: u32,
    hi: u32,
) -> Result<u32, String> {
    match get(key) {
        None => Ok(default),
        Some(s) if s.trim().is_empty() => Ok(default),
        Some(s) => match s.trim().parse::<u32>() {
            Ok(n) if (lo..=hi).contains(&n) => Ok(n),
            _ => Err(format!("{key}={s:?} is not in {lo}..={hi}")),
        },
    }
}

impl Config {
    pub(super) fn off() -> Self {
        Self {
            mode: Mode::Off,
            seg: DEFAULT_SEG,
            group: DEFAULT_GROUP,
            mingap: DEFAULT_MINGAP,
            query: true,
            audit: 0,
            out: None,
        }
    }

    /// Every unknown or out-of-range value falls back to the original path.
    pub(super) fn from_env(get: impl Fn(&str) -> Option<String>) -> Self {
        let mode = match get("SKYARC_GEO05").as_deref().map(str::trim) {
            None | Some("") | Some("off") | Some("0") => return Self::off(),
            Some("observe") => Mode::Observe,
            Some("skip") => Mode::Skip,
            Some(other) => {
                eprintln!("GEO05 SKYARC_GEO05={other:?} unrecognised; using off");
                return Self::off();
            }
        };
        let parsed = (|| -> Result<Self, String> {
            Ok(Self {
                mode,
                seg: number(&get, "SKYARC_GEO05_SEG", DEFAULT_SEG, 16, 1 << 20)?,
                group: number(&get, "SKYARC_GEO05_GROUP", DEFAULT_GROUP, 1, 4096)?,
                mingap: number(&get, "SKYARC_GEO05_MINGAP", DEFAULT_MINGAP, 0, 1 << 30)?,
                query: number(&get, "SKYARC_GEO05_QUERY", 1, 0, 1)? == 1,
                audit: number(&get, "SKYARC_GEO05_AUDIT", 0, 0, 1 << 24)?,
                out: get("SKYARC_GEO05_OUT")
                    .filter(|s| !s.trim().is_empty())
                    .map(PathBuf::from),
            })
        })();
        match parsed {
            Ok(c) => c,
            Err(e) => {
                eprintln!("GEO05 {e}; using off");
                Self::off()
            }
        }
    }
}

pub(super) fn config() -> &'static Config {
    static CONFIG: OnceLock<Config> = OnceLock::new();
    CONFIG.get_or_init(|| Config::from_env(|k| std::env::var(k).ok()))
}

// ---------------------------------------------------------------------------
// The bytes the main-pass vertex function reads.

/// Class bytes whose position place() leaves at the stored vertex. Same set
/// as world::survey::static_dry (127 unpacks to part 3.5). place() moves 4
/// (lamps), 6, 10..57 (parks), 70..83 (boats), 87 and 88; patch.py verifies
/// those branches in the WGSL and check_msl() in every loaded MSL library.
fn static_class(class: i8) -> bool {
    matches!(class, 0 | 1 | 3 | 7 | 8 | 9 | 85 | 86 | 89 | 90 | 127)
}

pub(super) struct Source<'a> {
    verts: &'a [u8],
    stride: usize,
    facade: bool,
    index: &'a [u8],
    width: usize,
}

/// # Safety
/// `b` must be CPU-visible and not written while the slice is alive.
unsafe fn bytes(b: &BufferRef) -> Option<&[u8]> {
    let p = b.contents() as *const u8;
    if p.is_null() {
        return None;
    }
    // SAFETY: shared storage of `length()` bytes, per the caller's contract.
    Some(unsafe { std::slice::from_raw_parts(p, b.length() as usize) })
}

impl<'a> Source<'a> {
    pub(super) fn new(verts: &'a [u8], facade: bool, index: &'a [u8], width: usize) -> Option<Self> {
        if width != 2 && width != 4 {
            return None;
        }
        let stride = (if facade { FACADE_STRIDE } else { SURVEY_STRIDE }) as usize;
        Some(Self { verts, stride, facade, index, width })
    }

    /// City pages are written once by Geometry::page into shared buffers and
    /// never written again by the CPU or the GPU.
    pub(super) fn of(m: &'a Geometry) -> Option<Self> {
        let (i, width) = m.geo05_indices();
        // SAFETY: see above; the slices do not outlive `m`.
        let verts = unsafe { bytes(&m.v) }?;
        let index = unsafe { bytes(i) }?;
        Self::new(verts, m.facade, index, width as usize)
    }

    fn indices(&self) -> usize {
        self.index.len() / self.width
    }

    fn index(&self, k: usize) -> Option<u32> {
        let a = k.checked_mul(self.width)?;
        let b = self.index.get(a..a.checked_add(self.width)?)?;
        Some(if self.width == 2 {
            u32::from(u16::from_ne_bytes([b[0], b[1]]))
        } else {
            u32::from_ne_bytes([b[0], b[1], b[2], b[3]])
        })
    }

    /// Clip-space input position of vertex `i` if place() leaves it at rest.
    fn rest(&self, i: u32) -> Option<Vec3> {
        let a = (i as usize).checked_mul(self.stride)?;
        let v = self.verts.get(a..a.checked_add(self.stride)?)?;
        let f = |o: usize| f32::from_ne_bytes([v[o], v[o + 1], v[o + 2], v[o + 3]]);
        let p = Vec3::new(f(0), f(4), f(8));
        // facade_vs always passes class 127 (part 3.5).
        let fixed = self.facade || static_class(v[15] as i8);
        (fixed && p.is_finite()).then_some(p)
    }
}

// ---------------------------------------------------------------------------
// Tables: parent tile -> coarse groups -> fine segments, built once from the
// page's own buffers. A segment never mixes proved and unproved triangles.

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Bounds {
    pub lo: Vec3,
    pub hi: Vec3,
}

impl Bounds {
    pub(super) const EMPTY: Self = Self {
        lo: Vec3::new(f32::INFINITY, f32::INFINITY, f32::INFINITY),
        hi: Vec3::new(f32::NEG_INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY),
    };
    fn add(&mut self, p: Vec3) {
        self.lo = self.lo.min(p);
        self.hi = self.hi.max(p);
    }
    fn union(&mut self, o: &Self) {
        self.lo = self.lo.min(o.lo);
        self.hi = self.hi.max(o.hi);
    }
    pub(super) fn valid(&self) -> bool {
        self.lo.is_finite() && self.hi.is_finite() && self.lo.cmple(self.hi).all()
    }
}

#[derive(Clone, Debug)]
pub(super) struct Seg {
    pub start: u32,
    pub end: u32,
    pub b: Bounds,
    pub proven: bool,
}

#[derive(Clone, Debug)]
pub(super) struct Group {
    pub segs: Range<u32>,
    pub b: Bounds,
    pub proven: u32,
    pub unknown_tris: u32,
}

#[derive(Clone, Debug)]
pub(super) struct TileRec {
    pub far: Range<u32>,
    pub groups: Range<u32>,
    pub b: Bounds,
    pub proven: u32,
    pub segs: u32,
    pub unknown_tris: u32,
}

#[derive(Clone, Debug, Default)]
pub(super) struct Table {
    pub tiles: Vec<TileRec>,
    pub groups: Vec<Group>,
    pub segs: Vec<Seg>,
    pub tris: u64,
    pub tris_proven: u64,
    pub tiles_bad: u64,
}

impl Table {
    pub(super) fn bytes(&self) -> u64 {
        (self.tiles.capacity() * std::mem::size_of::<TileRec>()
            + self.groups.capacity() * std::mem::size_of::<Group>()
            + self.segs.capacity() * std::mem::size_of::<Seg>()) as u64
    }
    fn range(&self, segs: &Range<u32>) -> Range<u32> {
        match (self.segs.get(segs.start as usize), segs.end.checked_sub(1).and_then(|e| self.segs.get(e as usize))) {
            (Some(a), Some(b)) if segs.start < segs.end => a.start..b.end,
            _ => 0..0,
        }
    }
}

pub(super) fn build_table(src: &Source<'_>, tiles: &[Tile], seg: u32, group: u32) -> Table {
    let seg = seg.max(1);
    let group = group.max(1) as usize;
    let n = src.indices();
    let mut out = Table::default();
    for t in tiles {
        let far = t.far.clone();
        let g0 = out.groups.len() as u32;
        let ok = far.start < far.end && (far.end as usize) <= n && far.len() % 3 == 0;
        out.tris += far.len() as u64 / 3;
        if !ok {
            out.tiles_bad += u64::from(far.start != far.end);
            let unknown_tris = (far.len() / 3) as u32;
            out.tiles.push(TileRec { far, groups: g0..g0, b: Bounds::EMPTY, proven: 0, segs: 0, unknown_tris });
            continue;
        }
        let s0 = out.segs.len();
        let mut cur: Option<Seg> = None;
        let mut k = far.start;
        while k < far.end {
            let mut b = Bounds::EMPTY;
            let mut proven = true;
            for j in 0..3 {
                match src.index((k + j) as usize).and_then(|i| src.rest(i)) {
                    Some(p) => b.add(p),
                    None => proven = false,
                }
            }
            let extend = cur
                .as_ref()
                .is_some_and(|c| c.proven == proven && (c.end - c.start) / 3 < seg);
            if extend {
                if let Some(c) = cur.as_mut() {
                    c.end = k + 3;
                    if proven {
                        c.b.union(&b);
                    }
                }
            } else {
                if let Some(c) = cur.take() {
                    out.segs.push(c);
                }
                cur = Some(Seg { start: k, end: k + 3, b: if proven { b } else { Bounds::EMPTY }, proven });
            }
            k += 3;
        }
        if let Some(c) = cur.take() {
            out.segs.push(c);
        }
        let s1 = out.segs.len();
        let mut tb = Bounds::EMPTY;
        let (mut tp, mut tu) = (0u32, 0u32);
        let mut a = s0;
        while a < s1 {
            let e = (a + group).min(s1);
            let mut gb = Bounds::EMPTY;
            let (mut gp, mut gu) = (0u32, 0u32);
            for s in &out.segs[a..e] {
                let tris = (s.end - s.start) / 3;
                if s.proven {
                    gb.union(&s.b);
                    gp += 1;
                    out.tris_proven += u64::from(tris);
                } else {
                    gu += tris;
                }
            }
            tb.union(&gb);
            tp += gp;
            tu += gu;
            out.groups.push(Group { segs: (a as u32)..(e as u32), b: gb, proven: gp, unknown_tris: gu });
            a = e;
        }
        out.tiles.push(TileRec {
            far,
            groups: g0..(out.groups.len() as u32),
            b: tb,
            proven: tp,
            segs: (s1 - s0) as u32,
            unknown_tris: tu,
        });
    }
    out
}

/// Identity of the buffers and tile list a table was built from. A page whose
/// identity changed is drawn by the original rule. `sample` hashes 64 evenly
/// spaced vertex and index records, so a page rebuilt into a recycled
/// allocation of the same size is also caught (defence in depth: any future
/// city edit must rebuild the tables in the same snapshot swap).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) struct Ident {
    v: usize,
    v_len: u64,
    i: usize,
    i_len: u64,
    width: u64,
    len: u32,
    tiles: usize,
    facade: bool,
    sample: u64,
}

const SAMPLES: usize = 64;

fn fnv(mut h: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3);
    }
    h
}

/// Hash of `SAMPLES` evenly spaced records of `stride` bytes.
pub(super) fn sample(data: &[u8], stride: usize) -> u64 {
    let mut h = fnv(0xcbf2_9ce4_8422_2325, &(data.len() as u64).to_ne_bytes());
    let n = if stride == 0 { 0 } else { data.len() / stride };
    if n == 0 {
        return h;
    }
    for k in 0..SAMPLES {
        let r = k * (n - 1) / (SAMPLES - 1);
        if let Some(rec) = data.get(r * stride..r * stride + stride) {
            h = fnv(h, rec);
        }
    }
    h
}

impl Ident {
    fn of(m: &Geometry) -> Self {
        let (i, width) = m.geo05_indices();
        let stride = (if m.facade { FACADE_STRIDE } else { SURVEY_STRIDE }) as usize;
        // SAFETY: as in Source::of; read only for the duration of this call.
        let sample = match (unsafe { bytes(&m.v) }, unsafe { bytes(i) }) {
            (Some(v), Some(x)) => sample(v, stride) ^ sample(x, width as usize).rotate_left(1),
            _ => 0,
        };
        Self {
            v: m.v.contents() as usize,
            v_len: m.v.length(),
            i: i.contents() as usize,
            i_len: i.length(),
            width,
            len: m.len,
            tiles: m.scenery.len(),
            facade: m.facade,
            sample,
        }
    }
}

pub(super) struct Page {
    ident: Ident,
    valid: bool,
    table: Table,
}

// ---------------------------------------------------------------------------
// Clip planes and the box test.

/// Metres. Covers f32 rounding of positions tens of kilometres from origin.
pub(super) const PLANE_MARGIN: f32 = 0.5;
/// Extra margin per metre of distance from the pose origin.
pub(super) const REL_MARGIN: f32 = 1e-5;

/// Near (z <= w) and far (z >= 0) planes of `vp`, normalised like Scene's.
pub(super) fn depth_planes(vp: Mat4) -> [Vec4; 2] {
    let m = vp.transpose();
    [m.w_axis - m.z_axis, m.z_axis].map(|p| p / p.truncate().length().max(1e-5))
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Test {
    /// Entirely outside plane k (0..3 Scene side planes, 4 near, 5 far).
    Outside(u8),
    /// Inside every plane still in the mask.
    Inside,
    /// Planes still to test for children.
    Partial(u8),
}

pub(super) const ALL: u8 = 0x3f;

pub(super) fn test(planes: &[Vec4; 6], mask: u8, b: &Bounds, origin: Vec3) -> Test {
    if !b.valid() || !origin.is_finite() {
        return Test::Partial(mask);
    }
    let lo = b.lo - origin;
    let hi = b.hi - origin;
    let margin = PLANE_MARGIN + REL_MARGIN * lo.abs().max(hi.abs()).max_element();
    let mut left = mask;
    for k in 0..6u8 {
        if mask & (1 << k) == 0 {
            continue;
        }
        let p = planes[k as usize];
        if !p.is_finite() {
            continue;
        }
        let n = p.truncate();
        let positive = n.cmpge(Vec3::ZERO);
        let far = Vec3::select(positive, hi, lo);
        let near = Vec3::select(positive, lo, hi);
        if n.dot(far) + p.w < -margin {
            return Test::Outside(k);
        }
        if n.dot(near) + p.w > margin {
            left &= !(1 << k);
        }
    }
    if left == 0 {
        Test::Inside
    } else {
        Test::Partial(left)
    }
}

/// The vertex function's clip test: all three vertices strictly outside the
/// same clip half-space.
pub(super) fn outside_same_plane(c: &[Vec4; 3]) -> bool {
    let tests: [fn(Vec4) -> bool; 6] = [
        |c: Vec4| c.x < -c.w,
        |c: Vec4| c.x > c.w,
        |c: Vec4| c.y < -c.w,
        |c: Vec4| c.y > c.w,
        |c: Vec4| c.z > c.w,
        |c: Vec4| c.z < 0.,
    ];
    tests.iter().any(|f| c.iter().all(|&v| f(v)))
}

/// Re-verify every triangle of `r` from the GPU bytes. Returns (checked,
/// failed, first failing index position).
pub(super) fn verify_range(src: &Source<'_>, r: Range<u32>, vp: Mat4, origin: Vec3) -> (u64, u64, Option<u32>) {
    let (mut checked, mut failed, mut first) = (0u64, 0u64, None);
    for k in r.step_by(3) {
        checked += 1;
        let mut c = [Vec4::ZERO; 3];
        let mut ok = true;
        for (j, slot) in c.iter_mut().enumerate() {
            match src.index(k as usize + j).and_then(|i| src.rest(i)) {
                Some(p) => *slot = vp * (p - origin).extend(1.),
                None => ok = false,
            }
        }
        if !ok || !outside_same_plane(&c) {
            failed += 1;
            first = first.or(Some(k));
        }
    }
    (checked, failed, first)
}

// ---------------------------------------------------------------------------
// Planning (pure, no Metal).

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Kind {
    Draw,
    Cand,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) struct Piece {
    pub r: Range<u32>,
    pub kind: Kind,
}

fn push(out: &mut Vec<Piece>, r: Range<u32>, kind: Kind) {
    if r.is_empty() {
        return;
    }
    if let Some(last) = out.last_mut() {
        if last.kind == kind && last.r.end == r.start {
            last.r.end = r.end;
            return;
        }
    }
    out.push(Piece { r, kind });
}

#[derive(Clone, Copy, Default, Debug)]
pub(super) struct Stats {
    pub pages: u64,
    pub pages_fallback: u64,
    pub tiles: u64,
    pub tiles_stale: u64,
    pub tiles_unproven: u64,
    pub tiles_inside: u64,
    pub tiles_outside: u64,
    pub tiles_partial: u64,
    pub groups_tested: u64,
    pub segs_tested: u64,
    pub box_tests: u64,
    pub tris_orig: u64,
    pub tris_unproven: u64,
    pub tris_cand: u64,
    pub tris_skipped: u64,
    pub tris_drawn: u64,
    pub segs_cand: u64,
    pub runs_cand: u64,
    pub runs_skipped: u64,
    pub runs_gap_kept: u64,
    pub draws_orig: u64,
    pub draws_issued: u64,
    pub plane_tris: [u64; 6],
    pub probes: u64,
    pub unverified_probes: u64,
    pub verify_tris: u64,
    pub verify_failed: u64,
    pub audit_tris: u64,
    pub audit_failed: u64,
}

fn cand(st: &mut Stats, out: &mut Vec<Piece>, r: Range<u32>, k: u8, segs: u64) {
    let tris = u64::from(r.end - r.start) / 3;
    st.tris_cand += tris;
    st.segs_cand += segs;
    st.plane_tris[usize::from(k).min(5)] += tris;
    push(out, r, Kind::Cand);
}

/// Every segment of `segs`: proved ones become candidates of plane k.
fn reject(table: &Table, segs: Range<u32>, proven: u32, unknown_tris: u32, k: u8, out: &mut Vec<Piece>, st: &mut Stats) {
    if proven == segs.end - segs.start {
        let r = table.range(&segs);
        cand(st, out, r, k, u64::from(proven));
        return;
    }
    st.tris_unproven += u64::from(unknown_tris);
    for s in &table.segs[segs.start as usize..segs.end as usize] {
        if s.proven {
            cand(st, out, s.start..s.end, k, 1);
        } else {
            push(out, s.start..s.end, Kind::Draw);
        }
    }
}

fn plan_group(table: &Table, g: &Group, mask: u8, planes: &[Vec4; 6], origin: Vec3, out: &mut Vec<Piece>, st: &mut Stats) {
    if g.proven == 0 {
        st.tris_unproven += u64::from(g.unknown_tris);
        push(out, table.range(&g.segs), Kind::Draw);
        return;
    }
    st.groups_tested += 1;
    st.box_tests += 1;
    match test(planes, mask, &g.b, origin) {
        Test::Inside => {
            st.tris_unproven += u64::from(g.unknown_tris);
            push(out, table.range(&g.segs), Kind::Draw);
        }
        Test::Outside(k) => reject(table, g.segs.clone(), g.proven, g.unknown_tris, k, out, st),
        Test::Partial(m) => {
            for s in &table.segs[g.segs.start as usize..g.segs.end as usize] {
                if !s.proven {
                    st.tris_unproven += u64::from(s.end - s.start) / 3;
                    push(out, s.start..s.end, Kind::Draw);
                    continue;
                }
                st.segs_tested += 1;
                st.box_tests += 1;
                match test(planes, m, &s.b, origin) {
                    Test::Outside(k) => cand(st, out, s.start..s.end, k, 1),
                    _ => push(out, s.start..s.end, Kind::Draw),
                }
            }
        }
    }
}

/// Pieces of one parent tile, in index order, covering exactly `t.far`.
pub(super) fn plan_tile(
    table: &Table,
    ti: usize,
    t: &Tile,
    planes: &[Vec4; 6],
    origin: Vec3,
    out: &mut Vec<Piece>,
    st: &mut Stats,
) {
    let tris = t.far.len() as u64 / 3;
    st.tiles += 1;
    st.tris_orig += tris;
    let rec = match table.tiles.get(ti) {
        Some(r) if r.far == t.far => r,
        _ => {
            st.tiles_stale += 1;
            st.tris_unproven += tris;
            push(out, t.far.clone(), Kind::Draw);
            return;
        }
    };
    if rec.proven == 0 {
        st.tiles_unproven += 1;
        st.tris_unproven += tris;
        push(out, rec.far.clone(), Kind::Draw);
        return;
    }
    st.box_tests += 1;
    match test(planes, ALL, &rec.b, origin) {
        Test::Inside => {
            st.tiles_inside += 1;
            st.tris_unproven += u64::from(rec.unknown_tris);
            push(out, rec.far.clone(), Kind::Draw);
        }
        Test::Outside(k) => {
            st.tiles_outside += 1;
            let first = table.groups.get(rec.groups.start as usize).map_or(0, |g| g.segs.start);
            reject(table, first..first + rec.segs, rec.proven, rec.unknown_tris, k, out, st);
        }
        Test::Partial(mask) => {
            st.tiles_partial += 1;
            for g in &table.groups[rec.groups.start as usize..rec.groups.end as usize] {
                plan_group(table, g, mask, planes, origin, out, st);
            }
        }
    }
}

/// Fallback for a tile without a usable table: drawn as is.
pub(super) fn plan_plain(t: &Tile, out: &mut Vec<Piece>, st: &mut Stats) {
    let tris = t.far.len() as u64 / 3;
    st.tiles += 1;
    st.tiles_stale += 1;
    st.tris_orig += tris;
    st.tris_unproven += tris;
    push(out, t.far.clone(), Kind::Draw);
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) enum Cmd {
    Draw(Range<u32>),
    Probe(Range<u32>),
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) struct Policy {
    pub mode: Mode,
    pub mingap: u32,
    pub query: bool,
}

fn extend(ix: &mut Range<u32>, r: Range<u32>, cmds: &mut Vec<Cmd>) {
    if !ix.is_empty() && ix.end == r.start {
        ix.end = r.end;
    } else {
        if !ix.is_empty() {
            cmds.push(Cmd::Draw(ix.clone()));
        }
        *ix = r;
    }
}

/// Commands for one page. Drawn triangles keep the original relative order;
/// in observe the triangle sequence equals the original exactly.
pub(super) fn emit(pieces: &[Piece], p: Policy, cmds: &mut Vec<Cmd>, skipped: &mut Vec<Range<u32>>, st: &mut Stats) {
    let mut ix: Range<u32> = 0..0;
    for (n, piece) in pieces.iter().enumerate() {
        let r = piece.r.clone();
        let tris = u64::from(r.end - r.start) / 3;
        if piece.kind == Kind::Draw {
            st.tris_drawn += tris;
            extend(&mut ix, r, cmds);
            continue;
        }
        st.runs_cand += 1;
        match p.mode {
            Mode::Skip => {
                let prev = n.checked_sub(1).and_then(|i| pieces.get(i));
                let next = pieces.get(n + 1);
                let interior = prev.is_some_and(|q| q.kind == Kind::Draw && q.r.end == r.start)
                    && next.is_some_and(|q| q.kind == Kind::Draw && q.r.start == r.end);
                if interior && tris < u64::from(p.mingap) {
                    st.runs_gap_kept += 1;
                    st.tris_drawn += tris;
                    extend(&mut ix, r, cmds);
                } else {
                    st.runs_skipped += 1;
                    st.tris_skipped += tris;
                    skipped.push(r);
                }
            }
            Mode::Observe if p.query => {
                st.tris_drawn += tris;
                if !ix.is_empty() {
                    cmds.push(Cmd::Draw(ix.clone()));
                }
                ix = 0..0;
                cmds.push(Cmd::Probe(r));
            }
            _ => {
                st.tris_drawn += tris;
                extend(&mut ix, r, cmds);
            }
        }
    }
    if !ix.is_empty() {
        cmds.push(Cmd::Draw(ix));
    }
}

// ---------------------------------------------------------------------------
// Metal side.

#[derive(Clone, Debug)]
struct Probe {
    page: u32,
    r: Range<u32>,
}

pub(super) struct Frame {
    policy: Policy,
    vp: Mat4,
    origin: Vec3,
    planes: [Vec4; 6],
    audit_left: u64,
    audit_seed: u64,
    vis: Option<Buffer>,
    probes: Vec<Probe>,
    pieces: Vec<Piece>,
    cmds: Vec<Cmd>,
    skipped: Vec<Range<u32>>,
    stats: Stats,
    plan: Duration,
    verify: Duration,
    failures: Vec<String>,
    index: u64,
}

impl Frame {
    /// One city page: same pipeline already bound, same parent gate.
    pub(super) fn page(
        &mut self,
        geo: &State,
        e: &RenderCommandEncoderRef,
        page: usize,
        m: &Geometry,
        mut original: impl FnMut(&Tile) -> bool,
    ) {
        let started = Instant::now();
        self.pieces.clear();
        self.skipped.clear();
        let mut cmds = std::mem::take(&mut self.cmds);
        cmds.clear();
        self.stats.pages += 1;
        let table = geo
            .pages
            .get(page)
            .filter(|p| p.valid && p.ident == Ident::of(m))
            .map(|p| &p.table);
        if table.is_none() {
            self.stats.pages_fallback += 1;
        }
        // draws_orig mirrors scene::subset exactly, empty tiles included.
        let mut ox: Range<u32> = 0..0;
        for (i, t) in m.scenery.iter().enumerate() {
            if !original(t) {
                continue;
            }
            if ox.end != t.far.start {
                self.stats.draws_orig += u64::from(!ox.is_empty());
                ox = t.far.clone();
            } else {
                ox.end = t.far.end;
            }
            match table {
                Some(tb) => plan_tile(tb, i, t, &self.planes, self.origin, &mut self.pieces, &mut self.stats),
                None => plan_plain(t, &mut self.pieces, &mut self.stats),
            }
        }
        self.stats.draws_orig += u64::from(!ox.is_empty());
        emit(&self.pieces, self.policy, &mut cmds, &mut self.skipped, &mut self.stats);
        self.plan += started.elapsed();

        let verifying = self.policy.mode == Mode::Observe || self.audit_left > 0;
        if verifying {
            let started = Instant::now();
            match Source::of(m) {
                Some(src) if self.policy.mode == Mode::Observe => {
                    for p in self.pieces.iter().filter(|p| p.kind == Kind::Cand) {
                        let (c, f, first) = verify_range(&src, p.r.clone(), self.vp, self.origin);
                        self.stats.verify_tris += c;
                        self.stats.verify_failed += f;
                        if let Some(k) = first {
                            self.failures.push(format!(
                                "GEO05 MISJUDGE frame {} page {page} range {}..{} cpu tris {f} first {k}",
                                self.index, p.r.start, p.r.end
                            ));
                        }
                    }
                }
                Some(src) => self.audit(&src, page),
                None => {
                    if self.pieces.iter().any(|p| p.kind == Kind::Cand) {
                        self.failures.push(format!(
                            "GEO05 MISJUDGE frame {} page {page} buffers unreadable",
                            self.index
                        ));
                    }
                }
            }
            self.verify += started.elapsed();
        }

        for c in &cmds {
            self.stats.draws_issued += 1;
            match c {
                Cmd::Draw(r) => m.draw(e, r.clone()),
                Cmd::Probe(r) => match self.slot(page as u32, r) {
                    Some(offset) => {
                        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, offset);
                        m.draw(e, r.clone());
                        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
                    }
                    None => m.draw(e, r.clone()),
                },
            }
        }
        self.cmds = cmds;
    }

    /// Skip mode: re-verify part of this page's skipped triangles.
    fn audit(&mut self, src: &Source<'_>, page: usize) {
        let skipped = std::mem::take(&mut self.skipped);
        for r in skipped.iter().cloned() {
            if self.audit_left == 0 {
                break;
            }
            let tris = u64::from(r.end - r.start) / 3;
            let take = tris.min(self.audit_left);
            let offset = if tris > take { (self.audit_seed % (tris - take + 1)) * 3 } else { 0 };
            let a = r.start + offset as u32;
            let sub = a..a + take as u32 * 3;
            let (c, f, first) = verify_range(src, sub.clone(), self.vp, self.origin);
            self.audit_left -= c.min(self.audit_left);
            self.stats.audit_tris += c;
            self.stats.audit_failed += f;
            if let Some(k) = first {
                self.failures.push(format!(
                    "GEO05 MISJUDGE frame {} page {page} audit {}..{} tris {f} first {k}",
                    self.index, sub.start, sub.end
                ));
            }
        }
        self.skipped = skipped;
    }

    fn slot(&mut self, page: u32, r: &Range<u32>) -> Option<u64> {
        let offset = self.probes.len() as u64 * 8;
        match &self.vis {
            Some(b) if offset + 8 <= b.length() => {
                self.probes.push(Probe { page, r: r.clone() });
                self.stats.probes += 1;
                Some(offset)
            }
            _ => {
                self.stats.unverified_probes += 1;
                None
            }
        }
    }
}

struct Pending {
    cmd: CommandBuffer,
    buf: Buffer,
    probes: Vec<Probe>,
    frame: u64,
}

struct Output {
    dir: PathBuf,
    tag: String,
    frames: BufWriter<File>,
}

#[derive(Default)]
struct Totals {
    frames: u64,
    gpu_frames: u64,
    gpu_unverified_frames: u64,
    probes_checked: u64,
    probe_samples: u64,
    misjudged: u64,
    verify_tris: u64,
    verify_failed: u64,
    audit_tris: u64,
    audit_failed: u64,
    unverified_probes: u64,
    tris_orig: u64,
    tris_cand: u64,
    tris_skipped: u64,
    draws_orig: u64,
    draws_issued: u64,
    plan_us: u64,
    verify_us: u64,
    pages_fallback: u64,
    tiles_stale: u64,
}

#[derive(Default, Clone, Debug)]
struct Built {
    ms: f64,
    pages: u64,
    pages_valid: u64,
    tiles: u64,
    tiles_bad: u64,
    groups: u64,
    segs: u64,
    segs_proven: u64,
    tris: u64,
    tris_proven: u64,
    bytes: u64,
}

/// Per-frame vectors kept between frames (no steady-state allocation).
#[derive(Default)]
struct Spare {
    probes: Vec<Probe>,
    pieces: Vec<Piece>,
    cmds: Vec<Cmd>,
    skipped: Vec<Range<u32>>,
    failures: Vec<String>,
}

pub(super) struct State {
    cfg: Config,
    spare: Spare,
    pages: Vec<Page>,
    built: Built,
    slots: u64,
    poisoned: bool,
    frame: u64,
    pending: Vec<Pending>,
    free: Vec<Buffer>,
    totals: Totals,
    out: Option<Output>,
    out_dir: Option<PathBuf>,
}

const MAX_PENDING: usize = 8;
const MAX_AGE: u64 = 240;
const MAX_SLOTS: u64 = 1 << 20;

impl State {
    /// Called once in Scene::build with the final city pages, before any
    /// GPU use. Off builds nothing.
    pub(super) fn build(pages: &[Geometry]) -> Self {
        Self::with(config().clone(), pages)
    }

    pub(super) fn with(cfg: Config, pages: &[Geometry]) -> Self {
        let mut s = Self {
            out_dir: cfg.out.clone(),
            cfg,
            spare: Spare::default(),
            pages: Vec::new(),
            built: Built::default(),
            slots: 0,
            poisoned: false,
            frame: 0,
            pending: Vec::new(),
            free: Vec::new(),
            totals: Totals::default(),
            out: None,
        };
        if s.cfg.mode == Mode::Off {
            return s;
        }
        let started = Instant::now();
        for m in pages {
            let src = Source::of(m);
            let valid = src.is_some();
            let table = match src {
                Some(src) => build_table(&src, &m.scenery, s.cfg.seg, s.cfg.group),
                None => Table::default(),
            };
            let b = &mut s.built;
            b.pages += 1;
            b.pages_valid += u64::from(valid);
            b.tiles += table.tiles.len() as u64;
            b.tiles_bad += table.tiles_bad;
            b.groups += table.groups.len() as u64;
            b.segs += table.segs.len() as u64;
            b.segs_proven += table.segs.iter().filter(|x| x.proven).count() as u64;
            b.tris += table.tris;
            b.tris_proven += table.tris_proven;
            b.bytes += table.bytes();
            s.pages.push(Page { ident: Ident::of(m), valid, table });
        }
        s.built.bytes += (s.pages.capacity() * std::mem::size_of::<Page>()) as u64;
        s.built.ms = started.elapsed().as_secs_f64() * 1e3;
        s.slots = (s.built.segs + s.built.pages).clamp(1, MAX_SLOTS);
        eprintln!("GEO05 {}", s.describe());
        s
    }

    fn describe(&self) -> String {
        let b = &self.built;
        format!(
            "mode {:?} seg {} group {} mingap {} query {} audit {} | build {:.1} ms, \
             pages {}/{} tiles {} bad {} groups {} segs {} proven {} tris {} proven_tris {} bytes {}",
            self.cfg.mode,
            self.cfg.seg,
            self.cfg.group,
            self.cfg.mingap,
            self.cfg.query,
            self.cfg.audit,
            b.ms,
            b.pages_valid,
            b.pages,
            b.tiles,
            b.tiles_bad,
            b.groups,
            b.segs,
            b.segs_proven,
            b.tris,
            b.tris_proven,
            b.bytes
        )
    }

    /// False in off, and in skip after any audit failure: original loop.
    pub(super) fn active(&self) -> bool {
        match self.cfg.mode {
            Mode::Off => false,
            Mode::Observe => true,
            Mode::Skip => !self.poisoned,
        }
    }

    /// Reads finished counters, then returns a zeroed visibility buffer for
    /// this frame when observe queries are on.
    pub(super) fn prepare(&mut self, d: &DeviceRef) -> Option<Buffer> {
        self.collect();
        if self.cfg.mode != Mode::Observe || !self.cfg.query {
            return None;
        }
        if self.pending.len() >= MAX_PENDING {
            self.totals.gpu_unverified_frames += 1;
            return None;
        }
        let bytes = self.slots * 8;
        let buf = match self.free.pop() {
            Some(b) if b.length() >= bytes => b,
            _ => d.new_buffer(bytes, MTLResourceOptions::StorageModeShared),
        };
        // SAFETY: shared storage, not referenced by any in-flight command buffer.
        unsafe { std::ptr::write_bytes(buf.contents().cast::<u8>(), 0, buf.length() as usize) };
        Some(buf)
    }

    pub(super) fn frame(&mut self, vis: Option<Buffer>, vp: Mat4, origin: Vec3, planes: [Vec4; 6]) -> Frame {
        let audit = if self.cfg.mode == Mode::Skip { u64::from(self.cfg.audit) } else { 0 };
        let mut spare = std::mem::take(&mut self.spare);
        spare.probes.clear();
        spare.failures.clear();
        Frame {
            policy: Policy { mode: self.cfg.mode, mingap: self.cfg.mingap, query: vis.is_some() },
            vp,
            origin,
            planes,
            audit_left: audit,
            audit_seed: self.frame.wrapping_mul(0x9E37_79B9),
            vis,
            probes: spare.probes,
            pieces: spare.pieces,
            cmds: spare.cmds,
            skipped: spare.skipped,
            stats: Stats::default(),
            plan: Duration::ZERO,
            verify: Duration::ZERO,
            failures: spare.failures,
            index: self.frame,
        }
    }

    /// `elapsed`: planning plus encoding of the whole city loop.
    pub(super) fn finish(&mut self, cmd: &CommandBufferRef, mut f: Frame, elapsed: Duration) {
        if let Some(buf) = f.vis.take() {
            if f.probes.is_empty() {
                self.free.push(buf);
            } else {
                self.pending.push(Pending {
                    cmd: cmd.to_owned(),
                    buf,
                    probes: std::mem::take(&mut f.probes),
                    frame: self.frame,
                });
            }
        }
        let s = f.stats;
        let t = &mut self.totals;
        t.frames += 1;
        t.verify_tris += s.verify_tris;
        t.verify_failed += s.verify_failed;
        t.audit_tris += s.audit_tris;
        t.audit_failed += s.audit_failed;
        t.unverified_probes += s.unverified_probes;
        t.tris_orig += s.tris_orig;
        t.tris_cand += s.tris_cand;
        t.tris_skipped += s.tris_skipped;
        t.draws_orig += s.draws_orig;
        t.draws_issued += s.draws_issued;
        t.plan_us += f.plan.as_micros() as u64;
        t.verify_us += f.verify.as_micros() as u64;
        t.pages_fallback += s.pages_fallback;
        t.tiles_stale += s.tiles_stale;
        let row = format!(
            "{},{:?},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
            self.frame,
            self.cfg.mode,
            u8::from(self.poisoned),
            s.pages,
            s.pages_fallback,
            s.tiles,
            s.tiles_stale,
            s.tiles_unproven,
            s.tiles_inside,
            s.tiles_outside,
            s.tiles_partial,
            s.groups_tested,
            s.segs_tested,
            s.box_tests,
            s.tris_orig,
            s.tris_unproven,
            s.tris_cand,
            s.tris_skipped,
            s.tris_drawn,
            s.segs_cand,
            s.runs_cand,
            s.runs_skipped,
            s.runs_gap_kept,
            s.draws_orig,
            s.draws_issued,
            s.plane_tris[0],
            s.plane_tris[1],
            s.plane_tris[2],
            s.plane_tris[3],
            s.plane_tris[4],
            s.plane_tris[5],
            s.probes,
            s.unverified_probes,
            s.verify_tris,
            s.verify_failed,
            s.audit_tris,
            s.audit_failed,
            f.plan.as_micros(),
            f.verify.as_micros(),
            elapsed.as_micros(),
            self.pending.len(),
        );
        if let Some(o) = self.output() {
            let _ = writeln!(o.frames, "{row}");
        }
        let mut failures = std::mem::take(&mut f.failures);
        for line in failures.drain(..) {
            self.misjudge(&line);
        }
        self.spare = Spare {
            probes: std::mem::take(&mut f.probes),
            pieces: std::mem::take(&mut f.pieces),
            cmds: std::mem::take(&mut f.cmds),
            skipped: std::mem::take(&mut f.skipped),
            failures,
        };
        self.frame += 1;
    }

    fn misjudge(&mut self, line: &str) {
        self.totals.misjudged += 1;
        self.poisoned = true;
        eprintln!("{line}");
        if let Some(o) = self.output() {
            let path = o.dir.join(format!("geo05-MISJUDGE-{}.txt", o.tag));
            if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(path) {
                let _ = writeln!(f, "{line}");
            }
        }
    }

    fn collect(&mut self) {
        let mut i = 0;
        while i < self.pending.len() {
            let status = self.pending[i].cmd.status();
            let age = self.frame.saturating_sub(self.pending[i].frame);
            if status == MTLCommandBufferStatus::Completed {
                let p = self.pending.swap_remove(i);
                self.verify_gpu(&p);
                self.free.push(p.buf);
            } else if status == MTLCommandBufferStatus::Error || age > MAX_AGE {
                // Never reuse a buffer whose command buffer did not complete.
                self.pending.swap_remove(i);
                self.totals.gpu_unverified_frames += 1;
            } else {
                i += 1;
            }
        }
    }

    fn verify_gpu(&mut self, p: &Pending) {
        let n = p.probes.len().min(p.buf.length() as usize / 8);
        if n != p.probes.len() {
            self.totals.gpu_unverified_frames+=1;
            self.misjudge(&format!("GEO05 MISJUDGE truncated buffer frame {}",p.frame));
            return;
        }
        // SAFETY: the command buffer completed; shared storage, 8-byte counters.
        let counts = unsafe { std::slice::from_raw_parts(p.buf.contents().cast::<u64>(), n) };
        let mut bad = Vec::new();
        for (probe, &samples) in p.probes.iter().zip(counts) {
            self.totals.probes_checked += 1;
            self.totals.probe_samples += samples;
            if samples > 0 {
                bad.push(format!(
                    "GEO05 MISJUDGE frame {} page {} range {}..{} gpu samples {samples}",
                    p.frame, probe.page, probe.r.start, probe.r.end
                ));
            }
        }
        self.totals.gpu_frames += 1;
        for line in bad {
            self.misjudge(&line);
        }
    }

    fn output(&mut self) -> Option<&mut Output> {
        if self.out.is_none() {
            let dir = self.out_dir.take()?;
            let tag = format!(
                "{}-{}",
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .map_or(0, |d| d.as_millis())
            );
            let path = dir.join(format!("geo05-frames-{tag}.csv"));
            let file = match OpenOptions::new().write(true).create_new(true).open(&path) {
                Ok(f) => f,
                Err(e) => {
                    eprintln!("GEO05 cannot create {path:?}: {e}; output disabled");
                    return None;
                }
            };
            let mut frames = BufWriter::with_capacity(1 << 16, file);
            let _ = writeln!(
                frames,
                "frame,mode,poisoned,pages,pages_fallback,tiles,tiles_stale,tiles_unproven,\
                 tiles_inside,tiles_outside,tiles_partial,groups_tested,segs_tested,box_tests,\
                 tris_orig,tris_unproven,tris_cand,tris_skipped,tris_drawn,segs_cand,runs_cand,\
                 runs_skipped,runs_gap_kept,draws_orig,draws_issued,plane_left_tris,\
                 plane_right_tris,plane_bottom_tris,plane_top_tris,plane_near_tris,plane_far_tris,\
                 probes,unverified_probes,verify_tris,verify_failed,audit_tris,audit_failed,\
                 plan_us,verify_us,loop_us,gpu_pending"
            );
            let _ = std::fs::write(dir.join(format!("geo05-build-{tag}.txt")), self.describe() + "\n");
            self.out = Some(Output { dir, tag, frames });
        }
        self.out.as_mut()
    }
}

impl Drop for State {
    fn drop(&mut self) {
        if self.cfg.mode == Mode::Off {
            return;
        }
        // This test has already waited on each submission, including the last.
        // Never consider a short read or unfinished submission a successful audit.
        self.collect();
        let t = &self.totals;
        let line = format!(
            "GEO05 summary {} | frames {} tris_orig {} tris_cand {} tris_skipped {} draws_orig {} \
             draws_issued {} cpu_verify_tris {} cpu_verify_failed {} gpu_frames {} \
             gpu_unverified_frames {} probes {} probe_samples {} unverified_probes {} audit_tris {} \
             audit_failed {} misjudged {} pages_fallback {} tiles_stale {} plan_us {} verify_us {} \
             in_flight {} poisoned {}",
            self.describe(),
            t.frames,
            t.tris_orig,
            t.tris_cand,
            t.tris_skipped,
            t.draws_orig,
            t.draws_issued,
            t.verify_tris,
            t.verify_failed,
            t.gpu_frames,
            t.gpu_unverified_frames,
            t.probes_checked,
            t.probe_samples,
            t.unverified_probes,
            t.audit_tris,
            t.audit_failed,
            t.misjudged,
            t.pages_fallback,
            t.tiles_stale,
            t.plan_us,
            t.verify_us,
            self.pending.len(),
            self.poisoned
        );
        eprintln!("{line}");
        if let Some(o) = self.out.as_mut() {
            let _ = o.frames.flush();
            let _ = std::fs::write(o.dir.join(format!("geo05-summary-{}.txt", o.tag)), line + "\n");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::Vertex;

    fn tile(id: usize, far: Range<u32>) -> Tile {
        Tile { center: Vec3::ZERO, radius: 1e9, reach: f32::INFINITY, id, far }
    }
    fn vertex(p: Vec3, part: f32) -> Vertex {
        Vertex { p: p.to_array(), n: [0., 1., 0.], paint: [0.; 4], part }
    }
    fn survey(v: &[Vertex]) -> Vec<u8> {
        let packed: Vec<SurveyVertex> = v.iter().map(SurveyVertex::quantize).collect();
        bytemuck::cast_slice(&packed).to_vec()
    }
    fn facade(v: &[Vertex]) -> Vec<u8> {
        let packed: Vec<FacadeVertex> = v.iter().map(FacadeVertex::encode).collect();
        bytemuck::cast_slice(&packed).to_vec()
    }
    fn u16s(i: &[u32]) -> Vec<u8> {
        i.iter().flat_map(|&k| (k as u16).to_ne_bytes()).collect()
    }
    fn u32s(i: &[u32]) -> Vec<u8> {
        i.iter().flat_map(|&k| k.to_ne_bytes()).collect()
    }
    fn camera(eye: Vec3, dir: Vec3) -> (Mat4, [Vec4; 6]) {
        let view = Mat4::look_at_rh(eye, eye + dir, Vec3::Y);
        let vp = Mat4::perspective_infinite_reverse_rh(54f32.to_radians(), 1.42, 0.5) * view;
        let m = vp.transpose();
        let w = m.w_axis;
        let sides = [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
            .map(|p| p / p.truncate().length().max(1e-5));
        let [n, f] = depth_planes(vp);
        (vp, [sides[0], sides[1], sides[2], sides[3], n, f])
    }
    struct Rng(u64);
    impl Rng {
        fn next(&mut self) -> f32 {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (self.0 >> 40) as f32 / (1u64 << 24) as f32
        }
    }
    fn reference_subset(tiles: &[Tile], keep: impl Fn(&Tile) -> bool) -> Vec<Range<u32>> {
        // Verbatim logic of scene::subset, recording instead of drawing.
        let mut out = Vec::new();
        let mut ix: Range<u32> = 0..0;
        for t in tiles.iter().filter(|t| keep(t)) {
            if ix.end != t.far.start {
                if !ix.is_empty() {
                    out.push(ix.clone());
                }
                ix = t.far.clone()
            } else {
                ix.end = t.far.end;
            }
        }
        if !ix.is_empty() {
            out.push(ix);
        }
        out
    }
    fn triangles(cmds: &[Cmd]) -> Vec<u32> {
        cmds.iter()
            .flat_map(|c| match c {
                Cmd::Draw(r) | Cmd::Probe(r) => r.clone().step_by(3),
            })
            .collect()
    }
    fn plan(table: &Table, tiles: &[Tile], keep: impl Fn(&Tile) -> bool, planes: &[Vec4; 6], p: Policy) -> (Vec<Piece>, Vec<Cmd>, Vec<Range<u32>>, Stats) {
        let mut pieces = Vec::new();
        let mut st = Stats::default();
        for (i, t) in tiles.iter().enumerate() {
            if keep(t) {
                plan_tile(table, i, t, planes, Vec3::ZERO, &mut pieces, &mut st);
            }
        }
        let (mut cmds, mut skipped) = (Vec::new(), Vec::new());
        emit(&pieces, p, &mut cmds, &mut skipped, &mut st);
        (pieces, cmds, skipped, st)
    }
    const SKIP0: Policy = Policy { mode: Mode::Skip, mingap: 0, query: false };
    const OBSERVE: Policy = Policy { mode: Mode::Observe, mingap: 0, query: true };

    /// Small triangles in rows of 40 (index order is spatially coherent, as
    /// in the survey); one in 37 uses a moving part.
    fn city(rng: &mut Rng, n: usize, extent: f32) -> (Vec<Vertex>, Vec<u32>) {
        let mut v = Vec::new();
        let mut i = Vec::new();
        let row = 40usize;
        let step = extent / row as f32;
        for k in 0..n {
            let (a, b) = ((k % row) as f32, (k / row) as f32);
            let c = Vec3::new(a * step - extent * 0.5, rng.next() * 60., b * step - extent * 0.5);
            let part = if k % 37 == 5 { 88. } else { [0., 3., 3.5, 7., 85.][k % 5] };
            for _ in 0..3 {
                let d = Vec3::new(rng.next(), rng.next(), rng.next()) * 12.;
                i.push(v.len() as u32);
                v.push(vertex(c + d, part));
            }
        }
        (v, i)
    }

    #[test]
    fn config_falls_back_to_off() {
        let env = |pairs: &'static [(&'static str, &'static str)]| {
            move |k: &str| pairs.iter().find(|(a, _)| *a == k).map(|(_, b)| b.to_string())
        };
        assert_eq!(Config::from_env(env(&[])).mode, Mode::Off);
        assert_eq!(Config::from_env(env(&[("SKYARC_GEO05", "maybe")])).mode, Mode::Off);
        assert_eq!(Config::from_env(env(&[("SKYARC_GEO05", "skip"), ("SKYARC_GEO05_SEG", "8")])).mode, Mode::Off);
        assert_eq!(Config::from_env(env(&[("SKYARC_GEO05", "skip"), ("SKYARC_GEO05_SEG", "x")])).mode, Mode::Off);
        assert_eq!(Config::from_env(env(&[("SKYARC_GEO05", "observe"), ("SKYARC_GEO05_QUERY", "2")])).mode, Mode::Off);
        let c = Config::from_env(env(&[("SKYARC_GEO05", "skip"), ("SKYARC_GEO05_SEG", "512"), ("SKYARC_GEO05_MINGAP", "0")]));
        assert_eq!((c.mode, c.seg, c.group, c.mingap, c.audit), (Mode::Skip, 512, DEFAULT_GROUP, 0, 0));
        let c = Config::from_env(env(&[("SKYARC_GEO05", "observe"), ("SKYARC_GEO05_QUERY", "0")]));
        assert_eq!((c.mode, c.query), (Mode::Observe, false));
    }

    #[test]
    fn source_reads_what_the_vertex_function_reads() {
        let v = [
            vertex(Vec3::new(24339.074, 99.29, -17820.), 3.5),
            vertex(Vec3::new(1., 2., 3.), 85.),
            vertex(Vec3::new(1., 2., 3.), 88.),
            vertex(Vec3::new(1., 2., 3.), 4.),
            vertex(Vec3::new(f32::NAN, 2., 3.), 0.),
            vertex(Vec3::new(1., 2., 3.), 3.7),
        ];
        let bytes = survey(&v);
        let idx = u16s(&[0, 1, 2, 3, 4, 5]);
        let s = Source::new(&bytes, false, &idx, 2).unwrap();
        assert_eq!(s.rest(0), Some(Vec3::new(24339.074, 99.29, -17820.)));
        assert_eq!(s.rest(1), Some(Vec3::new(1., 2., 3.)));
        assert_eq!(s.rest(2), None, "sway");
        assert_eq!(s.rest(3), None, "lamp");
        assert_eq!(s.rest(4), None, "NaN");
        assert_eq!(s.rest(5), Some(Vec3::new(1., 2., 3.)), "class byte 3");
        assert_eq!(s.rest(6), None, "out of range");
        assert_eq!(s.index(5), Some(5));
        assert_eq!(s.index(6), None);
        // Facade pages always unpack to 3.5, whatever the material byte.
        let f = facade(&[vertex(Vec3::new(5., 6., 7.), 3.5)]);
        let idx4 = u32s(&[0]);
        let s = Source::new(&f, true, &idx4, 4).unwrap();
        assert_eq!(s.rest(0), Some(Vec3::new(5., 6., 7.)));
        assert!(Source::new(&f, true, &idx4, 3).is_none());
    }

    #[test]
    fn segments_partition_tiles_in_order_with_exact_bounds() {
        let mut rng = Rng(7);
        let (v, i) = city(&mut rng, 900, 3000.);
        let bytes = survey(&v);
        let idx = u32s(&i);
        let src = Source::new(&bytes, false, &idx, 4).unwrap();
        let tiles = vec![tile(0, 0..900), tile(1, 900..900), tile(2, 900..2400), tile(3, 2400..2700)];
        for seg in [16u32, 64, 100, 5000] {
            for group in [1u32, 3, 8] {
                let t = build_table(&src, &tiles, seg, group);
                assert_eq!(t.tiles.len(), tiles.len());
                assert_eq!(t.tiles_bad, 0);
                for (rec, tl) in t.tiles.iter().zip(&tiles) {
                    assert_eq!(rec.far, tl.far);
                    let mut at = tl.far.start;
                    let gs = &t.groups[rec.groups.start as usize..rec.groups.end as usize];
                    let mut tb = Bounds::EMPTY;
                    for g in gs {
                        assert!(g.segs.end - g.segs.start <= group);
                        let mut gb = Bounds::EMPTY;
                        for s in &t.segs[g.segs.start as usize..g.segs.end as usize] {
                            assert_eq!(s.start, at, "contiguous");
                            assert!(s.end > s.start && (s.end - s.start) % 3 == 0);
                            assert!((s.end - s.start) / 3 <= seg);
                            at = s.end;
                            let mut exact = Bounds::EMPTY;
                            let mut all = true;
                            for &k in &i[s.start as usize..s.end as usize] {
                                match src.rest(k) {
                                    Some(p) => exact.add(p),
                                    None => all = false,
                                }
                            }
                            assert_eq!(s.proven, all);
                            if s.proven {
                                assert_eq!(s.b, exact, "exact bounds");
                                gb.union(&s.b);
                            }
                        }
                        if g.proven > 0 {
                            assert_eq!(g.b, gb);
                        }
                        tb.union(&gb);
                    }
                    assert_eq!(at, tl.far.end, "covers the tile");
                    if rec.proven > 0 {
                        assert_eq!(rec.b, tb);
                    }
                }
            }
        }
    }

    #[test]
    fn broken_tiles_are_unproven() {
        let v = [vertex(Vec3::ZERO, 3.), vertex(Vec3::X, 3.), vertex(Vec3::Y, 3.)];
        let bytes = survey(&v);
        let idx = u32s(&[0, 1, 2, 0, 1, 99]);
        let src = Source::new(&bytes, false, &idx, 4).unwrap();
        let t = build_table(&src, &[tile(0, 0..3), tile(1, 3..6), tile(2, 0..9), tile(3, 0..4), tile(4, 3..0)], 16, 2);
        assert_eq!(t.tiles[0].proven, 1);
        assert_eq!(t.tiles[1].proven, 0, "bad index");
        assert_eq!(t.tiles[1].segs, 1);
        assert_eq!(t.tiles[2].proven, 0, "range past the buffer");
        assert_eq!(t.tiles[3].proven, 0, "not a multiple of 3");
        assert_eq!(t.tiles[4].proven, 0, "reversed");
        assert_eq!(t.tiles_bad, 3);
    }

    #[test]
    fn box_test_counterexamples() {
        let (_, planes) = camera(Vec3::new(0., 300., 0.), -Vec3::Z);
        let b = |lo: [f32; 3], hi: [f32; 3]| Bounds { lo: Vec3::from_array(lo), hi: Vec3::from_array(hi) };
        // Below the bottom plane by 200 m: outside.
        assert!(matches!(test(&planes, ALL, &b([-50., -400., -450.], [50., -380., -350.]), Vec3::ZERO), Test::Outside(_)));
        // Straddles the bottom plane by 1 m: kept.
        let edge = 300. - 450. * 27f32.to_radians().tan();
        assert!(!matches!(test(&planes, ALL, &b([-50., -10., -450.], [50., edge + 1., -350.]), Vec3::ZERO), Test::Outside(_)));
        // Behind the camera: only the near plane rejects.
        assert_eq!(test(&planes, ALL, &b([-5000., -100., 10.], [5000., 900., 2000.]), Vec3::ZERO), Test::Outside(4));
        // Contains the eye: kept.
        assert!(!matches!(test(&planes, ALL, &b([-10., 290., -10.], [10., 310., 10.]), Vec3::ZERO), Test::Outside(_)));
        // Within the margin: kept.
        let mut p = planes;
        p[0] = Vec4::new(1., 0., 0., 0.);
        assert!(!matches!(test(&p, 1, &b([-0.4, 0., 0.], [-0.1, 1., 1.]), Vec3::ZERO), Test::Outside(_)));
        // Non-finite planes, bounds or origin never reject.
        let nan = [Vec4::splat(f32::NAN); 6];
        assert!(!matches!(test(&nan, ALL, &b([0.; 3], [1.; 3]), Vec3::ZERO), Test::Outside(_)));
        assert!(!matches!(test(&planes, ALL, &Bounds::EMPTY, Vec3::ZERO), Test::Outside(_)));
        assert!(!matches!(test(&planes, ALL, &b([-50., -400., -450.], [50., -380., -350.]), Vec3::splat(f32::NAN)), Test::Outside(_)));
        // Origin shift: the same box 24 km away is still outside.
        let o = Vec3::new(24_000., 0., -17_000.);
        assert!(matches!(test(&planes, ALL, &b([-50. + o.x, -400., -450. + o.z], [50. + o.x, -380., -350. + o.z]), o), Test::Outside(_)));
        // Well inside: inside.
        assert_eq!(test(&planes, ALL, &b([-5., 295., -100.], [5., 305., -90.]), Vec3::ZERO), Test::Inside);
    }

    #[test]
    fn observe_keeps_the_original_triangle_sequence() {
        let mut rng = Rng(11);
        let (v, i) = city(&mut rng, 3000, 4000.);
        let bytes = survey(&v);
        let idx = u32s(&i);
        let src = Source::new(&bytes, false, &idx, 4).unwrap();
        let tiles: Vec<Tile> = (0..10u32).map(|k| tile(k as usize, k * 900..k * 900 + 900)).collect();
        let keep = |t: &Tile| t.id != 4;
        let table = build_table(&src, &tiles, 32, 4);
        let (vp, planes) = camera(Vec3::new(0., 200., 0.), Vec3::new(0.3, -0.2, -1.));
        let want: Vec<u32> = reference_subset(&tiles, keep).into_iter().flat_map(|r| r.step_by(3)).collect();
        for p in [OBSERVE, Policy { query: false, ..OBSERVE }] {
            let (pieces, cmds, skipped, st) = plan(&table, &tiles, keep, &planes, p);
            assert_eq!(triangles(&cmds), want);
            assert!(skipped.is_empty());
            assert_eq!(st.tris_drawn, st.tris_orig);
            assert!(st.tris_cand > 0, "the camera sees part of the city");
            for piece in pieces.iter().filter(|x| x.kind == Kind::Cand) {
                let (c, f, _) = verify_range(&src, piece.r.clone(), vp, Vec3::ZERO);
                assert!(c > 0 && f == 0);
            }
        }
        let (_, cmds, _, _) = plan(&table, &tiles, keep, &planes, Policy { query: false, ..OBSERVE });
        let orig: Vec<Cmd> = reference_subset(&tiles, keep).into_iter().map(Cmd::Draw).collect();
        assert_eq!(cmds, orig, "QUERY=0 issues the original commands");
    }

    #[test]
    fn skip_omits_only_proved_triangles_and_keeps_order() {
        let mut rng = Rng(23);
        let mut total_skipped = 0;
        for trial in 0..40 {
            let (v, i) = city(&mut rng, 2000, 5000.);
            let bytes = survey(&v);
            let idx = u32s(&i);
            let src = Source::new(&bytes, false, &idx, 4).unwrap();
            let tiles: Vec<Tile> = (0..8u32).map(|k| tile(k as usize, k * 750..k * 750 + 750)).collect();
            let table = build_table(&src, &tiles, [16, 48, 512][trial % 3], [1, 2, 8][trial % 3]);
            let eye = Vec3::new(rng.next() - 0.5, rng.next() * 0.3, rng.next() - 0.5) * 3000.;
            let dir = Vec3::new(rng.next() - 0.5, rng.next() - 0.7, rng.next() - 0.5).try_normalize().unwrap_or(-Vec3::Z);
            let (vp, planes) = camera(eye, dir);
            let keep = |t: &Tile| t.id % 3 != 1;
            let original: Vec<u32> = reference_subset(&tiles, keep).into_iter().flat_map(|r| r.step_by(3)).collect();
            let (_, cmds, skipped, st) = plan(&table, &tiles, keep, &planes, SKIP0);
            let drawn = triangles(&cmds);
            // Order: the drawn sequence is the original minus skipped triangles.
            let gone: std::collections::HashSet<u32> = skipped.iter().flat_map(|r| r.clone().step_by(3)).collect();
            let expect: Vec<u32> = original.iter().copied().filter(|k| !gone.contains(k)).collect();
            assert_eq!(drawn, expect, "trial {trial}");
            assert_eq!(st.tris_skipped + st.tris_drawn, st.tris_orig);
            total_skipped += st.tris_skipped;
            // Every skipped triangle is outside one clip half-space, and static.
            for &k in &gone {
                let c: [Vec4; 3] = std::array::from_fn(|j| {
                    let vert = &v[i[k as usize + j] as usize];
                    assert_ne!(vert.part, 88., "moving part skipped");
                    vp * (Vec3::from_array(vert.p)).extend(1.)
                });
                assert!(outside_same_plane(&c), "trial {trial} triangle {k}");
            }
            // Adjacent survivors are merged: no two draws touch.
            for w in cmds.windows(2) {
                if let (Cmd::Draw(a), Cmd::Draw(b)) = (&w[0], &w[1]) {
                    assert_ne!(a.end, b.start);
                }
            }
        }
        assert!(total_skipped > 0);
    }

    #[test]
    fn mingap_keeps_short_interior_runs() {
        let pieces = vec![
            Piece { r: 0..30, kind: Kind::Draw },
            Piece { r: 30..60, kind: Kind::Cand },  // interior, 10 tris
            Piece { r: 60..90, kind: Kind::Draw },
            Piece { r: 90..300, kind: Kind::Cand }, // trailing
            Piece { r: 600..630, kind: Kind::Cand }, // isolated
            Piece { r: 900..930, kind: Kind::Draw },
        ];
        let mut st = Stats::default();
        let (mut cmds, mut skipped) = (Vec::new(), Vec::new());
        emit(&pieces, Policy { mode: Mode::Skip, mingap: 11, query: false }, &mut cmds, &mut skipped, &mut st);
        assert_eq!(cmds, vec![Cmd::Draw(0..90), Cmd::Draw(900..930)]);
        assert_eq!(skipped, vec![90..300, 600..630]);
        assert_eq!((st.runs_gap_kept, st.runs_skipped), (1, 2));
        let (mut cmds, mut skipped) = (Vec::new(), Vec::new());
        emit(&pieces, Policy { mode: Mode::Skip, mingap: 10, query: false }, &mut cmds, &mut skipped, &mut st);
        assert_eq!(cmds, vec![Cmd::Draw(0..30), Cmd::Draw(60..90), Cmd::Draw(900..930)]);
        let (mut cmds, mut skipped) = (Vec::new(), Vec::new());
        emit(&pieces, OBSERVE, &mut cmds, &mut skipped, &mut st);
        assert_eq!(
            cmds,
            vec![
                Cmd::Draw(0..30),
                Cmd::Probe(30..60),
                Cmd::Draw(60..90),
                Cmd::Probe(90..300),
                Cmd::Probe(600..630),
                Cmd::Draw(900..930)
            ]
        );
        assert!(skipped.is_empty());
    }

    #[test]
    fn stale_or_unproven_tiles_are_drawn_whole() {
        let mut rng = Rng(5);
        let (v, i) = city(&mut rng, 300, 4000.);
        let bytes = survey(&v);
        let idx = u32s(&i);
        let src = Source::new(&bytes, false, &idx, 4).unwrap();
        let tiles = vec![tile(0, 0..450), tile(1, 450..900)];
        let table = build_table(&src, &tiles, 16, 2);
        // Camera far away looking up: everything is outside.
        let (_, planes) = camera(Vec3::new(0., -50_000., 0.), Vec3::new(0., -1., 0.001));
        let (_, _, skipped, _) = plan(&table, &tiles, |_| true, &planes, SKIP0);
        assert!(!skipped.is_empty());
        // A tile list that no longer matches the table is drawn whole.
        let moved = vec![tile(0, 0..447), tile(1, 447..900)];
        let (_, cmds, skipped, st) = plan(&table, &moved, |_| true, &planes, SKIP0);
        assert!(skipped.is_empty());
        assert_eq!(cmds, vec![Cmd::Draw(0..900)]);
        assert_eq!(st.tiles_stale, 2);
    }

    #[test]
    fn content_sample_detects_a_rewrite() {
        let mut rng = Rng(3);
        let (v, _) = city(&mut rng, 400, 3000.);
        let a = survey(&v);
        let mut b = a.clone();
        assert_eq!(sample(&a, 28), sample(&b, 28));
        // Move the first sampled vertex by 1 m.
        let x = f32::from_ne_bytes([b[0], b[1], b[2], b[3]]) + 1.;
        b[..4].copy_from_slice(&x.to_ne_bytes());
        assert_ne!(sample(&a, 28), sample(&b, 28));
        assert_ne!(sample(&a, 28), sample(&a[..a.len() - 28], 28), "length is hashed");
        assert_eq!(sample(&[], 28), sample(&[], 28));
    }

    #[test]
    fn verifier_catches_a_wrong_candidate() {
        let v = [vertex(Vec3::new(0., 300., -100.), 3.), vertex(Vec3::new(1., 300., -100.), 3.), vertex(Vec3::new(0., 301., -100.), 3.)];
        let bytes = survey(&v);
        let idx = u16s(&[0, 1, 2]);
        let src = Source::new(&bytes, false, &idx, 2).unwrap();
        let (vp, _) = camera(Vec3::new(0., 300., 0.), -Vec3::Z);
        let (c, f, first) = verify_range(&src, 0..3, vp, Vec3::ZERO);
        assert_eq!((c, f, first), (1, 1, Some(0)), "visible triangle must fail verification");
        // A triangle straddling a frustum corner: each vertex is outside some
        // plane, but not all three outside the same plane.
        let c = [Vec4::new(-2., 0., 0.5, 1.), Vec4::new(0., -2., 0.5, 1.), Vec4::new(2., 2., 0.5, 1.)];
        assert!(!outside_same_plane(&c));
    }
}
