//! Stream KOVIK005 into dense unique raw vertices for one draw-only page.
//! Exact equality of all 44 bytes includes the pre-cluster detail tag.
//! No packed-normal aliases or IDs from other pages can enter this path.
use super::{Mesh, Vertex};

const QUAD: u32 = 1 << 31;
const NONE: u32 = u32::MAX;
const ID: u32 = (1 << 20) - 1;
const MAX: usize = 1_000_003;
type Row = [u32; 11];

// Keep in sync between the upload and decoder modules. The installer
// verifies both definitions before wiring the optional decoder.
pub(super) fn requested(name: &str) -> bool {
    match std::env::var(name) {
        Ok(v) => !matches!(
            v.trim().to_ascii_lowercase().as_str(),
            "" | "0" | "off" | "base" | "false" | "none"
        ),
        Err(std::env::VarError::NotPresent) => false,
        Err(std::env::VarError::NotUnicode(_)) => true,
    }
}

// A6R, A6R2..9 and future numeric revisions own their own draw streams.
// Match selector names only. Trace, log and resource variables are metadata.
// Check the active process each time a C1 operation was requested, never
// before parsing the opt-in or via a stale cross-scene decision cache.
fn foreign_owner() -> bool {
    requested("SKY261_C6_B6")
        || requested("SKY261_B6")
        || std::env::vars_os().any(|(key, value)| {
            let Some(suffix) = key.to_str().and_then(|key| key.strip_prefix("SKY261_A6R")) else {
                return false;
            };
            suffix.bytes().all(|b| b.is_ascii_digit())
                && value.to_str().is_none_or(|v| !matches!(
                    v.trim().to_ascii_lowercase().as_str(),
                    "" | "0" | "off" | "base" | "false" | "none"
                ))
        })
}

fn external_ids() -> bool {
    let b = std::env::var("SKY261_B").is_ok_and(|value| {
        let n = match value.as_bytes().first() {
            Some(b'g' | b'c') => &value[1..],
            Some(b'1') if value == "1" => &value,
            _ => return false,
        };
        n.parse::<f32>()
            .is_ok_and(|t| t == 0. || (0.001..=10_000.).contains(&t))
    });
    foreign_owner()
        || (b && (std::env::var("SKY261_B_BASE").as_deref() != Ok("only")
            || !matches!(
                std::env::var("SKY261_B_BATCH").as_deref(),
                Ok("" | "0" | "1") | Err(std::env::VarError::NotPresent)
            )))
        || [
            "SKY261_C6_PAGE",
            "SKY261_C6_KEY",
            "SKY261_C6",
            "SKY261_C5",
            "SKY261_A1",
            "SKY261_A2",
            "SKY261_A5",
            "SKY261_A6",
            // Current HOUSE only reads page 00, but the selector alone
            // does not identify the uploader revision in mixed trees.
            "SKY261_HOUSE",
            "SKY261_D2",
            "SKY261_D2_PACK",
        ]
        .into_iter()
        .any(requested)
        || (requested("SKY261_A") && std::env::var("SKY261_A").as_deref() != Ok("full"))
}

pub(super) fn active() -> bool {
    let requested =
        std::env::var("SKY261_C").as_deref() == Ok("decode") && !cfg!(feature = "survey143");
    if !requested {
        return false;
    }
    // B2/r4 checks the original 44-byte city Mesh even in base-only
    // mode. The later upload compressor can still run after that check.
    let allowed = !external_ids()
        && !std::env::var("SKY261_B").is_ok_and(|b| super::c4options::active_cluster(&b));
    #[cfg(all(test, target_os = "macos"))]
    if !allowed && std::env::var("SKY261_C_TRACE").as_deref() == Ok("1") {
        eprintln!("C1 mode=decode active=false reason=source-ids");
    }
    allowed
}

pub(super) struct Window {
    slots: Vec<u32>,
    source: u32,
    clear: bool,
    fallback: bool,
}

#[inline(always)]
fn key(row: &Row) -> u64 {
    // Include position, normal, paint and detail in the lookup. This key
    // only short-circuits misses. Equality below covers every original bit.
    let a = row[0] ^ row[1].rotate_left(11) ^ row[2].rotate_left(21);
    let b = row[3] ^ row[4].rotate_left(12) ^ row[5].rotate_left(23);
    let c = row[6] ^ row[7].rotate_left(9) ^ row[8].rotate_left(17);
    let d = row[9] ^ row[10].rotate_left(7);
    let h = (u64::from(a) | (u64::from(b) << 32)).wrapping_mul(0x9e37_79b9_7f4a_7c15)
        ^ (u64::from(c) | (u64::from(d) << 32)).wrapping_mul(0xff51_afd7_ed55_8ccd);
    h ^ (h >> 28)
}

