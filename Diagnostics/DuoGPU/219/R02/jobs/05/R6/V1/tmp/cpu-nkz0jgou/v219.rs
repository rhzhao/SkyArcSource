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
fn observe(_record: Record) {}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Mode {
    Split,
    Observe,
    Cull,
}

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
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
pub(crate) use c04b219::shore;

pub(crate) const EDGE_ENABLED: bool = false;
// Sealed. Neither a photo argument nor a collector option enables V.
pub(crate) fn edge_photo(_args: impl IntoIterator<Item = String>) -> bool {
    false
}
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
                if r.class.odd
                    || r.ix.start != at
                    || r.ix.start % 3 != 0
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

    pub(crate) fn matches_upload(
        &self,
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
    }

    pub(crate) fn matches(
        &self,
        tiles: &[Tile],
        len: u32,
        generation: u64,
        width: u32,
        bytes: [u64; 2],
    ) -> bool {
        self.matches_upload(len, generation, width, bytes)
            && self.parents.len() == tiles.len()
            && self
                .parents
                .iter()
                .zip(tiles)
                .all(|(p, t)| p.ix == t.far && p.id == t.id && p.gate == gate(t))
    }

    // The parent and run partitions were validated at upload and are
    // private. Each callback describes exactly one nonempty A submission.
    fn groups(
        &self,
        tiles: &[Tile],
        mut selected: impl FnMut(&Tile) -> bool,
        mut group: impl FnMut(Range<u32>, &[Segment]) -> Option<()>,
    ) -> Option<()> {
        if self.parents.len() != tiles.len() {
            return None;
        }
        let mut first = None;
        let mut flush = |a: usize, b: usize| {
            let start = self.parents.get(a)?;
            let last = self.parents.get(b.checked_sub(1)?)?;
            let seq = self.segments.get(start.runs.start..last.runs.end)?;
            let orig = start.ix.start..last.ix.end;
            if orig.is_empty()
                || seq.first()?.ix.start != orig.start
                || seq.last()?.ix.end != orig.end
                || orig.start % 3 != 0
                || orig.end % 3 != 0
            {
                return None;
            }
            group(orig, seq)
        };
        for (i, t) in tiles.iter().enumerate() {
            if selected(t) {
                first.get_or_insert(i);
            } else if let Some(a) = first.take() {
                flush(a, i)?;
            }
        }
        if let Some(a) = first {
            flush(a, tiles.len())?;
        }
        Some(())
    }

    #[inline]
    fn side(&self, s: &Segment, view: &View) -> u8 {
        if self.unaligned_parent || s.retain {
            0
        } else {
            view.outside(&s.bounds)
        }
    }

    // VO and V use the very same edge proof. Never inspect an interior
    // gap for omission, even at a boundary between adjacent parents.
    fn retained(&self, runs: &[Segment], view: &View) -> Range<usize> {
        let left = runs.iter().take_while(|s| self.side(s, view) != 0).count();
        let right = runs.len()
            - runs[left..]
                .iter()
                .rev()
                .take_while(|s| self.side(s, view) != 0)
                .count();
        left..right
    }

    pub(crate) fn visit(
        &self,
        page: usize,
        tiles: &[Tile],
        view: Option<&View>,
        selected: impl FnMut(&Tile) -> bool,
        mut emit: impl FnMut(Range<u32>, Record),
    ) -> bool {
        self.groups(tiles, selected, |_, seq| {
            let keep = view.map_or(0..seq.len(), |v| self.retained(seq, v));
            for (i, s) in seq.iter().enumerate() {
                let tile = s.tile as usize;
                let parent = self.parents.get(tile)?;
                let plane = if keep.contains(&i) {
                    0
                } else {
                    self.side(s, view?)
                };
                emit(
                    parent.ix.clone(),
                    Record {
                        page,
                        tile,
                        first: s.ix.start,
                        count: s.ix.end.checked_sub(s.ix.start)?,
                        bounds: s.bounds,
                        plane,
                    },
                );
            }
            Some(())
        })
        .is_some()
    }

    // Controls only. Compare every logical parent before independently
    // comparing the coalesced V1 A submission sequence. No GPU calls here.
    pub(crate) fn audit(
        &self,
        page: usize,
        tiles: &[Tile],
        mode: Mode,
        view: &View,
        selected: impl Fn(&Tile) -> bool + Copy,
        frame: &mut Frame,
    ) -> Option<Counts> {
        if mode == Mode::Cull {
            return None;
        }
        let mut stats = Counts::default();
        let mut parents = tiles.iter().enumerate().filter(|(_, t)| selected(t));
        let mut cursor: Option<(usize, u32, u32)> = None;
        let mut merged: Vec<Range<u32>> = Vec::new();
        merged.try_reserve_exact(tiles.len()).ok()?;
        let mut record = |parent: Range<u32>, r: Record| {
            let (tile, first, end) = match cursor {
                Some(pos) => pos,
                None => {
                    let (i, t) = parents.next()?;
                    (i, t.far.start, t.far.end)
                }
            };
            let last = first.checked_add(r.count)?;
            if (r.page, r.tile, r.first) != (page, tile, first)
                || parent != tiles.get(tile)?.far
                || r.count == 0
                || r.count % 3 != 0
                || first % 3 != 0
                || last > end
                || r.plane > 4
                || (r.plane != 0 && (mode == Mode::Split || self.unaligned_parent))
            {
                return None;
            }
            cursor = (last < end).then_some((tile, last, end));
            match merged.last_mut() {
                Some(prev) if prev.end == first => prev.end = last,
                _ => merged.push(first..last),
            }
            stats.batches = stats.batches.checked_add(1)?;
            stats.selected += u64::from(r.count / 3);
            if r.plane != 0 {
                stats.rejected += 1;
                stats.triangles += u64::from(r.count / 3);
            }
            if mode == Mode::Observe {
                observe(r);
            }
            Some(())
        };
        let mut valid = true;
        let complete = self.visit(
            page,
            tiles,
            (mode == Mode::Observe).then_some(view),
            selected,
            |p, r| {
                if valid {
                    valid = record(p, r).is_some();
                }
            },
        );
        if !complete || !valid || cursor.is_some() || parents.next().is_some() {
            return None;
        }
        frame.check(
            page,
            self.width,
            self.generation,
            tiles,
            selected,
            Some(&merged),
        )?;
        Some(stats)
    }
}

