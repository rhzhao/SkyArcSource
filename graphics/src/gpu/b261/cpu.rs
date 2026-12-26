//! CPU reference for the same per-page cut as compute.wgsl.
//! Call only with a page whose triangle ranges have been checked on attach.
use super::{Cluster, Cut};

#[inline]
fn distance2(a: &[f32; 4], b: &[f32; 4]) -> f32 {
    let x = a[0] - b[0];
    let y = a[1] - b[1];
    let z = a[2] - b[2];
    x * x + y * y + z * z
}

#[inline]
fn visible(bounds: &[f32; 4], cut: &Cut) -> bool {
    let r = bounds[3];
    if cut.extra[0] <= 1.0e18 {
        let far = cut.extra[0] + r;
        if distance2(bounds, &cut.eye) > far * far {
            return false;
        }
    }
    // Plane offsets are local to the floating origin, unlike the LOD eye.
    let x = bounds[0] - cut.origin[0];
    let y = bounds[1] - cut.origin[1];
    let z = bounds[2] - cut.origin[2];
    cut.side
        .iter()
        .all(|p| p[0] * x + p[1] * y + p[2] * z + p[3] >= -r)
}

#[inline]
fn fits(sphere: &[f32; 4], error: f32, cut: &Cut) -> bool {
    // A zero tolerance requires leaves. A root's parent is never selectable.
    if error == 0.0 {
        return true;
    }
    let gain = cut.eye[3];
    if gain > 1.0e29 || error >= 1.0e29 {
        return false;
    }
    let depth = distance2(sphere, &cut.eye).sqrt() - sphere[3];
    let d = depth.max(cut.origin[3]);
    let lambda = cut.extra[1];
    let effective = if lambda > 0.0 {
        d / (1.0 + d * lambda)
    } else {
        d
    };
    error * gain <= effective
}

use std::{collections::HashMap, fmt, ops::Range};

#[derive(Clone, Copy, Debug)]
pub(super) struct Span {
    src: u32,
    dst: u32,
    len: u32,
}

/// Also check invisible transitions. Rounding can accept a parent while
/// rejecting its own child even if their balls are geometrically nested.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Fault {
    Overflow { needed: u32, capacity: u32 },
    Inverted { cluster: u32 },
    InvalidMode,
}
impl fmt::Display for Fault {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Overflow { needed, capacity } => write!(
                f,
                "capacity overflow, need {needed} indices, capacity {capacity}"
            ),
            Self::Inverted { cluster } => write!(f, "non-monotone group cut at cluster {cluster}"),
            Self::InvalidMode => write!(f, "invalid SKY261_B_CPU"),
        }
    }
}
fn checked(count: u32, capacity: u32, inverted: Option<u32>) -> Result<u32, Fault> {
    if count > capacity {
        return Err(Fault::Overflow {
            needed: count,
            capacity,
        });
    }
    if let Some(cluster) = inverted {
        return Err(Fault::Inverted { cluster });
    }
    Ok(count)
}

/// Scalar oracle. Keep the input order even for coincident triangles.
fn scalar(clusters: &[Cluster], cut: &Cut, mut emit: impl FnMut(Span)) -> (u32, Option<u32>) {
    let mut run = Span {
        src: 0,
        dst: 0,
        len: 0,
    };
    let mut count = 0;
    let mut inverted = None;
    for (i, c) in clusters.iter().enumerate() {
        let own = fits(&c.own, c.error, cut);
        let parent = fits(&c.parent, c.parent_error, cut);
        if parent && !own {
            inverted.get_or_insert(i as u32);
        }
        if !own || parent || !visible(&c.bounds, cut) {
            continue;
        }
        let src = c.first * 3;
        if src != run.src + run.len {
            if run.len > 0 {
                emit(run);
            }
            run = Span {
                src,
                dst: count,
                len: 0,
            };
        }
        run.len += c.count * 3;
        count += c.count * 3;
    }
    if run.len > 0 {
        emit(run);
    }
    (count, inverted)
}

