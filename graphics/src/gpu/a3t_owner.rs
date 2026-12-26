// Input vertices and triangle order are immutable. Record only the vertices
// that must be clipped from the *main* B draw for a single source owner.
use super::{FacadeVertex, Mesh};
use std::collections::HashSet;

const STRIDE: usize = std::mem::size_of::<FacadeVertex>();

type Law = [u32; 5];
type RuleSpan = (u32, u32, [f32; 4], f32, [f32; 4], f32);
fn law(s: [f32; 4], e: f32) -> Law {
    [s[0], s[1], s[2], s[3], e].map(f32::to_bits)
}
// Walk the current, validated B partition from leaves to roots. R7 never
// approximates a cut at the CPU and does not use frame results for provenance.
// The key includes the complete post-MEND and post-facade transition rule.
fn ancestry(spans: &[RuleSpan], indices: &[u32], flags: &[u8]) -> Option<Vec<u8>> {
    use std::collections::HashMap;
    let mut order = (0..spans.len()).collect::<Vec<_>>();
    order.sort_unstable_by_key(|&i| spans[i].3.to_bits());
    let mut parents = HashMap::<Law, u8>::new();
    let mut claims = vec![0; spans.len()];
    for i in order {
        let (first, n, own, error, up, parent) = spans[i];
        let root = parent == 1e30 || parent == f32::INFINITY;
        if !(0.0..=1e8).contains(&error)
            || !(parent > error)
            || (!root && parent > 1e8)
            || own[3] < 0.
            || up[3] < 0.
            || !own.into_iter().chain(up).all(|v| v.abs() <= 1e8)
        {
            return None;
        }
        let mut tag = if error == 0. {
            0
        } else {
            let v = parents.get_mut(&law(own, error))?;
            *v |= 4;
            *v & 3
        };
        if error == 0. {
            for &j in indices.get(first as usize * 3..first.checked_add(n)? as usize * 3)? {
                let code = *flags.get(j as usize)?;
                if code & WARM != 0 {
                    tag |= if code & SOURCE != 0 { 1 } else { 2 };
                }
            }
        }
        claims[i] = tag;
        if !root {
            *parents.entry(law(up, parent)).or_default() |= tag;
        }
    }
    if parents.values().any(|tag| tag & 4 == 0) {
        return None;
    }
    Some(claims)
}
const WARM: u8 = 1;
const SOURCE: u8 = 2;
const CLAIM: u8 = 4;
const KEEP: u8 = 8;
const FOREIGN: u8 = 16;

// A shared vertex is one draw owner. Extend an unanchored selection to a
// connected synthetic component only if no authored other pane reaches it.
fn components(spans: &[RuleSpan], indices: &[u32], flags: &mut [u8], masks: &[u8]) -> Option<()> {
    const INCLUDED: u8 = 32;
    let mut edges = Vec::new();
    for (&(first, n, _, error, _, _), &kind) in spans.iter().zip(masks) {
        for ids in indices
            .get(first as usize * 3..first.checked_add(n)? as usize * 3)?
            .chunks_exact(3)
        {
            let [i, j, k] = [ids[0] as usize, ids[1] as usize, ids[2] as usize];
            let (x, y, z) = (*flags.get(i)?, *flags.get(j)?, *flags.get(k)?);
            if (x | y | z) & (WARM | SOURCE) != WARM {
                continue;
            }
            if (x & y & z) & WARM == 0 {
                return None;
            }
            let tag = if error == 0. || kind & 1 == 0 {
                FOREIGN
            } else if kind == 1 {
                INCLUDED
            } else {
                0
            };
            for v in [i, j, k] {
                flags[v] |= tag;
            }
            edges.push([i, j, k]);
        }
    }
    let mut done = false;
    for _ in 0..64 {
        let mut any = false;
        for &[i, j, k] in &edges {
            let tag = (flags[i] | flags[j] | flags[k]) & (INCLUDED | FOREIGN);
            for v in [i, j, k] {
                if flags[v] & tag != tag {
                    flags[v] |= tag;
                    any = true;
                }
            }
        }
        if !any {
            done = true;
            break;
        }
    }
    if !done {
        return None;
    }

    for [i, j, k] in edges {
        let tag = flags[i] & (INCLUDED | FOREIGN);
        if tag == (INCLUDED | FOREIGN) {
            return None;
        }
        if tag == INCLUDED {
            for v in [i, j, k] {
                flags[v] |= INHERITED;
            }
        }
    }

    Some(())
}
const INHERITED: u8 = 64;