impl Counts {
    pub(crate) fn add(&mut self, rhs: Counts) -> Option<()> {
        self.batches = self.batches.checked_add(rhs.batches)?;
        self.rejected = self.rejected.checked_add(rhs.rejected)?;
        self.selected = self.selected.checked_add(rhs.selected)?;
        self.triangles = self.triangles.checked_add(rhs.triangles)?;
        Some(())
    }
    fn valid(&self, compact_parents: usize) -> bool {
        if compact_parents == 0 {
            (self.batches, self.rejected, self.selected, self.triangles) == (0, 0, 0, 0)
        } else {
            self.batches as usize >= compact_parents
                && self.selected >= u64::from(self.batches)
                && self.rejected <= self.batches
                && self.triangles <= self.selected
                && self.triangles >= u64::from(self.rejected)
                && (self.rejected == 0) == (self.triangles == 0)
        }
    }
}

// This diagnostic is tied to the complete 218 packet inventory. An edit
// changing the page shape returns to A until recertified. Values are
// (parents, index elements), in the exact upload order used by V3.
pub const FROZEN: &[(usize, u32)] = &[
    (39, 594294),
    (21, 1492548),
    (19, 59772),
    (19, 372507),
    (12, 1499892),
    (36, 1493970),
    (15, 1497126),
    (18, 1497288),
    (20, 1497768),
    (42, 429333),
    (13, 454611),
    (18, 1496943),
    (21, 1497147),
    (6, 1497219),
    (21, 1496796),
    (9, 1497534),
    (6, 1498164),
    (26, 1428537),
    (32, 1492560),
    (14, 1489896),
    (4, 412869),
    (44, 401946),
];
pub(crate) const PAGES: usize = 23;
pub(crate) fn layout(
    page: usize,
    parents: usize,
    indices: u32,
    width: u32,
    witness: u32,
    mode: Mode,
) -> bool {
    let expected = if page == 3 { 2 } else { 4 };
    width == expected
        && witness == if mode == Mode::Observe { 4 } else { expected }
        && (page == 0 || FROZEN.get(page - 1) == Some(&(parents, indices)))
}

