//! SKY261_A6R11: grouped far layer for the 2500 m facade veneers.
//! std only, no renderer handles. Input is static geometry and paint; there is
//! no light, time of day or camera in here, so nothing can be baked into it.
//! Colours are linear albedo / glass tint. The live shader does all lighting.

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Face {
    pub p: [[f32; 3]; 3],
    pub rgb: [f32; 3],
    /// Paint w, including the fractional ordinary/low-glare tag.
    pub k: f32,
    /// Shaded with a smooth normal that is not the face's own (curved glass).
    /// A flat group would reflect another part of the sky.
    pub bent: bool,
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
    /// Open air an emitted rectangle may cover: share of it, and m2.
    pub void: [f32; 2],
    /// Air across two neighbouring lines of samples (0..2) that cuts a group.
    pub slot: f32,
    /// Depth step that ends a group, metres.
    pub step: f32,
    /// Glass-free width that separates two panes of one group, metres.
    pub pier: f32,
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
    /// Front-visible share a verbatim wall keeps, largest faces first.
    pub cover: f32,
    /// Glass and finish outside any wall (bay facets) are kept from here, m2.
    pub chip: f32,
    /// `full`: every other face left out above is kept from here, m2. 0 = off.
    pub extra: f32,
    /// How far a group may move out to clear the permanent wall behind it, m.
    /// What needs more than this becomes a group of its own.
    pub clear: f32,
    pub form: Form,
}
/// What is emitted for a wall that passed every test of grouping. The tests
/// are the same for all three, and so are the walls that fail them.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Form {
    Joined,
    /// The rectangles of the cells, before equal neighbours are joined.
    Cells,
    /// Every visible source face instead of rectangles.
    Source,
}
/// Whether a triangle needs its own vertices. `raw`: the marker the shader
/// replaces by the surface normal, turned to the viewer. Any other normal is
/// used as it is, so it must agree with the surface to 1 degree (twice that in
/// the reflected ray), side included, at all three corners.
pub fn uneven(p: &[[f32; 3]; 3], n: [[f32; 3]; 3], paint: [[f32; 4]; 3]) -> bool {
    const RAW: [f32; 3] = [0.6, -0.8, 0.];
    if paint.iter().any(|c| *c != paint[0]) {
        return true;
    }
    if n.iter().all(|n| *n == RAW) {
        return false;
    }
    let Some((face, _)) = normal(p) else {
        return false; // Nothing to see.
    };
    n.iter().any(|n| {
        let m = n.map(f64::from);
        let long = m.iter().map(|v| v * v).sum::<f64>().sqrt();
        let along = (0..3).map(|i| m[i] * face[i]).sum::<f64>();
        // Written so that a zero or non-finite normal fails.
        !(long > 0. && long.is_finite() && along >= 0.99985 * long) || *n == RAW
    })
}
pub fn finish(k: f32) -> bool {
    matches!(k.round() as i32, 38..=45 | 64)
}
impl Config {
    /// `full`: roofs, small walls and narrow trim as well.
    pub fn full(self) -> Self {
        Self {
            extra: 2.,
            cover: 0.99,
            ..self
        }
    }
    pub fn cells(u: f32, v: f32) -> Self {
        Self {
            min_cell: [u, v],
            sample: 0.2,
            thick: 0.9,
            void: [0.12, 1.],
            slot: 0.6,
            step: 0.3,
            pier: 1.5,
            colour_tol: 0.06,
            lift: 0.04,
            gain: 0.8,
            facade: 4.,
            trim: 0.35,
            cover: 0.95,
            chip: 0.5,
            extra: 0.,
            clear: 0.1,
            form: Form::Joined,
        }
    }
}
/// Glass groups that must not be averaged with each other. scene.wgsl lights
/// only k=37 above tint .103..131 at dusk and has its own branch for exactly
/// 49; facade_glass() turns clear glass dark between .049 and .084.
/// The surveyed tints are .024-.065, .082-.095 and .151. A pane on the slope
/// between dark and lit is neither, and is averaged with its like only.
fn tint(f: &Face) -> u8 {
    match (f.k.round() as i32, f.rgb[0]) {
        (37, r) if r > 0.103 && r < 0.131 => 6,
        (37, r) if r >= 0.131 => 0,
        (37, r) => 1 + (r >= 0.066) as u8,
        (49, _) => 3,
        (_, r) => 4 + (r >= 0.066) as u8,
    }
}
/// At night 32/37/59 are lit rooms, the .25 tag darkens three fifths of them,
/// and 63 is not lit by that rule at all.
fn night(f: &Face) -> u8 {
    match f.k.round() {
        63. => 16,
        k if f.k - k > 0.125 => 8,
        _ => 0,
    }
}
/// The part of a bin that decides when a pane emits light, and whether the
/// shader draws mullions on it (all but 37). Slivers may change tint by
/// joining the pane next to them, never this.
fn light(bin: u8) -> (u8, u8, bool) {
    let kind = match bin & 7 {
        k @ (0 | 3 | 6) => k,
        _ => 1,
    };
    (bin & 24, kind, matches!(bin & 7, 0 | 1 | 2 | 6))
}
/// Warm at dusk, fully or in part.
fn warm(bin: u8) -> bool {
    bin != 255 && matches!(bin & 7, 0 | 6)
}
/// Material of an averaged backing and the shader gain it replaces. A group
/// has no paving, no liner noise and no fins: those tags would paint the whole
/// rectangle. 0 is what most source masonry uses, by day and at night.
fn plain(k: f32) -> (f32, f64) {
    match k.round() as i32 {
        34 | 42 => (0., 0.78),
        35 => (0., 0.95),
        33 | 46 => (0., 1.),
        _ => (k, 1.),
    }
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
    /// Always zero since this round: ragged cells are divided until each part
    /// has its rectangle. Still read by the reviews' programs.
    pub lost: f64,
    /// Vertical faces too narrow to form a wall (sill ends, reveals).
    pub narrow: f64,
    /// Permanent wall visible between veneers and covered by a backing.
    pub paved: f64,
    /// Window trim that gives way to the wall behind it.
    pub trimmed: f64,
    /// Railings, kerbs and other walls that are not facades. Absent today.
    pub minor: f64,
    /// Warm k=37 glass only, m2. Its area is what the twilight sees.
    pub lit_src: f64,
    pub lit_out: f64,
    /// Emitted behind the permanent wall where the source was not, m2.
    pub buried: f64,
    /// Source area more than a `step` away from the group that replaces it, m2:
    /// shallow niches and ledges, too small for a group of their own.
    pub moved: f64,
    /// Visible source glass that the panes of its wall do not show again: they
    /// lie behind the permanent wall, m2. `veiled_lit`: warm glass alone.
    pub veiled: f64,
    pub veiled_lit: f64,
    /// Permanent wall that hid its veneer and now lies behind a rectangle, m2.
    pub pierced: f64,
    /// Panes that lie behind a backing of their own wall, m2.
    pub sunk: f64,
    /// Walls kept whole: for curved faces, or for one that no rectangle fits.
    pub curved: usize,
    pub blocked: usize,
    /// Roofs, soffits and Omit classes that are not in the result.
    pub omitted_tris: usize,
    /// `guard` and `panes`: faces left out above that came back.
    pub restored: usize,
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
        self.lit_src += o.lit_src;
        self.lit_out += o.lit_out;
        self.narrow += o.narrow;
        self.minor += o.minor;
        self.paved += o.paved;
        self.trimmed += o.trimmed;
        self.omitted_tris += o.omitted_tris;
        self.buried += o.buried;
        self.curved += o.curved;
        self.moved += o.moved;
        self.blocked += o.blocked;
        self.veiled += o.veiled;
        self.veiled_lit += o.veiled_lit;
        self.pierced += o.pierced;
        self.sunk += o.sunk;
        self.restored += o.restored;
    }
}
#[derive(Default)]
pub struct Far {
    pub quads: Vec<Quad>,
    /// Source faces kept verbatim, by index.
    pub kept: Vec<u32>,
    /// Faces of `base` this result relies on: they hide a source face, or show
    /// where trim gave way. Whoever draws `base` must go on drawing them.
    pub relies: Vec<u32>,
    /// Source faces of the walls that became rectangles: replaced, not left out.
    pub stood: Vec<u32>,
    pub stats: Stats,
}
impl Far {
    pub fn triangles(&self) -> usize {
        self.quads.len() * 2 + self.kept.len()
    }
}

/// What the sampling loops ask of a face, looked up once per face.
#[derive(Clone, Copy)]
struct Info {
    class: Class,
    /// Curved, or beside a curved face of its own paint.
    bent: bool,
    finish: bool,
    metal: bool,
    bin: u8,
    k: f32,
    gain: f64,
}
fn info(f: &Face, bent: bool) -> Info {
    let (k, gain) = plain(f.k);
    Info {
        class: class(f.k),
        bent,
        finish: finish(f.k),
        metal: f.k.round() == 33.,
        bin: tint(f) | night(f),
        k,
        gain,
    }
}
/// A face and its table entry. Faces and table have the same order.
#[derive(Clone, Copy)]
struct Set<'a> {
    faces: &'a [Face],
    info: &'a [Info],
}

