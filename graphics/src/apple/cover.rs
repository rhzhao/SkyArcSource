//! Which tiles of a HUD bitmap may hold ink. `ui::paint_covered` marks a tile
//! before it draws there, always generously. Every other pixel is still the
//! zero the bitmap started with, so the upload may skip it wherever the
//! texture is known to be zero too.

const TILE: u32 = 64;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Cover {
    size: [u32; 2],
    cols: usize,
    tiles: Vec<bool>,
}
impl Cover {
    pub fn new(size: [u32; 2], ink: bool) -> Self {
        let [cols, rows] = size.map(|n| n.div_ceil(TILE) as usize);
        Self {
            size,
            cols,
            tiles: vec![ink; cols * rows],
        }
    }
    pub fn fill(&mut self) {
        self.tiles.fill(true);
    }
    /// Marks the pixels between two corners. Doubt marks everything.
    pub fn mark(&mut self, a: [f32; 2], b: [f32; 2]) {
        if !a.iter().chain(&b).all(|v| v.is_finite()) {
            self.fill();
            return;
        }
        let mut span = [(0, 0); 2];
        for i in 0..2 {
            let (lo, hi) = (a[i].min(b[i]), a[i].max(b[i]));
            if hi < 0. || lo >= self.size[i] as f32 {
                return;
            }
            let last = self.size[i] - 1;
            span[i] = (
                (lo.max(0.) as u32 / TILE) as usize,
                ((hi as u32).min(last) / TILE) as usize,
            );
        }
        let [(x0, x1), (y0, y1)] = span;
        for y in y0..=y1 {
            self.tiles[y * self.cols + x0..=y * self.cols + x1].fill(true);
        }
    }
    /// Tiles inked in either image. Images of two sizes share nothing.
    pub fn union(&self, new: &Self) -> Self {
        if self.size != new.size {
            return Self::new(new.size, true);
        }
        let mut both = new.clone();
        for (t, old) in both.tiles.iter_mut().zip(&self.tiles) {
            *t |= *old;
        }
        both
    }
    /// The marked tiles as disjoint pixel rectangles (x, y, w, h). Equal
    /// neighbouring rows are joined; a full cover is one rectangle.
    pub fn rects(&self) -> Vec<[u32; 4]> {
        let mut out = vec![];
        if self.cols == 0 {
            return out;
        }
        let rows: Vec<&[bool]> = self.tiles.chunks_exact(self.cols).collect();
        let mut y = 0;
        while y < rows.len() {
            let mut end = y + 1;
            while end < rows.len() && rows[end] == rows[y] {
                end += 1;
            }
            let top = y as u32 * TILE;
            let h = (end as u32 * TILE).min(self.size[1]) - top;
            let mut x = 0;
            while x < self.cols {
                if !rows[y][x] {
                    x += 1;
                    continue;
                }
                let left = x as u32 * TILE;
                while x < self.cols && rows[y][x] {
                    x += 1;
                }
                out.push([left, top, (x as u32 * TILE).min(self.size[0]) - left, h]);
            }
            y = end;
        }
        out
    }
}

#[cfg(test)]
impl Cover {
    /// True if every pixel outside the marked tiles is zero.
    pub fn holds(&self, px: &[u8]) -> bool {
        let row = self.size[0] as usize * 4;
        px.len() == row * self.size[1] as usize
            && px.chunks_exact(row).enumerate().all(|(y, line)| {
                let base = y / TILE as usize * self.cols;
                line.chunks(TILE as usize * 4)
                    .enumerate()
                    .all(|(x, run)| self.tiles[base + x] || run.iter().all(|b| *b == 0))
            })
    }
    pub fn share(&self) -> f32 {
        let area: u64 = self.rects().iter().map(|r| u64::from(r[2]) * u64::from(r[3])).sum();
        area as f32 / (self.size[0] as f32 * self.size[1] as f32)
    }
}

/// The upload in plain memory: after any series of images a slot that got
/// only the joined tiles equals the last image.
#[test]
fn joined_tiles_are_enough() {
    let mut seed = 7u32;
    let mut roll = |n: u32| {
        seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        (seed >> 8) % n
    };
    for size in [[1u32, 1], [64, 64], [65, 129], [300, 200]] {
        let [w, h] = size.map(|n| n as usize);
        // A new texture holds anything.
        let mut slots = vec![(vec![99u8; w * h], Cover::new(size, true)); 3];
        for step in 1..200u32 {
            let mut img = vec![0u8; w * h];
            let mut cover = Cover::new(size, false);
            for _ in 0..roll(4) {
                let (x, y) = (roll(size[0]), roll(size[1]));
                let (r, b) = ((x + roll(90)).min(size[0] - 1), (y + roll(90)).min(size[1] - 1));
                cover.mark([x as f32, y as f32], [r as f32, b as f32]);
                for j in y..=b {
                    let j = j as usize * w;
                    img[j + x as usize..=j + r as usize].fill(step as u8 | 1);
                }
            }
            let (tex, old) = &mut slots[roll(3) as usize];
            let todo = old.union(&cover);
            let mut seen = vec![false; w * h];
            for [x, y, rw, rh] in todo.rects() {
                for j in y..y + rh {
                    let a = j as usize * w + x as usize;
                    let run = a..a + rw as usize;
                    assert!(seen[run.clone()].iter().all(|s| !s));
                    seen[run.clone()].fill(true);
                    tex[run.clone()].copy_from_slice(&img[run]);
                }
            }
            *old = cover;
            assert!(*tex == img, "{size:?} step {step}");
        }
        assert_eq!(Cover::new(size, true).rects(), [[0, 0, size[0], size[1]]]);
        assert!(Cover::new(size, false).rects().is_empty());
        let mut odd = Cover::new(size, false);
        odd.mark([f32::NAN, 0.], [1., 1.]);
        assert_eq!(odd, Cover::new(size, true));
        let mut off = Cover::new(size, false);
        off.mark([-9., -9.], [-1., 5.]);
        off.mark([1e9, 0.], [2e9, 5.]);
        assert_eq!(off, Cover::new(size, false));
    }
    assert_eq!(Cover::new([64, 64], false).union(&Cover::new([65, 1], false)), Cover::new([65, 1], true));
}
