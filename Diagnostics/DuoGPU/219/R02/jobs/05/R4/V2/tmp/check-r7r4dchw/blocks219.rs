//! J05-R2-01, diagnostic CPU model only. No shader, draw, buffer or history.
//! Build against one immutable upload in its original index order. The
//! reverse lists have one entry per distinct (64-vertex block, run), and a
//! count for *every* index occurrence, including repeated/shared vertices.
use std::ops::Range;

const BLOCK: usize = 64;
const WORLD: f32 = 32768.;
pub type Stamp = [u32; 4];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Key {
    pub page: u32,
    pub generation: u64,
    pub content: u64,
    pub vertices: u32,
    pub widths: [u32; 2], // main, witness
}

#[derive(Clone, Debug)]
pub struct Run {
    pub ix: Range<u32>,
    pub parent: usize,
    pub bounds: [f32; 6],
    // Inherited flags from the whole structure. Unknown is a veto.
    pub retain: bool,
}

#[derive(Clone, Debug)]
pub struct Sample {
    pub key: Key,
    pub stamp: Stamp,
    pub slot: usize,   // page-local logical run, including unselected runs
    pub global: usize, // original index into this frame's measured slots
    pub ix: Range<u32>,
    pub count: u64,
}

// Historical CPU audit only. Not an R4 proof: the new V3 geometric
// controls, complete run and seal must be checked independently by V3.
#[derive(Clone, Copy, Debug)]
pub struct Batch {
    pub stamp: Stamp,
    pub group: usize,
    pub first: usize,
    pub len: usize,
    pub ends: [u64; 2],
}

pub struct Frame<'a> {
    pub key: Key,
    pub stamp: Stamp,
    pub vp: [f32; 16],
    pub origin: [f32; 4],
    pub selected: &'a [bool],
    pub batches: Vec<Batch>,
    pub total: usize,
    pub page_span: Range<usize>,
    pub samples: &'a [Sample],
}

#[derive(Clone, Copy)]
struct Reference {
    slot: u32,
    uses: u32,
}

pub struct Table<'a> {
    key: Key,
    parents: usize,
    runs: &'a [Run],
    indices: &'a [u32],
    valid: Vec<bool>,
    root: Vec<usize>,
    refs: Vec<Vec<Reference>>,
}

pub struct Report {
    pub blocks: usize,
    pub multi_run_blocks: usize,
    pub links: usize,
    pub references: u32,
    pub tested: usize,
    pub selected_triangles: u32,
    pub eligible_triangles: u32,
    pub marked_triangles: u32,
    pub marked_blocks: usize,
    pub mask_bytes: usize,
    // Intentionally private. All bits default to keep, including padding.
    vertices: u32,
    keep: Vec<u32>,
}

impl Report {
    pub fn kept(&self, vertex: u32) -> bool {
        if vertex >= self.vertices {
            return true;
        }
        let b = vertex as usize / BLOCK;
        self.keep
            .get(b / 32)
            .is_none_or(|word| word & (1 << (b % 32)) != 0)
    }
}

fn find(parent: &mut [usize], mut b: usize) -> usize {
    while parent[b] != b {
        parent[b] = parent[parent[b]];
        b = parent[b];
    }
    b
}
fn join(parent: &mut [usize], a: usize, b: usize) {
    let (a, b) = (find(parent, a), find(parent, b));
    parent[a.max(b)] = a.min(b);
}

fn filled<T: Clone>(len: usize, value: T) -> Option<Vec<T>> {
    let mut v = Vec::new();
    v.try_reserve_exact(len).ok()?;
    v.resize(len, value);
    Some(v)
}

