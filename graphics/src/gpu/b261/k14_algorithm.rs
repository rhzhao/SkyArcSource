// Per-page transformation of a PRIVATE, validated upload candidate. The two
// index slices must have zero base. Never run on a previously published page.
// An error discards all three buffers together with their unpublished Scene.
const STRIDE: usize = 24;
const EMPTY: u32 = u32::MAX;
const SLOTS: usize = 1024;
const GROUP: usize = 128 * 3;
type V = [u8; STRIDE];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Mode {
    Same,  // Flat shader only, no change to vertex or index storage.
    First, // Both streams may borrow, vertex numbers and count stay fixed.
    Guard, // Full attributes of every original corner, first on DAG only.
    Pack,  // Both streams may borrow, then stable dense numbering.
}
impl Mode {
    pub(crate) fn dense(self) -> bool {
        matches!(self, Self::Guard | Self::Pack)
    }
    pub(crate) fn shared(self) -> bool {
        matches!(self, Self::First | Self::Pack)
    }
}

#[derive(Default)]
pub(crate) struct Count {
    pub(crate) redirected: [usize; 2],
    pub(crate) roads: [usize; 2],
    pub(crate) glass: [usize; 2],
}

#[inline]
fn road(a: &V) -> bool {
    (24..=27).contains(&a[15])
}

// Lock every 37, including cold panes and exact-threshold material. This is
// deliberately stronger than the A3T predicate and holds on both streams.
#[inline]
fn glass(a: &V) -> bool {
    a[15] == 37
}

#[inline]
fn hash_position(a: &V) -> usize {
    let word = |p: usize| u32::from_le_bytes([a[p], a[p+1], a[p+2], a[p+3]]);
    let h = word(0) ^ word(4).rotate_left(11) ^ word(8).rotate_left(21);
    (h.wrapping_mul(0x9e37_79b1) >> 22) as usize
}

// A cluster cannot touch more than 384 distinct places. The first pass
// installs required IDs only, the second may add a previously unbound place.
struct Table([u32; SLOTS]);
impl Table {
    #[inline]
    fn insert(&mut self, v: &[V], id: u32) -> u32 {
        let a = &v[id as usize];
        let mut at = hash_position(a);
        loop {
            let prev = self.0[at];
            if prev == EMPTY {
                self.0[at] = id;
                return id;
            }
            if v[prev as usize][..12] == a[..12] {
                return prev;
            }
            at = (at+1) & (SLOTS-1);
        }
    }
}

// Every source and simplified triangle is checked, even when the original
// stream is protected. Variable attributes are not safe to flatten.
#[inline]
fn check(t: &[u32], v: &[V]) -> Result<(bool, bool), &'static str> {
    let a = v.get(t[0] as usize).ok_or("first corner outside page")?;
    let r = road(a);
    for &id in &t[1..] {
        let b = v.get(id as usize).ok_or("corner outside page")?;
        let valid = if r {
            a[12..16] == b[12..16] && a[22..24] == b[22..24]
        } else {
            a[12..] == b[12..]
        };
        if !valid {
            return Err("face needs interpolated attributes");
        }
    }
    Ok((r, glass(a)))
}