// A scratch list of at most one kept range per original submission.
// Capacity is reserved once when the V scene is built. Never reused as
// visibility evidence. No diagnostic digests or second gate pass on V.
#[derive(Default)]
pub(crate) struct Edges {
    draws: Vec<Range<u32>>,
    ends: [usize; PAGES],
    page: usize,
    compact_parents: usize,
}
impl Edges {
    pub(crate) fn new(enabled: bool) -> Self {
        let mut result = Self::default();
        if enabled && EDGE_ENABLED {
            let capacity = FROZEN.iter().map(|p| p.0).sum::<usize>();
            // Any failure leaves capacity at zero. begin() will reject.
            let _ = result.draws.try_reserve_exact(capacity);
        }
        result
    }
    pub(crate) fn reset(&mut self) {
        self.draws.clear();
        self.ends = [0; PAGES];
        self.page = 0;
        self.compact_parents = 0;
    }
    pub(crate) fn begin(&mut self) -> Option<()> {
        self.reset();
        (EDGE_ENABLED && self.draws.capacity() > 0).then_some(())
    }
    pub(crate) fn plan(
        &mut self,
        page: usize,
        table: &Page,
        tiles: &[Tile],
        view: &View,
        mut selected: impl FnMut(&Tile) -> bool,
    ) -> Option<Counts> {
        if page != self.page + 1 || page >= PAGES {
            return None;
        }
        let mut counts = Counts::default();
        let mut parents = 0;
        let base = self.draws.len();
        table.groups(
            tiles,
            |t| {
                let yes = selected(t);
                parents += usize::from(yes);
                yes
            },
            |src, seq| {
                let keep = table.retained(seq, view);
                let runs = seq.get(keep)?;
                let mut retained = 0;
                if let (Some(first), Some(last)) = (runs.first(), runs.last()) {
                    let ix = first.ix.start..last.ix.end;
                    if ix.is_empty()
                        || ix.start < src.start
                        || ix.end > src.end
                        || ix.start % 3 != 0
                        || ix.end % 3 != 0
                        || table.unaligned_parent && ix != src
                        || table.width == 2 && ix.start != src.start && ix.start % 2 != 0
                        || self.draws.len() == self.draws.capacity()
                        || self.draws.len() > base && self.draws.last()?.end >= ix.start
                    {
                        return None;
                    }
                    retained = ix.end - ix.start;
                    self.draws.push(ix);
                } else if table.unaligned_parent {
                    return None;
                }
                let total = src.end - src.start;
                counts.add(Counts {
                    batches: u32::try_from(seq.len()).ok()?,
                    rejected: u32::try_from(seq.len() - runs.len()).ok()?,
                    selected: u64::from(total / 3),
                    triangles: u64::from((total - retained) / 3),
                })
            },
        )?;
        if !counts.valid(parents) {
            return None;
        }
        self.compact_parents += parents;
        self.ends[page] = self.draws.len();
        self.page = page;
        Some(counts)
    }
    pub(crate) fn complete(&self, counts: &Counts) -> bool {
        self.page + 1 == PAGES && counts.valid(self.compact_parents)
    }
    pub(crate) fn pages(&self) -> impl Iterator<Item = &[Range<u32>]> {
        // Private offsets are written only from draws.len() in order.
        self.ends
            .windows(2)
            .take(self.page)
            .map(|r| &self.draws[r[0]..r[1]])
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
    ) -> Option<()> {
        if page != self.pages
            || page >= PAGES
            || !matches!(width, 2 | 4)
            || (page == 0) != planned.is_none()
            || (page == 0) != (generation == 0)
        {
            return None;
        }
        self.pages += 1;
        self.compact += usize::from(planned.is_some());
        self.identity = fold(self.identity, [page as u64, generation, u64::from(width)]);
        let mut expected = Vec::new();
        expected.try_reserve_exact(tiles.len()).ok()?;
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
        if merged != expected.as_slice() {
            return None;
        }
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
        Some(())
    }

