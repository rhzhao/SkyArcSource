//! SKY261_A6: grouped far layer for finite-range facade veneers (reach 2500).
//! std only, no renderer handles. Input is static geometry and paint; there is
//! no light, time of day or camera in here, so nothing can be baked into it.
//! Colours are linear albedo / glass tint. The live shader does all lighting.

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Face {
    pub p: [[f32; 3]; 3],
    pub rgb: [f32; 3],
    /// Paint w, including the fractional ordinary/low-glare tag.
    pub k: f32,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Class {
    Glass,
    Opaque,
    /// Shader-authored walls: copied through, never averaged.
    Copy,
    /// Lamps, planting, water, roads: absent beyond the range today as well.
    Omit,
}
pub fn class(k: f32) -> Class {
    match k.round() as i32 {
        32 | 37 | 49 | 63 => Class::Glass,
        0 | 6 | 7 | 11 | 12 | 14 | 18 | 22 | 23 | 29 | 33..=35 | 38..=46 | 64 => Class::Opaque,
        1..=5 | 54..=60 => Class::Copy,
        _ => Class::Omit,
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Config {
    /// Smallest group along the wall and vertically, metres.
    pub min_cell: [f32; 2],
    pub sample: f32,
    /// Veneer depth on each side of the seed plane.
    pub thick: f32,
    /// Minimum covered share of an emitted rectangle.
    pub fill: f32,
    pub colour_tol: f32,
    /// Glass quad in front of its backing.
    pub lift: f32,
    /// Keep the source when the far layer needs more than this share of it.
    pub gain: f32,
    /// Glazing, finish and broad panels a wall must hold to be a facade, m2.
    /// 4 m2 is about half a pixel at 2500 m (60 degrees, 1080 rows).
    pub facade: f32,
    /// Sashes and sills around a pane need no backing below this share of the
    /// cell when the wall between the windows is still drawn.
    pub trim: f32,
    /// Smallest front-visible opaque face worth keeping in a fallback, m2.
    pub crumb: f32,
}
pub fn finish(k: f32) -> bool {
    matches!(k.round() as i32, 38..=41 | 43..=45 | 64)
}
impl Config {
    pub fn cells(u: f32, v: f32) -> Self {
        Self { min_cell: [u, v], sample: 0.2, thick: 0.9, fill: 0.85, colour_tol: 0.06, lift: 0.04, gain: 0.8, facade: 4., trim: 0.35, crumb: 0.4 }
    }
}
/// Metres covered by one pixel at the centre of a perspective view.
pub fn footprint(distance: f32, fov_y: f32, height_px: f32) -> f32 {
    2. * distance * (fov_y * 0.5).tan() / height_px
}

/// Same expression as gpu.rs near_enough(). The far twin MUST reuse the
/// centre, radius and reach of its source range: then exactly one is drawn.
pub fn near_enough(d2: f32, reach: f32, ratio: f32, radius: f32) -> bool {
    d2 <= (reach * ratio + radius).powi(2)
}

#[derive(Clone, Copy, Debug)]
pub struct Quad {
    pub p: [[f32; 3]; 4],
    pub rgb: [f32; 3],
    pub k: f32,
}
#[derive(Default, Debug, Clone, Copy)]
pub struct Stats {
    pub source_tris: usize,
    pub walls: usize,
    pub kept_walls: usize,
    /// Front-visible square metres sampled from the source / emitted.
    pub glass_src: f64,
    pub glass_out: f64,
    pub cover_src: f64,
    pub cover_out: f64,
    /// Covered samples in ragged cells that no rectangle represents.
    pub lost: f64,
    /// Vertical faces too narrow to form a wall (sill ends, reveals).
    pub narrow: f64,
    /// Permanent wall visible between veneers and covered by a backing.
    pub paved: f64,
    /// Window trim that gives way to the wall behind it.
    pub trimmed: f64,
    /// Railings, kerbs and other walls that are not facades. Absent today.
    pub minor: f64,
    /// Roofs, soffits and Omit classes. Not represented today either.
    pub omitted_tris: usize,
}
impl Stats {
    pub fn add(&mut self, o: &Stats) {
        self.source_tris += o.source_tris;
        self.walls += o.walls;
        self.kept_walls += o.kept_walls;
        self.glass_src += o.glass_src;
        self.glass_out += o.glass_out;
        self.cover_src += o.cover_src;
        self.cover_out += o.cover_out;
        self.lost += o.lost;
        self.narrow += o.narrow;
        self.minor += o.minor;
        self.paved += o.paved;
        self.trimmed += o.trimmed;
        self.omitted_tris += o.omitted_tris;
    }
}
#[derive(Default)]
pub struct Far {
    pub quads: Vec<Quad>,
    /// Source faces kept verbatim, by index.
    pub kept: Vec<u32>,
    pub stats: Stats,
}
impl Far {
    pub fn triangles(&self) -> usize {
        self.quads.len() * 2 + self.kept.len()
    }
}

fn sub(a: [f32; 3], b: [f32; 3]) -> [f64; 3] {
    [0, 1, 2].map(|i| a[i] as f64 - b[i] as f64)
}
/// Unit normal and area.
fn normal(f: &Face) -> Option<([f64; 3], f64)> {
    let (a, b) = (sub(f.p[1], f.p[0]), sub(f.p[2], f.p[0]));
    let c = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    let l = (c[0] * c[0] + c[1] * c[1] + c[2] * c[2]).sqrt();
    (l > 1e-8 && l.is_finite()).then(|| (c.map(|v| v / l), l * 0.5))
}
#[derive(Clone, Copy)]
struct Plane {
    n: [f64; 2],
    o: [f64; 3],
}
impl Plane {
    /// (along the wall, height, outwards)
    fn uvd(&self, p: [f32; 3]) -> [f64; 3] {
        let q = [p[0] as f64 - self.o[0], p[1] as f64, p[2] as f64 - self.o[2]];
        [q[0] * self.n[1] - q[2] * self.n[0], q[1], q[0] * self.n[0] + q[2] * self.n[1]]
    }
    fn at(&self, u: f64, y: f64, d: f64) -> [f32; 3] {
        [
            (self.o[0] + u * self.n[1] + d * self.n[0]) as f32,
            y as f32,
            (self.o[2] - u * self.n[0] + d * self.n[1]) as f32,
        ]
    }
}
#[derive(Clone, Copy)]
struct Wall {
    face: u32,
    n: [f64; 2],
    area: f64,
}
fn vertical(f: &Face) -> Option<([f64; 2], f64)> {
    let (n, a) = normal(f)?;
    let l = n[0].hypot(n[2]);
    (n[1].abs() < 0.2).then(|| ([n[0] / l, n[2] / l], a))
}

/// 3 degree bins. The 0.999 normal test spans 2.6, so neighbours suffice.
const BINS: usize = 120;
fn bin(n: [f64; 2]) -> usize {
    let t = n[0].atan2(n[1]) / std::f64::consts::TAU + 0.5;
    (t * BINS as f64) as usize % BINS
}
fn around(b: usize) -> [usize; 3] {
    [(b + BINS - 1) % BINS, b, (b + 1) % BINS]
}

/// `faces`: one finite-range tile. `base`: every nearby wall that is still
/// drawn beyond this tile's range (longer ranges as well as permanent ones).
pub fn build(faces: &[Face], base: &[Face], cfg: &Config) -> Far {
    let mut out = Far::default();
    out.stats.source_tris = faces.len();
    let mut walls = vec![];
    for (i, f) in faces.iter().enumerate() {
        match (class(f.k), vertical(f)) {
            (Class::Omit, _) | (_, None) => out.stats.omitted_tris += 1,
            (_, Some((n, area))) => walls.push(Wall { face: i as u32, n, area }),
        }
    }
    let mut permanent: Vec<Vec<(&Face, [f64; 2])>> = vec![vec![]; BINS];
    for f in base {
        if let Some((n, _)) = vertical(f) {
            permanent[bin(n)].push((f, n));
        }
    }
    // Large faces define the planes; small, noisy normals only join them.
    walls.sort_by(|a, b| b.area.total_cmp(&a.area).then(a.face.cmp(&b.face)));
    let mut bins: Vec<Vec<usize>> = vec![vec![]; BINS];
    for (i, w) in walls.iter().enumerate() {
        bins[bin(w.n)].push(i);
    }
    let mut used = vec![false; walls.len()];
    for seed in 0..walls.len() {
        if used[seed] {
            continue;
        }
        // Trim chips left without a wall to belong to cannot start one.
        if walls[seed].area < 0.25 {
            let rest = (seed..walls.len()).filter(|&i| !used[i]);
            out.stats.narrow += rest.map(|i| walls[i].area).sum::<f64>();
            break;
        }
        let n = walls[seed].n;
        let o = faces[walls[seed].face as usize].p[0].map(f64::from);
        let plane = Plane { n, o };
        let joins = |f: &Face, m: [f64; 2]| {
            m[0] * n[0] + m[1] * n[1] > 0.999
                && f.p.iter().all(|&p| plane.uvd(p)[2].abs() <= cfg.thick as f64)
        };
        let mut group = vec![];
        for b in around(bin(n)) {
            bins[b].retain(|&i| {
                let hit = joins(&faces[walls[i].face as usize], walls[i].n);
                if hit {
                    used[i] = true;
                    group.push(walls[i]);
                }
                !hit
            });
        }
        if !used[seed] {
            // The seed itself leans out of its own slab: keep it verbatim.
            used[seed] = true;
            bins[bin(n)].retain(|&i| i != seed);
            out.kept.push(walls[seed].face);
            // Its neighbours still form a wall of their own.
            if group.is_empty() {
                continue;
            }
        }
        let span = |f: &Face| {
            let u = f.p.map(|p| plane.uvd(p)[0]);
            (u[0].min(u[1]).min(u[2]), u[0].max(u[1]).max(u[2]))
        };
        group.sort_by(|a, b| {
            let (x, y) = (span(&faces[a.face as usize]).0, span(&faces[b.face as usize]).0);
            x.total_cmp(&y).then(a.face.cmp(&b.face))
        });
        let mut shell: Option<Vec<Face>> = None;
        let mut start = 0;
        let mut end = f64::NEG_INFINITY;
        for i in 0..=group.len() {
            let s = group.get(i).map(|w| span(&faces[w.face as usize]));
            if i > start && s.is_none_or(|s| s.0 > end + 1.5) {
                let part = &group[start..i];
                let weight = |w: &Wall| {
                    let k = faces[w.face as usize].k;
                    if finish(k) || class(k) != Class::Opaque || w.area >= 2. { w.area } else { 0. }
                };
                if part.iter().map(weight).sum::<f64>() < cfg.facade as f64 {
                    out.stats.minor += part.iter().map(|w| w.area).sum::<f64>();
                } else {
                    let shell = shell.get_or_insert_with(|| {
                        let near = around(bin(n));
                        let near = near.iter().flat_map(|&b| &permanent[b]);
                        near.filter(|(f, m)| joins(f, *m)).map(|(f, _)| **f).collect()
                    });
                    wall(faces, part, shell, plane, cfg, &mut out);
                }
                start = i;
                end = f64::NEG_INFINITY;
            }
            if let Some(s) = s {
                end = end.max(s.1);
            }
        }
    }
    out
}

const EMPTY: u32 = u32::MAX;
const SHELL: u32 = u32::MAX - 1;

struct Grid {
    w: usize,
    h: usize,
    id: Vec<u32>,
    d: Vec<f32>,
}
/// Stratified offset. A fixed lattice would alias with regular mullions.
fn jitter(x: usize, y: usize) -> [f64; 2] {
    let mut h = (x as u32).wrapping_mul(0x9E37_79B1) ^ (y as u32).wrapping_mul(0x85EB_CA77);
    h ^= h >> 15;
    h = h.wrapping_mul(0x2C1B_3C6D);
    h ^= h >> 13;
    [(h & 0xffff) as f64 / 65536., (h >> 16) as f64 / 65536.]
}
impl Grid {
    fn draw(&mut self, f: &Face, id: u32, pl: &Plane, org: [f64; 2], s: f64) {
        let v = f.p.map(|p| pl.uvd(p));
        let q = v.map(|a| [(a[0] - org[0]) / s, (a[1] - org[1]) / s]);
        let det = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]);
        if det.abs() < 1e-9 {
            return;
        }
        let lim = |i: usize, top: usize| {
            let lo = q[0][i].min(q[1][i]).min(q[2][i]).floor().max(0.) as usize;
            let hi = q[0][i].max(q[1][i]).max(q[2][i]).ceil().clamp(0., top as f64) as usize;
            lo..hi
        };
        for y in lim(1, self.h) {
            for x in lim(0, self.w) {
                let j = jitter(x, y);
                let c = [x as f64 + j[0] - q[0][0], y as f64 + j[1] - q[0][1]];
                let b = (c[0] * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * c[1]) / det;
                let g = ((q[1][0] - q[0][0]) * c[1] - c[0] * (q[1][1] - q[0][1])) / det;
                if b < 0. || g < 0. || b + g > 1. {
                    continue;
                }
                let d = (v[0][2] + b * (v[1][2] - v[0][2]) + g * (v[2][2] - v[0][2])) as f32;
                let i = y * self.w + x;
                if self.id[i] == EMPTY || d > self.d[i] {
                    self.id[i] = id;
                    self.d[i] = d;
                }
            }
        }
    }
}
/// Cut at the emptiest line at least `min` samples on. The first near-minimum
/// wins, so equal bays give equal groups and never drift out of phase.
fn cuts(glass: &[f32], min: usize) -> Vec<usize> {
    let (n, min) = (glass.len(), min.max(1));
    let mut v = vec![0];
    let mut at = 0;
    while n - at >= 2 * min {
        let range = at + min..(at + 2 * min).min(n - min + 1);
        let low = glass[range.clone()].iter().copied().fold(f32::MAX, f32::min);
        at = range.into_iter().find(|&i| glass[i] <= low + 0.02).unwrap();
        v.push(at);
    }
    v.push(n);
    v
}
type Rect = [f64; 4]; // u0,y0,u1,y1 in samples
#[derive(Clone, Copy)]
struct Patch {
    r: Rect,
    rgb: [f64; 3],
    n: f64,
    k: f32,
}
fn join(list: Vec<Patch>, tol: f64) -> Vec<Patch> {
    let mut v = list;
    for axis in 0..2 {
        let cross = 1 - axis;
        v.sort_by(|a, b| a.r[cross].total_cmp(&b.r[cross]).then(a.r[axis].total_cmp(&b.r[axis])));
        let mut next: Vec<Patch> = vec![];
        for q in v {
            if let Some(p) = next.last_mut() {
                let near = |a: f64, b: f64| (a - b).abs() < 0.51;
                if p.k == q.k && (p.n < 0.) == (q.n < 0.)
                    && near(p.r[cross], q.r[cross])
                    && near(p.r[cross + 2], q.r[cross + 2])
                    && near(p.r[axis + 2], q.r[axis])
                    && (0..3).all(|i| (p.rgb[i] - q.rgb[i]).abs() < tol)
                {
                    let n = p.n + q.n;
                    p.rgb = [0, 1, 2].map(|i| (p.rgb[i] * p.n + q.rgb[i] * q.n) / n);
                    p.n = n;
                    p.r[axis + 2] = q.r[axis + 2];
                    continue;
                }
            }
            next.push(q);
        }
        v = next;
    }
    v
}

fn wall(faces: &[Face], group: &[Wall], shell: &[Face], pl: Plane, cfg: &Config, out: &mut Far) {
    out.stats.walls += 1;
    let mut lo = [f64::MAX; 2];
    let mut hi = [f64::MIN; 2];
    for w in group {
        for p in faces[w.face as usize].p {
            let q = pl.uvd(p);
            for i in 0..2 {
                lo[i] = lo[i].min(q[i]);
                hi[i] = hi[i].max(q[i]);
            }
        }
    }
    // Tall jambs count by area (cfg.facade), not by width alone.
    if hi[0] - lo[0] < 0.6 || hi[1] - lo[1] < 0.6 {
        out.stats.narrow += group.iter().map(|w| w.area).sum::<f64>();
        out.stats.walls -= 1;
        return;
    }
    let s = cfg.sample as f64;
    let dim = [0, 1].map(|i| ((hi[i] - lo[i]) / s).ceil().max(1.) as usize);
    let mut g = Grid { w: dim[0], h: dim[1], id: vec![EMPTY; dim[0] * dim[1]], d: vec![0.; dim[0] * dim[1]] };
    let mut copies = vec![];
    let shell: Vec<_> = shell.iter().filter(|f| {
        let u = f.p.map(|p| pl.uvd(p)[0]);
        u[0].max(u[1]).max(u[2]) > lo[0] && u[0].min(u[1]).min(u[2]) < hi[0]
    }).collect();
    for w in group {
        if class(faces[w.face as usize].k) == Class::Copy {
            copies.push(w.face);
        } else {
            g.draw(&faces[w.face as usize], w.face, &pl, lo, s);
        }
    }
    for f in shell {
        g.draw(f, SHELL, &pl, lo, s);
    }
    let glassy = |id: u32| id < SHELL && class(faces[id as usize].k) == Class::Glass;
    let (mut col, mut row) = (vec![0f32; g.w], vec![0f32; g.h]);
    let mut depths = vec![];
    let (mut covered, mut glass) = (0usize, 0usize);
    for y in 0..g.h {
        for x in 0..g.w {
            let id = g.id[y * g.w + x];
            if id >= SHELL {
                continue;
            }
            covered += 1;
            if glassy(id) {
                glass += 1;
                col[x] += 1. / g.h as f32;
                row[y] += 1. / g.w as f32;
            } else {
                depths.push(g.d[y * g.w + x]);
            }
        }
    }
    let cell_area = s * s;
    // Fallback: only faces that own front samples. Loose chips are dropped.
    let mut seen: Vec<u32> = g.id.iter().copied().filter(|&i| i < SHELL).collect();
    seen.sort_unstable();
    let mut front: Vec<(u32, usize)> = vec![];
    for run in seen.chunk_by(|a, b| a == b) {
        if glassy(run[0]) || run.len() as f64 * cell_area >= cfg.crumb as f64 {
            front.push((run[0], run.len()));
        }
    }
    out.stats.glass_src += glass as f64 * cell_area;
    out.stats.cover_src += covered as f64 * cell_area;
    if covered == 0 {
        // Entirely behind the permanent shell.
        out.kept.extend(copies);
        return;
    }
    if depths.is_empty() {
        depths = g.id.iter().zip(&g.d).filter(|(i, _)| **i < SHELL).map(|(_, d)| *d).collect();
    }
    let mid = depths.len() / 2;
    let depth = *depths.select_nth_unstable_by(mid, f32::total_cmp).1 as f64;
    let steps = [0, 1].map(|i| (cfg.min_cell[i] as f64 / s).round().max(1.) as usize);
    let (us, vs) = (cuts(&col, steps[0]), cuts(&row, steps[1]));
    let (mut backs, mut panes) = (vec![], vec![]);
    let (mut lost, mut paved, mut trimmed) = (0usize, 0usize, 0usize);
    for v in vs.windows(2) {
        for u in us.windows(2) {
            let mut stack = vec![[u[0], v[0], u[1], v[1]]];
            while let Some(c) = stack.pop() {
                let [a, b, c] = cell(faces, &g, depth as f32, c, cfg, &mut stack, &mut backs, &mut panes);
                lost += a;
                paved += b;
                trimmed += c;
            }
        }
    }
    let backs = join(backs, cfg.colour_tol as f64);
    let panes = join(panes, 0.02);
    if (backs.len() + panes.len()) * 2 > (front.len() as f32 * cfg.gain) as usize {
        out.stats.kept_walls += 1;
        for (id, n) in front {
            out.kept.push(id);
            out.stats.cover_out += n as f64 * cell_area;
            out.stats.glass_out += if glassy(id) { n as f64 * cell_area } else { 0. };
        }
        out.kept.extend(copies);
        return;
    }
    out.kept.extend(copies);
    out.stats.lost += lost as f64 * cell_area;
    out.stats.paved += paved as f64 * cell_area;
    out.stats.trimmed += trimmed as f64 * cell_area;
    let area = |r: &Rect| (r[2] - r[0]) * (r[3] - r[1]) * cell_area;
    out.stats.glass_out += panes.iter().map(|p| area(&p.r)).sum::<f64>();
    // Glass always lies over a backing, except in all-glass cells.
    let glass_only: f64 = panes.iter().filter(|p| p.n < 0.).map(|p| area(&p.r)).sum();
    out.stats.cover_out += backs.iter().map(|p| area(&p.r)).sum::<f64>() + glass_only;
    for (list, d) in [(backs, depth), (panes, depth + cfg.lift as f64)] {
        for q in list {
            let [a, b, c, e] = q.r;
            let at = |x: f64, y: f64| {
                pl.at((lo[0] + x * s).min(hi[0]), (lo[1] + y * s).min(hi[1]), d)
            };
            out.quads.push(Quad {
                p: [at(a, b), at(c, b), at(c, e), at(a, e)],
                rgb: q.rgb.map(|v| v as f32),
                k: q.k,
            });
        }
    }
}

/// Separable fit: mean width over glazed courses, then the exact area.
/// Ribbons stay horizontal, fins vertical and punched windows punched.
fn fit(sum: [f64; 2], n: usize, rows: usize, area: f64, r: Rect) -> Rect {
    let size = [r[2] - r[0], r[3] - r[1]];
    let w = (n as f64 / rows as f64).max(area / size[1]).min(size[0]);
    let half = [w * 0.5, (area / w).min(size[1]) * 0.5];
    // Rounding can turn a full-width pane's clamp limits around by one ulp.
    let m = [0, 1].map(|i| {
        let (lo, hi) = (r[i] + half[i], r[i + 2] - half[i]);
        if lo < hi { (sum[i] / n as f64).clamp(lo, hi) } else { (r[i] + r[i + 2]) * 0.5 }
    });
    [m[0] - half[0], m[1] - half[1], m[0] + half[0], m[1] + half[1]]
}

/// One group. Returns samples left unrepresented and wall samples covered.
#[allow(clippy::too_many_arguments)]
fn cell(
    faces: &[Face], g: &Grid, depth: f32, c: [usize; 4], cfg: &Config,
    stack: &mut Vec<[usize; 4]>, backs: &mut Vec<Patch>, panes: &mut Vec<Patch>,
) -> [usize; 3] {
    let mut b = [usize::MAX, usize::MAX, 0, 0];
    let (mut n, mut ng, mut shell, mut blocked) = (0usize, 0usize, 0usize, false);
    let mut centre = [0f64; 2];
    let mut rows = 0usize;
    let mut finished = false;
    // [opaque, clear glass, tinted glass]
    let mut sum = [[0f64; 4]; 3];
    let mut by_k: [Vec<(f32, u32)>; 2] = Default::default();
    for y in c[1]..c[3] {
        let mut any = false;
        for x in c[0]..c[2] {
            let i = y * g.w + x;
            let id = g.id[i];
            if id == SHELL {
                // Behind: covered. In front: the depth test hides the quad.
                // Only a coincident surface would flicker.
                let gap = g.d[i] - depth;
                if gap > -0.03 && gap < cfg.lift + 0.03 {
                    blocked = true;
                } else {
                    shell += 1;
                }
                continue;
            }
            if id == EMPTY {
                continue;
            }
            n += 1;
            b = [b[0].min(x), b[1].min(y), b[2].max(x + 1), b[3].max(y + 1)];
            let f = &faces[id as usize];
            let glass = class(f.k) == Class::Glass;
            finished |= finish(f.k);
            if glass {
                ng += 1;
                any = true;
                centre[0] += x as f64 + 0.5;
                centre[1] += y as f64 + 0.5;
            }
            // facade_glass() changes behaviour between tint.r .049 and .084.
            let bin = if !glass { 0 } else if f.rgb[0] < 0.066 { 1 } else { 2 };
            let gain = if f.k.round() == 34. { 0.78 } else { 1. };
            for i in 0..3 {
                sum[bin][i] += f.rgb[i] as f64 * gain;
            }
            sum[bin][3] += 1.;
            let list = &mut by_k[glass as usize];
            match list.iter_mut().find(|e| e.0 == f.k) {
                Some(e) => e.1 += 1,
                None => list.push((f.k, 1)),
            }
        }
        rows += any as usize;
    }
    if n == 0 {
        return [0; 3];
    }
    // The outline stays that of the veneers. Inside it, joints that show the
    // wall behind may be covered; open air and gaps in the building may not.
    let size = [b[2] - b[0], b[3] - b[1]];
    let open = ((c[2] - c[0]) * (c[3] - c[1])).max(1);
    let trim = n - ng;
    // A punched window in a wall that is still there. Sampled over the whole
    // cell: the wall has to be visible, not merely assumed behind the sash.
    if ng > 0 && !finished && shell > 0 && !blocked
        && (trim as f32) < cfg.trim * open as f32
        && (n + shell) as f32 >= cfg.fill * open as f32
        && (shell as f32) >= 0.3 * open as f32
    {
        let t = if sum[1][3] >= sum[2][3] { sum[1] } else { sum[2] };
        panes.push(Patch {
            r: fit(centre, ng, rows, ng as f64, b.map(|v| v as f64)),
            rgb: [0, 1, 2].map(|i| t[i] / t[3]),
            n: -t[3],
            k: by_k[1].iter().max_by_key(|e| e.1).unwrap().0,
        });
        return [0, 0, trim];
    }
    if blocked || n < shell / 2 || ((n + shell) as f32) < cfg.fill * (size[0] * size[1]) as f32 {
        // Follow steps, gables and gaps instead of paving across them.
        let axis = usize::from(size[1] > size[0]);
        if size[axis] as f32 * cfg.sample > 1.0 {
            let mid = b[axis] + size[axis] / 2;
            let (mut p, mut q) = (b, b);
            p[axis + 2] = mid;
            q[axis] = mid;
            stack.extend([p, q]);
            return [0; 3];
        }
        return [n, 0, 0];
    }
    let top = |l: &Vec<(f32, u32)>| l.iter().max_by_key(|e| e.1).unwrap().0;
    let r = b.map(|v| v as f64);
    let share = ng as f64 / (n + shell.min(size[0] * size[1] - n)) as f64;
    if share < 0.96 && sum[0][3] > 0. {
        let o = sum[0];
        backs.push(Patch {
            r,
            rgb: [0, 1, 2].map(|i| o[i] / o[3]),
            n: o[3],
            k: match top(&by_k[0]) { 34. | 35. | 46. => 39., k => k },
        });
    }
    if share > 0.04 {
        let t = if sum[1][3] >= sum[2][3] { sum[1] } else { sum[2] };
        let area = share * (size[0] * size[1]) as f64;
        let full = share >= 0.96 || sum[0][3] == 0.;
        panes.push(Patch {
            r: if full { r } else { fit(centre, ng, rows, area, r) },
            rgb: [0, 1, 2].map(|i| t[i] / t[3]),
            // Negative weight marks a pane without a backing. Ratios in
            // join() stay valid because it never merges the two signs.
            n: if full { -t[3] } else { t[3] },
            k: top(&by_k[1]),
        });
    }
    [0, shell, 0]
}

#[cfg(test)]
#[path = "facade_far_tests.rs"]
mod tests;
