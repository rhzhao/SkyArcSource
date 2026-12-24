// W0 core. Whole original draws only. Default off, no engine state, no GPU calls.
// Needs in scope: Range, Tile {center, radius, reach, id, far}.
// Contract: build at upload from the final positions, plan once per main view
// before the first city draw, and use the unmodified loop unless plan is Some.

/// Everything that names one immutable upload. `generation` must be unique,
/// nonzero and never reused. An in-place edit must take a new one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Upload { pub generation: u64, pub vertex: (usize, u64), pub index: (usize, u64), pub width: u32, pub len: u32, pub facade: bool }

fn seal(tiles: &[Tile]) -> u64 {
    let mut h = 0xcbf29ce484222325u64;
    let mut eat = |x: u32| h = (h ^ u64::from(x)).wrapping_mul(0x100000001b3);
    for t in tiles {
        for f in [t.center.x, t.center.y, t.center.z, t.radius, t.reach] { eat(f.to_bits()) }
        eat(t.far.start); eat(t.far.end); eat(t.id as u32);
    }
    h
}

/// Exact box of the indexed positions of every tile, 24 bytes each.
pub struct Bounds { id: Upload, tiles: u64, boxes: Vec<[f32; 6]> }
impl Bounds {
    pub fn build(id: Upload, tiles: &[Tile], index: impl Fn(u32) -> u32, xyz: impl Fn(u32) -> [f32; 3]) -> Option<Self> {
        // Only compact facades keep stored positions in the vertex shader.
        // The base page animates several parts, so its boxes prove nothing.
        if !id.facade || id.generation == 0 || !matches!(id.width, 2 | 4) || tiles.is_empty() { return None }
        let mut at = 0;
        let mut boxes = Vec::with_capacity(tiles.len());
        for t in tiles {
            if t.far.start != at || t.far.is_empty() || t.far.end > id.len || t.far.end % 3 != 0 { return None }
            let mut b = [f32::INFINITY, f32::INFINITY, f32::INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY];
            for i in t.far.clone() {
                let p = xyz(index(i));
                for k in 0..3 {
                    if !(p[k].abs() <= 32768.) { return None }
                    b[k] = b[k].min(p[k]); b[k + 3] = b[k + 3].max(p[k]);
                }
            }
            boxes.push(b); at = t.far.end;
        }
        (at == id.len).then(|| Self { id, tiles: seal(tiles), boxes })
    }
    pub fn current(&self, live: &Upload, tiles: &[Tile]) -> bool {
        self.id == *live && self.boxes.len() == tiles.len() && self.tiles == seal(tiles)
    }
    pub fn bytes(&self) -> usize { std::mem::size_of::<Self>() + self.boxes.capacity() * 24 }
}

/// Four side planes in clip space from the uniforms the shader will read.
/// w + s*x < 0 (or y) at every corner puts the whole box outside, also behind
/// the eye, because the expression is affine in world position. No near test.
pub struct Sides([[f64; 4]; 4]);
impl Sides {
    pub fn new(vp: &[f32; 16], origin: &[f32; 4]) -> Option<Self> {
        // origin.w is 1 in the planar mirror. That view must keep everything.
        if origin[3] != 0. || !origin.iter().chain(vp).all(|x| x.is_finite() && x.abs() <= 65536.) { return None }
        let row = |r: usize| (0..3).map(|j| f64::from(vp[4 * j + r]).powi(2)).sum::<f64>();
        if !(0.99..=1.01).contains(&row(3)) || row(0) < 1e-3 || row(1) < 1e-3 { return None }
        Some(Self(std::array::from_fn(|k| {
            let (axis, s) = (k / 2, if k % 2 == 0 { 1. } else { -1. });
            let at = |j: usize, r: usize| f64::from(vp[4 * j + r]);
            let mut p = [0.; 4];
            let mut size = at(3, 3).abs() + at(3, axis).abs();
            p[3] = at(3, 3) + s * at(3, axis);
            for j in 0..3 {
                p[j] = at(j, 3) + s * at(j, axis);
                p[3] -= p[j] * f64::from(origin[j]);
                size += (at(j, 3).abs() + at(j, axis).abs()) * (32768. + f64::from(origin[j]).abs());
            }
            // f32 shader arithmetic, bounded for the whole accepted domain.
            p[3] += 0.05 + 32. * f64::from(f32::EPSILON) * size;
            p
        })))
    }
    /// 0 = keep, 1..=4 = left, right, bottom, top.
    #[inline] pub fn off(&self, b: &[f32; 6]) -> u8 {
        for (k, p) in self.0.iter().enumerate() {
            let hi = p[3] + (0..3).map(|j| p[j] * f64::from(b[if p[j] >= 0. { j + 3 } else { j }])).sum::<f64>();
            if hi < 0. { return k as u8 + 1 }
        }
        0
    }
}

/// Exactly the draws subset() makes, plus the run of tiles behind each one.
/// Merging comes first. Filtering tiles before it would alter neighbours.
pub fn originals(tiles: &[Tile], mut selected: impl FnMut(&Tile) -> bool, mut emit: impl FnMut(Range<u32>, Range<usize>)) {
    let mut run: Option<usize> = None;
    for (i, t) in tiles.iter().enumerate() {
        if selected(t) {
            if let Some(a) = run { if tiles[i - 1].far.end != t.far.start { emit(tiles[a].far.start..tiles[i - 1].far.end, a..i); run = Some(i) } } else { run = Some(i) }
        } else if let Some(a) = run.take() { emit(tiles[a].far.start..tiles[i - 1].far.end, a..i) }
    }
    if let Some(a) = run { emit(tiles[a].far.start..tiles[tiles.len() - 1].far.end, a..tiles.len()) }
}

#[derive(Clone, Copy)]
pub struct Scope { pub enabled: bool, pub flight_main: bool, pub hardware: bool, pub other_experiment: bool }
#[derive(Clone, Debug, PartialEq)]
pub struct Draw { pub page: usize, pub ix: Range<u32>, pub tiles: Range<usize>, pub skip: bool }
/// The whole frame or nothing. `pages` are city[1..], page numbers 1..=22.
pub fn plan<'a>(scope: Scope, view: Option<Sides>, count: usize, pages: impl Iterator<Item = (&'a [Tile], Option<&'a Bounds>, Upload)>,
    mut selected: impl FnMut(&Tile) -> bool, out: &mut Vec<Draw>) -> Option<()> {
    out.clear();
    if !scope.enabled || !scope.flight_main || !scope.hardware || scope.other_experiment { return None }
    let view = view?;
    let mut n = 0;
    for (tiles, bounds, live) in pages {
        let Some(b) = bounds.filter(|b| b.current(&live, tiles)) else { out.clear(); return None };
        n += 1;
        originals(tiles, &mut selected, |ix, t| {
            let skip = b.boxes[t.clone()].iter().all(|x| view.off(x) != 0);
            out.push(Draw { page: n, ix, tiles: t, skip });
        });
    }
    if n != count { out.clear(); return None }
    Some(())
}