    pub(crate) fn valid(&self, counts: &Counts) -> bool {
        self.pages == PAGES
            && self.compact == FROZEN.len()
            && counts.valid(self.compact_parents)
            && self.original == self.merged
    }
}

// Scene hands off ownership to one invocation of render(). A failed
// drawable, pause or early return drops that local without a serial.
pub(crate) struct Receipt {
    frame: Frame,
    counts: Counts,
    mode: Mode,
}
impl Receipt {
    pub(crate) fn new(frame: Frame, counts: Counts, mode: Mode) -> Self {
        Self {
            frame,
            counts,
            mode,
        }
    }
    // No row number is assigned here. observe() can return without registering
    // a callback, and asynchronous photo frames can still fail after commit.
    pub(crate) fn commit(self) -> bool {
        let valid = self.frame.valid(&self.counts) && self.mode != Mode::Cull;
        let state = LOG.get_or_init(|| Mutex::new(open_log().map_err(|e| e.to_string())));
        let Ok(mut lock) = state.lock() else {
            return false;
        };
        let result = match &mut *lock {
            Ok(None) => return valid,
            Ok(Some(log)) if valid => log.stage(self),
            Ok(Some(_)) => Err("invalid frame"),
            Err(e) => {
                eprintln!("V1 receipt unavailable {e}");
                return false;
            }
        };
        if let Err(e) = result {
            eprintln!("V1 staging rejected {e}");
            *lock = Err(e.into());
            return false;
        }
        true
    }
    fn arm(&self) -> &'static str {
        match self.mode {
            Mode::Split => "VS",
            Mode::Observe => "VO",
            Mode::Cull => "V",
        }
    }
    fn write_row(&self, serial: usize, out: &mut impl std::io::Write) -> std::io::Result<()> {
        let f = &self.frame;
        let c = self.counts;
        writeln!(
            out,
            "{serial},{},{},{},{},{},{},{},{},{},{:016x},{:016x},{:016x},{:016x},1",
            self.arm(),
            f.pages,
            f.compact,
            f.parents,
            f.draws,
            c.batches,
            c.rejected,
            c.selected,
            c.triangles,
            f.identity,
            f.parent_hash,
            f.original,
            f.merged
        )
    }
}

use std::{
    io,
    path::PathBuf,
    sync::{Mutex, OnceLock},
};
const FRAMES: usize = 690;
const HEADER: &str = "serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid";
static LOG: OnceLock<Mutex<Result<Option<Log>, String>>> = OnceLock::new();
struct Log {
    dir: PathBuf,
    mode: String,
    arm: String,
    staged: Vec<Receipt>,
}
impl Log {
    fn stage(&mut self, row: Receipt) -> Result<(), &'static str> {
        if self.staged.len() >= FRAMES || row.arm() != self.arm {
            return Err("extra submission");
        }
        if let Some(first) = self.staged.first() {
            if first.mode != row.mode || first.frame.identity != row.frame.identity {
                return Err("arm or upload changed");
            }
        }
        self.staged.push(row);
        Ok(())
    }

    fn publish(self) -> io::Result<()> {
        use std::io::Write;
        if self.staged.len() != FRAMES {
            return Err(io::Error::other("V1 incomplete trial"));
        }
        let mut body = Vec::new();
        writeln!(&mut body, "{HEADER}")?;
        for (i, row) in self.staged.iter().enumerate() {
            row.write_row(i + 1, &mut body)?;
        }
        let snapshot = Snapshot {
            dir: &self.dir,
            mode: &self.mode,
            arm: &self.arm,
        };
        snapshot.joined(&body)?;
        publish_new(&self.dir, |file| file.write_all(&body))?;
        // A publication failure never grants permission to pull the directory.
        if snapshot.read("v1.frames.csv")? != body {
            return Err(io::Error::other("V1 publication changed"));
        }
        snapshot.joined(&body)
    }
}

