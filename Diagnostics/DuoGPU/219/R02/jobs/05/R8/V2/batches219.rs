//! J05-R3-03 CPU observation, no renderer hook, no GPU, no persistent visibility.
//! One marker per *original nonempty draw*, never a new draw plan. None means
//! reject the entire observation and keep A. Never feed the marks to a mirror,
//! a caster, an acceleration structure, the residency policy or another frame.
use std::{ops::Range, ptr};
#[path = "side219.rs"]
mod side;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Source {
    BaseCity,
    RidgeScenery,
    RidgeTiles,
    Fine { tile: u32, cut: u32 }, // only the exact resident terrain prefix
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Key {
    // A dedicated immutable upload token is mandatory. The legacy base
    // generation219 == 0 is NOT an upload token.
    pub upload: u64,
    pub world: u64,
    pub source: Source,
    pub width: u32,
}

#[derive(Clone, Copy)]
pub struct Upload<'a> {
    pub key: Key,
    pub vertices: &'a [u8],        // exact 28 B SurveyVertex or 44 B Vertex
    pub indices: &'a [u8],         // original unsigned little-endian indices
    pub parents: &'a [Range<u32>], // original far ranges, not split V1 runs
}

#[derive(Clone, Copy)]
pub struct Frame<'a> {
    pub world: u64,
    pub serial: u64,
    pub matrix_serial: u64,
    pub selection_serial: u64,
    pub vp: [f32; 16],
    pub origin: [f32; 4],
    pub original_main: bool, // false for mirror, map, shadow, probe, preview
    pub period: u8,
    pub library: u8, // 1 hardware, 2 daylight, 3 clear_dusk
    // Produced by the same original A selection: clip, atmosphere, reach,
    // distance and active fine substitutions have already been applied.
    pub selected: &'a [bool],
    pub draws: &'a [Range<u32>],
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Marker {
    pub ix: Range<u32>,
    pub outside: bool,
}
pub struct Table<'a> {
    upload: Upload<'a>,
    bounds: Vec<Option<[f32; 6]>>,
}

fn unpack(bytes: &[u8]) -> [f32; 3] {
    std::array::from_fn(|i| f32::from_le_bytes(bytes[4 * i..4 * i + 4].try_into().unwrap()))
}

impl<'a> Table<'a> {
    pub fn build(u: Upload<'a>) -> Option<Self> {
        let width = u.key.width as usize;
        let fine = matches!(u.key.source, Source::Fine { .. });
        let stride = if fine { 44 } else { 28 };
        if u.key.upload == 0
            || u.key.world == 0
            || !matches!(width, 2 | 4)
            || u.vertices.is_empty()
            || u.vertices.len() % stride != 0
            || u.indices.is_empty()
            || u.indices.len() % width != 0
            || u.parents.is_empty()
        {
            return None;
        }
        let indices = u32::try_from(u.indices.len() / width).ok()?;
        let vertices = u32::try_from(u.vertices.len() / stride).ok()?;
        if (vertices <= 65536) != (width == 2) {
            return None;
        }
        if let Source::Fine { tile, cut } = u.key.source {
            if tile >= 48 * 48 || u.parents.len() != 1 || u.parents[0] != (0..cut) {
                return None;
            }
        }
        let mut bounds = Vec::new();
        bounds.try_reserve_exact(u.parents.len()).ok()?;
        let mut previous = 0;
        for ix in u.parents {
            if ix.is_empty()
                || ix.end > indices
                || ix.start < previous
                || ix.start % 3 != 0
                || ix.end % 3 != 0
            {
                return None;
            }
            previous = ix.end;
            let mut stable = true;
            let mut b = [
                f32::INFINITY,
                f32::INFINITY,
                f32::INFINITY,
                f32::NEG_INFINITY,
                f32::NEG_INFINITY,
                f32::NEG_INFINITY,
            ];
            for chunk in
                u.indices[ix.start as usize * width..ix.end as usize * width].chunks_exact(width)
            {
                let id = if width == 2 {
                    u32::from(u16::from_le_bytes(chunk.try_into().ok()?))
                } else {
                    u32::from_le_bytes(chunk.try_into().ok()?)
                };
                if id >= vertices {
                    return None;
                }
                let offset = id as usize * stride;
                let raw = &u.vertices[offset..offset + stride];
                // Read the class the vertex function consumes, not the editor tag.
                // SurveyVertex encodes part 3.5 as i8 127. No compact facade,
                // grove, leaf, animated, unknown, or non-terrain fine inputs.
                stable &= match u.key.source {
                    Source::BaseCity => matches!(
                        raw[15] as i8,
                        0 | 1 | 3 | 127 | 7 | 8 | 9 | 85 | 86 | 89 | 90
                    ),
                    Source::RidgeScenery | Source::RidgeTiles => raw[15] == 0,
                    Source::Fine { .. } => f32::from_le_bytes(raw[40..44].try_into().ok()?) == 0.,
                };
                for (j, p) in unpack(raw).into_iter().enumerate() {
                    if !p.is_finite() {
                        return None;
                    }
                    // Finite backdrop outside the error bound vetoes this parent
                    // only. Scan every remaining coordinate and reference anyway.
                    if p.abs() > 32768. {
                        stable = false;
                        continue;
                    }
                    b[j] = b[j].min(p);
                    b[j + 3] = b[j + 3].max(p);
                }
            }
            bounds.push(stable.then_some(b));
        }
        Some(Self { upload: u, bounds })
    }

    pub fn observe(&self, live: Upload<'_>, f: Frame<'_>) -> Option<Vec<Marker>> {
        if live.key != self.upload.key
            || f.world != live.key.world
            || !ptr::eq(live.vertices, self.upload.vertices)
            || !ptr::eq(live.indices, self.upload.indices)
            || !ptr::eq(live.parents, self.upload.parents)
            || f.selected.len() != self.bounds.len()
            || !f.original_main
            || f.serial == 0
            || f.selection_serial != f.serial
            || f.matrix_serial != f.serial
            || f.period > 1
            || !(f.library == 1 || f.library == 2 + f.period)
            || !side::view_ok(&f.vp, &f.origin)
        {
            return None;
        }
        let mut result = Vec::<Marker>::new();
        result.try_reserve_exact(f.draws.len()).ok()?;
        // Exactly reconstitute subset()'s adjacency, including coalesced
        // parents. A single uncertain parent vetoes the entire draw. An
        // excluded parent never supplies a proof and never bridges a gap.
        for ((ix, b), selected) in live.parents.iter().zip(&self.bounds).zip(f.selected) {
            if !*selected {
                continue;
            }
            let outside = b.is_some_and(|bb| side::outside(&f.vp, &f.origin, &bb));
            if let Some(tail) = result.last_mut().filter(|m| m.ix.end == ix.start) {
                tail.ix.end = ix.end;
                tail.outside &= outside;
            } else {
                if result.len() >= f.draws.len()
                    || u64::from(ix.start) * u64::from(live.key.width) % 4 != 0
                {
                    return None;
                }
                result.push(Marker {
                    ix: ix.clone(),
                    outside,
                });
            }
        }
        if !result.iter().map(|m| &m.ix).eq(f.draws.iter()) {
            return None;
        }
        Some(result)
    }
}