fn sub(a: [f32; 3], b: [f32; 3]) -> [f64; 3] {
    [0, 1, 2].map(|i| a[i] as f64 - b[i] as f64)
}
/// Unit normal and area.
fn normal(p: &[[f32; 3]; 3]) -> Option<([f64; 3], f64)> {
    let (a, b) = (sub(p[1], p[0]), sub(p[2], p[0]));
    let c = [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ];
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
        let q = [
            p[0] as f64 - self.o[0],
            p[1] as f64,
            p[2] as f64 - self.o[2],
        ];
        [
            q[0] * self.n[1] - q[2] * self.n[0],
            q[1],
            q[0] * self.n[0] + q[2] * self.n[1],
        ]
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
    /// First corner in plan: settles most plane tests without the face.
    at: [f64; 2],
}
fn corner(f: &Face) -> [f64; 2] {
    [f.p[0][0] as f64, f.p[0][2] as f64]
}
fn vertical(f: &Face) -> Option<([f64; 2], f64)> {
    let (n, a) = normal(&f.p)?;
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

/// For comparing by value: -0 and 0 are one place and one colour.
fn bits(v: f32) -> u32 {
    (v + 0.).to_bits()
}
fn key(f: &Face) -> [u32; 3] {
    f.p[0].map(bits)
}
/// The other half of a quad: the next or previous triangle of the same paint
/// that shares two corners. One half alone would leave a diagonal wedge.
pub fn halves(faces: &[Face]) -> Vec<u32> {
    let mut other: Vec<u32> = (0..faces.len() as u32).collect();
    let mut i = 0;
    while i + 1 < faces.len() {
        let (a, b) = (&faces[i], &faces[i + 1]);
        let shared = a.p.iter().filter(|p| b.p.contains(p)).count();
        if shared == 2 && a.k == b.k && a.rgb == b.rgb {
            (other[i], other[i + 1]) = (i as u32 + 1, i as u32);
            i += 1;
        }
        i += 1;
    }
    other
}
/// The edges of curved upright faces. A flat face on one of them, in the same
/// paint, is most likely the other half of a curved quad. A curved roof that
/// meets a wall does not count: the survey has 33 such walls. Pairs by position in the list
/// would not do here: that differs between tiles, and so would their walls.
#[derive(Default)]
struct Curves(std::collections::HashSet<[u32; 10]>);
impl Curves {
    fn edges(f: &Face) -> impl Iterator<Item = [u32; 10]> + '_ {
        (0..3).map(|i| {
            let [a, b] = [i, (i + 1) % 3].map(|i| f.p[i].map(bits));
            let (a, b) = (a.min(b), a.max(b));
            let c = f.rgb.map(bits);
            [
                a[0],
                a[1],
                a[2],
                b[0],
                b[1],
                b[2],
                c[0],
                c[1],
                c[2],
                bits(f.k),
            ]
        })
    }
    fn has(f: &Face) -> bool {
        f.bent && vertical(f).is_some()
    }
    fn of(faces: &[Face]) -> Self {
        let curved = faces.iter().filter(|f| Self::has(f));
        Self(curved.flat_map(Self::edges).collect())
    }
    fn touch(&self, f: &Face) -> bool {
        !self.0.is_empty() && Self::edges(f).any(|e| self.0.contains(&e))
    }
}
/// Neighbour faces of walls that cross this tile's border. Both tiles then see
/// the whole wall and choose the same plane, cuts and depth for it.
pub fn context(own: &[Face], others: &[Face], cell: f32) -> Vec<Face> {
    let Some(first) = own.first() else {
        return vec![];
    };
    let at = |v: f32| (v / cell).floor();
    let home = [at(first.p[0][0]), at(first.p[0][2])];
    let past = |p: &[f32; 3], m: f32| {
        [(p[0], home[0]), (p[2], home[1])]
            .iter()
            .any(|&(v, h)| v < h * cell + m || v > (h + 1.) * cell - m)
    };
    let mut planes: Vec<Vec<Plane>> = vec![vec![]; BINS];
    for f in own
        .iter()
        .filter(|f| class(f.k) != Class::Omit && f.p.iter().any(|p| past(p, 1.5)))
    {
        let Some((n, _)) = vertical(f) else { continue };
        let known = around(bin(n)).iter().flat_map(|&b| &planes[b]).any(|q| {
            q.n[0] * n[0] + q.n[1] * n[1] > 0.9999 && f.p.iter().all(|&p| q.uvd(p)[2].abs() < 0.2)
        });
        if !known {
            planes[bin(n)].push(Plane {
                n,
                o: f.p[0].map(f64::from),
            });
        }
    }
    let joins = |f: &&Face| {
        // No wall in the survey is longer than this on one side of a border.
        if f.p.iter().all(|p| past(p, -150.)) {
            return false;
        }
        vertical(f).is_some_and(|(n, _)| {
            around(bin(n)).iter().flat_map(|&b| &planes[b]).any(|q| {
                q.n[0] * n[0] + q.n[1] * n[1] > 0.999
                    && f.p.iter().all(|&p| q.uvd(p)[2].abs() <= 0.9)
            })
        })
    };
    let mut list: Vec<Face> = others.iter().filter(joins).copied().collect();
    let curves = Curves::of(others);
    if !curves.0.is_empty() {
        // A curved face counts for the flat ones beside it, on any plane.
        let known: std::collections::HashSet<_> =
            own.iter().chain(&list).flat_map(Curves::edges).collect();
        let beside =
            |f: &&Face| Curves::has(f) && !joins(f) && Curves::edges(f).any(|e| known.contains(&e));
        list.extend(others.iter().filter(beside));
    }
    list
}

// halves() is a tile-wide adjacency hint. A shared edge can also be a fold
// into a roof, another wall, or a wall that stays verbatim. A fitted wall
// cannot speak for a face it never rasterized. Restrict the hint before
// *both* the cost/ordering decision and the two paired() expansions.
// Wall parts have disjoint source IDs. Only private tile scratch is changed.
fn own_pairs(halves: &mut [u32], member: &mut [bool], part: &[Wall]) {
    let own = halves.len();
    let local = || part.iter().map(|w| w.face as usize).filter(|&i| i < own);
    for i in local() {
        member[i] = true;
    }
    for i in local() {
        let h = halves[i] as usize;
        if !member[h] {
            debug_assert_eq!(halves[h] as usize, i);
            halves[i] = i as u32;
            halves[h] = h as u32;
        }
    }
    for i in local() {
        member[i] = false;
    }
}

/// `faces`: one finite-range tile in `..own`, then `context()` of its
/// neighbours, which shapes shared walls but is never emitted. `base`: every
/// nearby wall that is still drawn beyond this tile's range.
pub fn build(faces: &[Face], own: usize, base: &[Face], cfg: &Config) -> Far {
    let mut out = Far::default();
    out.stats.source_tris = own;
    let mut halves = halves(&faces[..own]);
    let mut member = vec![false; own];
    let curves = Curves::of(faces);
    let mut walls = vec![];
    // With the place in `base`; authored windows belong to the tiles instead.
    type Fixed<'a> = (&'a Face, [f64; 2], [f64; 2], u32);
    let mut permanent: Vec<Vec<Fixed>> = vec![vec![]; BINS];
    let table: Vec<Info> = faces
        .iter()
        .map(|f| info(f, f.bent || curves.touch(f)))
        .collect();
    let set = Set {
        faces,
        info: &table,
    };
    for (i, f) in faces.iter().enumerate() {
        match (class(f.k), normal(&f.p), vertical(f)) {
            // Authored windows: every face, whatever its size or direction.
            (Class::Copy, Some(_), v) => {
                if i < own {
                    out.kept.push(i as u32);
                }
                if let Some((n, _)) = v {
                    permanent[bin(n)].push((f, n, corner(f), NONE));
                }
            }
            (Class::Glass | Class::Opaque, _, Some((n, area))) => walls.push(Wall {
                face: i as u32,
                n,
                area,
                at: corner(f),
            }),
            (c, n, _) if i < own => {
                if c != Class::Omit && cfg.extra > 0. && n.is_some_and(|n| n.1 >= cfg.extra as f64)
                {
                    out.kept.push(i as u32);
                } else {
                    out.stats.omitted_tris += 1;
                }
            }
            _ => {}
        }
    }
    for (i, f) in base.iter().enumerate() {
        if let Some((n, _)) = vertical(f) {
            permanent[bin(n)].push((f, n, corner(f), i as u32));
        }
    }
    // Large faces define the planes; small, noisy normals only join them.
    // Ties break by position, so neighbouring tiles agree.
    let order = |a: &Wall, b: &Wall| {
        b.area
            .total_cmp(&a.area)
            .then_with(|| key(&faces[a.face as usize]).cmp(&key(&faces[b.face as usize])))
            .then(a.face.cmp(&b.face))
    };
    walls.sort_by(order);
    let mut bins: Vec<Vec<usize>> = vec![vec![]; BINS];
    for (i, w) in walls.iter().enumerate() {
        bins[bin(w.n)].push(i);
    }
    let weight = |w: &Wall| {
        let k = faces[w.face as usize].k;
        if finish(k) || class(k) == Class::Glass || w.area >= 2. {
            w.area
        } else {
            0.
        }
    };
    // Facade material per 6 m column and direction. A wall tiled entirely in
    // small faces is still a wall; loose trim is not worth a search.
    let column = |w: &Wall| {
        let p = faces[w.face as usize].p[0];
        (
            bin(w.n),
            (p[0] / 6.).floor() as i32,
            (p[2] / 6.).floor() as i32,
        )
    };
    let mut tiled = std::collections::HashMap::<_, f64>::new();
    for w in &walls {
        *tiled.entry(column(w)).or_default() += weight(w);
    }
    let leftover = |part: &[Wall], out: &mut Far, tally: fn(&mut Stats) -> &mut f64| {
        for w in part.iter().filter(|w| (w.face as usize) < own) {
            let k = faces[w.face as usize].k;
            let fabric = class(k) == Class::Glass || finish(k);
            let bent = table[w.face as usize].bent;
            if bent
                || (fabric && w.area >= cfg.chip as f64)
                || (cfg.extra > 0. && w.area >= cfg.extra as f64)
            {
                out.kept.push(w.face);
            } else {
                *tally(&mut out.stats) += w.area;
            }
        }
    };
    let mut used = vec![false; walls.len()];
    for seed in 0..walls.len() {
        if used[seed] {
            continue;
        }
        if walls[seed].area < 0.25 && tiled[&column(&walls[seed])] < cfg.facade as f64 {
            continue;
        }
        let n = walls[seed].n;
        let plane = Plane {
            n,
            o: faces[walls[seed].face as usize].p[0].map(f64::from),
        };
        let joins = |f: &Face, m: [f64; 2], at: [f64; 2]| {
            m[0] * n[0] + m[1] * n[1] > 0.999
                && ((at[0] - plane.o[0]) * n[0] + (at[1] - plane.o[2]) * n[1]).abs()
                    <= cfg.thick as f64
                && f.p
                    .iter()
                    .all(|&p| plane.uvd(p)[2].abs() <= cfg.thick as f64)
        };
        let mut group = vec![];
        for b in around(bin(n)) {
            bins[b].retain(|&i| {
                let hit = joins(&faces[walls[i].face as usize], walls[i].n, walls[i].at);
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
            if (walls[seed].face as usize) < own {
                out.kept.push(walls[seed].face);
            }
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
            let (x, y) = (
                span(&faces[a.face as usize]).0,
                span(&faces[b.face as usize]).0,
            );
            x.total_cmp(&y).then(a.face.cmp(&b.face))
        });
        let mut shell: Option<Vec<(Face, u32)>> = None;
        let mut start = 0;
        let mut end = f64::NEG_INFINITY;
        for i in 0..=group.len() {
            let s = group.get(i).map(|w| span(&faces[w.face as usize]));
            if i > start && s.is_none_or(|s| s.0 > end + 1.5) {
                let part = &group[start..i];
                if !part.iter().any(|w| (w.face as usize) < own) {
                    // Only a neighbour's.
                } else if part.iter().map(weight).sum::<f64>() < cfg.facade as f64 {
                    leftover(part, &mut out, |s| &mut s.minor);
                } else {
                    let shell = shell.get_or_insert_with(|| {
                        let near = around(bin(n));
                        let near = near.iter().flat_map(|&b| &permanent[b]);
                        near.filter(|(f, m, at, _)| joins(f, *m, *at))
                            .map(|&(f, .., i)| (*f, i))
                            .collect()
                    });
                    // Local plane: the seed may stand far away along the street.
                    let lead = part.iter().min_by(|a, b| order(a, b)).unwrap();
                    let own_plane = Plane {
                        n: lead.n,
                        o: faces[lead.face as usize].p[0].map(f64::from),
                    };
                    own_pairs(&mut halves, &mut member, part);
                    if !wall(set, &halves, part, shell, own_plane, cfg, &mut out) {
                        leftover(part, &mut out, |s| &mut s.narrow);
                    }
                }
                start = i;
                end = f64::NEG_INFINITY;
            }
            if let Some(s) = s {
                end = end.max(s.1);
            }
        }
    }
    let rest: Vec<Wall> = (0..walls.len())
        .filter(|&i| !used[i])
        .map(|i| walls[i])
        .collect();
    leftover(&rest, &mut out, |s| &mut s.narrow);
    // Source order again: it decides ties between coplanar faces.
    out.kept.sort_unstable();
    out.kept.dedup();
    debug_assert!(out.stood.iter().all(|id| out.kept.binary_search(id).is_err()));
    out.relies.sort_unstable();
    out.relies.dedup();
    out
}