use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path};
const MAX_FILE: u64 = 4 * 1024 * 1024;

fn directory(dir: &Path) -> io::Result<()> {
    if !dir.is_absolute() || dir.components().any(|x| x == Component::ParentDir) {
        return Err(io::Error::other("V1 unsafe path"));
    }
    for p in dir.ancestors() {
        if !p.symlink_metadata()?.is_dir() {
            return Err(io::Error::other("V1 linked directory"));
        }
    }
    Ok(())
}

fn same_file(path: &Path, opened: &std::fs::Metadata) -> io::Result<()> {
    let current = path.symlink_metadata()?;
    if !current.is_file() || current.dev() != opened.dev() || current.ino() != opened.ino() {
        return Err(io::Error::other("V1 evidence replaced"));
    }
    Ok(())
}

fn publish_new(
    dir: &Path,
    write: impl FnOnce(&mut std::fs::File) -> io::Result<()>,
) -> io::Result<()> {
    use std::io::Write;
    directory(dir)?;
    let tmp = dir.join("v1.frames.csv.part");
    let dst = dir.join("v1.frames.csv");
    // A pre-existing file, directory or symlink is never ours to remove.
    let mut file = std::fs::File::create_new(&tmp)?;
    let result = (|| {
        write(&mut file)?;
        file.flush()?;
        file.sync_all()?;
        directory(dir)?;
        same_file(&tmp, &file.metadata()?)?;
        std::fs::hard_link(&tmp, &dst)?;
        same_file(&dst, &file.metadata()?)
    })();
    // Catch every ordinary write/flush/sync/link failure and fail closed on
    // cleanup errors. Keep the handle live while checking ownership.
    directory(dir)?;
    same_file(&tmp, &file.metadata()?)?;
    std::fs::remove_file(tmp)?;
    result
}