// prior[x] is an ID retained by the DAG at the exact place of x, or EMPTY.
// Idempotence means that a fixed point is a used vertex. In the original
// stream, reusing that representative cannot widen a packed DAG cluster.
fn group(
    v: &[V], ids: &mut [u32], prior: &mut [u32],
    original: bool, change: bool, totals: &mut Count, shared_rows: usize,
) -> Result<(), &'static str> {
    if ids.is_empty() || ids.len() > GROUP || ids.len() % 3 != 0 {
        return Err("invalid group length");
    }
    let stream = original as usize;
    let mut table = Table([EMPTY; SLOTS]);
    for tri in ids.chunks_exact(3) {
        if original && tri.iter().any(|&id| id as usize >= shared_rows) {
            return Err("private DAG vertex in original input");
        }
        let (r, g) = check(tri, v)?;
        totals.roads[stream] += r as usize;
        totals.glass[stream] += g as usize;
        if change && !g {
            table.insert(v, tri[0]);
            if r {
                table.insert(v, tri[1]);
                table.insert(v, tri[2]);
            }
        }
    }
    for tri in ids.chunks_exact_mut(3) {
        let head = &v[tri[0] as usize];
        let locked = !change || glass(head) || road(head);
        for (k, slot) in tri.iter_mut().enumerate() {
            let old = *slot;
            if k != 0 && !locked {
                let known = prior[old as usize];
                // Rows appended by glass::remap belong only to the DAG.
                // Even a coincident position cannot loan one to the mirror.
                let target = if original && (known as usize) < shared_rows {
                    known
                } else {
                    table.insert(v, old)
                };
                if target != old {
                    let a = &v[old as usize];
                    let b = v.get(target as usize).ok_or("invalid representative")?;
                    if a[..12] != b[..12] || glass(a) || glass(b) {
                        return Err("unsafe free corner");
                    }
                    *slot = target;
                    totals.redirected[stream] += 1;
                }
            }
            prior[*slot as usize] = *slot;
            if prior[old as usize] == EMPTY {
                prior[old as usize] = *slot;
            }
        }
    }
    Ok(())
}

pub(crate) fn rewrite(
    vertices: &mut Vec<u8>, dag: &mut [u32], original: &mut [u32],
    ranges: impl Iterator<Item = (u32, u32)>, mode: Mode, shared_rows: usize,
) -> Result<Count, &'static str> {
    if !cfg!(target_endian = "little") || vertices.is_empty() || vertices.len() % STRIDE != 0
        || dag.is_empty() || dag.len() % 3 != 0 || original.is_empty() || original.len() % 3 != 0
    {
        return Err("invalid facade inputs");
    }
    let n = vertices.len() / STRIDE;
    if n > 1 << 21 || shared_rows == 0 || shared_rows > n {
        return Err("per-page scratch limit exceeded");
    }
    let mut rank = Vec::<u32>::new();
    rank.try_reserve_exact(n).map_err(|_| "per-page rank storage")?;
    rank.resize(n, EMPTY);
    let mut totals = Count::default();
    let v = bytemuck::try_cast_slice::<u8, V>(vertices.as_slice()).map_err(|_| "invalid rows")?;
    let mut next = 0usize;
    for (first, count) in ranges {
        if first as usize * 3 != next || !(1..=128).contains(&count) {
            return Err("cluster extent");
        }
        let end = next + count as usize * 3;
        let part = dag.get_mut(next..end).ok_or("cluster overrun")?;
        group(v, part, &mut rank, false, mode != Mode::Same, &mut totals, shared_rows)?;
        next = end;
    }
    if next != dag.len() {
        return Err("incomplete DAG");
    }
    for part in original.chunks_mut(GROUP) {
        group(v, part, &mut rank, true, mode.shared(), &mut totals, shared_rows)?;
    }
    if !mode.dense() {
        return Ok(totals);
    }
    // Stable, injective numbering of the union. Read before overwriting
    // each row, retaining distinct IDs even if they have identical bytes.
    let mut kept = 0usize;
    for (old, entry) in rank.iter_mut().enumerate() {
        if *entry != old as u32 {
            *entry = EMPTY;
            continue;
        }
        if old != kept {
            vertices.copy_within(old*STRIDE..(old+1)*STRIDE, kept*STRIDE);
            if vertices[old*STRIDE..(old+1)*STRIDE] != vertices[kept*STRIDE..(kept+1)*STRIDE] {
                return Err("unstable dense row");
            }
        }
        *entry = kept as u32;
        kept += 1;
    }
    vertices.truncate(kept * STRIDE);
    for id in dag.iter_mut().chain(original.iter_mut()) {
        let next = rank[*id as usize];
        if next as usize >= kept {
            return Err("lost reference during compaction");
        }
        *id = next;
    }
    Ok(totals)
}
