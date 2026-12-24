// P1 v2. Only the CPU mirror of an unpublished directory is accepted.
// Its checksum and pages_used are finalised by P2 after all strips. The
// optional columns follow, and never change, the original four-word entry.
struct Format {
    lower: bool,
    cap: u32,
    near: usize,
    aux: usize,
    mode: u32,
}

impl Format {
    fn read(dir: &DirBuf, pool: &PoolBuf) -> Result<Self, Fault> {
        let w = dir.words.get(..HEAD_WORDS).ok_or(Fault::Size)?;
        if w[20] != layout::MAGIC || w[3] != (HEAD_WORDS as f32).to_bits()
            || w[22] != PAGE_WORDS as u32 || !matches!(w[23], 2 | 3) || w[30] != 0
        {
            return Err(Fault::Magic);
        }
        let [cw, ch] = [w[18], w[19]];
        if !(1..=MAX_COARSE).contains(&cw) || !(1..=MAX_COARSE).contains(&ch)
            || w[12] != ((cw * PAGE_SIDE) as f32).to_bits()
            || w[13] != ((ch * PAGE_SIDE) as f32).to_bits()
        {
            return Err(Fault::Grid);
        }
        let f = |i: usize| f32::from_bits(w[i]);
        let triple = |i: usize| [f(i), f(i + 1), f(i + 2)];
        let view = View::from_parts(
            triple(0), triple(4), triple(8), f(7), f(11),
            [cw * PAGE_SIDE, ch * PAGE_SIDE], f(14), f(15),
        )?;
        if !upper::supported(&view) {
            return Err(Fault::Grid);
        }
        let cap = w[21];
        if cap >= 1 << 24 || pool.words.len() != cap as usize * PAGE_WORDS
            || pool.free.len() > cap as usize
        {
            return Err(Fault::Pool);
        }
        // cw, ch <= 2048. Even both columns fit in 32-bit word offsets.
        let n = (cw * ch) as usize;
        let mut end = HEAD_WORDS + layout::COARSE_WORDS * n;
        let near = w[26] as usize;
        let aux = w[27] as usize;
        let mode = w[29];
        if w[24] as usize != end || (near != 0 && near != end) {
            return Err(Fault::Size);
        }
        if near != 0 {
            end += n;
        }
        if aux != 0 {
            if aux != end || mode != (if view.s[1] > 0.5 { 1 } else { 2 }) {
                return Err(Fault::Size);
            }
            end += 4 * n;
        } else if mode != 0 {
            return Err(Fault::Size);
        }
        let used = if near == 0 && aux == 0 { 0 } else { end };
        if w[28] as usize != used || end != dir.words.len() {
            return Err(Fault::Size);
        }
        Ok(Self { lower: w[23] & 1 != 0, cap, near, aux, mode })
    }

    fn clear(&self, dir: &mut DirBuf, ci: usize) {
        if self.near != 0 {
            dir.words[self.near + ci] = 0;
        }
        if self.aux != 0 {
            let offset = self.aux + 4 * ci;
            dir.words[offset..offset + 4].fill(0);
        }
        dir.set(ci, Coarse::UNKNOWN);
    }

    fn store(&self, dir: &mut DirBuf, ci: usize, page: &Page, e: Coarse, floor: Option<f32>) {
        if self.near != 0 {
            // This is an independent proof over ALL outer spans, including
            // degenerate faces. A missing or inconsistent floor proves nothing.
            dir.words[self.near + ci] = floor.filter(|&z| {
                page.empty != u64::MAX && zok(z)
                    && z <= page.min_occupied_hi && z <= page.min_covered_lo
            }).map_or(0, layout::near_encode);
        }
        if self.aux != 0 {
            // Only mirror actual, fully written fine values. In particular
            // pool exhaustion cannot turn an absent page into an empty mask.
            let offset = self.aux + 4 * ci;
            let out = &mut dir.words[offset..offset + 4];
            let values = match (self.mode, e.page != 0) {
                (1, true) => Some((page.min_occupied_hi, page.max_lo.max(EMPTY[1]), page.empty)),
                (2, true) if page.covered != 0 => {
                    Some((page.min_covered_lo, page.max_covered_hi, page.covered))
                }
                _ => None,
            };
            if let Some((a, b, bits)) = values {
                out.copy_from_slice(&[a.to_bits(), b.to_bits(), bits as u32, (bits >> 32) as u32]);
            } else {
                out.fill(0);
            }
        }
        dir.set(ci, e);
    }
}