struct Snapshot<'a> {
    dir: &'a Path,
    mode: &'a str,
    arm: &'a str,
}
impl Snapshot<'_> {
    fn read(&self, name: &str) -> io::Result<Vec<u8>> {
        use std::io::Read;
        directory(self.dir)?;
        let path = self.dir.join(name);
        let meta = path.symlink_metadata()?;
        if !meta.is_file() || meta.len() > MAX_FILE {
            return Err(io::Error::other("V1 bad evidence file"));
        }
        let file = std::fs::File::open(&path)?;
        let opened = file.metadata()?;
        same_file(&path, &opened)?;
        if opened.dev() != meta.dev() || opened.ino() != meta.ino() {
            return Err(io::Error::other("V1 stale file"));
        }
        let mut bytes = Vec::new();
        file.take(MAX_FILE + 1).read_to_end(&mut bytes)?;
        same_file(&path, &opened)?;
        if bytes.len() as u64 != meta.len() {
            return Err(io::Error::other("V1 file changed size"));
        }
        Ok(bytes)
    }
    fn csv(&self, meta: &serde_json::Value, name: &str, header: &str) -> io::Result<String> {
        let bytes = self.read(name)?;
        let mut crc = flate2::Crc::new();
        crc.update(&bytes);
        if meta["files_crc32"][name] != format!("{:08x}", crc.sum()) {
            return Err(io::Error::other(format!("V1 CRC {name}")));
        }
        let text = String::from_utf8(bytes).map_err(io::Error::other)?;
        let mut lines = text.lines();
        if lines.next() != Some(header) || lines.count() != FRAMES || !text.ends_with('\n') {
            return Err(io::Error::other(format!("V1 incomplete {name}")));
        }
        Ok(text)
    }
    fn joined(&self, body: &[u8]) -> io::Result<()> {
        for name in ["nora219.json.part", "v1.frames.csv.part", "v3.invalid"] {
            match self.dir.join(name).symlink_metadata() {
                Err(e) if e.kind() == io::ErrorKind::NotFound => (),
                _ => return Err(io::Error::other("V1 pending or invalid")),
            }
        }
        let arm = self.arm;
        let ledger = std::str::from_utf8(body).map_err(io::Error::other)?;
        let mut lines = ledger.lines();
        if !matches!(self.mode, "nora-stages" | "nora-photos")
            || !matches!(arm, "VS" | "VO")
            || !self.dir.file_name().and_then(|v| v.to_str()).is_some_and(valid_label)
            || body.len() as u64 > MAX_FILE
            || !ledger.ends_with('\n')
            || lines.next() != Some(HEADER)
            || lines.clone().count() != FRAMES
        {
            return Err(io::Error::other("V1 invalid final ledger"));
        }
        let meta: serde_json::Value =
            serde_json::from_slice(&self.read("nora219.json")?).map_err(io::Error::other)?;
        if meta["run"].as_str() != self.dir.file_name().and_then(|v| v.to_str())
            || meta["mode"] != self.mode
            || meta["rows"] != FRAMES
            || meta["interrupted"] != false
            || meta["lab"]["partial"] != ""
            || meta["lab"]["actual"] != arm
            || meta["lab"]["requested"] != arm
        {
            return Err(io::Error::other("V1 I2 identity or interruption"));
        }
        let route = self.csv(&meta,"route218.csv","serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin")?;
        let flight = self.csv(&meta,"flight.csv","id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather")?;
        let nora = self.csv(&meta,"nora.csv","serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle,submit_s,in_flight,battery_state,footprint_bytes,process_peak_bytes,vm_age_ms,present_seen,displayed")?;
        let rows = route
            .lines()
            .skip(1)
            .zip(flight.lines().skip(1))
            .zip(nora.lines().skip(1));
        let mut generation = None;
        let (mut submit, mut start, mut present) = (0.0, 0.0, 0.0);
        for (i, ((route, flight), nora)) in rows.enumerate() {
            let bad = || io::Error::other(format!("V1 I2 mismatch at {}", i + 1));
            let r: Vec<_> = route.split(',').collect();
            let f: Vec<_> = flight.split(',').collect();
            let n: Vec<_> = nora.split(',').collect();
            let v: Vec<_> = lines.next().ok_or_else(bad)?.split(',').collect();
            if r.len() != 16 || f.len() != 37 || n.len() != 22 || v.len() != 15 {
                return Err(bad());
            }
            let count = |s: &str| {
                s.parse::<u64>()
                    .ok()
                    .filter(|x| x.to_string() == s)
                    .ok_or_else(bad)
            };
            let (parents, draws) = (count(v[4])?, count(v[5])?);
            let (total, proposed, tris, removed) =
                (count(v[6])?, count(v[7])?, count(v[8])?, count(v[9])?);
            if v[0] != (i + 1).to_string()
                || v[1] != arm
                || v[2] != "23"
                || v[3] != "22"
                || v[14] != "1"
                || v[10..14].iter().any(|h| {
                    h.len() != 16
                        || !h
                            .bytes()
                            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
                })
                || v[12] != v[13]
                || *generation.get_or_insert(v[10]) != v[10]
                || draws > parents
                || (parents == 0) != (draws == 0)
                || (total > 0 && draws == 0)
                || proposed > total
                || total > tris
                || proposed > removed
                || removed > tris
                || total > u64::from(u32::MAX)
                || proposed >= u64::from(u32::MAX)
                || (total == 0) != (tris == 0)
                || (proposed == 0) != (removed == 0)
                || arm == "VS" && proposed != 0
                || r[0] != v[0]
                || n[0] != v[0]
                || r[1] != arm
                || r[11] != arm
                || r[12] != arm
                || r[15] != "A"
                || count(r[3])? > u64::from(u32::MAX)
                || count(r[4]).is_err()
                || !matches!(r[5], "0" | "1")
                || r[6] != "0"
                || r[7..11] != v[6..10]
                || n[1] != f[0]
                || n[2] != f[4]
                || n[3] != r[3]
                || n[4] != r[4]
                || n[5] != r[5]
                || f[32] != "4"
                || f[33] != "0"
            {
                return Err(bad());
            }
            if n[20] != "1" {
                let reason = if i + 1 == FRAMES {
                    "V1 missing final presentation callback"
                } else {
                    "V1 missing presentation callback"
                };
                return Err(io::Error::other(format!("{reason} at {}", i + 1)));
            }
            let number = |s: &str| {
                s.parse::<f64>()
                    .ok()
                    .filter(|x| x.is_finite())
                    .ok_or_else(bad)
            };
            let (sent, a, b, p) = (
                number(n[14])?,
                number(f[30])?,
                number(f[31])?,
                number(f[29])?,
            );
            if (number(n[2])? - (i as f64 - 60.) / 30.).abs() > 0.00001 {
                return Err(bad());
            }
            // Fixed capture is not a display benchmark. An explicit zero is
            // a delivered callback with no displayed frame. -1 means absent.
            if !(sent > submit && a >= sent && a > start && b > a && p >= 0.)
                || n[21] != if p > 0. { "1" } else { "0" }
                || p > 0. && (p < b || p <= present)
            {
                return Err(bad());
            }
            (submit, start) = (sent, a);
            if p > 0. {
                present = p;
            }
        }
        Ok(())
    }
}

