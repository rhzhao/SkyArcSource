//! Immutable facade-page proof. No screen-space, visibility or lighting cache.
//! CPU-only. No accessible flags without world, page and command evidence.
#[cfg(not(test))]
compile_error!("R4 is an offline publication model only");
use crate::world::{Tile, Vertex};
use std::ops::Range;

use std::sync::atomic::{AtomicU64, Ordering};

// 0 is permanently invalid. Never wrap the counter or use buffer addresses.
static NEXT: AtomicU64 = AtomicU64::new(1);
pub(super) fn generation() -> u64 {
    NEXT.try_update(Ordering::Relaxed, Ordering::Relaxed, |v| v.checked_add(1))
        .unwrap_or(0)
}

pub(super) struct Page {
    generation: u64,
    // Ranges identify exactly what was proved, not merely how many tiles.
    ranges: Box<[Range<u32>]>,
    core: Box<[bool]>,
}

fn opaque(v: &Vertex) -> Option<u8> {
    // A strict subset of FacadeVertex::supports. Do not rely on lossy float
    // casts. In particular a fractional mixed-page tag must never pass.
    let k = v.paint[3] as u8;
    if v.part != 3.5
        || v.n != [0.6, -0.8, 0.]
        || v.paint[3].to_bits() != f32::from(k).to_bits()
        || !matches!(k, 0 | 33..=35 | 38..=48 | 53 | 61 | 64..=67)
        || !v.p.iter().chain(&v.paint).all(|x| x.is_finite())
    {
        return None;
    }
    Some(k)
}

impl Page {
    // Build once from the same Mesh that is about to be packed and uploaded.
    // A malformed range invalidates the table before any draws are encoded.
    pub(super) fn build(
        generation: u64,
        vertices: &[Vertex],
        indices: &[u32],
        tiles: &[Tile],
    ) -> Option<Self> {
        if generation == 0 || tiles.is_empty() || vertices.is_empty() || indices.is_empty() {
            return None;
        }
        let mut ranges = Vec::new();
        let mut core = Vec::new();
        ranges.try_reserve_exact(tiles.len()).ok()?;
        core.try_reserve_exact(tiles.len()).ok()?;
        let mut end = 0;
        for (id, tile) in tiles.iter().enumerate() {
            let ix = &tile.far;
            if tile.id != id || ix.start != end || ix.is_empty() || ix.len() % 3 != 0 {
                return None;
            }
            let data = indices.get(ix.start as usize..ix.end as usize)?;
            // Equal material at all three corners matters. E.g. interpolating
            // a triangle with tags 35 and 38 could select reflective 37.
            let mut safe = true;
            for tri in data.chunks_exact(3) {
                let a = vertices.get(tri[0] as usize)?;
                let b = vertices.get(tri[1] as usize)?;
                let c = vertices.get(tri[2] as usize)?;
                if safe {
                    safe = opaque(a).is_some_and(|k| opaque(b) == Some(k) && opaque(c) == Some(k));
                }
            }
            ranges.push(ix.clone());
            core.push(safe);
            end = ix.end;
        }
        if end as usize != indices.len() || !core.contains(&true) {
            return None;
        }
        // Only NEW PSO cuts need alignment. Merge consecutive tiles connected
        // by odd boundaries into one capability. Visibility gaps already
        // split A at exactly those offsets and do not change here.
        if vertices.len() <= 65536 {
            let mut first = 0;
            for next in 1..=ranges.len() {
                if next == ranges.len() || ranges[next].start % 2 == 0 {
                    let allowed = core[first..next].iter().all(|&ok| ok);
                    core[first..next].fill(allowed);
                    first = next;
                }
            }
            if !core.contains(&true) {
                return None;
            }
        }
        Some(Self {
            generation,
            ranges: ranges.into_boxed_slice(),
            core: core.into_boxed_slice(),
        })
    }

    pub(super) fn flags_cpu(&self, generation: u64, tiles: &[Tile], count: u32) -> Option<&[bool]> {
        (self.generation == generation
            && generation != 0
            && self.ranges.len() == tiles.len()
            && self.core.len() == tiles.len()
            && self.ranges.last()?.end == count
            && tiles
                .iter()
                .enumerate()
                .all(|(i, t)| t.id == i && t.far == self.ranges[i]))
        .then_some(&self.core)
    }
}

/// CPU submission receipt. Transfer exactly once to the corresponding command.
/// No claim about fragments surviving depth or actual GPU completion.
#[derive(Debug, Default)]
pub(crate) struct Frame {
    pub quality: u8,
    pub library: u8,
    pub companion_sha: &'static str,
    pub visible_tiles: u64,
    pub short_tiles: u64,
    pub visible_triangles: u64,
    pub short_triangles: u64,
    pub runs: u64,
    pub short_runs: u64,
    pub baseline_runs: u64,
    pub pages: u64,
    pub no_table: u64,
}