/// Unchecked reference for geometry tests, including deliberately invalid
/// examples. All live draws use Page::stage and check both failure modes.
#[allow(dead_code)]
pub(super) fn select(clusters: &[Cluster], indices: &[u32], cut: &Cut, out: &mut Vec<u32>) {
    scalar(clusters, cut, |s| {
        out.extend_from_slice(&indices[s.src as usize..(s.src + s.len) as usize])
    });
}

struct Group {
    sphere: [f32; 4],
    error: f32,
}
struct Entry {
    bounds: [f32; 4],
    first: u32,
    len: u32,
    own: u32,
    parent: u32,
}
const _: () = assert!(std::mem::size_of::<Entry>() == 32);
const MISSING: u32 = u32::MAX;
const MAX_WRITES: usize = 16;
const MAX_GAP: u32 = 8192;

pub(super) struct Cache {
    indices: Vec<u32>,
    entries: Vec<Entry>,
    groups: Vec<Group>,
    accepted: Vec<bool>,
    // Last committed draw and current plan never alias. An empty selection
    // or abandoned multi-page plan leaves last and first unchanged.
    last: Vec<u32>,
    next: Vec<u32>,
    spans: Vec<Span>,
    dirty: Vec<Range<u32>>,
    anchors: Vec<Span>,
    rank: Vec<(u32, u32)>,
    first: u32,
    pending_first: u32,
    slide: bool,
    exact: bool,
}

fn mark(dirty: &mut Vec<Range<u32>>, start: u32, end: u32) {
    match dirty.last_mut() {
        Some(r) if start == r.end => r.end = end,
        _ => dirty.push(start..end),
    }
}

// Among all ways of reducing n dirty runs to k calls, the cheapest one
// bridges the n-k smallest clean gaps. Only spend the optional merge budget
// on small gaps. The byte-priority 'exact' mode skips this step entirely.
fn coalesce(dirty: &mut Vec<Range<u32>>, rank: &mut Vec<(u32, u32)>) {
    if dirty.len() < 2 {
        return;
    }
    rank.clear();
    let mut raw = dirty[0].len();
    for i in 1..dirty.len() {
        raw += dirty[i].len();
        rank.push((dirty[i].start - dirty[i - 1].end, i as u32));
    }
    rank.sort_unstable();
    let forced = dirty.len().saturating_sub(MAX_WRITES);
    let mut budget = raw / 8;
    let mut n = 0;
    for &(gap, _) in rank.iter() {
        if n >= forced && (gap >= MAX_GAP || gap as usize > budget) {
            break;
        }
        n += 1;
        budget = budget.saturating_sub(gap as usize);
    }
    if n == 0 {
        return;
    }
    let threshold = rank[n - 1];
    let mut dst = 0;
    for i in 1..dirty.len() {
        let key = (dirty[i].start - dirty[dst].end, i as u32);
        if key <= threshold {
            dirty[dst].end = dirty[i].end;
        } else {
            dst += 1;
            dirty[dst] = dirty[i].clone();
        }
    }
    dirty.truncate(dst + 1);
}

// Count every surviving run at an offset, including runs separated by a
// source replacement of equal length. Ties prefer the prior base.
fn best_base(anchors: &[Span], slack: u32, prior: u32, rank: &mut Vec<(u32, u32)>) -> u32 {
    rank.clear();
    for s in anchors {
        if s.src <= slack {
            rank.push((s.src, s.len));
        }
    }
    rank.sort_unstable();
    let mut base = (slack / 6) * 3;
    let mut best = 0;
    let mut sum = 0;
    let mut prev = MISSING;
    for &(offset, len) in rank.iter() {
        if offset != prev {
            sum = 0;
            prev = offset;
        }
        sum += len;
        if sum > best || (sum == best && offset == prior) {
            best = sum;
            base = offset;
        }
    }
    base
}