const EMPTY: u32 = u32::MAX;
const SHELL: u32 = u32::MAX - 1;
/// No face of `base`, or none hidden.
const NONE: u32 = u32::MAX;
/// Surfaces nearer than this flicker, metres.
const FLUSH: f32 = 0.03;

struct Grid {
    /// Faces from here on belong to another range.
    own: usize,
    w: usize,
    h: usize,
    id: Vec<u32>,
    d: Vec<f32>,
    /// Outermost permanent surface, also where a veneer hides it.
    behind: Vec<f32>,
    /// Where the permanent wall is in front: the veneer it hides.
    under: Vec<u32>,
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
        let det =
            (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[2][0] - q[0][0]) * (q[1][1] - q[0][1]);
        if det.abs() < 1e-9 {
            return;
        }
        let lim = |i: usize, top: usize| {
            let lo = q[0][i].min(q[1][i]).min(q[2][i]).floor().max(0.) as usize;
            let hi = q[0][i]
                .max(q[1][i])
                .max(q[2][i])
                .ceil()
                .clamp(0., top as f64) as usize;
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
                if id == SHELL {
                    self.behind[i] = self.behind[i].max(d);
                }
                if self.id[i] == EMPTY || d > self.d[i] {
                    if id == SHELL {
                        if self.id[i] < SHELL {
                            self.under[i] = self.id[i];
                        }
                    }
                    self.id[i] = id;
                    self.d[i] = d;
                }
            }
        }
    }
}
type P = [f64; 3];
/// Twice the area of `abp` as seen on the wall; positive to the left of `ab`.
fn side(a: P, b: P, p: P) -> f64 {
    (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
}
fn size(v: &[P]) -> f64 {
    (1..v.len().max(2) - 1)
        .map(|i| side(v[0], v[i], v[i + 1]))
        .sum()
}
/// On the wall, seen from outside whatever the winding.
fn flat(f: &Face, pl: &Plane) -> [P; 3] {
    let mut t = f.p.map(|p| pl.uvd(p));
    if side(t[0], t[1], t[2]) < 0. {
        t.swap(1, 2);
    }
    t
}
fn span(t: &[P; 3], i: usize) -> [f64; 2] {
    [
        t.iter().fold(f64::MAX, |m, p| m.min(p[i])),
        t.iter().fold(f64::MIN, |m, p| m.max(p[i])),
    ]
}
fn apart(a: &[P; 3], b: &[P; 3]) -> bool {
    (0..2).any(|i| {
        let (a, b) = (span(a, i), span(b, i));
        a[1] <= b[0] || b[1] <= a[0]
    })
}
/// The part of `piece` that the triangle `t` stands more than `gap` in front
/// of, and the parts it does not: cut along its edges and where the planes meet.
fn behind(piece: &[P], t: &[P; 3], gap: f64) -> (Vec<P>, Vec<Vec<P>>) {
    let area = side(t[0], t[1], t[2]);
    let depth = |p: P| {
        (0..3)
            .map(|i| t[i][2] * side(t[(i + 1) % 3], t[(i + 2) % 3], p))
            .sum::<f64>()
            / area
    };
    let (mut inside, mut rest) = (piece.to_vec(), vec![]);
    for i in 0..4 {
        let by = |p| match i {
            3 => depth(p) - p[2] - gap,
            _ => side(t[i], t[(i + 1) % 3], p),
        };
        let mut parts = [vec![], vec![]];
        for (i, &p) in inside.iter().enumerate() {
            let q = inside[(i + 1) % inside.len()];
            let (m, n) = (by(p), by(q));
            if m >= 0. {
                parts[0].push(p);
            }
            if m <= 0. {
                parts[1].push(p);
            }
            if m * n < 0. {
                let c = [0, 1, 2].map(|i| p[i] + (q[i] - p[i]) * m / (m - n));
                parts.iter_mut().for_each(|part| part.push(c));
            }
        }
        let [a, b] = parts;
        inside = a;
        rest.push(b);
    }
    (inside, rest)
}
/// Whether any part of `f` is seen past all `others`, exactly: what is left of
/// it after cutting away every triangle that stands in front.
fn peeks<'a>(f: &Face, others: impl Iterator<Item = &'a Face>, pl: &Plane) -> bool {
    let whole = flat(f, pl);
    let least = size(&whole) * 1e-6;
    if least <= 0. {
        return false; // Edge on: no area to see from outside.
    }
    let mut left = vec![whole.to_vec()];
    for o in others.filter(|o| !std::ptr::eq(*o, f)) {
        let t = flat(o, pl);
        if apart(&t, &whole) || size(&t) < 1e-12 {
            continue;
        }
        let mut next = vec![];
        for piece in left {
            // 1 mm: coplanar faces do not hide each other.
            let (inside, rest) = behind(&piece, &t, 1e-3);
            if size(&inside) > least {
                next.extend(rest.into_iter().filter(|v| size(v) > least));
            } else {
                next.push(piece);
            }
        }
        left = next;
        // In shreds: count it as seen, which keeps the source.
        if left.is_empty() || left.len() > 64 {
            break;
        }
    }
    !left.is_empty()
}
/// The faces of `shell` that hide any part of any face of `own`, exactly. Samples
/// would miss those that lie between them, and with them whole windows (OT6).
/// Not `front`: those that any face of `own` hides a part of.
fn hiders(own: &[&Face], shell: &[&(Face, u32)], front: bool, pl: &Plane, out: &mut Vec<u32>) {
    // Looked up by metre along the wall.
    let column = |v: f64| v.floor() as i64;
    let own: Vec<[P; 3]> = own.iter().map(|f| flat(f, pl)).collect();
    let mut at = std::collections::HashMap::<i64, Vec<u32>>::new();
    for (i, t) in own.iter().enumerate() {
        let [a, b] = span(t, 0);
        for c in column(a)..=column(b) {
            at.entry(c).or_default().push(i as u32);
        }
    }
    for (f, from) in shell.iter().filter(|s| s.1 != NONE) {
        let t = flat(f, pl);
        if size(&t) < 1e-12 {
            continue;
        }
        let [a, b] = span(&t, 0);
        let mut near = (column(a)..=column(b)).filter_map(|c| at.get(&c)).flatten();
        if near.any(|&i| {
            let f = &own[i as usize];
            let (back, lid) = if front { (f, &t) } else { (&t, f) };
            let far = span(lid, 2)[1] <= span(back, 2)[0];
            // 1 mm2: neighbours that only share an edge.
            !far && !apart(lid, back) && size(&behind(back, lid, 0.).0) > 2e-6
        }) {
            out.push(*from);
        }
    }
}
/// A pane shows, or shows more, only from here, m2. Below it: seams of faces.
const SLIT: f64 = 1e-3;
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [0, 1, 2].map(|i| a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3])
}
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
/// Faces are looked up in cubes of 4 m, a metre wider than any may stand off.
fn cubes(f: &Face) -> impl Iterator<Item = [i32; 3]> + use<> {
    let [x, y, z] = [0, 1, 2].map(|a| {
        let v = f.p.map(|p| p[a]);
        let place = |v: f32| (v / 4.).floor() as i32;
        place(v[0].min(v[1]).min(v[2]) - 0.5)..=place(v[0].max(v[1]).max(v[2]) + 0.5)
    });
    x.flat_map(move |x| {
        let z = z.clone();
        y.clone()
            .flat_map(move |y| z.clone().map(move |z| [x, y, z]))
    })
}
/// One face seen straight on, whatever its direction.
struct Front {
    u: [f64; 3],
    v: [f64; 3],
    n: [f64; 3],
    at: [f32; 3],
    own: [P; 3],
}
impl Front {
    fn of(f: &Face) -> Option<Self> {
        let (n, _) = normal(&f.p)?;
        let up = if n[1].abs() < 0.7 {
            [0., 1., 0.]
        } else {
            [1., 0., 0.]
        };
        let u = cross(up, n);
        let u = u.map(|v| v / dot(u, u).sqrt());
        let v = cross(n, u);
        let mut view = Self {
            u,
            v,
            n,
            at: f.p[0],
            own: Default::default(),
        };
        view.own = view.flat(f);
        Some(view)
    }
    fn flat(&self, g: &Face) -> [P; 3] {
        g.p.map(|p| {
            let d = sub(p, self.at);
            [dot(d, self.u), dot(d, self.v), dot(d, self.n)]
        })
    }
    /// `g` as it stands before this face: as far apart and as parallel as
    /// within one wall, seen from both. `n`: its normal.
    fn before(&self, g: &Face, n: Option<[f64; 3]>) -> Option<[P; 3]> {
        if n.is_none_or(|n| dot(n, self.n) < 0.996) {
            return None;
        }
        let t = self.flat(g);
        let [low, high] = span(&t, 2);
        let meets = high > 1e-3 && low < 0.9 && !apart(&t, &self.own) && size(&t) > 1e-12;
        (meets && size(&behind(&self.own, &t, 1e-3).0) > 2e-6).then_some(t)
    }
}
/// Takes away what lies behind `t`.
fn less(left: &mut Vec<Vec<P>>, t: &[P; 3]) {
    for piece in std::mem::take(left) {
        let (inside, rest) = behind(&piece, t, 1e-3);
        if size(&inside) > 2e-6 {
            left.extend(rest.into_iter().filter(|v| size(v) > 2e-6));
        } else {
            left.push(piece);
        }
    }
}
/// What is drawn whatever is decided here, near the places in question.
struct Lids(std::collections::HashMap<[i32; 3], Vec<u32>>, Vec<Face>);
impl Lids {
    fn of<'a>(front: &[Face], lids: impl Iterator<Item = &'a Face>) -> Self {
        let places = front.iter().flat_map(cubes).map(|c| (c, vec![]));
        let mut all = Self(places.collect(), vec![]);
        lids.for_each(|f| all.add(f));
        all
    }
    /// Once in the list, however many cubes it crosses.
    fn add(&mut self, f: &Face) {
        let (id, mut near) = (self.1.len() as u32, false);
        for c in cubes(f) {
            if let Some(v) = self.0.get_mut(&c) {
                v.push(id);
                near = true;
            }
        }
        if near {
            self.1.push(*f);
        }
    }
    /// What is seen of `f` past them, in pieces.
    fn left(&self, f: &Face, view: &Front) -> Vec<Vec<P>> {
        let mut left = vec![view.own.to_vec()];
        let mut done = std::collections::HashSet::new();
        for &g in cubes(f).filter_map(|c| self.0.get(&c)).flatten() {
            let g = &self.1[g as usize];
            if done.insert(g.p.map(|p| p.map(f32::to_bits))) {
                let n = normal(&g.p).map(|n| n.0);
                if let Some(t) = view.before(g, n) {
                    less(&mut left, &t);
                }
            }
        }
        left
    }
}
/// Which panes of `front` are seen past `lids`; one half keeps the other.
pub fn shown(front: &[Face], other: &[u32], lids: &[&[Face]]) -> Vec<bool> {
    let lids = Lids::of(front, lids.iter().copied().flatten());
    let seen = |f: &Face| {
        let left = Front::of(f).map(|view| lids.left(f, &view));
        left.is_some_and(|v| v.iter().map(|v| size(v)).sum::<f64>() * 0.5 > SLIT)
    };
    let seen: Vec<bool> = front.iter().map(seen).collect();
    let pair = |i: usize| seen[i] || seen[other[i] as usize];
    (0..front.len()).map(pair).collect()
}
/// Which faces of `front` hide a part of a pane that stays: left out, they would
/// uncover a window, lit or not, that nobody saw before. `all`: a part of any
/// face that stays. Exact, for any direction. `other`: the half that makes a
/// quad of each face of `front`, or itself. One half needed keeps both, and what
/// is kept here can be uncovered as well (OT7). Every face is looked at once.
pub fn covers(stays: Vec<Face>, front: &[Face], other: &[u32], all: bool) -> Vec<bool> {
    seek(stays, None, front, other, all)
}
/// The same where others may go on standing before the same pane: only as many
/// of `front` as it takes to show no more of any pane than there was before
/// (AN15). `lids`: what is drawn besides `stays`.
pub fn guards(stays: Vec<Face>, lids: &[Face], front: &[Face], other: &[u32]) -> Vec<bool> {
    seek(stays, Some(lids), front, other, false)
}
fn seek(
    mut stays: Vec<Face>,
    lids: Option<&[Face]>,
    front: &[Face],
    other: &[u32],
    all: bool,
) -> Vec<bool> {
    let normals: Vec<Option<[f64; 3]>> = front.iter().map(|f| Some(normal(&f.p)?.0)).collect();
    let mut near = std::collections::HashMap::<[i32; 3], Vec<u32>>::new();
    for (i, f) in front.iter().enumerate().filter(|f| normals[f.0].is_some()) {
        cubes(f).for_each(|c| near.entry(c).or_default().push(i as u32));
    }
    let mut lids = lids.map(|l| Lids::of(front, stays.iter().chain(l)));
    let mut needed = vec![false; front.len()];
    let counts = |f: &Face| all || class(f.k) == Class::Glass;
    stays.retain(counts);
    let mut next = 0;
    while let Some(&f) = stays.get(next) {
        next += 1;
        let Some(view) = Front::of(&f) else { continue };
        let mut hits = vec![];
        for i in cubes(&f).filter_map(|c| near.get(&c)).flatten() {
            let i = *i as usize;
            if needed[i] {
                continue;
            }
            let Some(t) = view.before(&front[i], normals[i]) else {
                continue;
            };
            if lids.is_some() {
                hits.push((i, t));
                continue;
            }
            for i in [i, other[i] as usize] {
                if !std::mem::replace(&mut needed[i], true) && counts(&front[i]) {
                    stays.push(front[i]);
                }
            }
        }
        let Some(lids) = lids.as_mut().filter(|_| !hits.is_empty()) else {
            continue;
        };
        hits.sort_unstable_by_key(|h| h.0);
        hits.dedup_by_key(|h| h.0);
        let mut left = lids.left(&f, &view);
        // The one that hides most of the rest first, until nothing more shows.
        loop {
            let gain = |t: &[P; 3]| {
                left.iter()
                    .map(|v| size(&behind(v, t, 1e-3).0))
                    .sum::<f64>()
            };
            let best = hits.iter().map(|(i, t)| (gain(t), *i));
            let best = best.max_by(|a, b| a.0.total_cmp(&b.0).then(b.1.cmp(&a.1)));
            let Some((most, i)) = best else { break };
            // Slats may each hide less than counts and much together (OT8).
            if most * 0.5 <= SLIT {
                let mut rest = left.clone();
                hits.iter().for_each(|h| less(&mut rest, &h.1));
                let sum = |v: &[Vec<P>]| v.iter().map(|v| size(v)).sum::<f64>();
                if (sum(&left) - sum(&rest)) * 0.5 <= SLIT {
                    break;
                }
            }
            for i in [i, other[i] as usize] {
                if !std::mem::replace(&mut needed[i], true) {
                    if counts(&front[i]) {
                        stays.push(front[i]);
                    }
                    lids.add(&front[i]);
                }
                if let Some(t) = view.before(&front[i], normals[i]) {
                    less(&mut left, &t);
                }
            }
            hits.retain(|h| !needed[h.0]);
        }
    }
    needed
}
/// Cut at the emptiest line at least `min` samples on. The first near-minimum
/// wins, so equal bays give equal groups and never drift out of phase.
fn cuts(glass: &[f32], min: usize) -> Vec<usize> {
    let (n, min) = (glass.len(), min.max(1));
    let mut v = vec![0];
    let mut at = 0;
    while n - at >= 2 * min {
        let range = at + min..(at + 2 * min).min(n - min + 1);
        let low = glass[range.clone()]
            .iter()
            .copied()
            .fold(f32::MAX, f32::min);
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
    d: f32,
    /// Innermost and outermost depth joined so far.
    deep: [f32; 2],
    /// The nearest permanent wall in front of it: it must stay behind that.
    ceil: f32,
    bin: u8,
    /// Darkest and brightest of the patches joined so far.
    span: [[f64; 3]; 2],
    /// One of several panes in its cell: joining may not even out its edges,
    /// or it would cover the narrow pane beside it.
    cut: bool,
}
/// `lift`: how far in front of its depth the patch is drawn. Evening out two
/// edges may not draw it over a permanent wall that neither of them covered, nor
/// over glass of another kind (`table`). `lids`, for backings: the panes that
/// will be drawn over them, and how far out. A joined backing stands as far out
/// as the outer one of the two, which may be past the panes of the other.
fn join(
    list: Vec<Patch>,
    tol: f64,
    lift: f32,
    g: &Grid,
    table: &[Info],
    lids: &[(Rect, f32)],
) -> Vec<Patch> {
    // The nearest permanent wall over what is new, which the result must stay
    // behind however often it is joined again (AN13). None: it may not be.
    let over = |p: &Patch, q: &Patch, axis: usize| {
        let mut r = p.r;
        r[axis] = p.r[axis + 2].min(q.r[axis]);
        r[axis + 2] = q.r[axis + 2];
        let mut ceil = f32::INFINITY;
        let mut whole = p.r;
        whole[axis + 2] = q.r[axis + 2];
        for (pane, at) in lids {
            let meet = |a: usize| whole[a + 2].min(pane[a + 2]) - whole[a].max(pane[a]);
            if meet(0) > 0. && meet(1) > 0. && meet(0) * meet(1) > 1e-3 {
                if p.d.max(q.d) + FLUSH > *at {
                    return None;
                }
                ceil = ceil.min(*at);
            }
        }
        if r == q.r {
            return Some(ceil);
        }
        let d = p.d.max(q.d) + lift + FLUSH;
        let old = |r: Rect, i: usize| {
            let at = [i % g.w, i / g.w];
            let part = |a: usize| r[a + 2].min(at[a] as f64 + 1.) - r[a].max(at[a] as f64);
            part(0).max(0.) * part(1).max(0.)
        };
        for (i, part) in parts(r, [g.w, g.h]) {
            let id = g.id[i];
            // A backing has `lids` for the panes of its own range. Another
            // range draws its own, at the place of the source or before it.
            let pane = (lift > 0. || id as usize >= g.own) && id < SHELL && {
                let f = &table[id as usize];
                f.class == Class::Glass && f.bin != p.bin
            };
            if (id == SHELL || pane) && part > old(p.r, i) + old(q.r, i) + 1e-3 {
                if d > g.d[i] {
                    return None;
                }
                ceil = ceil.min(g.d[i]);
            }
        }
        Some(ceil)
    };
    let mut v = list;
    for axis in 0..2 {
        let cross = 1 - axis;
        v.sort_by(|a, b| {
            a.r[cross]
                .total_cmp(&b.r[cross])
                .then(a.r[axis].total_cmp(&b.r[axis]))
        });
        let mut next: Vec<Patch> = vec![];
        for q in v {
            if let Some(p) = next.last_mut() {
                let limit = if p.cut || q.cut { 0.01 } else { 0.51 };
                let deep = [p.deep[0].min(q.deep[0]), p.deep[1].max(q.deep[1])];
                let near = |a: f64, b: f64| (a - b).abs() < limit;
                let ceil = p.ceil.min(q.ceil);
                let alike = p.k == q.k
                    && p.d.max(q.d) + lift <= ceil - FLUSH
                    && p.bin == q.bin
                    && (p.d - q.d).abs() < 0.05
                    && deep[1] - deep[0] < 0.08
                    && (p.n < 0.) == (q.n < 0.)
                    && near(p.r[cross], q.r[cross])
                    && near(p.r[cross + 2], q.r[cross + 2])
                    && near(p.r[axis + 2], q.r[axis])
                    && (0..3).all(|i| (p.rgb[i] - q.rgb[i]).abs() < tol)
                    && (0..3).all(|i| {
                        p.span[1][i].max(q.span[1][i]) - p.span[0][i].min(q.span[0][i]) < 2. * tol
                    });
                if let Some(new) = alike.then(|| over(p, &q, axis)).flatten() {
                    for i in 0..3 {
                        p.span[0][i] = p.span[0][i].min(q.span[0][i]);
                        p.span[1][i] = p.span[1][i].max(q.span[1][i]);
                    }
                    let n = p.n + q.n;
                    p.rgb = [0, 1, 2].map(|i| (p.rgb[i] * p.n + q.rgb[i] * q.n) / n);
                    // The outer one of the two: never behind what either covers.
                    p.d = p.d.max(q.d);
                    p.deep = deep;
                    p.ceil = ceil.min(new);
                    p.n = n;
                    p.cut |= q.cut;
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

/// False when the group is too slim to be a wall; the caller keeps its faces.
fn wall(
    set: Set,
    halves: &[u32],
    group: &[Wall],
    shell: &[(Face, u32)],
    pl: Plane,
    cfg: &Config,
    out: &mut Far,
) -> bool {
    let (faces, table) = (set.faces, set.info);
    let own = halves.len();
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
        return false;
    }
    out.stats.walls += 1;
    let s = cfg.sample as f64;
    let dim = [0, 1].map(|i| ((hi[i] - lo[i]) / s).ceil().max(1.) as usize);
    let len = dim[0] * dim[1];
    let mut g = Grid {
        own,
        w: dim[0],
        h: dim[1],
        id: vec![EMPTY; len],
        d: vec![0.; len],
        behind: vec![f32::NEG_INFINITY; len],
        under: vec![NONE; len],
    };
    for w in group {
        g.draw(&faces[w.face as usize], w.face, &pl, lo, s);
    }
    let beside: Vec<&(Face, u32)> = shell
        .iter()
        .filter(|(f, _)| {
            let [a, b] = span(&flat(f, &pl), 0);
            b > lo[0] && a < hi[0]
        })
        .collect();
    for (f, _) in &beside {
        g.draw(f, SHELL, &pl, lo, s);
    }
    // Whatever is hidden here is left out below, so the face in front must stay.
    let mine: Vec<&Face> = group
        .iter()
        .filter(|w| (w.face as usize) < own)
        .map(|w| &faces[w.face as usize])
        .collect();
    hiders(&mine, &beside, true, &pl, &mut out.relies);
    let glassy = |id: u32| id < SHELL && table[id as usize].class == Class::Glass;
    let (mut col, mut row) = (vec![0f32; g.w], vec![0f32; g.h]);
    // Runs along a line of samples first: far fewer entries to sort.
    let mut seen: Vec<(u32, usize)> = vec![];
    let mut shown = 0usize;
    // Also a neighbour's, or two tiles would treat one wall differently.
    let mut curved = false;
    for y in 0..g.h {
        for x in 0..g.w {
            let id = g.id[y * g.w + x];
            if id >= SHELL {
                continue;
            }
            curved |= table[id as usize].bent;
            if glassy(id) {
                col[x] += 1. / g.h as f32;
                row[y] += 1. / g.w as f32;
            }
            if (id as usize) < own {
                shown += 1;
                match seen.last_mut() {
                    Some(e) if e.0 == id => e.1 += 1,
                    _ => seen.push((id, 1)),
                }
            }
        }
    }
    // Curved faces that no sample shows may still be seen between the samples.
    // There are none in the survey, so this costs nothing there.
    let mut thin: Vec<u32> = group.iter().map(|w| w.face).collect();
    thin.retain(|&id| table[id as usize].bent);
    if !thin.is_empty() {
        let shown: std::collections::HashSet<u32> = g.id.iter().copied().collect();
        let others = || {
            group
                .iter()
                .map(|w| &faces[w.face as usize])
                .chain(shell.iter().map(|s| &s.0))
        };
        thin.retain(|id| {
            let f = &faces[*id as usize];
            let seen = !shown.contains(id) && peeks(f, others(), &pl);
            seen
        });
        curved |= !thin.is_empty();
        thin.retain(|&id| (id as usize) < own);
    }
    let cell_area = s * s;
    seen.sort_unstable();
    let mut front: Vec<(u32, usize)> = seen
        .chunk_by(|a, b| a.0 == b.0)
        .map(|r| (r[0].0, r.iter().map(|e| e.1).sum()))
        .collect();
    let count = |f: &[(u32, usize)], test: &dyn Fn(u32) -> bool| {
        f.iter().filter(|e| test(e.0)).map(|e| e.1).sum::<usize>() as f64 * cell_area
    };
    let lit = |id: u32| glassy(id) && warm(table[id as usize].bin);
    out.stats.glass_src += count(&front, &glassy);
    out.stats.lit_src += count(&front, &lit);
    out.stats.cover_src += count(&front, &|_| true);
    if front.is_empty() && thin.is_empty() {
        // Entirely behind the permanent shell, or a neighbour's part.
        return true;
    }
    front.extend(thin.iter().map(|&id| (id, 0)));
    let all = front.clone();
    // Verbatim choice: all glass, then the largest faces until enough of the
    // wall is covered. A fixed size limit would empty a finely tiled wall.
    // Quads stay whole, so the order goes by both halves together.
    let quad = |id: u32| id.min(halves[id as usize]);
    let mut size = std::collections::HashMap::<u32, usize>::new();
    for &(id, n) in &front {
        *size.entry(quad(id)).or_default() += n;
    }
    front.sort_by_key(|&(id, _)| {
        (
            !glassy(id),
            std::cmp::Reverse(size[&quad(id)]),
            quad(id),
            id,
        )
    });
    let goal = shown as f64 * cfg.cover as f64;
    let mut sum = 0;
    let need = front
        .iter()
        .position(|&(_, n)| {
            sum += n;
            sum as f64 >= goal
        })
        .map_or(front.len(), |i| i + 1);
    let glasses = front.iter().filter(|e| glassy(e.0)).count();
    let last = quad(front[need.max(glasses) - 1].0);
    let mut keep = need.max(glasses);
    while keep < front.len() && quad(front[keep].0) == last {
        keep += 1;
    }
    front.truncate(keep);
    let paired = |mut list: Vec<(u32, usize)>| {
        let there: std::collections::HashSet<u32> = list.iter().map(|e| e.0).collect();
        list.extend(
            there
                .iter()
                .map(|&id| halves[id as usize])
                .filter(|h| !there.contains(h))
                .map(|h| (h, 0)),
        );
        list.sort_unstable();
        list
    };
    let front = paired(front);
    // Everything visible, for a wall that must stay whole: one kept for its
    // curves or because no rectangle can stand for a part of it.
    let whole = paired(all);
    let keep = |list: &[(u32, usize)], out: &mut Far| {
        out.stats.kept_walls += 1;
        out.stats.cover_out += count(list, &|_| true);
        out.stats.glass_out += count(list, &glassy);
        out.stats.lit_out += count(list, &lit);
        out.kept.extend(list.iter().map(|e| e.0));
    };
    // The rest of such a wall gives way to the permanent one behind it, which
    // must then stay as it does behind window trim (AN13).
    let most = |out: &mut Far| {
        keep(&front, out);
        let gone = whole.iter().map(|e| e.0);
        let gone = gone.filter(|&id| front.binary_search_by_key(&id, |e| e.0).is_err());
        let gone: Vec<&Face> = gone.map(|id| &faces[id as usize]).collect();
        hiders(&gone, &beside, false, &pl, &mut out.relies);
    };
    if curved {
        out.stats.curved += 1;
        keep(&whole, out);
        return true;
    }
    let lids = |panes: &[Patch]| -> Vec<(Rect, f32)> {
        panes.iter().map(|p| (p.r, p.d + cfg.lift)).collect()
    };
    let steps = [0, 1].map(|i| (cfg.min_cell[i] as f64 / s).round().max(1.) as usize);
    let (us, vs) = (cuts(&col, steps[0]), cuts(&row, steps[1]));
    let (mut backs, mut panes) = (vec![], vec![]);
    let (mut paved, mut trimmed) = (0usize, 0usize);
    // join() never merges two materials, so their number is a lower bound.
    let room = (front.len() as f32 * cfg.gain) as usize;
    let mut kinds: Vec<(f32, u8, bool)> = vec![];
    let mut known = [0; 2];
    for v in vs.windows(2) {
        for u in us.windows(2) {
            let root = [u[0], v[0], u[1], v[1]];
            let mut stack = vec![root];
            let from = [backs.len(), panes.len()];
            while let Some(c) = stack.pop() {
                let Some((area, trim)) = cell(
                    set, own, &g, root, c, cfg, &mut stack, &mut backs, &mut panes,
                ) else {
                    // The face in the way is among the smallest: keep them all.
                    out.stats.blocked += 1;
                    keep(&whole, out);
                    return true;
                };
                paved += area;
                if let Some(trim) = trim {
                    trimmed += trim;
                    // Here the wall itself shows between the panes, also where
                    // trim was: all of it, seen by a sample or not.
                    let [a, b] = [0, 1].map(|i| [c[i], c[i + 2]].map(|v| lo[i] + v as f64 * s));
                    let over = |f: &Face| {
                        let t = flat(f, &pl);
                        let [u, v] = [span(&t, 0), span(&t, 1)];
                        u[1] > a[0] && u[0] < a[1] && v[1] > b[0] && v[0] < b[1]
                    };
                    let wall = beside.iter().filter(|(f, i)| *i != NONE && over(f));
                    out.relies.extend(wall.map(|s| s.1));
                }
            }
            // The parts of one cell first, so that `Cells` shows whole cells
            // and only what is joined between them is missing from it.
            let part = backs.split_off(from[0]);
            let over = lids(&panes[from[1]..]);
            backs.extend(join(part, cfg.colour_tol as f64, 0., &g, table, &over));
            let part = join(panes.split_off(from[1]), 0.02, cfg.lift, &g, table, &[]);
            panes.extend(part);
            if room < 16 {
                for (list, known) in [&backs, &panes].into_iter().zip(&mut known) {
                    for q in &list[*known..] {
                        let kind = (q.k, q.bin, q.n < 0.);
                        if !kinds.contains(&kind) {
                            kinds.push(kind);
                        }
                    }
                    *known = list.len();
                }
                if kinds.len() * 2 > room {
                    most(out);
                    return true;
                }
            }
        }
    }
    let cells = (cfg.form == Form::Cells).then(|| (backs.clone(), panes.clone()));
    let over = lids(&panes);
    let backs = join(backs, cfg.colour_tol as f64, 0., &g, table, &over);
    let panes = join(panes, 0.02, cfg.lift, &g, table, &[]);
    let made = backs.len() + panes.len();
    if made * 2 > room {
        most(out);
        return true;
    }
    if cfg.form == Form::Source || made == 0 {
        keep(&whole, out);
        return true;
    }
    let (backs, panes) = cells.unwrap_or((backs, panes));
    // What is really drawn, after fitting, dividing and joining.
    for (list, lift) in [(&backs, 0.), (&panes, cfg.lift)] {
        for p in list {
            let r = [0, 1, 2, 3].map(|i| (p.r[i].round() as usize).min(dim[i % 2]));
            for y in r[1]..r[3] {
                for i in y * g.w + r[0]..y * g.w + r[2] {
                    let mine = (g.id[i] as usize) < own && glassy(g.id[i]) == (lift > 0.);
                    let hid = mine && g.behind[i] > p.d + lift;
                    out.stats.buried += f64::from(hid) * cell_area;
                    let off = mine && (p.d - g.d[i]).abs() > cfg.step;
                    out.stats.moved += f64::from(off) * cell_area;
                }
            }
        }
    }
    out.stood.extend(whole.iter().map(|e| e.0));
    // Measured, not decided: what is seen of the result past the permanent
    // wall. Cell by cell, or a pane too many here would make up for one that is
    // missing there.
    let of = |at: &[usize], n: usize| {
        let mut to = vec![0; n];
        at.windows(2)
            .enumerate()
            .for_each(|(i, c)| to[c[0]..c[1]].fill(i));
        to
    };
    let (cols, rows) = (of(&us, g.w), of(&vs, g.h));
    let place = |i: usize| rows[i / g.w] * us.len() + cols[i % g.w];
    let mut want = vec![[0f64; 2]; us.len() * vs.len()];
    let (mut have, mut over) = (want.clone(), vec![0f64; len]);
    for (i, &id) in g.id.iter().enumerate() {
        let mine = (id as usize) < own && glassy(id);
        want[place(i)][0] += f64::from(mine);
        want[place(i)][1] += f64::from(mine && lit(id));
    }
    for (list, lift) in [(&backs, 0.), (&panes, cfg.lift)] {
        for p in list {
            for (i, part) in parts(p.r, dim) {
                if g.id[i] == SHELL && p.d + lift > g.d[i] && (g.under[i] as usize) < own {
                    over[i] = over[i].max(part);
                }
                if lift > 0. && (g.id[i] != SHELL || p.d + lift > g.d[i]) {
                    have[place(i)][0] += part;
                    have[place(i)][1] += part * f64::from(warm(p.bin));
                }
            }
        }
    }
    out.stats.pierced += over.iter().sum::<f64>() * cell_area;
    for p in &panes {
        for q in backs.iter().filter(|q| q.d > p.d + cfg.lift) {
            let meet = |a: usize| (p.r[a + 2].min(q.r[a + 2]) - p.r[a].max(q.r[a])).max(0.);
            out.stats.sunk += meet(0) * meet(1) * cell_area;
        }
    }
    let gone = |a: usize| {
        let cells = want.iter().zip(&have);
        cells.map(|(w, h)| (w[a] - h[a]).max(0.)).sum::<f64>()
    };
    out.stats.veiled += gone(0) * cell_area;
    out.stats.veiled_lit += gone(1) * cell_area;
    let have = [0, 1].map(|a| have.iter().map(|h| h[a]).sum::<f64>());
    // Only what shows counts as glass given back.
    out.stats.glass_out += have[0] * cell_area;
    out.stats.lit_out += have[1] * cell_area;
    out.stats.paved += paved as f64 * cell_area;
    out.stats.trimmed += trimmed as f64 * cell_area;
    let area = |r: &Rect| (r[2] - r[0]) * (r[3] - r[1]) * cell_area;
    let alone = panes.iter().filter(|p| p.n < 0.);
    // Glass always lies over a backing, except in all-glass cells.
    out.stats.cover_out +=
        backs.iter().map(|p| area(&p.r)).sum::<f64>() + alone.map(|p| area(&p.r)).sum::<f64>();
    for (list, lift) in [(backs, 0.), (panes, cfg.lift as f64)] {
        for q in list {
            let [a, b, c, e] = q.r;
            let at = |x: f64, y: f64| {
                pl.at(
                    (lo[0] + x * s).min(hi[0]),
                    (lo[1] + y * s).min(hi[1]),
                    q.d as f64 + lift,
                )
            };
            out.quads.push(Quad {
                p: [at(a, b), at(c, b), at(c, e), at(a, e)],
                rgb: q.rgb.map(|v| v as f32),
                k: q.k,
            });
        }
    }
    true
}

/// The samples of a grid under a rectangle, each with the part it covers.
fn parts(r: Rect, dim: [usize; 2]) -> impl Iterator<Item = (usize, f64)> {
    let span = |a: usize| {
        (
            r[a].max(0.) as usize,
            (r[a + 2].ceil() as usize).min(dim[a]),
        )
    };
    let part = move |a: usize, i: usize| (r[a + 2].min(i as f64 + 1.) - r[a].max(i as f64)).max(0.);
    let ((x0, x1), (y0, y1)) = (span(0), span(1));
    (y0..y1).flat_map(move |y| (x0..x1).map(move |x| (y * dim[0] + x, part(0, x) * part(1, y))))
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
        if lo < hi {
            (sum[i] / n as f64).clamp(lo, hi)
        } else {
            (r[i] + r[i + 2]) * 0.5
        }
    });
    [
        m[0] - half[0],
        m[1] - half[1],
        m[0] + half[0],
        m[1] + half[1],
    ]
}
#[derive(Clone, Copy, Default)]
struct Tint {
    bin: u8,
    n: usize,
    rgb: [f64; 3],
    at: [f64; 2],
    k: f32,
    best: usize,
}
/// Divide one pane between glass groups that the shader treats differently:
/// each keeps its own tint, material, area and side of the pane.
fn divide(r: Rect, mut t: Vec<Tint>, d: [f32; 2], bare: bool, panes: &mut Vec<Patch>) {
    let all: usize = t.iter().map(|t| t.n).sum();
    // Slivers join the largest group that emits light like them. Lit rooms may
    // neither vanish nor spread, so without such a group they stay as they are.
    let list = t.clone();
    let host = |s: &Tint| {
        if s.n * 20 >= all {
            return None;
        }
        let same = list
            .iter()
            .filter(|o| light(o.bin) == light(s.bin))
            .filter(|o| (o.n, o.bin) > (s.n, s.bin));
        same.max_by_key(|o| (o.n, o.bin)).map(|o| o.bin)
    };
    let (small, mut rest): (Vec<Tint>, Vec<Tint>) = t.drain(..).partition(|t| host(t).is_some());
    for o in &mut rest {
        // Colour stays that of the host's own samples.
        let grown = o.n
            + small
                .iter()
                .filter(|s| host(s) == Some(o.bin))
                .map(|t| t.n)
                .sum::<usize>();
        o.rgb = o.rgb.map(|v| v * grown as f64 / o.n as f64);
        o.n = grown;
    }
    let axis = usize::from(r[3] - r[1] > r[2] - r[0]);
    rest.sort_by(|a, b| (a.at[axis] / a.n as f64).total_cmp(&(b.at[axis] / b.n as f64)));
    let mut from = r[axis];
    let cut = rest.len() > 1;
    for t in rest {
        let mut q = r;
        q[axis] = from;
        from += (r[axis + 2] - r[axis]) * t.n as f64 / all as f64;
        q[axis + 2] = from;
        let n = t.n as f64;
        // Negative weight marks glass without a backing; join() keeps the
        // two kinds apart, so its ratios stay valid.
        let rgb = t.rgb.map(|v| v / n);
        panes.push(Patch {
            r: q,
            rgb,
            n: if bare { -n } else { n },
            k: t.k,
            d: d[0],
            deep: [d[0]; 2],
            ceil: d[1],
            bin: t.bin,
            span: [rgb; 2],
            cut,
        });
    }
}

/// The cut along an edge of `part` that frees the largest piece of `b`: axis
/// and place in it. None: the part fills it.
fn along(part: [usize; 4], b: [usize; 4]) -> Option<(usize, usize)> {
    let size = [b[2] - b[0], b[3] - b[1]];
    let cuts = (0..4).map(|i| {
        let (axis, at) = (i % 2, part[i] - b[i % 2]);
        let free = if i < 2 { at } else { size[axis] - at };
        (free * size[1 - axis], std::cmp::Reverse((axis, at)))
    });
    let (free, std::cmp::Reverse(cut)) = cuts.max()?;
    (free > 0).then_some(cut)
}

/// One group. Returns own samples left unrepresented, wall samples covered and
/// trim that gave way. Only samples of `..own` faces are ever emitted. None: the
/// permanent wall would cover part of it, however it is divided.
#[allow(clippy::too_many_arguments)]
fn cell(
    set: Set,
    own: usize,
    g: &Grid,
    root: [usize; 4],
    c: [usize; 4],
    cfg: &Config,
    stack: &mut Vec<[usize; 4]>,
    backs: &mut Vec<Patch>,
    panes: &mut Vec<Patch>,
) -> Option<(usize, Option<usize>)> {
    let (faces, table) = (set.faces, set.info);
    let mut b = [usize::MAX, usize::MAX, 0, 0];
    let mut n = 0usize;
    for y in c[1]..c[3] {
        for x in c[0]..c[2] {
            let id = g.id[y * g.w + x];
            if (id as usize) < own {
                n += 1;
                b = [b[0].min(x), b[1].min(y), b[2].max(x + 1), b[3].max(y + 1)];
            }
        }
    }
    if n == 0 {
        return Some((0, None));
    }
    let size = [b[2] - b[0], b[3] - b[1]];
    let mut air = [vec![0f32; size[0]], vec![0f32; size[1]]];
    for y in b[1]..b[3] {
        for (x, id) in g.id[y * g.w + b[0]..y * g.w + b[2]].iter().enumerate() {
            if *id == EMPTY {
                air[0][x] += 1. / size[1] as f32;
                air[1][y - b[1]] += 1. / size[0] as f32;
            }
        }
    }
    // Samples of this tile's own faces inside the outline.
    let samples = || {
        (b[1]..b[3])
            .flat_map(|y| y * g.w + b[0]..y * g.w + b[2])
            .filter(|&i| (g.id[i] as usize) < own)
    };
    let mut split = |axis: usize, at: usize| {
        let (mut p, mut q) = (b, b);
        p[axis + 2] = b[axis] + at;
        q[axis] = b[axis] + at;
        stack.extend([p, q]);
        Some((0, None))
    };
    // 1. A passage, slot or notch: cut in its middle. Each side then finds its
    // own outline. Two lines hold a gap that is narrower than a sample.
    for (axis, air) in air.iter().enumerate() {
        let last = air.len();
        if last >= 4 {
            let gap = |i: usize| air[i] + air[i + 1];
            let i = (1..last - 2)
                .max_by(|&i, &j| gap(i).total_cmp(&gap(j)).then(j.cmp(&i)))
                .unwrap();
            if gap(i) >= cfg.slot {
                return split(axis, i + 1);
            }
        }
    }
    // Opaque depth per column and row: sum, count.
    let mut deep = [vec![[0f64; 2]; size[0]], vec![[0f64; 2]; size[1]]];
    // The same with the glass.
    let mut skin = deep.clone();
    let mut depths = Vec::with_capacity(size[0] * size[1]);
    let mut own_depths = Vec::with_capacity(size[0] * size[1]);
    let (mut ng, mut other, mut shell) = (0usize, 0usize, 0usize);
    let mut finished = false;
    let mut opaque = [0f64; 4];
    let mut by_k: Vec<(f32, usize)> = vec![];
    let mut glass_col = vec![0usize; size[0]];
    for y in b[1]..b[3] {
        for x in b[0]..b[2] {
            let i = y * g.w + x;
            let id = g.id[i];
            let q = [x - b[0], y - b[1]];
            if id == EMPTY {
                continue;
            }
            if id == SHELL {
                shell += 1;
                continue;
            }
            if id as usize >= own {
                other += 1;
                continue;
            }
            let f = &faces[id as usize];
            own_depths.push(g.d[i]);
            let what = &table[id as usize];
            finished |= what.finish;
            for a in 0..2 {
                skin[a][q[a]][0] += g.d[i] as f64;
                skin[a][q[a]][1] += 1.;
            }
            if what.class == Class::Glass {
                ng += 1;
                glass_col[q[0]] += 1;
                continue;
            }
            depths.push(g.d[i]);
            for a in 0..2 {
                deep[a][q[a]][0] += g.d[i] as f64;
                deep[a][q[a]][1] += 1.;
            }
            for i in 0..3 {
                opaque[i] += f.rgb[i] as f64 * what.gain;
            }
            opaque[3] += 1.;
            // Metal keeps its tag only where the wall is mostly metal.
            let k = if what.metal { 33. } else { what.k };
            match by_k.iter_mut().find(|e| e.0 == k) {
                Some(e) => e.1 += 1,
                None => by_k.push((k, 1)),
            }
        }
    }
    let area = size[0] * size[1];
    // 2. A step of the wall: a single depth would sink one side into the
    // building or pull it off the corner.
    // Opaque samples first; then all of them, or a bay of pure glass would pull
    // the wall next to it out to its own depth.
    for (deep, axis) in [(&deep, 0), (&deep, 1), (&skin, 0), (&skin, 1)] {
        let list = &deep[axis];
        let all = list
            .iter()
            .fold([0f64; 2], |a, v| [a[0] + v[0], a[1] + v[1]]);
        let mut left = [0f64; 2];
        let mut best = (0f64, 0, 0f64);
        for (i, v) in list.iter().enumerate().take(list.len() - 1) {
            left = [left[0] + v[0], left[1] + v[1]];
            let right = [all[0] - left[0], all[1] - left[1]];
            if left[1] < 25. || right[1] < 25. {
                continue;
            }
            let jump = left[0] / left[1] - right[0] / right[1];
            let gain = jump * jump * left[1] * right[1];
            if gain > best.0 {
                best = (gain, i + 1, jump.abs());
            }
        }
        if best.2 >= cfg.step as f64 {
            return split(axis, best.1);
        }
    }
    // Glass without its own frame here: the frame depth of the group, also
    // across a tile border, then its own.
    for (c, frames) in [(c, true), (root, true), (c, false)] {
        if !depths.is_empty() {
            break;
        }
        for y in c[1]..c[3] {
            for i in y * g.w + c[0]..y * g.w + c[2] {
                let id = g.id[i];
                if id < SHELL
                    && if frames {
                        table[id as usize].class == Class::Opaque
                    } else {
                        (id as usize) < own
                    }
                {
                    depths.push(g.d[i]);
                }
            }
        }
    }
    let mid = depths.len() / 2;
    let mut median = *depths.select_nth_unstable_by(mid, f32::total_cmp).1;
    if n == ng {
        // Panes stand in a frame up to `step` deep. Farther off, the frame is
        // another wall's and the glass has its own place.
        let mid = own_depths.len() / 2;
        let glass = *own_depths.select_nth_unstable_by(mid, f32::total_cmp).1;
        // Likewise where the permanent wall stands between the two.
        if (glass - median).abs() > cfg.step
            || samples().any(|i| g.behind[i] + 0.04 > median + cfg.clear)
        {
            median = glass;
        }
    }
    // The source stood in front of the permanent wall here. So must this, at
    // every sample. Move out a little for that; whatever needs more gets a
    // group of its own, or it would take the whole cell with it.
    let mut depth = median;
    for i in samples() {
        let need = g.behind[i] + 0.04;
        if need <= median + cfg.clear {
            depth = depth.max(need);
        }
    }
    let covered = |i: usize, depth: f32| {
        let glass = table[g.id[i] as usize].class == Class::Glass;
        g.behind[i] > depth + if glass { cfg.lift } else { 0. }
    };
    let mut gone = [usize::MAX, usize::MAX, 0, 0];
    for i in samples().filter(|&i| covered(i, depth)) {
        let (x, y) = (i % g.w, i / g.w);
        gone = [
            gone[0].min(x),
            gone[1].min(y),
            gone[2].max(x + 1),
            gone[3].max(y + 1),
        ];
    }
    if gone[2] > 0 {
        if let Some((axis, at)) = along(gone, b) {
            return split(axis, at);
        }
        let axis = usize::from(size[1] > size[0]);
        if size[axis] >= 4 {
            return split(axis, size[axis] / 2);
        }
        // Under 0.8 m: one depth for all of it, unless that is a step away.
        depth = samples().fold(depth, |d, i| d.max(g.behind[i] + 0.04));
        if depth - median > cfg.step {
            return None;
        }
    }
    // A visible permanent wall behind is covered, and one in front goes on
    // hiding what it hid. Only a coincident surface would flicker.
    let front = |i: usize| g.id[i] == SHELL && g.d[i] - depth >= cfg.lift + FLUSH;
    let (mut touching, mut hidden, mut ceil) = (false, 0, f32::INFINITY);
    for y in b[1]..b[3] {
        for i in y * g.w + b[0]..y * g.w + b[2] {
            if front(i) {
                hidden += 1;
                ceil = ceil.min(g.d[i]);
            } else {
                touching |= g.id[i] == SHELL && g.d[i] - depth > -FLUSH;
            }
        }
    }
    // From here on only the wall that shows behind this one.
    shell -= hidden;
    let wall_seen = (c[1]..c[3])
        .flat_map(|y| y * g.w + c[0]..y * g.w + c[2])
        .filter(|&i| g.id[i] == SHELL && !front(i))
        .count();
    let void = area - n - shell - other - hidden;
    let holes = void as f32 > cfg.void[0] * area as f32
        || void as f32 * cfg.sample * cfg.sample > cfg.void[1];
    // 3. Punched windows in a wall that is still there. Counted over the whole
    // cell: the wall has to be visible, not merely assumed behind the sash.
    let open = ((c[2] - c[0]) * (c[3] - c[1])) as f32;
    let trim = n - ng;
    let bare = ng > 0
        && !finished
        && !touching
        && other == 0
        && !holes
        && (trim as f32) < cfg.trim * open
        && (n + wall_seen) as f32 >= 0.85 * open
        && wall_seen as f32 >= 0.3 * open;
    // Outline: move each side in by the air in its own line of samples.
    let mut r = b.map(|v| v as f64);
    for a in 0..2 {
        let (first, last) = (air[a][0] as f64, air[a][size[a] - 1] as f64);
        if size[a] > 1 {
            r[a] += first;
            r[a + 2] -= last;
        } else {
            r[a] += first * 0.5;
            r[a + 2] -= first * 0.5;
        }
    }
    if !bare && (touching || n < shell / 2 || holes || other * 50 > area) {
        // Follow steps, gables and gaps instead of paving across them. Beside
        // a flush permanent wall or another tile's part, down to the sample:
        // nothing else can stand here, and what shows must not be lost.
        let axis = usize::from(size[1] > size[0]);
        if size[axis] as f32 * cfg.sample > 1.0 || touching || other > 0 || n * 4 < area {
            return split(axis, size[axis] / 2);
        }
        // Too small to divide: same place, exact area.
        let shrink = ((n + shell + hidden) as f64 / ((r[2] - r[0]) * (r[3] - r[1])))
            .sqrt()
            .min(1.);
        for a in 0..2 {
            let (m, h) = ((r[a] + r[a + 2]) * 0.5, (r[a + 2] - r[a]) * 0.5 * shrink);
            r[a] = m - h;
            r[a + 2] = m + h;
        }
    }
    let share = ng as f64 / (n + shell) as f64;
    let full = !bare && share >= 0.96;
    // Frameless glass with the wall between it has nothing to back it with.
    let bare = bare || (!full && opaque[3] == 0.);
    let mut back = None;
    if !bare && !full {
        by_k.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.total_cmp(&b.0)));
        let metal = by_k.iter().find(|e| e.0 == 33.).map_or(0, |e| e.1);
        let k = if metal as f64 >= opaque[3] * 2. / 3. {
            33.
        } else {
            by_k.iter().find(|e| e.0 != 33.).map_or(0., |e| e.0)
        };
        let rgb = [0, 1, 2].map(|i| opaque[i] / opaque[3]);
        back = Some(Patch {
            r,
            rgb,
            n: opaque[3],
            k,
            d: depth,
            deep: [depth; 2],
            ceil,
            bin: 255,
            span: [rgb; 2],
            cut: false,
        });
    }
    let mut glass = vec![];
    if ng > 0 && (bare || share > 0.02) {
        // Panes on both sides of a broad pier stay two panes.
        let gap = (cfg.pier / cfg.sample) as usize;
        let glazed: Vec<usize> = (0..size[0])
            .filter(|&x| glass_col[x] * 50 > size[1])
            .collect();
        let mut edges = vec![b[0]];
        edges.extend(
            glazed
                .windows(2)
                .filter(|w| w[1] - w[0] > gap && !full)
                .map(|w| b[0] + (w[0] + w[1]) / 2),
        );
        edges.push(b[2]);
        for e in edges.windows(2) {
            let mut tints: Vec<Tint> = vec![];
            let mut ks: Vec<(u8, f32, usize)> = vec![];
            let (mut sum, mut m, mut rows) = ([0f64; 2], 0usize, 0usize);
            for y in b[1]..b[3] {
                let before = m;
                for x in e[0]..e[1] {
                    let i = y * g.w + x;
                    // The pane goes on behind what stands in front of it, or
                    // its visible parts would meet in the middle, out of sight.
                    let shown = !front(i);
                    let id = if shown { g.id[i] } else { g.under[i] };
                    if id as usize >= own || table[id as usize].class != Class::Glass {
                        continue;
                    }
                    let f = &faces[id as usize];
                    let at = [x as f64 + 0.5, y as f64 + 0.5];
                    m += 1;
                    sum = [sum[0] + at[0], sum[1] + at[1]];
                    if !shown {
                        continue;
                    }
                    let bin = table[id as usize].bin;
                    let i = tints.iter().position(|t| t.bin == bin).unwrap_or_else(|| {
                        tints.push(Tint {
                            bin,
                            ..Default::default()
                        });
                        tints.len() - 1
                    });
                    let t = &mut tints[i];
                    t.n += 1;
                    t.rgb = [0, 1, 2].map(|i| t.rgb[i] + f.rgb[i] as f64);
                    t.at = [t.at[0] + at[0], t.at[1] + at[1]];
                    match ks.iter_mut().find(|e| e.0 == bin && e.1 == f.k) {
                        Some(e) => e.2 += 1,
                        None => ks.push((bin, f.k, 1)),
                    }
                }
                rows += (m > before) as usize;
            }
            if tints.is_empty() {
                continue;
            }
            for (bin, k, n) in ks {
                let t = tints.iter_mut().find(|t| t.bin == bin).unwrap();
                if n > t.best {
                    (t.best, t.k) = (n, k);
                }
            }
            let mut room = r;
            if edges.len() > 2 {
                room[0] = r[0].max(e[0] as f64);
                room[2] = r[2].min(e[1] as f64);
            }
            let fits = (m as f64).min((room[2] - room[0]) * (room[3] - room[1]));
            let pane = if full {
                r
            } else {
                fit(sum, m, rows, fits, room)
            };
            divide(pane, tints, [depth, ceil], bare || full, &mut glass);
        }
    }
    // 4. What stood out of the permanent wall may not slip behind it, nor cover
    // it where it hid this very surface, and no pane may take the place of one
    // that emits another light. Then the edge of that wall divides the group.
    let mut edge = [usize::MAX, usize::MAX, 0, 0];
    let mut pierced = false;
    let hid = |i: usize| g.id[i] == SHELL && (g.under[i] as usize) < own;
    // By tint: glass seen in the source, seen in the panes, behind the wall in
    // the source, behind it in the panes. In samples.
    let mut sums: Vec<(u8, [f64; 4])> = vec![];
    let mut add = |bin: u8, what: usize, part: f64| {
        let i = sums.iter().position(|e| e.0 == bin).unwrap_or_else(|| {
            sums.push((bin, [0.; 4]));
            sums.len() - 1
        });
        sums[i].1[what] += part;
    };
    let mut mark = |i: usize| {
        let (x, y) = (i % g.w, i / g.w);
        edge = [
            edge[0].min(x),
            edge[1].min(y),
            edge[2].max(x + 1),
            edge[3].max(y + 1),
        ];
    };
    if hidden > 0 {
        for i in (b[1]..b[3]).flat_map(|y| y * g.w + b[0]..y * g.w + b[2]) {
            let behind = front(i);
            let id = if behind { g.under[i] } else { g.id[i] };
            if (id as usize) < own && table[id as usize].class == Class::Glass {
                add(table[id as usize].bin, 2 * usize::from(behind), 1.);
                if behind {
                    mark(i);
                }
            }
        }
    }
    for q in glass.iter().chain(&back) {
        for (i, part) in parts(q.r, [g.w, g.h]) {
            if q.bin != 255 && hidden > 0 {
                add(q.bin, 1 + 2 * usize::from(front(i)), part);
            }
            if front(i) && q.bin != 255 {
                mark(i);
            } else if !front(i) && hid(i) && part >= 0.5 {
                pierced = true;
                mark(i);
            }
        }
    }
    // More went behind than was there, too little is seen because of what is
    // there, or too much because it came out.
    let differs = |[want, have, before, after]: [f64; 4], by: f64| {
        after - before > by || (want - have).min(after) > by || (have - want).min(before) > by
    };
    // Exact for what emits another light. Within it a tint may give way to its
    // like where divide() lets a sliver do so, no more (AN13).
    let slivers = sums.iter().map(|e| e.1[0] + e.1[2]).sum::<f64>() / 20.;
    let moved = sums.iter().any(|&(bin, own)| {
        let like = sums.iter().filter(|e| light(e.0) == light(bin));
        let all = like.fold([0.; 4], |a, e| [0, 1, 2, 3].map(|i| a[i] + e.1[i]));
        differs(all, 0.5) || differs(own, 0.5 + slivers)
    });
    if pierced || moved {
        if let Some((axis, at)) = along(edge, b) {
            return split(axis, at);
        }
        let axis = usize::from(size[1] > size[0]);
        if size[axis] > 1 {
            return split(axis, size[axis] / 2);
        }
    }
    backs.extend(back);
    panes.append(&mut glass);
    Some(if bare { (0, Some(trim)) } else { (shell, None) })
}

#[cfg(test)]
#[path = "a6r11_tests.rs"]
mod tests;

#[path = "a6r12_cross.rs"]
pub(crate) mod cross12;