impl<'a> Table<'a> {
    pub fn build(
        key: Key,
        parents: &[Range<u32>],
        indices: &'a [u32],
        runs: &'a [Run],
        vertex: impl Fn(u32) -> Option<([f32; 3], bool)>,
    ) -> Option<Self> {
        let len = u32::try_from(indices.len()).ok()?;
        if key.generation == 0
            || key.page == 0
            || key.content == 0
            || key.vertices == 0
            || key.vertices > 1_000_003
            || len == 0
            || len % 3 != 0
            || parents.is_empty()
            || runs.is_empty()
            || runs.len() > indices.len() / 3
        {
            return None;
        }
        let short = key.widths[0] == 2;
        let odd = short && parents.iter().any(|p| p.start % 2 != 0);
        if !matches!((odd, key.widths), (true, [2, 4]) | (false, [2, 2] | [4, 4]))
            || short && key.vertices > 65536
        {
            return None;
        }
        let mut at = 0;
        for p in parents {
            if p.start != at || p.is_empty() || p.end % 3 != 0 || p.end > len {
                return None;
            }
            at = p.end;
        }
        if at != len {
            return None;
        }
        let n = (key.vertices as usize).div_ceil(BLOCK);
        let mut root = filled(n, 0)?;
        for (i, r) in root.iter_mut().enumerate() {
            *r = i;
        }
        let mut refs = filled(n, Vec::<Reference>::new())?;
        let mut valid = filled(runs.len(), false)?;
        at = 0;
        for (slot, r) in runs.iter().enumerate() {
            let parent = parents.get(r.parent)?;
            if r.ix.start != at
                || r.ix.is_empty()
                || r.ix.end % 3 != 0
                || r.ix.start < parent.start
                || r.ix.end > parent.end
                || (0..3).any(|i| {
                    !(-WORLD <= r.bounds[i]
                        && r.bounds[i] <= r.bounds[i + 3]
                        && r.bounds[i + 3] <= WORLD)
                })
            {
                return None;
            }
            at = r.ix.end;
            valid[slot] = !odd && !r.retain && (!short || r.ix.start % 2 == 0);
            for tri in indices[r.ix.start as usize..r.ix.end as usize].chunks_exact(3) {
                let mut blocks = [0; 3];
                for (j, &vid) in tri.iter().enumerate() {
                    if vid >= key.vertices {
                        return None;
                    }
                    let (p, eligible) = vertex(vid)?;
                    if (0..3).any(|i| !(r.bounds[i] <= p[i] && p[i] <= r.bounds[i + 3])) {
                        return None;
                    }
                    valid[slot] &= eligible;
                    let b = vid as usize / BLOCK;
                    blocks[j] = b;
                    let list = &mut refs[b];
                    if list.last().is_none_or(|last| last.slot != slot as u32) {
                        list.try_reserve(1).ok()?;
                        list.push(Reference {
                            slot: slot as u32,
                            uses: 0,
                        });
                    }
                    let last = list.last_mut()?;
                    last.uses = last.uses.checked_add(1)?;
                }
                // A mark may not divide a triangle. Sharing a block or
                // vertex propagates a veto transitively, also across runs.
                join(&mut root, blocks[0], blocks[1]);
                join(&mut root, blocks[0], blocks[2]);
            }
        }
        if at != len {
            return None;
        }
        for i in 0..n {
            root[i] = find(&mut root, i);
        }
        Some(Self {
            key,
            parents: parents.len(),
            runs,
            indices,
            valid,
            root,
            refs,
        })
    }

