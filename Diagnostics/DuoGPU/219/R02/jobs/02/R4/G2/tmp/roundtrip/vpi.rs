//! CPU-only side model for the final, immutable surface rows in AS order.
//! Never changes a primitive ID or exports an index as a hit. No render hooks.
use std::collections::HashMap;

pub const MAX_UNIQUE: usize = 65_534;
type Bits = [u32; 4];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Snapshot {
    pub session: u64,
    pub generation: u64,
    // Published together with AS, primitive order and material contents.
    pub publication: [u8; 32],
    pub primitives: usize,
}

#[derive(Clone, Copy, Default, Debug, PartialEq, Eq)]
pub enum Mode {
    #[default]
    Original,
    Palette,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fallback {
    Disabled,
    TooManyDistinct,
    Allocation,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reject {
    InvalidSnapshot,
    Stale,
    InvalidId,
}

#[derive(Debug, PartialEq, Eq)]
pub struct Material {
    pub primitive: usize,
    pub bits: Bits,
    pub coral: bool,
    pub city: bool,
}

pub struct Table<'a> {
    stamp: Snapshot,
    rows: &'a [[f32; 4]],
    palette: Result<Palette, Fallback>,
}

struct Palette {
    index: Vec<u16>, // same order and length as the original rows
    words: Vec<Bits>,
    coral_end: u16,
    city_start: u16,
}

// Keep the *rejection* test in city_query. NaNs fail both '<' predicates.
// No FP arithmetic, canonicalization or tolerance is applied to the stored key.
fn group(w: f32) -> usize {
    if w < 0.0 {
        0
    } else if w < 0.5 {
        1
    } else {
        2
    }
}

fn pack(rows: &[[f32; 4]]) -> Result<Palette, Fallback> {
    let mut slots = HashMap::new();
    let mut counts = [0u16; 3];
    for row in rows {
        let key = row.map(f32::to_bits);
        if slots.contains_key(&key) {
            continue;
        }
        if slots.len() == MAX_UNIQUE {
            return Err(Fallback::TooManyDistinct);
        }
        slots.try_reserve(1).map_err(|_| Fallback::Allocation)?;
        slots.insert(key, u16::MAX);
        counts[group(row[3])] += 1;
    }

    let coral_end = counts[0];
    let city_start = coral_end + counts[1];
    let mut next = [0, coral_end, city_start];
    let mut words = Vec::new();
    let mut index = Vec::new();
    words
        .try_reserve_exact(slots.len())
        .map_err(|_| Fallback::Allocation)?;
    words.resize(slots.len(), [0; 4]);
    index
        .try_reserve_exact(rows.len())
        .map_err(|_| Fallback::Allocation)?;
    // Stable first occurrence within each group, independent of hash order.
    for row in rows {
        let key = row.map(f32::to_bits);
        let slot = slots
            .get_mut(&key)
            .expect("immutable rows visited in pass one");
        if *slot == u16::MAX {
            let cursor = &mut next[group(row[3])];
            *slot = *cursor;
            *cursor += 1;
            words[usize::from(*slot)] = key;
        }
        index.push(*slot);
    }
    Ok(Palette {
        index,
        words,
        coral_end,
        city_start,
    })
}

impl<'a> Table<'a> {
    pub fn build(mode: Mode, stamp: Snapshot, rows: &'a [[f32; 4]]) -> Result<Self, Reject> {
        if stamp.session == 0
            || stamp.generation == 0
            || stamp.publication == [0; 32]
            || !(1..=1 << 24).contains(&stamp.primitives)
            || stamp.primitives != rows.len()
        {
            return Err(Reject::InvalidSnapshot);
        }
        let palette = match mode {
            Mode::Original => Err(Fallback::Disabled),
            Mode::Palette => pack(rows),
        };
        Ok(Self {
            stamp,
            rows,
            palette,
        })
    }

    // Logical index + palette payload only. The oracle is always retained.
    pub fn layout(&self) -> Result<(usize, usize, u16, u16), Fallback> {
        let p = self.palette.as_ref().map_err(|reason| *reason)?;
        Ok((
            p.words.len(),
            2 * p.index.len() + 16 * p.words.len(),
            p.coral_end,
            p.city_start,
        ))
    }

    pub fn lookup(&self, current: Snapshot, primitive: usize) -> Result<Material, Reject> {
        if current != self.stamp {
            return Err(Reject::Stale);
        }
        if primitive >= self.rows.len() {
            return Err(Reject::InvalidId);
        }
        Ok(match &self.palette {
            Ok(p) => {
                let slot = p.index[primitive];
                Material {
                    primitive,
                    bits: p.words[usize::from(slot)],
                    coral: slot < p.coral_end,
                    city: slot >= p.city_start,
                }
            }
            Err(_) => {
                let row = self.rows[primitive];
                Material {
                    primitive,
                    bits: row.map(f32::to_bits),
                    coral: row[3] < 0.0,
                    city: !(row[3] < 0.5),
                }
            }
        })
    }
}
