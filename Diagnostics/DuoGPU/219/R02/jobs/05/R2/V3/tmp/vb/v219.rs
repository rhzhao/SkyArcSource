//! 219 V-A. One immutable table per compact district buffer pair. No depth,
//! material visibility, background work or previous-frame state participates.
use crate::world::{Tile, Vertex};
use std::ops::Range;

#[derive(Clone, Copy, Debug)]
pub(crate) struct Record {
    pub page: usize,
    pub tile: usize,
    pub first: u32,
    pub count: u32,
    pub bounds: [f32; 6],
    pub plane: u8,
}

#[inline]
fn observe(record: Record) {
    V3_RECORDS.with(|r| {
        if let Some(out) = r.borrow_mut().as_mut() { out.push(record); }
    });
}
// Only the synchronous CPU visit between the two V1 markers is tapped.
std::thread_local! {
    static V3_RECORDS: std::cell::RefCell<Option<Vec<Record>>> =
        const { std::cell::RefCell::new(None) };
}
pub(crate) fn v3_begin() {
    V3_RECORDS.with(|r| *r.borrow_mut() = Some(Vec::new()));
}
pub(crate) fn v3_end() -> Option<Vec<Record>> {
    V3_RECORDS.with(|r| r.borrow_mut().take())
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Mode {
    Split,
    Observe,
    Cull,
}

#[derive(Debug, Default)]
pub(crate) struct Counts {
    pub batches: u32,
    pub rejected: u32,
    pub selected: u64,
    pub triangles: u64,
}

// One immutable table for the exact vertex/index buffers uploaded together.
// C04 is vendored by V1 so assembly never reads a moving peer checkout.
#[allow(dead_code)]
#[path = "c04b219.rs"]
mod c04b219;

pub(crate) const EDGE_ENABLED: bool = false;
const WORLD: f32 = 32768.;
type Box3 = [f32; 6];

pub(crate) fn next_generation() -> u64 {
    use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
    static NEXT: AtomicU64 = AtomicU64::new(1);
    // A unique identity, not a publication fence. Never issue a reused ID.
    NEXT.try_update(Relaxed, Relaxed, |v| v.checked_add(1))
        .unwrap_or(0)
}

struct Segment {
    ix: Range<u32>,
    bounds: Box3,
    tile: u32,
    retain: bool,
    hiz_veto219: bool,
}

struct Parent {
    ix: Range<u32>,
    runs: Range<usize>,
    id: usize,
    gate: [u32; 5],
}

fn gate(t: &Tile) -> [u32; 5] {
    let [x, y, z] = t.center.to_array();
    [x, y, z, t.radius, t.reach].map(f32::to_bits)
}

pub(crate) struct Page {
    generation: u64,
    vertices: u32,
    width: u32,
    unaligned_parent: bool,
    parents: Vec<Parent>,
    segments: Vec<Segment>,
}

impl Page {
    pub(crate) fn build(
        vertices: &[Vertex],
        indices: &[u32],
        tiles: &[Tile],
        generation: u64,
        short: bool,
        wet_line: impl Fn(f32, f32) -> f32,
    ) -> Option<Self> {
        let len = u32::try_from(indices.len()).ok()?;
        let count = u32::try_from(vertices.len()).ok()?;
        if generation == 0 || tiles.is_empty() || len == 0 || count == 0 || short && count > 65536 {
            return None;
        }
        let unaligned_parent = short && tiles.iter().any(|t| t.far.start % 2 != 0);
        let mut parents = Vec::new();
        let mut segments = Vec::new();
        parents.try_reserve_exact(tiles.len()).ok()?;
        let mut at = 0;
        for (tile, t) in tiles.iter().enumerate() {
            let tile = u32::try_from(tile).ok()?;
            let ix = t.far.clone();
            if ix.start != at
                || ix.is_empty()
                || ix.end > len
                || ix.end % 3 != 0
                || !t.center.to_array().into_iter().all(f32::is_finite)
                || !t.radius.is_finite()
                || t.radius < 0.
                || !(t.reach > 0.)
            {
                return None;
            }
            // Odd starts are logical only. Their VO witness uses a separate
            // u32 copy. That page is never trimmed in the main pass.
            let runs = c04b219::runs(
                vertices,
                indices,
                ix.clone(),
                short && !unaligned_parent,
                c04b219::DEFAULT,
                &wet_line,
            )?;
            segments.try_reserve(runs.len()).ok()?;
            let begin = segments.len();
            for r in runs {
                if r.ix.start != at
                    || r.ix.is_empty()
                    || r.ix.end > ix.end
                    || r.ix.end % 3 != 0
                    || short && !unaligned_parent && at % 2 != 0
                    || !(0..3).all(|i| {
                        -WORLD <= r.bounds[i]
                            && r.bounds[i] <= r.bounds[i + 3]
                            && r.bounds[i + 3] <= WORLD
                    })
                {
                    return None;
                }
                at = r.ix.end;
                segments.push(Segment {
                    ix: r.ix,
                    bounds: r.bounds,
                    tile,
                    retain: r.class.keep_r2(),
                    hiz_veto219: r.class.wet || r.class.water
                        || r.class.ribbon || r.class.ground,
                });
            }
            if at != ix.end || begin == segments.len() {
                return None;
            }
            parents.push(Parent {
                ix,
                runs: begin..segments.len(),
                id: t.id,
                gate: gate(t),
            });
        }
        (at == len).then_some(Self {
            generation,
            vertices: count,
            width: if short { 2 } else { 4 },
            unaligned_parent,
            parents,
            segments,
        })
    }

    pub(crate) fn matches(
        &self,
        tiles: &[Tile],
        len: u32,
        generation: u64,
        width: u32,
        bytes: [u64; 2],
    ) -> bool {
        self.generation == generation
            && generation != 0
            && self.width == width
            && bytes
                == [
                    u64::from(self.vertices) * 24,
                    u64::from(len) * u64::from(width),
                ]
            && self.parents.last().is_some_and(|p| p.ix.end == len)
            && self.parents.len() == tiles.len()
            && self
                .parents
                .iter()
                .zip(tiles)
                .all(|(p, t)| p.ix == t.far && p.id == t.id && p.gate == gate(t))
    }

    pub(crate) fn visit(
        &self,
        page: usize,
        tiles: &[Tile],
        view: Option<&View>,
        mut selected: impl FnMut(&Tile) -> bool,
        mut emit: impl FnMut(Range<u32>, Record),
    ) {
        let mut output = |s: &Segment, plane| {
            let tile = s.tile as usize;
            emit(
                self.parents[tile].ix.clone(),
                Record {
                    page,
                    tile,
                    first: s.ix.start,
                    count: s.ix.end - s.ix.start,
                    bounds: s.bounds,
                    plane,
                },
            );
        };
        // Work on the same maximal adjacent ranges as the original subset().
        // A parent boundary inside such a range is not a free draw boundary.
        let mut flush = |group: &[Segment]| {
            let Some(view) = view else {
                for s in group {
                    output(s, 0);
                }
                return;
            };
            // Keep every interior hole, even a wholly invisible parent
            // between two kept parents. One A draw yields at most one draw.
            let side = |s: &Segment| {
                if s.retain || self.unaligned_parent {
                    0
                } else {
                    view.outside(&s.bounds)
                }
            };
            let left = group.iter().take_while(|s| side(s) != 0).count();
            let right = group.len()
                - group[left..]
                    .iter()
                    .rev()
                    .take_while(|s| side(s) != 0)
                    .count();
            for (i, s) in group.iter().enumerate() {
                output(s, if i < left || i >= right { side(s) } else { 0 });
            }
        };
        let mut start = 0;
        for (p, t) in self.parents.iter().zip(tiles) {
            if !selected(t) {
                if start < p.runs.start {
                    flush(&self.segments[start..p.runs.start]);
                }
                start = p.runs.end;
            }
        }
        if start < self.segments.len() {
            flush(&self.segments[start..]);
        }
    }

    pub(crate) fn submit(
        &self,
        page: usize,
        tiles: &[Tile],
        mode: Mode,
        view: &View,
        selected: impl Fn(&Tile) -> bool + Copy,
        frame: &mut Frame,
        mut draw: impl FnMut(Range<u32>),
    ) -> Counts {
        let mut stats = Counts::default();
        let mut parents = tiles.iter().enumerate().filter(|(_, t)| selected(t));
        let mut cursor = None;
        let mut logical = Vec::new();
        let mut kept = Vec::new();
        self.visit(
            page,
            tiles,
            (mode != Mode::Split).then_some(view),
            selected,
            |parent, r| {
                // These assertions are live in release. Validate every parent
                // before coalescing. Contiguous parents could hide a bad cut.
                let (tile, first, end) = *cursor.get_or_insert_with(|| {
                    let (tile, t) = parents.next().expect("V1 extra selected parent");
                    assert_eq!(parent, t.far, "V1 parent range");
                    (tile, t.far.start, t.far.end)
                });
                assert_eq!(
                    (r.page, r.tile, r.first),
                    (page, tile, first),
                    "V1 segment order"
                );
                let last = first.checked_add(r.count).expect("V1 index overflow");
                assert!(
                    r.count > 0 && r.count % 3 == 0 && last <= end && parent == tiles[tile].far
                );
                cursor = (last < end).then_some((tile, last, end));
                merge(&mut logical, first..last);
                stats.batches += 1;
                stats.selected += u64::from(r.count / 3);
                if r.plane != 0 {
                    stats.rejected += 1;
                    stats.triangles += u64::from(r.count / 3);
                } else if mode == Mode::Cull {
                    merge(&mut kept, first..last);
                }
                if mode == Mode::Observe {
                    observe(r);
                }
            },
        );
        assert!(
            cursor.is_none() && parents.next().is_none(),
            "V1 missing parent or tail"
        );
        frame.check(
            page,
            self.width,
            self.generation,
            tiles,
            selected,
            Some(&logical),
        );
        if mode == Mode::Cull {
            // Even a future change to visit() cannot introduce a new draw
            // boundary inside an A interval or bridge a selection hole.
            let mut originals = logical.iter();
            for ix in kept {
                let src = originals.find(|a| a.end > ix.start).expect("V1 extra draw");
                assert!(src.start <= ix.start && ix.end <= src.end && !ix.is_empty());
                assert!(self.width == 4 || ix.start == src.start || ix.start % 2 == 0);
                draw(ix);
            }
        }
        // VS and VO never submit a logical run. The scene calls the exact
        // unmodified A subset with the same mesh, buffers and predicate.
        stats
    }
}

fn merge(seq: &mut Vec<Range<u32>>, ix: Range<u32>) {
    match seq.last_mut() {
        Some(prev) if prev.end == ix.start => prev.end = ix.end,
        _ => seq.push(ix),
    }
}

#[derive(Default)]
pub(crate) struct Frame {
    pages: usize,
    compact: usize,
    compact_parents: usize,
    parents: usize,
    draws: usize,
    identity: u64,
    parent_hash: u64,
    original: u64,
    merged: u64,
}

fn fold(mut state: u64, fields: impl IntoIterator<Item = u64>) -> u64 {
    for x in fields {
        state = (state ^ x).wrapping_mul(0x100000001b3);
    }
    state
}

impl Frame {
    pub(crate) fn check(
        &mut self,
        page: usize,
        width: u32,
        generation: u64,
        tiles: &[Tile],
        selected: impl Fn(&Tile) -> bool,
        planned: Option<&[Range<u32>]>,
    ) {
        assert_eq!(page, self.pages, "V1 page order");
        self.pages += 1;
        self.compact += usize::from(planned.is_some());
        self.identity = fold(self.identity, [page as u64, generation, u64::from(width)]);
        let mut expected = Vec::new();
        // Independent transcription of 218 subset(). Empty draw is a no-op.
        let mut ix = 0..0;
        for (i, t) in tiles.iter().enumerate().filter(|(_, t)| selected(t)) {
            self.parents += 1;
            self.compact_parents += usize::from(planned.is_some());
            self.parent_hash = fold(
                self.parent_hash,
                [
                    page as u64,
                    i as u64,
                    t.far.start as u64,
                    t.far.end as u64,
                    t.reach.to_bits() as u64,
                ],
            );
            if ix.end != t.far.start {
                if !ix.is_empty() {
                    expected.push(ix);
                }
                ix = t.far.clone();
            } else {
                ix.end = t.far.end;
            }
        }
        if !ix.is_empty() {
            expected.push(ix);
        }
        let merged = planned.unwrap_or(&expected);
        assert_eq!(
            merged,
            expected.as_slice(),
            "V1 A submission sequence on page {page}"
        );
        let digest = |mut h: u64, seq: &[Range<u32>]| {
            h = fold(h, [page as u64, u64::from(width), seq.len() as u64]);
            for r in seq {
                h = fold(h, [u64::from(r.start), u64::from(r.end)]);
            }
            h
        };
        self.draws += expected.len();
        self.original = digest(self.original, &expected);
        self.merged = digest(self.merged, merged);
    }

    pub(crate) fn finish(
        &self,
        mode: Mode,
        batches: u32,
        rejected: u32,
        selected: u64,
        omitted: u64,
    ) -> bool {
        use std::io::Write;
        use std::sync::{Mutex, OnceLock};
        static LOG: OnceLock<Mutex<Result<Option<(std::fs::File, u64)>, String>>> = OnceLock::new();
        // The last 39 frozen Nora poses legitimately see no district.
        // A missing table must not pass by also reporting zero slots.
        let covered = if self.compact_parents == 0 {
            self.pages == 23
                && self.compact == 22
                && (batches, rejected, selected, omitted) == (0, 0, 0, 0)
        } else {
            batches as usize >= self.compact_parents && selected >= u64::from(batches)
        };
        let ok =
            covered && rejected <= batches && omitted <= selected && self.original == self.merged;
        if mode == Mode::Cull {
            return ok;
        }
        let state = LOG.get_or_init(|| Mutex::new(open_log().map_err(|err| err.to_string())));
        let Ok(mut lock) = state.lock() else {
            return false;
        };
        match &mut *lock {
            Ok(None) => ok,
            Err(err) => {
                eprintln!("V1 summary unavailable {err}");
                false
            }
            Ok(Some((f, serial))) => {
                // A frozen Nora receipt requires the base and every district,
                // even when the remaining pages still produce real batches.
                let ok = ok && self.pages == 23 && self.compact == 22;
                *serial += 1;
                let name = if mode == Mode::Split { "VS" } else { "VO" };
                let row=format!("{serial},{name},{},{},{},{},{batches},{rejected},{selected},{omitted},{:016x},{:016x},{:016x},{:016x},{}\n",
                    self.pages,self.compact,self.parents,self.draws,self.identity,self.parent_hash,self.original,self.merged,u8::from(ok));
                if let Err(err) = f.write_all(row.as_bytes()) {
                    *lock = Err(err.to_string());
                    return false;
                }
                ok
            }
        }
    }
}

// Sidecar only for deterministic photos/stages. No I/O on ordinary flights,
// no append to old runs, and no change to the shared trial/receipt schema.
fn open_log() -> std::io::Result<Option<(std::fs::File, u64)>> {
    use std::io::{Error, ErrorKind, Write};
    let args: Vec<_> = std::env::args().collect();
    let value = |key: &str| args.windows(2).find(|a| a[0] == key).map(|a| a[1].as_str());
    if !matches!(value("--duo"), Some("nora-photos" | "nora-stages")) {
        return Ok(None);
    }
    let bad = || Error::new(ErrorKind::InvalidInput, "V1 invalid run directory");
    let run = value("--run")
        .filter(|s| {
            !s.is_empty()
                && s.len() <= 48
                && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
        })
        .ok_or_else(bad)?;
    let home = std::env::var_os("HOME").ok_or_else(bad)?;
    let dir = std::path::PathBuf::from(home)
        .join("Documents/SkyTrials")
        .join(run);
    if dir.is_symlink() || !dir.is_dir() {
        return Err(bad());
    }
    let mut f = std::fs::File::create_new(dir.join("v1.frames.csv"))?;
    writeln!(f,"serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid")?;
    Ok(Some((f, 0)))
}

// Work in homogeneous clip space, directly from the actual bound uniforms.
// Use f64 on the CPU and keep both terms of the numerical error estimate
// separate even if their plane coefficients cancel almost completely.
struct Plane {
    normal: [f64; 3],
    corner: [usize; 3],
    constant: f64,
}

impl Plane {
    fn new(vp: &[f32; 16], origin: &[f32; 4], axis: usize, sign: f64) -> Self {
        let mut normal = [0.; 3];
        let mut corner = [0; 3];
        let mut constant = f64::from(vp[15]) + sign * f64::from(vp[12 + axis]);
        let mut magnitude = f64::from(vp[15]).abs() + f64::from(vp[12 + axis]).abs();
        for j in 0..3 {
            let a = f64::from(vp[4 * j + 3]);
            let b = f64::from(vp[4 * j + axis]);
            normal[j] = a + sign * b;
            corner[j] = if normal[j] >= 0. { j + 3 } else { j };
            constant -= normal[j] * f64::from(origin[j]);
            magnitude += (a.abs() + b.abs()) * (f64::from(WORLD) + f64::from(origin[j]).abs());
        }
        // One f32 origin subtraction, two 4-term dots and a clip sum.
        // Allow 32 eps times the unsigned expression plus a full clip unit.
        // The bounded input domain keeps products far from overflow.
        constant += 1. + 32. * f64::from(f32::EPSILON) * magnitude;
        Self {
            normal,
            corner,
            constant,
        }
    }

    #[inline]
    fn maximum(&self, b: &Box3) -> f64 {
        let [x, y, z] = self.corner;
        self.constant
            + self.normal[0] * f64::from(b[x])
            + self.normal[1] * f64::from(b[y])
            + self.normal[2] * f64::from(b[z])
    }
}

pub(crate) struct View {
    sides: [Plane; 4],
    // With infinite reverse Z, clip.z is the near distance. This plane is
    // used only to keep near/eye crossings, never to reject geometry.
    near: Plane,
}

impl View {
    pub(crate) fn new(vp: &[f32; 16], origin: &[f32; 4]) -> Option<Self> {
        if origin[3] != 0.
            || !origin.iter().all(|x| x.abs() <= WORLD)
            || !vp.iter().all(|x| x.abs() <= 65536.)
            || [vp[2], vp[6], vp[10]] != [0.; 3]
            || !(0.01..=16.).contains(&vp[14])
        {
            return None;
        }
        let norm = |row: usize| (0..3).map(|j| vp[j * 4 + row].powi(2)).sum::<f32>();
        if !(0.99..=1.01).contains(&norm(3))
            || [0, 1]
                .into_iter()
                .any(|r| !(0.001..=4096.).contains(&norm(r)))
        {
            return None;
        }
        let sides = [(0, 1.), (0, -1.), (1, 1.), (1, -1.)]
            .map(|(axis, sign)| Plane::new(vp, origin, axis, sign));
        // max(near - w) = max((-row_w + row_z) dot p).
        let inverse = vp.map(|x| -x);
        let near = Plane::new(&inverse, origin, 2, -1.);
        Some(Self { sides, near })
    }

    #[inline]
    fn outside(&self, b: &Box3) -> u8 {
        if self.near.maximum(b) >= 0. {
            return 0;
        }
        for (k, plane) in self.sides.iter().enumerate() {
            if plane.maximum(b) < 0. {
                return k as u8 + 1;
            }
        }
        0
    }
}

impl Page {
    pub(super) fn hiz_veto219(&self) -> impl Iterator<Item=std::ops::Range<u32>> + '_ {
        self.segments.iter().filter(|s| s.hiz_veto219).map(|s| s.ix.clone())
    }
}