#[derive(Default)]
pub(crate) struct Tracker {
    pages: usize,
    precise: bool,
    source: usize,
    claimed: usize,
    inherited: usize,
    masks: Vec<Mask>,
}
#[derive(Clone)]
pub(crate) struct Mask {
    pub(crate) owner: usize,
    pub(crate) bits: Vec<u32>,
}
impl Mask {
    fn new(owner: usize) -> Self {
        Self {
            owner,
            bits: vec![],
        }
    }
    fn mark(&mut self, vertex: u32) -> Option<()> {
        let word = vertex >> 5;
        if self.bits.is_empty() {
            self.bits.push(word);
        }
        let start = self.bits[0];
        if word < start {
            return None;
        }
        let slot = (word - start + 1) as usize;
        if slot >= self.bits.len() {
            self.bits.resize(slot + 1, 0);
        }
        self.bits[slot] |= 1 << (vertex & 31);
        Some(())
    }
    pub(crate) fn owns(&self, vertex: u32) -> bool {
        let Some(&first) = self.bits.first() else {
            return false;
        };
        let Some(slot) = (vertex >> 5).checked_sub(first) else {
            return false;
        };
        self.bits
            .get(1 + slot as usize)
            .is_some_and(|x| x & (1 << (vertex & 31)) != 0)
    }
}
fn oriented(ids: &[u32]) -> [u32; 3] {
    let a = [ids[0], ids[1], ids[2]];
    a.min([a[1], a[2], a[0]]).min([a[2], a[0], a[1]])
}
impl Tracker {
    pub(crate) fn with_ancestry(precise: bool) -> Self {
        Self {
            precise,
            ..Default::default()
        }
    }
    pub(crate) fn precise(&self) -> bool {
        self.precise
    }
    #[allow(dead_code)]
    pub(crate) fn inherited(&self) -> usize {
        self.inherited
    }
    #[allow(clippy::too_many_arguments)]
    #[allow(dead_code)]
    pub(crate) fn capture(
        tracker: &mut Option<Self>,
        page: usize,
        owner: usize,
        base: usize,
        m: &Mesh,
        vertices: &[u8],
        indices: &[u32],
        original: Option<&[u32]>,
        clusters: impl Iterator<Item = (u32, u32, bool)>,
    ) {
        if tracker.as_ref().is_some_and(|t| t.precise) {
            *tracker = None;
            return;
        }
        Self::capture_dag(
            tracker,
            page,
            owner,
            base,
            m,
            vertices,
            indices,
            original,
            clusters.map(|(first, n, leaf)| {
                (
                    first,
                    n,
                    [0.; 4],
                    if leaf { 0. } else { 1. },
                    [0.; 4],
                    f32::INFINITY,
                )
            }),
        );
    }
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn capture_dag(
        tracker: &mut Option<Self>,
        page: usize,
        owner: usize,
        base: usize,
        m: &Mesh,
        vertices: &[u8],
        indices: &[u32],
        original: Option<&[u32]>,
        clusters: impl Iterator<Item = RuleSpan>,
    ) {
        let Some(t) = tracker.as_mut() else { return };
        if t.add(page, owner, base, m, vertices, indices, original, clusters)
            .is_none()
        {
            *tracker = None;
        }
    }
    #[allow(clippy::too_many_arguments)]
    fn add(
        &mut self,
        page: usize,
        owner: usize,
        base: usize,
        m: &Mesh,
        vertices: &[u8],
        indices: &[u32],
        original: Option<&[u32]>,
        clusters: impl Iterator<Item = RuleSpan>,
    ) -> Option<()> {
        if page != self.pages + 1
            || owner == 0
            || owner > page
            || vertices.len() % STRIDE != 0
            || STRIDE != 24
        {
            return None;
        }
        self.pages = page;
        let remap = original?;
        if remap.len() != m.indices.len() {
            return None;
        }
        let mut positions = HashSet::new();
        let mut leaves = HashSet::new();
        for t in &m.scenery {
            if t.reach != 2500. {
                continue;
            }
            let range = t.far.start as usize..t.far.end as usize;
            let src = m.indices.get(range.clone())?;
            let map = remap.get(range)?;
            if src.len() % 3 != 0 {
                return None;
            }
            for (tri, ids) in src.chunks_exact(3).zip(map.chunks_exact(3)) {
                let v = m.vertices.get(tri[0] as usize)?;
                if v.part != 3.5 || v.paint[3] != 37. || v.paint[0] <= 0.103 {
                    continue;
                }
                for (&i, &j) in tri.iter().zip(ids) {
                    let a = m.vertices.get(i as usize)?;
                    if a.part != 3.5 || a.paint[3] != 37. || a.paint[0] <= 0.103 {
                        return None;
                    }
                    let idx = j as usize * STRIDE;
                    if vertices.get(idx..idx + STRIDE)?
                        != bytemuck::bytes_of(&FacadeVertex::encode(a))
                    {
                        return None;
                    }
                    positions.insert(a.p.map(f32::to_bits));
                }
                if !leaves.insert(oriented(ids)) {
                    return None;
                }
            }
        }
        if leaves.is_empty() {
            return Some(());
        }
        self.source += leaves.len();
        // Other source glazing must stay in B even if a replacement
        // vertex has a new index or a slightly different paint.
        let mut foreign = HashSet::new();
        if self.precise {
            for v in &m.vertices {
                if v.part == 3.5 && v.paint[3] == 37. && v.paint[0] > 0.103 {
                    let pos = v.p.map(f32::to_bits);
                    if !positions.contains(&pos) {
                        foreign.insert(pos);
                    }
                }
            }
        }
        // The usual proof is an exact authored position. Solid additionally
        // traces newly generated vertices using the validated B cut records.
        // No marked vertex may be shared with an unrelated primitive.
        let mut flags = Vec::with_capacity(vertices.len() / STRIDE);
        for bytes in vertices.chunks_exact(STRIDE) {
            let mut code = 0;
            if bytes[15] == 37 {
                let a = bytemuck::pod_read_unaligned::<FacadeVertex>(bytes);
                if a.u > 0.103 {
                    code = WARM;
                    if positions.contains(&a.xyz.map(f32::to_bits)) {
                        code |= SOURCE;
                    } else if self.precise && foreign.contains(&a.xyz.map(f32::to_bits)) {
                        code |= FOREIGN;
                    }
                }
            }
            flags.push(code);
        }
        let mut clusters = clusters;
        let mut groups = Vec::new();
        if self.precise {
            groups.extend(clusters.by_ref());
            let claims = ancestry(&groups, indices, &flags)?;
            components(&groups, indices, &mut flags, &claims)?;
        }
        let mut end = 0;
        for (first, n, _, error, _, _) in groups.into_iter().chain(clusters) {
            let leaf = error == 0.;
            if first != end || n == 0 {
                return None;
            }
            end = first.checked_add(n)?;
            for i in indices
                .get(first as usize * 3..end as usize * 3)?
                .chunks_exact(3)
            {
                let ids = [i[0] as usize, i[1] as usize, i[2] as usize];
                let [a, b, c] = [
                    *flags.get(ids[0])?,
                    *flags.get(ids[1])?,
                    *flags.get(ids[2])?,
                ];
                let any = a | b | c;
                if any & WARM == 0 {
                    continue;
                }
                let restored = !leaf && any & INHERITED != 0 && any & SOURCE == 0;
                let selected = any & SOURCE != 0 || restored;
                if restored {
                    self.inherited += 1;
                }
                if selected {
                    if (a & b & c) & WARM == 0
                        || any & (KEEP | FOREIGN) != 0
                        || (leaf && !leaves.remove(&oriented(i)))
                    {
                        return None;
                    }
                    self.claimed += 1;
                } else if any & CLAIM != 0 {
                    return None;
                }
                let bit = if selected { CLAIM } else { KEEP };
                for k in ids {
                    flags[k] |= bit;
                }
            }
        }
        if !leaves.is_empty() || end as usize * 3 != indices.len() {
            return None;
        }
        if self.masks.last().is_none_or(|m| m.owner != owner) {
            if self.masks.last().is_some_and(|m| m.owner >= owner) {
                return None;
            }
            self.masks.push(Mask::new(owner));
        }
        let mask = self.masks.last_mut()?;
        for (k, f) in flags.into_iter().enumerate() {
            if f & CLAIM != 0 {
                mask.mark(u32::try_from(base.checked_add(k)?).ok()?)?;
            }
        }
        Some(())
    }
    pub(crate) fn publish(&self, pages: usize, source: usize, limit: u64) -> Option<Vec<Mask>> {
        if pages != 22
            || self.pages != pages
            || source == 0
            || source != self.source
            || self.claimed < source
            || self.masks.is_empty()
            || self
                .masks
                .iter()
                .any(|m| m.bits.len() < 2 || m.bits.len() as u64 * 4 > limit)
        {
            return None;
        }
        Some(self.masks.clone())
    }
}