    // None invalidates the entire observation. Unselected runs, unobserved
    // vertices and padding retain their default. No marker is a draw order.
    pub fn monitor(&self, f: &Frame<'_>, control_only: bool) -> Option<Report> {
        if self.key != f.key
            || f.stamp.contains(&0)
            || f.batches.is_empty()
            || f.page_span.start > f.page_span.end
            || f.page_span.end > f.total
            || f.page_span.len() != f.samples.len()
            || f.selected.len() != self.parents
            || !view_ok(&f.vp, &f.origin)
        {
            return None;
        }
        // Check ALL groups, not just the group of the page's first slot.
        // Derive the partition from first/len. Empty frames still have controls.
        let mut next = 0;
        for (group, batch) in f.batches.iter().enumerate() {
            if batch.stamp != f.stamp
                || batch.group != group
                || batch.first != next
                || batch.ends != [1, 2]
                || batch.len > 8190
                || (batch.len == 0 && (f.total != 0 || f.batches.len() != 1))
            {
                return None;
            }
            next = next.checked_add(batch.len)?;
        }
        if next != f.total
            || !f
                .samples
                .iter()
                .zip(f.page_span.clone())
                .all(|(s, n)| s.global == n)
        {
            return None;
        }
        let mut eligible_triangles = 0;
        let mut safe = filled(self.runs.len(), false)?;
        let mut samples = f.samples.iter();
        let mut selected_triangles = 0;
        for (slot, r) in self.runs.iter().enumerate() {
            if !f.selected[r.parent] {
                continue;
            }
            let s = samples.next()?;
            if s.key != f.key || s.stamp != f.stamp || s.slot != slot || s.ix != r.ix {
                return None;
            }
            selected_triangles += (r.ix.end - r.ix.start) / 3;
            let proposal = self.valid[slot] && outside(&f.vp, &f.origin, &r.bounds);
            if proposal && s.count != 0 {
                return None;
            }
            safe[slot] = proposal && !control_only;
            if safe[slot] {
                eligible_triangles += r.ix.len() as u32 / 3;
            }
        }
        if samples.next().is_some() {
            return None;
        }
        let mut all = filled(self.refs.len(), true)?;
        let mut marked = filled(self.refs.len().div_ceil(32), u32::MAX)?;
        let mut total = 0u32;
        let mut links = 0;
        let mut multi = 0;
        for (i, refs) in self.refs.iter().enumerate() {
            links += refs.len();
            multi += usize::from(refs.len() > 1);
            for edge in refs {
                total = total.checked_add(edge.uses)?;
                all[self.root[i]] &= safe[edge.slot as usize];
            }
        }
        if total as usize != self.indices.len() {
            return None;
        }
        let mut marked_blocks = 0;
        for (i, refs) in self.refs.iter().enumerate() {
            if !refs.is_empty() && all[self.root[i]] {
                marked[i / 32] &= !(1u32 << (i % 32));
                marked_blocks += 1;
            }
        }
        let mut report = Report {
            blocks: self.refs.len(),
            multi_run_blocks: multi,
            links,
            references: total,
            tested: f.samples.len(),
            selected_triangles,
            eligible_triangles,
            marked_triangles: 0,
            marked_blocks,
            mask_bytes: marked.len() * 4,
            vertices: self.key.vertices,
            keep: marked,
        };
        // Independent primitive-by-primitive audit over the original bytes.
        // Includes every unselected run and every shared-vertex occurrence.
        for (slot, r) in self.runs.iter().enumerate() {
            for tri in self.indices[r.ix.start as usize..r.ix.end as usize].chunks_exact(3) {
                let keep = report.kept(tri[0]);
                if keep != report.kept(tri[1])
                    || keep != report.kept(tri[2])
                    || !keep && !safe[slot]
                {
                    return None;
                }
                report.marked_triangles += u32::from(!keep);
            }
        }
        Some(report)
    }
}

fn view_ok(vp: &[f32; 16], origin: &[f32; 4]) -> bool {
    let norm = |r: usize| (0..3).map(|i| vp[i * 4 + r].powi(2)).sum::<f32>();
    origin[3] == 0.
        && origin.iter().all(|x| x.abs() <= WORLD)
        && vp.iter().all(|x| x.abs() <= 65536.)
        && [vp[2], vp[6], vp[10]] == [0.; 3]
        && (0.01..=16.).contains(&vp[14])
        && (0.99..=1.01).contains(&norm(3))
        && [0, 1]
            .into_iter()
            .all(|r| (0.001..=4096.).contains(&norm(r)))
}

// CPU-only independent verification of the V1 four-side criterion. Require
// *all eight* corners to be safely in front of near, and all to be outside
// one common side. Never classify by depth alone.
fn outside(vp: &[f32; 16], origin: &[f32; 4], b: &[f32; 6]) -> bool {
    let m = vp.map(f64::from);
    let o = origin.map(f64::from);
    let err: [f64; 4] = std::array::from_fn(|r| {
        32. * f64::from(f32::EPSILON)
            * (m[12 + r].abs()
                + (0..3)
                    .map(|i| m[i * 4 + r].abs() * (f64::from(WORLD) + o[i].abs()))
                    .sum::<f64>())
    });
    let mut sides = [true; 4];
    for k in 0..8 {
        let c: [f64; 4] = std::array::from_fn(|r| {
            m[12 + r]
                + (0..3)
                    .map(|i: usize| m[i * 4 + r] * (f64::from(b[i + 3 * ((k >> i) & 1)]) - o[i]))
                    .sum::<f64>()
        });
        if c[3] - c[2] <= 1. + err[2] + err[3] {
            return false;
        }
        for (s, side) in sides.iter_mut().enumerate() {
            let a = s / 2;
            *side &= c[3] + if s % 2 == 0 { c[a] } else { -c[a] } < -(1. + err[a] + err[3]);
        }
    }
    sides.contains(&true)
}
