//! Offline SVE only. GC3 uses one original city_ray lookup, so there is no
//! material pre-read to elide in the shader. No Metal layout or shared tail.
const BLOCK: usize = 1024;
pub struct Table<'a> {
    rows: &'a [[f32; 4]],
    generation: u64,
    dirty: Vec<u32>,
    lo: usize,
    hi: usize,
}

#[derive(Debug, PartialEq, Eq)]
pub enum Observation {
    OutsideLimit,
    VerifiedClean,
    Fallback { original_valid: bool },
}

impl<'a> Table<'a> {
    pub fn build(rows: &'a [[f32; 4]], n: usize, generation: u64) -> Option<Self> {
        if generation == 0 || !(1..=1 << 24).contains(&n) || n != rows.len() {
            return None;
        }
        let words = n.div_ceil(BLOCK * 32);
        let mut dirty = Vec::new();
        dirty.try_reserve_exact(words).ok()?;
        dirty.resize(words, 0u32);
        let mut lo = n;
        let mut hi = 0;
        for (id, surface) in rows.iter().enumerate() {
            let w = surface[3];
            if !w.is_finite() || w < 0.5 {
                lo = lo.min(id);
                hi = id + 1;
                let block = id / BLOCK;
                dirty[block / 32] |= 1 << (block % 32);
            }
        }
        Some(Self {
            rows,
            generation,
            dirty,
            lo,
            hi,
        })
    }

    pub fn audit(
        &self,
        generation: u64,
        id: usize,
        distance: f32,
        limit: f32,
    ) -> Result<Observation, &'static str> {
        if generation != self.generation
            || !distance.is_finite()
            || !limit.is_finite()
            || distance < 0.11
            || limit <= 0.
        {
            return Err("invalid generation or ray");
        }
        // Deliberately before the first ID-dependent operation, including
        // proof lookup AND fallback read. The original shader is unchanged.
        if distance >= limit {
            return Ok(Observation::OutsideLimit);
        }
        if id >= self.rows.len() {
            return Err("primitive out of range");
        }
        let block = id / BLOCK;
        let proof =
            id < self.lo || id >= self.hi || self.dirty[block / 32] & (1 << (block % 32)) == 0;
        let w = self.rows[id][3]; // actual tag is always read as the oracle
        if proof {
            if !w.is_finite() || w < 0.5 {
                return Err("false validity proof");
            }
            Ok(Observation::VerifiedClean)
        } else {
            Ok(Observation::Fallback {
                original_valid: !(w < 0.5),
            })
        }
    }
}