impl Cache {
    /// Page validation guarantees disjoint triangle ranges and a u32 index count.
    pub(super) fn new(clusters: Vec<Cluster>, indices: Vec<u32>) -> Self {
        let mut groups = Vec::new();
        let mut ids = HashMap::new();
        let mut intern = |sphere: [f32; 4], error: f32| {
            if error == 0.0 {
                return 0;
            }
            if error >= 1e29 {
                return 1;
            }
            let key = (sphere.map(f32::to_bits), error.to_bits());
            *ids.entry(key).or_insert_with(|| {
                groups.push(Group { sphere, error });
                groups.len() as u32 + 1
            })
        };
        // Collecting by value can retain the original 64-byte record storage
        // even though the hot loop only needs 32 bytes per entry.
        let mut entries = Vec::with_capacity(clusters.len());
        for c in clusters {
            entries.push(Entry {
                bounds: c.bounds,
                first: c.first * 3,
                len: c.count * 3,
                own: intern(c.own, c.error),
                parent: intern(c.parent, c.parent_error),
            });
        }
        let mut accepted = vec![false; groups.len() + 2];
        accepted[0] = true;
        Self {
            last: vec![MISSING; entries.len()],
            next: vec![MISSING; entries.len()],
            rank: Vec::new(),
            pending_first: 0,
            exact: false,
            indices,
            entries,
            groups,
            accepted,
            spans: Vec::new(),
            dirty: Vec::with_capacity(MAX_WRITES),
            anchors: Vec::new(),
            first: 0,
            slide: false,
        }
    }

    fn stage(&mut self, cut: &Cut, capacity: u32) -> Result<u32, Fault> {
        for (flag, g) in self.accepted[2..].iter_mut().zip(&self.groups) {
            *flag = fits(&g.sphere, g.error, cut);
        }
        self.spans.clear();
        self.dirty.clear();
        self.anchors.clear();
        let mut count = 0;
        let mut inverted = None;
        for (i, ((c, &last), next)) in self
            .entries
            .iter()
            .zip(&self.last)
            .zip(&mut self.next)
            .enumerate()
        {
            let own = self.accepted[c.own as usize];
            let parent = self.accepted[c.parent as usize];
            if parent && !own {
                inverted.get_or_insert(i as u32);
            }
            if !own || parent || !visible(&c.bounds, cut) {
                *next = MISSING;
                continue;
            }
            let end = count + c.len;
            if self.slide {
                let required = if last == MISSING {
                    MISSING
                } else {
                    (self.first + last).checked_sub(count).unwrap_or(MISSING)
                };
                match self.anchors.last_mut() {
                    Some(s) if s.src == required => s.len += c.len,
                    _ => self.anchors.push(Span {
                        src: required,
                        dst: count,
                        len: c.len,
                    }),
                }
            } else if last != count {
                mark(&mut self.dirty, count, end);
            }
            *next = count;
            match self.spans.last_mut() {
                Some(s) if s.src + s.len == c.first => s.len += c.len,
                _ => self.spans.push(Span {
                    src: c.first,
                    dst: count,
                    len: c.len,
                }),
            }
            count = end;
        }
        checked(count, capacity, inverted)?;
        if count == 0 {
            return Ok(0);
        }
        self.pending_first = 0;
        if self.slide {
            self.pending_first =
                best_base(&self.anchors, capacity - count, self.first, &mut self.rank);
            for s in &self.anchors {
                if s.src != self.pending_first {
                    mark(&mut self.dirty, s.dst, s.dst + s.len);
                }
            }
        }
        if !self.exact {
            coalesce(&mut self.dirty, &mut self.rank);
        }
        Ok(count)
    }
    fn commit(&mut self, scratch: &mut Vec<u32>, write: impl FnMut(u32, &[u32])) {
        if self.spans.is_empty() {
            return;
        }
        upload(
            &self.indices,
            &self.spans,
            &self.dirty,
            self.pending_first,
            scratch,
            write,
        );
        self.first = self.pending_first;
        std::mem::swap(&mut self.last, &mut self.next);
    }
}

