// GE01 | independent design draft. No renderer binding. No enabled backend.
// All input positions/indices are FINAL packed Facade page values, never proxies.
// None at the outer boundary means replay the original main subset unchanged.
use std::ops::Range;
type V = [f32; 3];

#[derive(Clone, Copy, PartialEq, Eq)]
struct Key {
    page: u64, generation: u64, layout: u64, geometry: u64, coverage: u64,
}
#[derive(Clone, Copy)]
struct Box3 { lo: V, hi: V }
struct Span {
    ix: Range<u32>, bounds: Box3, seed: Option<([V; 4], usize)>,
}
struct Tile { ix: Range<u32>, parts: Vec<Span> }
struct StaticPage { key: Key, tiles: Vec<Tile> }

// The importer supplies cuts and a positive solid-face allowlist in final
// order. Unknown faces have solid=false. Omitting hints means a single
// non-seed cut at each tile end. Bad partitions disable the page. No welding.
struct Cut { end: u32, solid: bool }
fn certify(key: Key, xyz: &[V], indices: &[u32], tiles: &[Range<u32>],
           ends: &[Vec<Cut>]) -> Option<StaticPage> {
    if tiles.len() != ends.len() { return None }
    let mut out = Vec::new();
    out.try_reserve(tiles.len()).ok()?;
    let mut cursor = 0;
    for (tile, cuts) in tiles.iter().zip(ends) {
        if tile.start != cursor || tile.is_empty() { return None }
        let mut parts = Vec::new();
        parts.try_reserve(cuts.len()).ok()?;
        for cut in cuts {
            let end = cut.end;
            if end <= cursor || end > tile.end || end % 3 != 0 { return None }
            let ids = indices.get(cursor as usize..end as usize)?;
            let mut lo = [f32::INFINITY; 3];
            let mut hi = [f32::NEG_INFINITY; 3];
            let mut v = [[0.; 3]; 4];
            for (j, &id) in ids.iter().enumerate() {
                let p = *xyz.get(id as usize)?;
                for k in 0..3 {
                    if !p[k].is_finite() { return None }
                    lo[k] = lo[k].min(p[k]);
                    hi[k] = hi[k].max(p[k]);
                }
                if j < 3 { v[j] = p }
                if j == 5 { v[3] = p }
            }
            let seed = match ids {
                [_, _, _] if cut.solid => Some((v, 3)),
                [a, _, c, d, e, _] if cut.solid && a == d && c == e => Some((v, 4)),
                _ => None,
            };
            parts.push(Span { ix: cursor..end, bounds: Box3 { lo, hi }, seed });
            cursor = end;
        }
        if cursor != tile.end { return None }
        out.push(Tile { ix: tile.clone(), parts });
    }
    if cursor as usize != indices.len() { return None }
    Some(StaticPage { key, tiles: out })
}

// Requires IEEE binary32, gradual underflow, no reassociation on CPU.
// Each arithmetic endpoint is expanded. Any overflow rejects the proof.
#[derive(Clone, Copy)]
struct I(f32, f32);
fn pt(x: f32) -> I { I(x, x) }
impl I {
    fn ok(self) -> bool { self.0.is_finite() && self.1.is_finite() && self.0 <= self.1 }
    fn outward(a: f32, b: f32) -> Option<Self> {
        let r = I(a.next_down(), b.next_up());
        r.ok().then_some(r)
    }
    fn add(self, b: Self) -> Option<Self> {
        Self::outward(self.0 + b.0, self.1 + b.1)
    }
    fn sub(self, b: Self) -> Option<Self> { self.add(I(-b.1, -b.0)) }
    fn pad(self, e: f32) -> Option<Self> { self.add(I(-e, e)) }
    fn mul(self, b: Self) -> Option<Self> {
        let a = [self.0*b.0, self.1*b.0, self.0*b.1, self.1*b.1];
        if !a.iter().all(|x| x.is_finite()) { return None }
        Self::outward(a.iter().copied().fold(f32::INFINITY, f32::min),
                      a.iter().copied().fold(f32::NEG_INFINITY, f32::max))
    }
    fn over(self, w: Self) -> Option<Self> {
        if w.0 <= 0. { return None }
        self.mul(Self::outward(1. / w.1, 1. / w.0)?)
    }
}

// Trust boundary. Only the renderer's validated per-configuration adapter
// could issue this token. A matching serial alone does NOT establish bounds.
// All errors are absolute upper bounds over every eligible primitive/sample.
// There is intentionally no default, constructor, or estimated epsilon.
struct CertifiedMain {
    serial: u64, origin: V, vp_rows: [[f32; 4]; 4], size: [u32; 2],
    clip_error: [f32; 4], xy_error_px: f32, depth_error: f32,
    edge_error_px2: f32, min_w: f32, watertight_diagonal: bool,
}
#[derive(Clone, Copy)]
struct P { x: I, y: I }
#[derive(Clone, Copy)]
struct Foot { p: P, z: I }
impl CertifiedMain {
    fn sane(&self) -> bool {
        self.origin.iter().chain(self.vp_rows.iter().flatten()).all(|x| x.is_finite())
            && self.size.iter().all(|&n| n > 0 && n <= (1 << 24))
            && self.clip_error.iter().copied().chain([self.xy_error_px,
                self.depth_error, self.edge_error_px2]).all(|e| e.is_finite() && e >= 0.)
            && self.min_w.is_finite() && self.min_w > 0.
    }
    fn project(&self, b: Box3) -> Option<Foot> {
        let mut c = [pt(0.); 4];
        for (r, row) in self.vp_rows.iter().enumerate() {
            let mut q = pt(row[3]);
            for k in 0..3 {
                let p = I(b.lo[k], b.hi[k]).sub(pt(self.origin[k]))?;
                q = q.add(p.mul(pt(row[k]))?)?;
            }
            c[r] = q.pad(self.clip_error[r])?;
        }
        let [x, y, z, w] = c;
        // No clipping, scissor, guard-band, near-plane or reverse-Z ambiguity.
        if w.0 <= self.min_w || z.0 <= 0. || z.1 >= w.0
            || x.0 <= -w.0 || x.1 >= w.0 || y.0 <= -w.0 || y.1 >= w.0 { return None }
        let [sx, sy] = self.size.map(|n| n as f32);
        let x = pt(1.).add(x.over(w)?)?.mul(pt(0.5*sx))?.pad(self.xy_error_px)?;
        let y = pt(1.).sub(y.over(w)?)?.mul(pt(0.5*sy))?.pad(self.xy_error_px)?;
        let z = z.over(w)?.pad(self.depth_error)?;
        if x.0 <= 0. || x.1 >= sx || y.0 <= 0. || y.1 >= sy
            || z.0 <= 0. || z.1 >= 1. { return None }
        Some(Foot { p: P { x, y }, z })
    }
}

