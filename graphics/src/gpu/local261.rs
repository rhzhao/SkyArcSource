//! KOVIK005 draw pages only. The original page may be binned in a different
//! order from the records of the faces. Record each face's index-stream
//! offset in its spare part=3.5 header, then retire that header before
//! compacting its vertices. No page-size scratch buffer or global dictionary.
const FACADE: u32 = 3.5f32.to_bits();
const QUAD: u32 = 1 << 31;
const SLOTS: usize = 256;
const GAP: usize = 64;
type Row = [u32; 11];

#[derive(Clone, Copy)]
struct Entry {
    last: u32,
    dest: u32,
}
const EMPTY: Entry = Entry {
    last: u32::MAX,
    dest: u32::MAX,
};

// Merely a hint for which prior row to compare. Collision may miss a
// duplicate, but a full bit comparison is required to merge.
#[inline(always)]
fn slot(x: &Row) -> usize {
    let k = x[0]
        ^ x[1].rotate_left(11)
        ^ x[2].rotate_left(21)
        ^ x[9].rotate_left(13)
        ^ x[6].rotate_left(3)
        ^ x[7].rotate_left(9)
        ^ x[8].rotate_left(25);
    let k = k ^ (k >> 16);
    (k.wrapping_mul(0x9e3779b1) >> (32 - SLOTS.trailing_zeros())) as usize
}

// Recognize exactly one stored face per original group of 3 or 4 vertices.
// If triangle order within a face or the asset format changes, reject the
// entire page. On failure the caller must restore the uniform part words.
pub(super) fn plan(v: &mut [Row], ix: &[u32]) -> bool {
    let mut total = 0;
    let mut k = 0;
    while k < ix.len() {
        let a = ix[k];
        let quad = ix.get(k + 3) == Some(&a);
        let count = 3 + usize::from(quad);
        let Some(face) = v.get_mut(a as usize..a as usize + count) else {
            return false;
        };
        if ix[k + 1] != a + 1
            || ix[k + 2] != a + 2
            || (quad && (ix[k + 4] != a + 2 || ix[k + 5] != a + 3))
            || face.iter().any(|row| row[10] != FACADE)
        {
            return false;
        }
        face[0][10] = (k as u32) | if quad { QUAD } else { 0 };
        for r in &mut face[1..] {
            r[10] = u32::MAX;
        }
        total += count;
        k += if quad { 6 } else { 3 };
    }
    total == v.len()
}

#[inline(always)]
fn face<const CORNER: bool>(
    v: &mut [Row],
    first: usize,
    n: usize,
    out: &mut usize,
    slots: &mut [Entry; SLOTS],
) -> [u32; 4] {
    let prior = *out;
    let mut ids = [u32::MAX; 4];
    let mut borrowed = 0u8;
    for j in 0..n {
        let read = first + j;
        let e = &mut slots[slot(&v[read])];
        // A quad keeps its two original triangles, including their shared
        // diagonal. Its two off-diagonal corners can each borrow one row.
        // With CORNER at most one corner per triangle belongs to any older
        // face. This precludes a new shared edge, even on a non-manifold mesh.
        let allowed = !CORNER || borrowed == 0 || (j == 3 && borrowed == 2);
        if allowed
            && (e.dest as usize) < prior
            && read - e.last as usize <= GAP
            && v[read][..10] == v[e.dest as usize][..10]
            && !ids.contains(&e.dest)
        {
            ids[j] = e.dest;
            borrowed |= 1 << j;
        } else {
            let mut row = v[read];
            row[10] = FACADE;
            v[*out] = row;
            e.dest = *out as u32;
            ids[j] = e.dest;
            *out += 1;
        }
        e.last = read as u32;
    }
    ids
}

fn fold<const CORNER: bool, const AUTO: bool>(v: &mut [Row], ix: &mut [u32]) -> usize {
    let mut slots = [EMPTY; SLOTS];
    let mut out = 0;
    let mut first = 0;
    let mut misses = 0;
    let mut skip_until = 0;
    while first < v.len() {
        let header = v[first][10];
        let k = (header & !QUAD) as usize;
        let n = 3 + usize::from(header & QUAD != 0);
        let old = out;
        let [a, b, c, d] = if AUTO && first < skip_until {
            for j in 0..n {
                let mut row = v[first + j];
                row[10] = FACADE;
                v[out + j] = row;
            }
            let a = out as u32;
            out += n;
            [a, a + 1, a + 2, a + 3]
        } else {
            let ids = face::<CORNER>(v, first, n, &mut out, &mut slots);
            if AUTO {
                misses = if old + n == out { misses + n } else { 0 };
                // After 32 misses, leave a short run unmerged. No persistent
                // classification. Probe again in this same page.
                if misses >= 32 {
                    skip_until = first + n + 96;
                    misses = 0;
                }
            }
            ids
        };
        ix[k..k + 3].copy_from_slice(&[a, b, c]);
        if n == 4 {
            ix[k + 3..k + 6].copy_from_slice(&[a, c, d]);
        }
        first += n;
    }
    out
}

/// Some(n) yields the compacted prefix, with the same draw-index count,
/// order, ranges and raw per-corner attributes. None changes no input.
pub(super) fn compact(v: &mut [Row], ix: &mut [u32], mode: &str) -> Option<usize> {
    if !matches!(mode, "auto" | "local" | "corner")
        || v.is_empty()
        || v.len() > u32::MAX as usize - 4
        || ix.is_empty()
        || ix.len() % 3 != 0
        || ix.len() >= FACADE as usize
        || v.iter().any(|row| row[10] != FACADE)
    {
        return None;
    }
    if !plan(v, ix) {
        for row in v {
            row[10] = FACADE;
        }
        return None;
    }
    Some(match mode {
        "corner" => fold::<true, false>(v, ix),
        "auto" => fold::<false, true>(v, ix),
        _ => fold::<false, false>(v, ix),
    })
}