impl Frame {
    pub(crate) fn counts_valid(&self) -> bool {
        matches!((self.quality, self.library), (1, 2 | 3) | (2, 1..=3))
            && self.companion_sha.len() == 64
            && self.companion_sha.bytes().all(|v| v.is_ascii_hexdigit())
            && self.companion_sha.bytes().any(|v| v != b'0')
            && self.pages > 0 && self.no_table == 0
            && self.short_tiles > 0
            && self.short_tiles <= self.visible_tiles
            && self.short_triangles > 0
            && self.short_triangles <= self.visible_triangles
            && self.short_runs > 0
            && self.short_runs <= self.runs
            && self.baseline_runs > 0
            && self.baseline_runs <= self.runs
    }

    pub(crate) fn encode(
        &mut self,
        tiles: &[Tile],
        flags: Option<&[bool]>,
        mut visible: impl FnMut(&Tile) -> bool,
        mut draw: impl FnMut(bool, Range<u32>),
    ) {
        let flags = flags.filter(|f| f.len() == tiles.len());
        self.pages += 1;
        self.no_table += u64::from(flags.is_none());
        let mut pending: Option<(bool, Range<u32>)> = None;
        let mut emit = |short: bool, ix: Range<u32>| {
            let triangles = ix.len() as u64 / 3;
            draw(short, ix);
            self.runs += 1;
            self.short_runs += u64::from(short);
            self.visible_triangles += triangles;
            self.short_triangles += if short { triangles } else { 0 };
        };
        for (i, tile) in tiles.iter().enumerate() {
            if tile.far.is_empty() || !visible(tile) {
                continue;
            }
            let short = flags.is_some_and(|f| f[i]);
            self.visible_tiles += 1;
            self.short_tiles += u64::from(short);
            if let Some((mode, range)) = &mut pending {
                if range.end == tile.far.start {
                    if *mode == short {
                        range.end = tile.far.end;
                        continue;
                    }
                } else {
                    self.baseline_runs += 1;
                }
            } else {
                self.baseline_runs += 1;
            }
            if let Some((mode, range)) = pending.replace((short, tile.far.clone())) {
                emit(mode, range);
            }
        }
        if let Some((mode, range)) = pending {
            emit(mode, range);
        }
    }
}

/// Per-resource *publication* epochs, not creation dates. Old immutable
/// content can be referenced by a new publication after dependency checks.
/// main, dry, wet, shadows, blocks, BLAS, TLAS, material, hit colors,
/// terrain, lights, leaf depth, positions/indices and tile table.
#[derive(Clone,Copy,PartialEq,Eq,Debug)]
pub(super) struct Publication {
    pub world: u64,
    pub resources: [u64; 14],
    pub page: u64,
    pub command: u64,
    pub sealed: bool,
    pub current: bool,
    pub callback_registered: bool,
}

impl Publication {
    pub(super) fn ready(&self) -> bool {
        self.world != 0 && self.command != 0 && self.page != 0
            && self.resources.iter().all(|&gen| gen == self.world)
            && self.sealed && self.current && self.callback_registered
    }
}

impl Page {
    pub(super) fn verified(&self, proof: &Publication, tiles: &[Tile], count: u32)
        -> Option<&[bool]>
    {
        if !proof.ready() { return None; }
        self.flags_cpu(proof.page, tiles, count)
    }
}

/// CPU model of one command-owned transfer. No mutable Scene slot. The live
/// app cannot instantiate this until the publication/callback contract exists.
#[derive(PartialEq,Eq,Debug,Clone,Copy)]
pub(super) struct Key {
    pub publication: Publication,
    pub quality: u8,
    pub library: u8,
    pub origin: &'static str,
    pub full_sha: &'static str,
    pub companion_sha: &'static str,
}

pub(super) struct Pending(Key, Frame);

impl Pending {
    pub(super) fn submit(key: Key, frame: Frame) -> Option<Self> {
        (key.publication.ready() && matches!(key.origin, "FS" | "F")
            && key.full_sha.len() == 64 && key.full_sha != key.companion_sha
            && key.full_sha.bytes().all(|v| v.is_ascii_hexdigit())
            && key.full_sha.bytes().any(|v| v != b'0')
            && frame.quality == key.quality && frame.library == key.library
            && frame.companion_sha == key.companion_sha && frame.counts_valid())
            .then_some(Self(key, frame))
    }

    pub(super) fn complete(slot: &mut Option<Self>, actual: Key, success: bool) -> Option<Frame> {
        let Self(expected, frame) = slot.take()?;
        (success && expected == actual && actual.publication.ready()).then_some(frame)
    }
}