fn upload(
    indices: &[u32],
    spans: &[Span],
    dirty: &[Range<u32>],
    base: u32,
    scratch: &mut Vec<u32>,
    mut write: impl FnMut(u32, &[u32]),
) {
    let mut cursor = 0;
    for range in dirty {
        while spans[cursor].dst + spans[cursor].len <= range.start {
            cursor += 1;
        }
        let first = spans[cursor];
        if range.end <= first.dst + first.len {
            let src = first.src + (range.start - first.dst);
            write(
                base + range.start,
                &indices[src as usize..src as usize + range.len()],
            );
            continue;
        }
        scratch.clear();
        scratch.reserve(range.len());
        let mut at = range.start;
        while at < range.end {
            let span = spans[cursor];
            let start = (span.src + (at - span.dst)) as usize;
            let next = (span.dst + span.len).min(range.end);
            scratch.extend_from_slice(&indices[start..start + (next - at) as usize]);
            at = next;
            if at == span.dst + span.len {
                cursor += 1;
            }
        }
        debug_assert_eq!(scratch.len(), range.len());
        write(base + range.start, scratch);
    }
}

// Exactly one immutable source generation and one exclusive output buffer.
// The host stages each active page once, then commits all nonempty plans in
// queue order only after the entire frame passes validation.
pub(super) enum Page {
    Reference(Vec<Cluster>, Vec<u32>, Vec<Span>),
    Retained(Cache),
    Invalid,
}
impl Page {
    pub(super) fn new(clusters: Vec<Cluster>, indices: Vec<u32>) -> Self {
        match std::env::var("SKY261_B_CPU") {
            Ok(mode) => Self::configured(&mode, clusters, indices),
            Err(std::env::VarError::NotPresent) => Self::configured("", clusters, indices),
            Err(_) => Self::Invalid,
        }
    }
    fn configured(mode: &str, clusters: Vec<Cluster>, indices: Vec<u32>) -> Self {
        match mode {
            "" | "0" | "ref" | "reference" => Self::Reference(clusters, indices, Vec::new()),
            "cache" | "slide" | "exact" => {
                let mut cache = Cache::new(clusters, indices);
                cache.slide = mode != "cache";
                cache.exact = mode == "exact";
                Self::Retained(cache)
            }
            _ => Self::Invalid,
        }
    }
    pub(super) fn mode(&self) -> &'static str {
        match self {
            Self::Reference(..) => "reference",
            Self::Retained(c) if c.exact => "exact",
            Self::Retained(c) if c.slide => "slide",
            Self::Retained(_) => "cache",
            Self::Invalid => "invalid",
        }
    }
    pub(super) fn range(&self, count: u32) -> Range<u32> {
        let base = match self {
            Self::Retained(c) if count != 0 => c.first,
            _ => 0,
        };
        base..base + count
    }
    /// All active pages must pass before the first queued write. Logging also
    /// applies outside the diagnostic trace and includes the stable page ID.
    pub(super) fn prepare(&mut self, cut: &Cut, capacity: u32, id: usize) -> Option<u32> {
        self.stage(cut, capacity)
            .map_err(|e| {
                eprintln!(
                    "[B261] CPU {e} on page {id}, mode {}, using Dev259 for this frame",
                    self.mode()
                );
            })
            .ok()
    }
    pub(super) fn stage(&mut self, cut: &Cut, capacity: u32) -> Result<u32, Fault> {
        match self {
            Self::Reference(clusters, _, spans) => {
                spans.clear();
                let (count, inverted) = scalar(clusters, cut, |s| spans.push(s));
                checked(count, capacity, inverted)
            }
            Self::Retained(c) => c.stage(cut, capacity),
            Self::Invalid => Err(Fault::InvalidMode),
        }
    }
    pub(super) fn commit(&mut self, scratch: &mut Vec<u32>, write: impl FnMut(u32, &[u32])) {
        match self {
            Self::Reference(_, indices, spans) => {
                if let Some(last) = spans.last() {
                    let all = 0..last.dst + last.len;
                    upload(
                        indices,
                        spans,
                        std::slice::from_ref(&all),
                        0,
                        scratch,
                        write,
                    );
                }
            }
            Self::Retained(c) => c.commit(scratch, write),
            Self::Invalid => unreachable!("stage rejected invalid CPU mode"),
        }
    }
    #[cfg(test)]
    pub(super) fn update(
        &mut self,
        cut: &Cut,
        capacity: u32,
        scratch: &mut Vec<u32>,
        write: impl FnMut(u32, &[u32]),
    ) -> Option<u32> {
        let n = self.stage(cut, capacity).ok()?;
        if n > 0 {
            self.commit(scratch, write);
        }
        Some(n)
    }
}