// Optional V3 recheck after V1 publication. Both phases use exactly the same
// bounded reader, final row validation and per-file CRCs. I2 owns the rest
// of the image/stage set and the end-to-end package validation.
#[allow(dead_code)]
pub(crate) fn verify_final219(dir: &Path, mode: &str, arm: &str) -> Result<(), String> {
    let snapshot = Snapshot { dir, mode, arm };
    let read = || {
        directory(dir)?;
        snapshot.joined(&snapshot.read("v1.frames.csv")?)
    };
    read().map_err(|e| e.to_string())
}

// Close even an empty trial exactly once. A success cannot be manufactured
// by never observing a submission, or by submitting after a failed close.
pub(crate) fn finish() -> bool {
    let state = LOG.get_or_init(|| {
        let args: Vec<_> = std::env::args().collect();
        Mutex::new(match run_label(&args) {
            Ok(None) => Ok(None),
            Ok(Some(_)) => Err("V1 zero submissions".into()),
            Err(e) => Err(e.to_string()),
        })
    });
    let Ok(mut lock) = state.lock() else {
        return false;
    };
    match std::mem::replace(&mut *lock, Err("V1 closed".into())) {
        Ok(Some(log)) => log
            .publish()
            .map_err(|e| eprintln!("V1 invalid receipt {e}"))
            .is_ok(),
        Ok(None) => true,
        Err(e) => {
            eprintln!("V1 invalid receipt {e}");
            false
        }
    }
}

fn valid_label(s: &str) -> bool {
    (1..=48).contains(&s.len()) && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
}