fn orient(a: P, b: P, q: P) -> Option<I> {
    b.x.sub(a.x)?.mul(q.y.sub(a.y)?)?.sub(b.y.sub(a.y)?.mul(q.x.sub(a.x)?)?)
}
struct Patch { p: [P; 4], n: usize, lower_z: f32 }
impl Patch {
    fn from_retained(f: &CertifiedMain, (v, n): ([V; 4], usize)) -> Option<Self> {
        if n == 4 && !f.watertight_diagonal { return None }
        let mut p = [P { x: pt(0.), y: pt(0.) }; 4];
        let mut lower_z = 1.0f32;
        for i in 0..n {
            let s = f.project(Box3 { lo: v[i], hi: v[i] })?;
            p[i] = s.p;
            lower_z = lower_z.min(s.z.0);
        }
        if orient(p[0], p[1], p[2])?.1 < 0. { p[1..n].reverse() }
        // Every other vertex lies strictly inside every directed edge.
        // The only allowed internal edge is the exact shared 0--2 diagonal.
        for i in 0..n {
            let j = (i+1)%n;
            for k in 0..n {
                if k != i && k != j && orient(p[i], p[j], p[k])?.0 <= f.edge_error_px2 {
                    return None
                }
            }
        }
        Some(Self { p, n, lower_z })
    }
    fn covers(&self, q: Foot, guard: f32) -> bool {
        self.lower_z > q.z.1 && (0..self.n).all(|i|
            orient(self.p[i], self.p[(i+1)%self.n], q.p).is_some_and(|e| e.0 > guard))
    }
}

// Prove the entire closed rectangle, never a sample at the centre. Child
// rectangles share the same split coordinate, so no seam can go untested.
fn hidden(mut q: Foot, patches: &[Patch], guard: f32, levels: u8) -> bool {
    if patches.iter().any(|p| p.covers(q, guard)) { return true }
    if levels == 0 { return false }
    let x = q.p.x.1 - q.p.x.0 >= q.p.y.1 - q.p.y.0;
    let a = if x { q.p.x } else { q.p.y };
    let mid = (a.0 + a.1) * 0.5;
    if !(a.0 < mid && mid < a.1) { return false }
    let mut r = q;
    if x { q.p.x.1 = mid; r.p.x.0 = mid } else { q.p.y.1 = mid; r.p.y.0 = mid }
    hidden(q, patches, guard, levels-1) && hidden(r, patches, guard, levels-1)
}

struct Live<'a> {
    page: &'a StaticPage, current: Key, serial: u64,
    // From the unchanged visible && range checks, in original scenery order.
    tiles: &'a [(Range<u32>, bool)],
}
struct Draw { page_index: usize, ix: Range<u32> }
// Input is the ordered eligible subsequence of main facade pages.
// Apply results only to the corresponding slots. Keep all other draws in situ.
// Limit to one continuous opaque epoch with no depth resets or state hazards.
fn plan(proof: Option<&CertifiedMain>, pages: &[Live<'_>],
        max_spans: usize, max_patches: usize, max_draws: usize) -> Option<Vec<Draw>> {
    let f = proof?;
    if !f.sane() { return None }
    let mut out: Vec<Draw> = Vec::new();
    let mut patches = Vec::new();
    let mut remaining = max_spans;
    for (page_index, live) in pages.iter().enumerate() {
        if live.serial != f.serial || live.page.key != live.current
            || live.tiles.len() != live.page.tiles.len() { return None }
        for (t, (ix, selected)) in live.page.tiles.iter().zip(live.tiles) {
            if &t.ix != ix { return None }
            if !*selected { continue }
            for s in &t.parts {
                remaining = remaining.checked_sub(1)?;
                if !patches.is_empty() && f.project(s.bounds)
                    .is_some_and(|q| hidden(q, &patches, f.edge_error_px2, 2)) { continue }
                if let Some(last) = out.last_mut().filter(|d|
                    d.page_index == page_index && d.ix.end == s.ix.start) {
                    last.ix.end = s.ix.end;
                } else {
                    if out.len() >= max_draws { return None }
                    out.try_reserve(1).ok()?;
                    out.push(Draw { page_index, ix: s.ix.clone() });
                }
                if patches.len() < max_patches {
                    if let Some(p) = s.seed.and_then(|seed| Patch::from_retained(f, seed)) {
                        patches.try_reserve(1).ok()?;
                        patches.push(p);
                    }
                }
            }
        }
    }
    Some(out)
}