impl Window {
    pub(super) fn new(nv: u32) -> Self {
        let want = (2 * MAX.min(nv as usize)).next_power_of_two();
        let mut slots = Vec::new();
        if nv != 0 && slots.try_reserve_exact(want).is_ok() {
            slots.resize(want, NONE);
        }
        Self {
            source: 0,
            clear: false,
            fallback: slots.is_empty(),
            slots,
        }
    }

    #[inline(always)]
    pub(super) fn source(&self) -> usize {
        self.source as usize
    }

    // A late unsupported material or a pathological probe chain must
    // restore ALL previously accepted faces. Each dense prefix contains
    // at most as many vertices as the original prefix. Work right to left.
    #[cold]
    fn restore(&mut self, m: &mut Mesh, n: usize) {
        let mut write = self.source();
        let first = m.vertices.len() - n;
        let mut tail = [m.vertices[first]; 4];
        tail[..n].copy_from_slice(&m.vertices[first..]);
        m.vertices.resize(write + n, tail[0]);
        m.vertices[write..].copy_from_slice(&tail[..n]);
        let mut end = m.indices.len();
        while end != 0 {
            let quad = m.indices[end - 1] & QUAD != 0;
            let count = 3 + usize::from(quad);
            write -= count;
            end -= if quad { 6 } else { 3 };
            let ix = &mut m.indices[end..];
            let fourth = if quad { ix[5] & !QUAD } else { ix[0] };
            let saved = [ix[0], ix[1], ix[2], fourth].map(|i| m.vertices[i as usize]);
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
    fn dense(&mut self, m: &mut Mesh, n: usize) -> Option<[u32; 4]> {
        if self.clear {
            self.slots.fill(NONE);
            self.clear = false;
        }
        let mask = self.slots.len() - 1;
        let v: &mut [Row] = bytemuck::cast_slice_mut::<Vertex, Row>(&mut m.vertices);
        let first = v.len() - n;
        let mut new = 0;
        let mut from = [0usize; 4];
        let mut ids = [0u32; 4];
        // Stage at most four source slots. Until all lookups succeed, the
        // original face is still intact and can be rolled back as a unit.
        for j in 0..n {
            let x = &v[first + j];
            let h = key(x);
            let mut p = h as usize & mask;
            let tag = ((h >> 32) as u32) & !ID;
            let mut probes = 0;
            ids[j] = loop {
                let e = self.slots[p];
                if e == NONE {
                    // ID itself is reserved: an all-one tag plus ID is NONE.
                    let id = first.checked_add(new)?;
                    if id >= ID as usize {
                        return None;
                    }
                    let id = id as u32;
                    from[new] = first + j;
                    new += 1;
                    self.slots[p] = tag | id;
                    break id;
                }
                let id = (e & ID) as usize;
                if e & !ID == tag {
                    let original = if id < first { id } else { from[id - first] };
                    if &v[original] == x {
                        break id as u32;
                    }
                }
                probes += 1;
                if probes >= 128 {
                    return None;
                }
                p = (p + 1) & mask;
            };
        }
        for (k, &j) in from[..new].iter().enumerate() {
            if first + k != j {
                v[first + k] = v[j];
            }
        }
        m.vertices.truncate(first + new);
        Some(ids)
    }

    #[inline(always)]
    pub(super) fn commit(&mut self, m: &mut Mesh, n: usize, material: u8) {
        let ids = if self.fallback || material > 127 {
            None
        } else {
            self.dense(m, n)
        };
        let [a, b, c, d] = ids.unwrap_or_else(|| {
            if !self.fallback {
                self.restore(m, n);
            }
            let i = self.source;
            [i, i + 1, i + 2, i + 3]
        });
        self.source += n as u32;
        m.indices.extend([a, b, c]);
        if n == 4 {
            m.indices
                .extend([a, c, if self.fallback { d } else { d | QUAD }]);
        }
    }

    pub(super) fn finish(&mut self, m: &mut Mesh) {
        if !self.fallback {
            for i in &mut m.indices {
                *i &= !QUAD;
            }
        }
        #[cfg(all(test, target_os = "macos"))]
        if std::env::var("SKY261_C_TRACE").as_deref() == Ok("1") {
            eprintln!(
                "C1 kind=facade mode=decode vertices={} corners={} retained={} active={}",
                self.source,
                m.indices.len(),
                m.vertices.len(),
                !self.fallback
            );
        }
        self.source = 0;
        self.clear = true;
        self.fallback = self.slots.is_empty();
    }
}
