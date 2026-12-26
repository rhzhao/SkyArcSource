//! Reuse earlier identical KOVIK005 records while streaming one draw page.
//! This is local to the decoder. No table travels with the page or to disk.
use super::{Mesh, Vertex};
#[path = "c4plane.rs"]
mod c4plane;
const MARK: u32 = 1 << 31;
const CAP: usize = 256;
const GAP: u32 = 64;
type Row = [u32; 11];
#[derive(Clone, Copy)]
struct Slot {
    last: u32,
    dest: u32,
}
const EMPTY: Slot = Slot {
    last: 0,
    dest: u32::MAX,
};

pub(super) fn mode() -> u8 {
    match super::c4options::mode() {
        Some("decode") => 1,
        Some("decode_corner") => 2,
        Some("decode_local") => 3,
        Some("decode_tile") => 4,
        Some("decode_plane") => 5,
        _ => 0,
    }
}

pub(crate) struct Window {
    source: u32,
    tile: (i32, i32),
    floor: u32,
    misses: u32,
    resume: u32,
    fallback: bool,
    slots: [Slot; CAP],
    history: c4plane::History,
}
impl Window {
    pub(crate) fn new() -> Self {
        Self {
            source: 0,
            tile: (0, 0),
            floor: 0,
            misses: 0,
            resume: 0,
            fallback: false,
            slots: [EMPTY; CAP],
            history: c4plane::History::new(),
        }
    }
    #[inline(always)]
    pub(super) fn source(&self) -> usize {
        self.source as usize
    }
    // A late out-of-range material makes the entire page ineligible. Expand
    // preceding faces in reverse. Every older face's output lies before this
    // face's original first slot, so nothing still needed can be overwritten.
    fn restore(&mut self, m: &mut Mesh, n: usize) {
        let mut write = self.source();
        let mut end = m.indices.len();
        let prior = m.vertices.len() - n;
        let mut tail = [m.vertices[prior]; 4];
        tail[..n].copy_from_slice(&m.vertices[prior..]);
        m.vertices.resize(write + n, tail[0]);
        m.vertices[write..].copy_from_slice(&tail[..n]);
        while end > 0 {
            let quad = m.indices[end - 1] & MARK != 0;
            let count = 3 + usize::from(quad);
            write -= count;
            end -= if quad { 6 } else { 3 };
            let ix = &mut m.indices[end..];
            let mut src = [ix[0], ix[1], ix[2], ix[0]];
            if quad {
                src[3] = ix[5] & !MARK;
            }
            let saved = src.map(|i| m.vertices[i as usize]);
            m.vertices[write..write + count].copy_from_slice(&saved[..count]);
            let i = write as u32;
            ix[..3].copy_from_slice(&[i, i + 1, i + 2]);
            if quad {
                ix[3..6].copy_from_slice(&[i, i + 2, i + 3]);
            }
        }
        debug_assert_eq!(write, 0);
        self.fallback = true;
    }

    #[inline(always)]
    pub(super) fn commit<const LEVEL: u8>(&mut self, m: &mut Mesh, n: usize, material: u8) {
        if material > 127 && !self.fallback {
            self.restore(m, n);
        }
        let first = m.vertices.len() - n;
        let (ids, out) = self.resolve::<LEVEL>(&mut m.vertices, first, n);
        m.vertices.truncate(out);
        let [a, b, c, d] = ids;
        m.indices.extend([a, b, c]);
        // During decoding only, tag the final corner so an incomplete page
        // can still be expanded if a later material forces a fallback.
        if n == 4 {
            m.indices
                .extend([a, c, if self.fallback { d } else { d | MARK }]);
        }
    }

    #[inline(always)]
    pub(crate) fn resolve<const LEVEL: u8>(
        &mut self,
        v: &mut [Vertex],
        first: usize,
        n: usize,
    ) -> ([u32; 4], usize) {
        let mut ids = [u32::MAX; 4];
        let read = self.source;
        self.source += n as u32;
        if self.fallback || (LEVEL == 1 && read < self.resume) {
            let i = first as u32;
            ids = [i, i + 1, i + 2, i + 3];
        } else {
            if LEVEL == 4 {
                // Same spatial bins as Mesh::cluster, before its reach tag
                // normalization. The complete raw-vertex check below also
                // enforces the same detail tag. Re-entering a tile starts
                // a new run rather than reviving any previous run.
                let p = v[first].p;
                let tile = ((p[0] / 448.).floor() as i32, (p[2] / 448.).floor() as i32);
                if self.tile != tile {
                    self.tile = tile;
                    self.floor = read;
                }
            }
            let v: &mut [Row] = bytemuck::cast_slice_mut::<Vertex, Row>(v);
            let pos = if LEVEL == 5 {
                c4plane::points(&v[first..first + n])
            } else {
                [[0.; 3]; 4]
            };
            let mut out = first;
            let mut borrowed = 0u8;
            for j in 0..n {
                let row = v[first + j];
                let x = &row;
                let k = x[0]
                    ^ x[1].rotate_left(11)
                    ^ x[2].rotate_left(21)
                    ^ x[9].rotate_left(13)
                    ^ x[6].rotate_left(3)
                    ^ x[7].rotate_left(9)
                    ^ x[8].rotate_left(25);
                let k = k ^ (k >> 16);
                let key = k;
                let slot = (key.wrapping_mul(0x9e3779b1) >> (32 - CAP.trailing_zeros())) as usize;
                let e = &mut self.slots[slot];
                let now = read + j as u32;
                let allowed = LEVEL != 2 || borrowed == 0 || (j == 3 && borrowed == 2);
                // All eleven raw words must match, including the detail tag
                // used for clustering before it becomes part 3.5.
                if allowed
                    && (e.dest as usize) < first
                    && now - e.last <= GAP
                    && (LEVEL != 4
                        || (e.last >= self.floor
                            && e.dest as usize >= first.saturating_sub(GAP as usize)))
                    && v[e.dest as usize] == row
                    && !ids.contains(&e.dest)
                    && (LEVEL != 5 || self.history.allows(e.last, e.dest, v, &ids, pos, n, j))
                {
                    ids[j] = e.dest;
                    borrowed |= 1 << j;
                    if LEVEL == 5 {
                        e.dest = u32::MAX;
                    }
                } else {
                    if out != first + j {
                        v[out] = row;
                    }
                    e.dest = out as u32;
                    ids[j] = e.dest;
                    out += 1;
                }
                e.last = if LEVEL == 5 { read } else { now };
            }
            if LEVEL == 1 {
                self.misses = if borrowed != 0 {
                    0
                } else {
                    self.misses + n as u32
                };
                if self.misses >= 32 {
                    self.resume = self.source + 96;
                    self.misses = 0;
                }
            }
            if LEVEL == 5 {
                self.history.note(read, ids);
            }
            return (ids, out);
        }
        (ids, first + n)
    }
    pub(super) fn finish(&mut self, m: &mut Mesh) {
        if !self.fallback {
            for i in &mut m.indices {
                *i &= !MARK;
            }
        }
        #[cfg(all(test, target_os = "macos"))]
        if std::env::var("SKY261_C4_TRACE").as_deref() == Ok("1") {
            eprintln!(
                "C4 decode active={} source={} vertices={} indices={}",
                !self.fallback,
                self.source,
                m.vertices.len(),
                m.indices.len()
            );
        }
        *self = Self::new();
    }
}
