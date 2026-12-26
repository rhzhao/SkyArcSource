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

/// Append a stable sequence of complete clusters to the page scratch vector.
/// Neighbouring draws can be merged only for contiguous *source* indices.
pub(super) fn select(clusters: &[Cluster], indices: &[u32], cut: &Cut, out: &mut Vec<u32>) {
    let (mut start, mut end) = (0, 0);
    for c in clusters {
        // Use exactly the same predicate on both sides of a group switch.
        // A tie chooses the coarser geometry for the entire group.
        if !visible(&c.bounds, cut)
            || !fits(&c.own, c.error, cut)
            || fits(&c.parent, c.parent_error, cut)
        {
            continue;
        }
        let from = c.first as usize * 3;
        if from != end {
            out.extend_from_slice(&indices[start..end]);
            start = from;
        }
        end = from + c.count as usize * 3;
    }
    out.extend_from_slice(&indices[start..end]);
}

// One cache belongs to one immutable, validated page and one exclusive output
// allocation. It is rebuilt when the page or its allocation is replaced.
use std::{collections::HashMap, ops::Range};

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
#[derive(Clone, Copy, Debug)]
struct Span {
    src: u32,
    dst: u32,
    len: u32,
}
const MISSING: u32 = u32::MAX;
const MIN_SKIP: u32 = 8192; // Leave gaps of at least 32 KiB between writes.
const MAX_WRITES: usize = 8;

pub(super) struct Cache {
    indices: Vec<u32>,
    entries: Vec<Entry>,
    groups: Vec<Group>,
    accepted: Vec<bool>,
    last: Vec<u32>,
    spans: Vec<Span>,
    dirty: Vec<Range<u32>>,
    anchors: Vec<Span>,
    first: u32,
    slide: bool,
}

fn mark(dirty: &mut Vec<Range<u32>>, start: u32, end: u32) {
    let room = dirty.len() < MAX_WRITES;
    match dirty.last_mut() {
        Some(r) if !room || start - r.end < MIN_SKIP => r.end = end,
        _ => dirty.push(start..end),
    }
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

    // Allow an aligned change in first_index within the same output buffer.
    // The logical stream and draw count remain identical to the fixed mode.
    fn anchor(&mut self, count: u32, capacity: u32) {
        let slack = capacity - count;
        self.first = self
            .anchors
            .iter()
            .filter(|s| s.src <= slack)
            .max_by_key(|s| s.len)
            .map_or((slack / 6) * 3, |s| s.src);
        for anchor in &self.anchors {
            if anchor.src != self.first {
                mark(&mut self.dirty, anchor.dst, anchor.dst + anchor.len);
            }
        }
    }

    /// Re-evaluate view-dependent selection. Reuse only an identical source
    /// cluster at its exact prior destination. Equal counts alone don't suffice.
    fn plan(&mut self, cut: &Cut) -> u32 {
        for (flag, g) in self.accepted[2..].iter_mut().zip(&self.groups) {
            *flag = fits(&g.sphere, g.error, cut);
        }
        self.spans.clear();
        self.dirty.clear();
        self.anchors.clear();
        let mut count = 0;
        for (c, last) in self.entries.iter().zip(&mut self.last) {
            if !self.accepted[c.own as usize]
                || self.accepted[c.parent as usize]
                || !visible(&c.bounds, cut)
            {
                *last = MISSING;
                continue;
            }
            let end = count + c.len;
            if self.slide {
                // The same cluster stayed in place iff last_first + last_dst
                // equals candidate_first + current_dst. MISSING cannot match.
                let required = if *last == MISSING {
                    MISSING
                } else {
                    (self.first + *last).checked_sub(count).unwrap_or(MISSING)
                };
                match self.anchors.last_mut() {
                    Some(s) if s.src == required => s.len += c.len,
                    _ => self.anchors.push(Span {
                        src: required,
                        dst: count,
                        len: c.len,
                    }),
                }
            } else if *last != count {
                mark(&mut self.dirty, count, end);
            }
            *last = count;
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
        count
    }

    /// All lengths and offsets use indices, never bytes. Schedule writes only
    /// after checking the whole page. None tells the host to use the original
    /// scene and forces a complete refresh on the next successful selection.
    pub(super) fn update(
        &mut self,
        cut: &Cut,
        capacity: u32,
        scratch: &mut Vec<u32>,
        mut write: impl FnMut(u32, &[u32]),
    ) -> Option<u32> {
        let count = self.plan(cut);
        if count > capacity {
            self.last.fill(MISSING);
            return None;
        }
        if self.slide {
            self.anchor(count, capacity);
        }
        let mut cursor = 0;
        for range in &self.dirty {
            while self.spans[cursor].dst + self.spans[cursor].len <= range.start {
                cursor += 1;
            }
            let first = self.spans[cursor];
            if range.end <= first.dst + first.len {
                let src = first.src + (range.start - first.dst);
                write(
                    self.first + range.start,
                    &self.indices[src as usize..src as usize + range.len()],
                );
                continue;
            }
            scratch.clear();
            scratch.reserve(range.len());
            let mut at = range.start;
            while at < range.end {
                let span = self.spans[cursor];
                let start = (span.src + (at - span.dst)) as usize;
                let next = (span.dst + span.len).min(range.end);
                scratch.extend_from_slice(&self.indices[start..start + (next - at) as usize]);
                at = next;
                if at == span.dst + span.len {
                    cursor += 1;
                }
            }
            debug_assert_eq!(scratch.len(), range.len());
            write(self.first + range.start, scratch);
        }
        Some(count)
    }
}

/// Host switch is evaluated once for each independently owned page.
pub(super) enum Page {
    Reference(Vec<Cluster>, Vec<u32>),
    Retained(Cache),
}
impl Page {
    pub(super) fn new(clusters: Vec<Cluster>, indices: Vec<u32>) -> Self {
        match std::env::var("SKY261_B_CPU").as_deref() {
            Ok("slide") => {
                let mut cache = Cache::new(clusters, indices);
                cache.slide = true;
                Self::Retained(cache)
            }
            Ok("cache") => Self::Retained(Cache::new(clusters, indices)),
            _ => Self::Reference(clusters, indices),
        }
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn mode(&self) -> &'static str {
        match self {
            Self::Reference(..) => "reference",
            Self::Retained(c) if c.slide => "slide",
            Self::Retained(_) => "cache",
        }
    }
    pub(super) fn range(&self, count: u32) -> Range<u32> {
        let base = match self {
            Self::Reference(..) => 0,
            Self::Retained(c) => c.first,
        };
        base..base + count
    }
    pub(super) fn update(
        &mut self,
        cut: &Cut,
        capacity: u32,
        scratch: &mut Vec<u32>,
        mut write: impl FnMut(u32, &[u32]),
    ) -> Option<u32> {
        match self {
            Self::Reference(clusters, indices) => {
                scratch.clear();
                select(clusters, indices, cut, scratch);
                let n = u32::try_from(scratch.len()).ok()?;
                if n > capacity {
                    return None;
                }
                if n > 0 {
                    write(0, scratch);
                }
                Some(n)
            }
            Self::Retained(cache) => cache.update(cut, capacity, scratch, write),
        }
    }
}