fn run_label(args: &[String]) -> std::io::Result<Option<&str>> {
    use std::io::{Error, ErrorKind};
    let bad = || {
        Error::new(
            ErrorKind::InvalidInput,
            "V1 needs unique --duo and explicit --run for fixed VS/VO",
        )
    };
    let unique = |key: &str| {
        let mut flags = args.iter().enumerate().filter(|(_, s)| s.as_str() == key);
        let Some((i, _)) = flags.next() else {
            return Ok(None);
        };
        if flags.next().is_some() {
            return Err(bad());
        }
        args.get(i + 1)
            .map(String::as_str)
            .filter(|s| !s.starts_with("--"))
            .map(Some)
            .ok_or_else(bad)
    };
    let duo = unique("--duo")?;
    let arm = unique("--experiment219")?;
    let label = unique("--run")?;
    if label.is_some_and(|s| !valid_label(s)) || arm == Some("")
        || duo == Some("")
    {
        return Err(bad());
    }
    if args.iter().any(|s| {
        s.starts_with("--duo=") || s.starts_with("--run=") || s.starts_with("--experiment219=")
    }) {
        return Err(bad());
    }
    if !matches!(arm, Some("VS" | "VO")) {
        return Ok(None);
    }
    match duo.ok_or_else(bad)? {
        "nora-photos" | "nora-stages" => (),
        "nora" | "timing" | "city" | "photos" | "stages" | "shock" => return Ok(None),
        _ => return Err(bad()),
    }
    // I2 generates a private unique label if omitted. Never guess it
    // from the directory list or reuse the old 218 fallback directory.
    label.map(Some).ok_or_else(bad)
}
fn open_log() -> std::io::Result<Option<Log>> {
    use std::io::{Error, ErrorKind};
    let args: Vec<_> = std::env::args().collect();
    let Some(run) = run_label(&args)? else {
        return Ok(None);
    };
    let bad = || Error::new(ErrorKind::InvalidInput, "V1 invalid run directory");
    let home = std::env::var_os("HOME").ok_or_else(bad)?;
    let root = std::path::PathBuf::from(home).join("Documents/SkyTrials");
    let dir = root.join(run);
    directory(&dir)?;
    let arm = args
        .windows(2)
        .find(|a| a[0] == "--experiment219")
        .ok_or_else(bad)?[1]
        .clone();
    let mode = args.windows(2).find(|a| a[0] == "--duo").ok_or_else(bad)?[1].clone();
    let mut staged = Vec::new();
    staged.try_reserve_exact(FRAMES).map_err(io::Error::other)?;
    Ok(Some(Log {
        dir,
        mode,
        arm,
        staged,
    }))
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

// Appended only to the scratch host module, never to a delivered app source.
pub(crate) fn inject_io() {
    use std::io::Write;
    let dir=std::path::PathBuf::from(std::env::var_os("CASE_DIR").unwrap());
    let tmp=dir.join("v1.frames.csv.part");
    let dst=dir.join("v1.frames.csv");
    assert!(publish_new(&dir,|f| {
        f.write_all(b"partial")?;
        Err(io::Error::other("forced write failure"))
    }).is_err());
    assert!(!tmp.exists() && !dst.exists());
    std::fs::write(&dst,b"foreign").unwrap();
    assert!(publish_new(&dir,|f| f.write_all(b"mine")).is_err());
    assert!(!tmp.exists());
    assert_eq!(std::fs::read(&dst).unwrap(),b"foreign");
    std::fs::write(&tmp,b"existing part").unwrap();
    assert!(publish_new(&dir,|_| panic!()).is_err());
    assert_eq!(std::fs::read(&tmp).unwrap(),b"existing part");
    let replaced=dir.join("replaced");
    std::fs::create_dir(&replaced).unwrap();
    let part=replaced.join("v1.frames.csv.part");
    assert!(publish_new(&replaced,|f| {
        f.write_all(b"original")?;
        std::fs::rename(&part,replaced.join("moved-original"))?;
        std::fs::write(&part,b"replacement")
    }).is_err());
    assert_eq!(std::fs::read(part).unwrap(),b"replacement");
    assert!(!replaced.join("v1.frames.csv").exists());
    println!("write error, link collision, foreign and replaced temporary retained");
}
