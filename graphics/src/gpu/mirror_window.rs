//! SKY259_B02W. Whole city pages that no visible sea pixel can look up are not
//! drawn into the planar mirror. Off unless the variable is set at start.
//!
//! Needs no depth, visibility list or cull result of the main view. From the
//! reflected camera it derives the finite window of sea on screen, cuts that into
//! 65 x 64 patches, and asks which patches can sample the image of a page's box.
//! `sea_fs` is the only reader of the mirror. Only submission changes.
//!
//!   SKY259_B02W=1         whole pages
//!   SKY259_B02W=tiles     whole pages, then single tiles of the pages kept
//!   SKY259_B02W=audit     decide and count both, draw everything
//!   SKY259_B02W=empty     null control: all sea counts as open. Same path and cost,
//!                         nothing on screen may be left out
//!   SKY259_B02W=wrong-one also drop the first readable page (must be seen)
//!   SKY259_B02W=wrong-all also drop every readable page (must be seen)
//!   SKY259_B02W_LOG=1     one line per mirror frame, with the time spent deciding
use super::{Mesh, Tile, TimeOfDay};
use crate::world::{NODES, SPAN};
use glam::{Mat4, Vec2, Vec3};
use std::{cell::Cell, sync::OnceLock};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Pages,
    Tiles,
    Audit,
    Empty,
    WrongOne,
    WrongAll,
}
/// Read once per process. Geometry and renderer must agree on it.
fn mode() -> Option<Mode> {
    static MODE: OnceLock<Option<Mode>> = OnceLock::new();
    *MODE.get_or_init(|| {
        let v = std::env::var_os("SKY259_B02W")?;
        Some(match v.to_str() {
            Some("off"|"0") => return None,
            Some("tiles") => Mode::Tiles,
            Some("audit") => Mode::Audit,
            Some("empty") => Mode::Empty,
            Some("wrong-one") => Mode::WrongOne,
            Some("wrong-all") => Mode::WrongAll,
            Some("1"|"pages") => Mode::Pages,
            _ => panic!("unknown SKY259_B02W={v:?}"),
        })
    })
}

/// World min and max. `tiles` holds None for a tile that is never left out,
/// `all` spans the others.
#[derive(Default)]
pub(super) struct Boxes {
    all: Option<[f32; 6]>,
    tiles: Box<[Option<[f32; 6]>]>,
}
/// Only parts that `place()` in scene.wgsl leaves where they are. Lamps,
/// vessels, cars and turbines move in the vertex shader and get no box.
pub(super) fn boxes(m: &Mesh) -> Boxes {
    if mode().is_none() || !m.tiles.is_empty() {
        return Boxes::default();
    }
    collect(m.scenery.iter().map(|t| bounds(m, t)).collect())
}
fn collect(tiles: Box<[Option<[f32; 6]>]>) -> Boxes {
    let all = tiles.iter().flatten().copied().reduce(|a, b| {
        std::array::from_fn(|i| if i < 3 { a[i].min(b[i]) } else { a[i].max(b[i]) })
    });
    Boxes { all, tiles }
}
fn bounds(m: &Mesh, t: &Tile) -> Option<[f32; 6]> {
    let ix = m.indices.get(t.far.start as usize..t.far.end as usize)?;
    if ix.is_empty() {
        return None;
    }
    let (mut lo, mut hi) = (Vec3::INFINITY, Vec3::NEG_INFINITY);
    for &i in ix {
        let v = m.vertices.get(i as usize)?;
        let p = Vec3::from_array(v.p);
        let fixed = matches!(
            v.part,
            0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.
        );
        if !fixed || !p.is_finite() {
            return None;
        }
        lo = lo.min(p);
        hi = hi.max(p);
    }
    Some([lo.x, lo.y, lo.z, hi.x, hi.y, hi.z])
}

/// Everything the decision for one mirror pass depends on.
pub(super) struct View {
    pub time: TimeOfDay,
    pub rays: bool,
    pub map: bool,
    pub quad: bool,
    pub arc49: bool,
    pub camera: u8,
    pub weather: u8,
    pub visibility: f32,
    pub vp: Mat4,
    /// Camera relative to `origin`.
    pub local: Vec3,
    pub origin: Vec3,
    /// `vp` mirrored in the sea plane, as in the mirror's uniforms.
    pub reflected: Mat4,
    /// Main target. `sea_fs` divides by the same size.
    pub size: [u32; 2],
    pub cutoff: f32,
}
impl View {
    /// First trial: clear dusk in Arc07's external view with scene rays.
    fn in_scope(&self) -> bool {
        self.time == TimeOfDay::Dusk
            && !self.time.look().strong_waves
            && self.rays
            && !self.map
            && !self.quad
            && !self.arc49
            && self.camera == 0
            && self.weather == 0
            && self.visibility == 0.
    }
}
/// As `mirrored()` in gpu.rs. apply.py refuses if that rule has changed.
fn mirror_size(size: [u32; 2]) -> [u32; 2] {
    size.map(|v| v.div_ceil(if size[0] > 2000 { 3 } else { 2 }))
}

#[derive(Clone, Copy, Default)]
struct Totals {
    frames: u64,
    active: u64,
    out_of_scope: u64,
    unsupported: u64,
    /// What reaches the mirror without this trial. A page counts with its first tile.
    pages: u64,
    tiles: u64,
    triangles: u64,
    /// Proved unread. Left out as far as the mode allows.
    unread_pages: u64,
    page_tiles: u64,
    page_triangles: u64,
    /// Of pages that were kept.
    unread_tiles: u64,
    tile_triangles: u64,
    /// Left out in fact, on purpose wrong ones included.
    omitted_triangles: u64,
    wrong_pages: u64,
    runs: u64,
    kept_runs: u64,
    asks: u64,
    cells: u64,
    nanos: u64,
}
impl Totals {
    fn fields(&mut self) -> [(&'static str, &mut u64); 19] {
        [
            ("mirror_frames", &mut self.frames),
            ("active", &mut self.active),
            ("out_of_scope", &mut self.out_of_scope),
            ("unsupported", &mut self.unsupported),
            ("pages", &mut self.pages),
            ("tiles", &mut self.tiles),
            ("triangles", &mut self.triangles),
            ("unread_pages", &mut self.unread_pages),
            ("page_tiles", &mut self.page_tiles),
            ("page_triangles", &mut self.page_triangles),
            ("unread_tiles", &mut self.unread_tiles),
            ("tile_triangles", &mut self.tile_triangles),
            ("omitted_triangles", &mut self.omitted_triangles),
            ("wrong_pages", &mut self.wrong_pages),
            ("runs", &mut self.runs),
            ("kept_runs", &mut self.kept_runs),
            ("asks", &mut self.asks),
            ("cells", &mut self.cells),
            ("decide_ns", &mut self.nanos),
        ]
    }
    fn add(&mut self, mut o: Self) {
        for ((_, a), (_, b)) in self.fields().into_iter().zip(o.fields()) {
            *a += *b;
        }
    }
    fn print(mut self, what: &str, mode: Mode) {
        eprint!("SKY259_B02W {what} mode={mode:?}");
        for (name, v) in self.fields() {
            eprint!(" {name}={v}");
        }
        eprintln!();
    }
}

/// One per renderer. The survey never changes in a process and everything else
/// is asked again for every mirror pass, so no answer outlives its frame.
pub(super) struct Filter {
    cover: Cover,
    mode: Mode,
    every_frame: bool,
    totals: Cell<Totals>,
}
impl Filter {
    pub(super) fn from_env(heights: &[f32]) -> Option<Self> {
        let mode = mode()?;
        let start = std::time::Instant::now();
        let cover = Cover::banks(heights)?;
        eprintln!(
            "SKY259_B02W ready mode={mode:?} cover_ms={:.1}",
            start.elapsed().as_secs_f64() * 1e3
        );
        Some(Self {
            cover,
            mode,
            every_frame: std::env::var_os("SKY259_B02W_LOG").is_some(),
            totals: Cell::default(),
        })
    }
    pub(super) fn begin(&self, v: &View) -> Pass<'_> {
        let mut count = Totals { frames: 1, ..Default::default() };
        let start = self.every_frame.then(std::time::Instant::now);
        let window = if v.in_scope() {
            let w = Window::new(&self.cover, v, self.mode == Mode::Empty);
            *(if w.is_some() { &mut count.active } else { &mut count.unsupported }) = 1;
            w
        } else {
            count.out_of_scope = 1;
            None
        };
        count.nanos = start.map_or(0, |s| s.elapsed().as_nanos() as u64);
        Pass { filter: self, window, count, page: None, end: None, kept_end: None }
    }
}
impl Drop for Filter {
    fn drop(&mut self) {
        self.totals.get().print("total", self.mode);
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Verdict {
    Read,
    Unread,
    Wrong,
}
pub(super) struct Pass<'a> {
    filter: &'a Filter,
    window: Option<Window<'a>>,
    count: Totals,
    /// The page asked for last. Its answer holds for all its tiles.
    page: Option<(*const Boxes, Verdict)>,
    end: Option<u32>,
    kept_end: Option<u32>,
}
impl Pass<'_> {
    /// Ask only for tiles that would be drawn, page by page. `t` must be an
    /// element of `tiles`.
    pub(super) fn omits(&mut self, tiles: &[Tile], boxes: &Boxes, t: &Tile) -> bool {
        let start = self.filter.every_frame.then(std::time::Instant::now);
        let triangles = u64::from(t.far.end.saturating_sub(t.far.start)) / 3;
        if !self.page.is_some_and(|(p, _)| std::ptr::eq(p, boxes)) {
            // Index ranges start anew with every page.
            (self.end, self.kept_end) = (None, None);
        }
        self.count.tiles += 1;
        self.count.triangles += triangles;
        self.count.runs += u64::from(self.end != Some(t.far.start));
        self.end = Some(t.far.end);
        let omit = self.decide(tiles, boxes, t, triangles);
        if omit {
            self.count.omitted_triangles += triangles;
        } else {
            self.count.kept_runs += u64::from(self.kept_end != Some(t.far.start));
            self.kept_end = Some(t.far.end);
        }
        self.count.nanos += start.map_or(0, |s| s.elapsed().as_nanos() as u64);
        omit
    }
    fn decide(&mut self, tiles: &[Tile], boxes: &Boxes, t: &Tile, triangles: u64) -> bool {
        let mode = self.filter.mode;
        let page = match self.page {
            Some((p, v)) if std::ptr::eq(p, boxes) => v,
            _ => {
                self.count.pages += 1;
                let v = self.ask_page(boxes);
                self.page = Some((std::ptr::from_ref(boxes), v));
                v
            }
        };
        let Some(window) = &mut self.window else {
            return false;
        };
        // Tiles without a box stay, whatever the page says.
        let Some(b) = box_of(tiles, &boxes.tiles, t) else {
            return false;
        };
        match page {
            Verdict::Unread => {
                self.count.page_tiles += 1;
                self.count.page_triangles += triangles;
                mode != Mode::Audit
            }
            Verdict::Wrong => true,
            Verdict::Read => {
                if !matches!(mode, Mode::Tiles | Mode::Audit | Mode::Empty) || !window.unread(b) {
                    return false;
                }
                self.count.unread_tiles += 1;
                self.count.tile_triangles += triangles;
                mode != Mode::Audit
            }
        }
    }
    fn ask_page(&mut self, boxes: &Boxes) -> Verdict {
        let (Some(w), Some(b)) = (&mut self.window, &boxes.all) else {
            return Verdict::Read;
        };
        if w.unread(b) {
            self.count.unread_pages += 1;
            return Verdict::Unread;
        }
        let wrong = match self.filter.mode {
            Mode::WrongOne => self.count.wrong_pages == 0,
            Mode::WrongAll => true,
            _ => false,
        };
        self.count.wrong_pages += u64::from(wrong);
        if wrong { Verdict::Wrong } else { Verdict::Read }
    }
    pub(super) fn finish(mut self) {
        if let Some(w) = &self.window {
            self.count.asks = u64::from(w.asks);
            self.count.cells = u64::from(w.cells);
        }
        let mut all = self.filter.totals.get();
        all.add(self.count);
        self.filter.totals.set(all);
        if self.filter.every_frame {
            self.count.print("frame", self.filter.mode);
        } else if all.frames == 1 || all.frames % 600 == 0 {
            all.print("so_far", self.filter.mode);
        }
    }
}
/// The box stored for this very tile, found by its place in the page.
fn box_of<'a>(
    tiles: &[Tile],
    boxes: &'a [Option<[f32; 6]>],
    t: &Tile,
) -> Option<&'a [f32; 6]> {
    if boxes.len() != tiles.len() {
        return None;
    }
    let offset = (t as *const Tile as usize).checked_sub(tiles.as_ptr() as usize)?;
    let i = offset / std::mem::size_of::<Tile>();
    if !std::ptr::eq(tiles.get(i)?, t) {
        return None;
    }
    boxes[i].as_ref()
}

const SIZE: usize = 768;
const HALF: f32 = SIZE as f32 * 16.;
/// Bounds the height of the sea, crests and troughs, near the eye and beyond the swell.
const WAVE: f32 = 3.5;
const FLAT: f32 = 0.1;
/// Swell ends 1008 m from the eye, plus the longest grid edge there (54 m).
const SWELL_END: f32 = 1100.;
/// Patches of the window. One more row runs from FAR to the horizon and is open sea.
const ROWS: usize = 64;
const SLICES: usize = 64;
const FAR: f32 = 16_000.;
/// Boxes are cut here. The mirror pass clips at its near plane, 0.55 m.
const NEAR: f32 = 0.5;
/// Pieces of one screen edge when asking who samples there.
const EDGE: usize = 16;

// A 32 m square spans at most two intervals of the fallback survey.
// Certify all nine 16 m posts and exclude *all* possible 2 m refinements.
// Shared vertices between LOD levels keep the terrain a continuous cover.
// Beyond the inner 24.6 km square everything counts as sea.
struct Cover {
    wet: Vec<u32>,
    peak: Vec<f32>,
}
impl Cover {
    /// Includes the refined cells that `bank` proves to be land. `bank` reads the
    /// loaded survey, which never changes in this process. None for any other
    /// heights: then the whole trial stays off.
    fn banks(heights: &[f32]) -> Option<Self> {
        if !std::ptr::eq(heights, sky_world::relief::grid()) {
            eprintln!("SKY259_B02W off: not the loaded survey");
            return None;
        }
        Some(Self::survey(heights))
    }
    fn survey(heights: &[f32]) -> Self {
        const P: usize = SIZE + 1;
        let mut wet = vec![0; P * P];
        let mut peak = vec![0.; SIZE * SIZE];
        let origin = ((SPAN - HALF) / 16.) as usize;
        for j in 0..SIZE {
            let mut row = 0;
            for i in 0..SIZE {
                let start = (origin + 2 * j) * NODES + origin + 2 * i;
                let mut low = f32::INFINITY;
                let mut high = f32::NEG_INFINITY;
                for z in 0..=2 {
                    for x in 0..=2 {
                        let h = heights[start + z * NODES + x];
                        low = low.min(h);
                        high = high.max(h);
                    }
                }
                // Use exactly the same refinement predicate as terrain. Mark
                // refined cells unbounded at the camera until their actual
                // 2 m posts have been checked. Never rely on the four corners
                // alone: refinement can expose a ridge crossing the near plane.
                for z in 0..2 {
                    for x in 0..2 {
                        let k=start+z*NODES+x;
                        let (a,b)=((i*32+x*16) as f32-HALF,(j*32+z*16) as f32-HALF);
                        if sky_world::relief::refine(a,b,[heights[k],heights[k+1],heights[k+NODES],heights[k+NODES+1]]) {
                            high=f32::INFINITY;
                        }
                    }
                }
                let dry = low > 5.
                    && (0..2).all(|z| {
                        (0..2).all(|x| {
                            let k = start + z * NODES + x;
                            let (a, b) = (
                                (i * 32 + x * 16) as f32 - HALF,
                                (j * 32 + z * 16) as f32 - HALF,
                            );
                            !sky_world::relief::refine(
                                a,
                                b,
                                [
                                    heights[k],
                                    heights[k + 1],
                                    heights[k + NODES],
                                    heights[k + NODES + 1],
                                ],
                            ) || bank(a, b)
                        })
                    });
                if !dry {
                    row += 1;
                }
                peak[j * SIZE + i] = high;
                wet[(j + 1) * P + i + 1] = wet[j * P + i + 1] + row;
            }
        }
        Self { wet, peak }
    }
    fn covered(&self, lo: Vec2, hi: Vec2) -> bool {
        if !lo.is_finite()
            || !hi.is_finite()
            || lo.cmpgt(hi).any()
            || lo.min_element() <= -HALF
            || hi.max_element() >= HALF
        {
            return false;
        }
        let a = ((lo + HALF) / 32.).as_uvec2();
        let b = ((hi + HALF) / 32.).as_uvec2() + glam::UVec2::ONE;
        // The last representable position inside HALF can round up
        // when translated by HALF. Never let a prefix lookup wrap a row.
        if b.max_element() > SIZE as u32 {
            return false;
        }
        let at = |x: u32, z: u32| self.wet[z as usize * (SIZE + 1) + x as usize];
        at(a.x, a.y) + at(b.x, b.y) == at(a.x, b.y) + at(b.x, a.y)
    }
    /// Is the eye above the ground around it? Then any sea point under dry ground is
    /// hidden: the sight line has to cross the terrain. 12 m of clearance over 32 m
    /// on every side keeps that crossing behind the near plane.
    fn above(&self, eye: Vec3) -> bool {
        if eye.y < 16. || eye.x.abs().max(eye.z.abs()) >= HALF - 66. {
            return false;
        }
        let x = ((eye.x + HALF) / 32.) as usize;
        let z = ((eye.z + HALF) / 32.) as usize;
        (z - 1..=z + 1).all(|j| (x - 1..=x + 1).all(|i| self.peak[i + SIZE * j] < eye.y - 12.))
    }
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Is a refined 16 m cell land after all? The near mesh fills it with convex
/// combinations of these 81 vertices and the far mesh with its corner posts,
/// so nothing it draws there is lower. City lakes and rivers lie 20 m up and
/// `sea_fs` never draws them. Only the cheap lattices are asked: elsewhere the
/// shoreline is resculpted, stays wet and costs nothing at load.
fn bank(x: f32, z: f32) -> bool {
    use sky_world::{eastern, kovik, relief};
    let graded =
        |x: f32, z: f32| kovik::zone(x.into(), z.into()) || eastern::contains(x.into(), z.into());
    graded(x, z)
        && graded(x + 16., z + 16.)
        && (0..81)
            .all(|i| relief::coast_post(x + (i % 9) as f32 * 2., z + (i / 9) as f32 * 2.) > 5.)
}

/// Bounds of |chop.x|, |chop.y| times `steady` in sea_fs, for lo <= dist <= hi.
/// noise() is in 0..=1, so gradient() is in -1..=1 and fbm() below 1.03.
fn chop(lo: f32, hi: f32, strong: bool) -> Vec2 {
    let fall = |a, b| 1. - smooth(a, b, lo);
    let slope = 0.33 * fall(145., 760.) + 0.145 * fall(16., 154.);
    let glint = if lo < 8400. {
        smooth(160., 563., hi) * fall(2100., 8400.)
    } else {
        0.
    };
    let swell = Vec2::new(0.41, 0.23) * if strong { 1.38 } else { 1. };
    let delta = swell * fall(370., 2300.) + 0.055 * smooth(150., 1200., hi);
    ((delta + slope * 0.847) * (1. - 0.83 * smooth(55., 690., lo)) + glint * 0.169)
        * if strong { 1.22 } else { 1. }
        * (1. - 0.55 * smooth(1200., 5200., lo))
}

/// Sea between two descents of the view ray. `t` is the plane coordinate, lowest first.
#[derive(Clone, Copy, Default)]
struct Row {
    t: [f32; 2],
    down: [f32; 2],
    wave: f32,
    /// Largest distance in the plane between a sea pixel here and a texel it reads.
    reach: Vec2,
}

/// The sea this frame can show, in the tangent plane of the view.
///
/// Plane coordinates are level: x runs along the horizon, y is the only one that
/// changes a ray's descent. Roll only turns the screen rectangle inside them.
/// A patch holds sea if part of it is on screen and not under dry ground.
struct Window<'a> {
    /// None: open sea everywhere, the null control.
    cover: Option<&'a Cover>,
    eye: Vec3,
    cutoff: f32,
    right: Vec3,
    up: Vec3,
    ahead: Vec3,
    side: Vec3,
    rise: Vec3,
    /// Tangents of the half angles of view.
    lens: Vec2,
    /// Columns take NDC x and y to plane coordinates.
    turn: [Vec2; 2],
    root: Vec2,
    step: f32,
    /// NDC reach of one bilinear footprint.
    texel: Vec2,
    /// NDC depth a tap can come back at the opposite edge. The sampler repeats.
    over: Vec2,
    rows: [Row; ROWS + 1],
    len: usize,
    known: [u64; ROWS + 1],
    wet: [u64; ROWS + 1],
    /// Right, left, top, bottom.
    edge: [Option<bool>; 4],
    asks: u32,
    cells: u32,
}

impl<'a> Window<'a> {
    /// None keeps every draw.
    fn new(cover: &'a Cover, v: &View, open: bool) -> Option<Self> {
        let eye = v.origin + v.local;
        let dim = mirror_size(v.size);
        if !eye.is_finite()
            || !v.vp.is_finite()
            || !v.reflected.is_finite()
            || v.cutoff.is_nan()
            || v.cutoff <= 0.
            || dim[0] < 384
            || dim[1] < 256
            || v.local.length_squared() > 128. * 128.
            || !cover.above(eye)
        {
            return None;
        }
        // The mirror must show this very camera reflected in the sea plane.
        let want = v.vp
            * Mat4::from_translation(Vec3::Y * (-2. * v.origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let same = want
            .to_cols_array()
            .iter()
            .zip(v.reflected.to_cols_array())
            .all(|(a, b)| (a - b).abs() <= 1e-4 * (1. + a.abs()));
        // An infinite reverse Z lens without shift or shear, `local` at its centre.
        let (x, y, z, w) = (v.vp.row(0), v.vp.row(1), v.vp.row(2), v.vp.row(3));
        let near = z.w;
        let lens = Vec2::new(1. / x.truncate().length(), 1. / y.truncate().length());
        if !same
            || z.truncate() != Vec3::ZERO
            || !(NEAR + 0.01..=2.).contains(&near)
            || !(0.01..100.).contains(&lens.x)
            || !(0.01..100.).contains(&lens.y)
        {
            return None;
        }
        let (right, up, ahead) = (x.truncate() * lens.x, y.truncate() * lens.y, w.truncate());
        let centre = v.vp * v.local.extend(1.);
        let skew = right.dot(up).abs().max(right.dot(ahead).abs()).max(up.dot(ahead).abs());
        let shift = Vec3::new(centre.x * lens.x, centre.y * lens.y, centre.w).length();
        if !(skew <= 1e-4)
            || !((ahead.length() - 1.).abs() <= 1e-4)
            || !(right.cross(up).dot(ahead) < -0.99)
            || !(shift <= 1e-3)
        {
            return None;
        }
        // Close to straight down there is no horizon to align with.
        let level = right.y.hypot(up.y);
        if !(level >= 0.1) {
            return None;
        }
        let (c, s) = (up.y / level, -right.y / level);
        let turn = [Vec2::new(c, -s) * lens.x, Vec2::new(s, c) * lens.y];
        let spread = |x: f32, y: f32| turn[0].abs() * x + turn[1].abs() * y;
        let root = spread(1.002, 1.002);
        let d = Vec2::new(dim[0] as f32, dim[1] as f32);
        let mut out = Self {
            cover: (!open).then_some(cover),
            eye,
            cutoff: v.cutoff,
            right,
            up,
            ahead,
            side: right * c + up * s,
            rise: up * c - right * s,
            lens,
            turn,
            root,
            step: 2. * root.x / SLICES as f32,
            texel: 2.5 / d,
            over: ((Vec2::new(0.0005, 0.0036) + 1.25 / d - 0.002) * 2.).max(Vec2::ZERO),
            rows: [Row::default(); ROWS + 1],
            len: 0,
            known: [0; ROWS + 1],
            wet: [0; ROWS + 1],
            edge: [None; 4],
            asks: 0,
            cells: 0,
        };
        let (low, high) = (out.descent(-root.y), out.descent(root.y));
        if low <= 0. {
            // The whole screen looks up. No sea pixel, no reader.
            return Some(out);
        }
        // NDC shift of the lookup per unit of chop.x and chop.y. The clamp shortens
        // each screen axis alone, so their parts must not cancel in a rolled view.
        let wx = spread(0.158 * (right.x / lens.x).abs(), 0.268 * (up.x / lens.y).abs());
        let wz = spread(0.158 * (right.z / lens.x).abs(), 0.268 * (up.z / lens.y).abs());
        let pad = spread(0.001 + out.texel.x + 0.0042, 0.0072 + out.texel.y + 0.0042);
        let crest = spread(0., 0.018 * WAVE);
        let far = eye.y / FAR;
        let end = high.max(far).min(low);
        let q = (end / low).powf(1. / ROWS as f32);
        let heading = Vec2::new(out.side.z, -out.side.x);
        let rise = out.rise;
        let forward = |t: f32| {
            let r = ahead + rise * t;
            Vec2::new(r.x, r.z).dot(heading).max(0.)
        };
        let mut rows = out.rows;
        let mut top = low;
        for (k, row) in rows.iter_mut().enumerate() {
            let next = if k + 1 < ROWS {
                (top * q).max(end)
            } else if k + 1 == ROWS {
                end
            } else if high < far {
                high.max(0.)
            } else {
                break;
            };
            let t = [out.at(top), out.at(next)];
            // Nearest level distance in the row.
            let ground = (eye.y - WAVE) / top * forward(t[0]).min(forward(t[1]));
            let wave = if ground < SWELL_END { WAVE } else { FLAT };
            let long = Vec3::new(1., root.x, t[0].abs().max(t[1].abs())).length();
            let most = if next > 0. { (eye.y + wave) / next * long } else { f32::INFINITY };
            let b = chop((eye.y - wave) / top, most, false);
            let mut reach = pad + wx * b.x + wz * b.y;
            if wave == WAVE {
                reach += crest;
            }
            *row = Row { t, down: [top, next], wave, reach };
            out.len = k + 1;
            top = next;
        }
        out.rows = rows;
        Some(out)
    }

    fn descent(&self, t: f32) -> f32 {
        -(self.ahead.y + self.rise.y * t)
    }
    fn at(&self, down: f32) -> f32 {
        -(down + self.ahead.y) / self.rise.y
    }
    /// Plane bounds of an NDC rectangle.
    fn level(&self, lo: Vec2, hi: Vec2) -> (Vec2, Vec2) {
        let (mid, half) = ((lo + hi) * 0.5, (hi - lo) * 0.5);
        let c = self.turn[0] * mid.x + self.turn[1] * mid.y;
        let r = self.turn[0].abs() * half.x + self.turn[1].abs() * half.y;
        (c - r, c + r)
    }

    /// Can this patch of sea be seen? Asked at most once per frame.
    fn cell(&mut self, k: usize, j: usize) -> bool {
        let bit = 1u64 << j;
        if self.known[k] & bit == 0 {
            self.known[k] |= bit;
            self.cells += 1;
            if self.look(&self.rows[k], j) {
                self.wet[k] |= bit;
            }
        }
        self.wet[k] & bit != 0
    }
    fn look(&self, row: &Row, j: usize) -> bool {
        let s0 = j as f32 * self.step - self.root.x;
        let s = [s0, s0 + self.step];
        let mid = Vec2::new(s[0] + s[1], row.t[0] + row.t[1]) * 0.5;
        let half = Vec2::new(self.step, row.t[1] - row.t[0]).abs() * 0.5;
        let off = |a: Vec2, l: f32| (a.dot(mid).abs() - a.abs().dot(half)) / (l * l) > 1.003;
        if off(self.turn[0], self.lens.x) || off(self.turn[1], self.lens.y) {
            return false;
        }
        let Some(cover) = self.cover else {
            return true;
        };
        if row.down[1] <= 0. {
            return true;
        }
        // For one height the patch is a convex quad, and heights only scale it.
        let (mut lo, mut hi) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
        for (t, d) in row.t.into_iter().zip(row.down) {
            for s in s {
                let r = self.ahead + self.side * s + self.rise * t;
                for y in [-row.wave, row.wave] {
                    let p = Vec2::new(r.x, r.z) * ((self.eye.y - y) / d);
                    lo = lo.min(p);
                    hi = hi.max(p);
                }
            }
        }
        // Ground that is not drawn hides nothing. A terrain tile is under 1800 m.
        let end = lo.abs().max(hi.abs()).extend(self.eye.y).length();
        let at = Vec2::new(self.eye.x, self.eye.z);
        !(end + 1800. < self.cutoff && cover.covered(at + lo - 3., at + hi + 3.))
    }

    /// Can any visible sea pixel look up a point of this plane rectangle?
    fn reads(&mut self, lo: Vec2, hi: Vec2) -> bool {
        self.asks += 1;
        if !lo.is_finite() || !hi.is_finite() {
            return true;
        }
        for k in 0..self.len {
            let Row { t, reach, .. } = self.rows[k];
            if hi.y < t[0] - reach.y || lo.y > t[1] + reach.y {
                continue;
            }
            // One slice more on both sides than rounding could ask for.
            let a = (lo.x - reach.x + self.root.x) / self.step - 0.01;
            let b = (hi.x + reach.x + self.root.x) / self.step + 0.01;
            if b < 0. || a >= SLICES as f32 {
                continue;
            }
            let last = (b as usize).min(SLICES - 1);
            if (a.max(0.) as usize..=last).any(|j| self.cell(k, j)) {
                return true;
            }
        }
        false
    }

    /// Can sea pixels sample at this screen edge? 0 right, 1 left, 2 top, 3 bottom.
    fn edge_read(&mut self, e: usize) -> bool {
        if let Some(v) = self.edge[e] {
            return v;
        }
        let inner = 1. - self.over[e / 2] * 1.5 - 0.012;
        let [a, b] = if e % 2 == 0 { [inner, 1.002] } else { [-1.002, -inner] };
        let v = (0..EDGE).any(|n| {
            let u = |n: usize| 2. * n as f32 / EDGE as f32 - 1.;
            let (mut lo, mut hi) = (Vec2::new(a, u(n)), Vec2::new(b, u(n + 1)));
            if e >= 2 {
                (lo, hi) = (Vec2::new(lo.y, lo.x), Vec2::new(hi.y, hi.x));
            }
            let (lo, hi) = self.level(lo, hi);
            self.reads(lo, hi)
        });
        self.edge[e] = Some(v);
        v
    }

    /// True only if no visible sea pixel can sample a texel of this box. `b` is
    /// the world min and max of vertices that the vertex shader leaves alone.
    fn unread(&mut self, b: &[f32; 6]) -> bool {
        let lo = Vec3::new(b[0], b[1], b[2]);
        let hi = Vec3::new(b[3], b[4], b[5]);
        if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
            return false;
        }
        // Every clipped mirror pipeline discards geometry below the sea plane.
        if hi.y < -0.05 {
            return true;
        }
        // The reflected box, seen from the camera.
        let e = self.eye;
        let a = Vec3::new(lo.x - e.x, -e.y - hi.y, lo.z - e.z) - 0.05;
        let z = Vec3::new(hi.x - e.x, -e.y - lo.y.max(-0.05), hi.z - e.z) + 0.05;
        let q: [Vec3; 8] = std::array::from_fn(|i| {
            let pick = |bit: usize, a: f32, z: f32| if i & bit == 0 { a } else { z };
            let p = Vec3::new(pick(1, a.x, z.x), pick(2, a.y, z.y), pick(4, a.z, z.z));
            Vec3::new(self.right.dot(p), self.up.dot(p), self.ahead.dot(p))
        });
        let (mut ll, mut ur) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
        let (mut p0, mut p1) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
        let mut add = |p: Vec3| {
            let n = Vec2::new(p.x, p.y) / (self.lens * p.z);
            let t = self.turn[0] * n.x + self.turn[1] * n.y;
            ll = ll.min(n);
            ur = ur.max(n);
            p0 = p0.min(t);
            p1 = p1.max(t);
        };
        for i in 0..8 {
            if q[i].z >= NEAR {
                add(q[i]);
            }
            for bit in [1, 2, 4] {
                let j = i | bit;
                if j != i && (q[i].z < NEAR) != (q[j].z < NEAR) {
                    let u = (NEAR - q[i].z) / (q[j].z - q[i].z);
                    let p = q[i] + (q[j] - q[i]) * u;
                    add(Vec3::new(p.x, p.y, NEAR));
                }
            }
        }
        if ll.x > ur.x {
            // Wholly before the near plane.
            return true;
        }
        if !ll.is_finite() || !ur.is_finite() {
            return false;
        }
        let edge = Vec2::ONE + self.texel;
        if ll.cmpgt(edge).any() || ur.cmplt(-edge).any() {
            return true;
        }
        let (ll, ur) = (ll.max(-edge), ur.min(edge));
        let (a, z) = self.level(ll, ur);
        if self.reads(p0.max(a), p1.min(z)) {
            return false;
        }
        // Texels at one edge are also read by taps that leave the opposite one.
        for i in 0..2 {
            if self.over[i] <= 0. {
                continue;
            }
            let s = 1. - self.over[i] * 1.5 - self.texel[i] * 1.6;
            if ur[i] >= s && self.edge_read(2 * i + 1) || ll[i] <= -s && self.edge_read(2 * i) {
                return false;
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const ORIGIN: Vec3 = Vec3::new(100., 0., 50.);

    /// `wet(x, z)` gets the world centre of every 32 m cell.
    fn cover(wet: impl Fn(f32, f32) -> bool) -> Cover {
        const P: usize = SIZE + 1;
        let mut sum = vec![0u32; P * P];
        for j in 0..SIZE {
            let mut row = 0;
            for i in 0..SIZE {
                let at = |k: usize| k as f32 * 32. + 16. - HALF;
                row += u32::from(wet(at(i), at(j)));
                sum[(j + 1) * P + i + 1] = sum[j * P + i + 1] + row;
            }
        }
        Cover { wet: sum, peak: vec![0.; SIZE * SIZE] }
    }
    /// Degrees. Yaw 0 looks along -Z, pitch is down.
    fn view(height: f32, yaw: f32, pitch: f32, roll: f32) -> View {
        let origin = ORIGIN + Vec3::Y * height;
        let local = Vec3::new(2., 0., -3.);
        let (sy, cy) = yaw.to_radians().sin_cos();
        let (sp, cp) = pitch.to_radians().sin_cos();
        let (sr, cr) = roll.to_radians().sin_cos();
        let ahead = Vec3::new(sy * cp, -sp, -cy * cp);
        let right = Vec3::new(cy, 0., sy);
        let up = right.cross(ahead) * cr + right * sr;
        let vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), 1536. / 1081., 0.55)
            * Mat4::look_at_rh(local, local + ahead, up);
        let mirror = Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        View {
            time: TimeOfDay::Dusk,
            rays: true,
            map: false,
            quad: false,
            arc49: false,
            camera: 0,
            weather: 0,
            visibility: 0.,
            vp,
            local,
            origin,
            reflected: vp * mirror,
            size: [1536, 1081],
            cutoff: f32::INFINITY,
        }
    }
    fn tile(id: usize) -> Tile {
        let start = 3 * id as u32;
        Tile { center: Vec3::ZERO, radius: 1., reach: f32::INFINITY, id, far: start..start + 3 }
    }
    /// A 100 m tower 1500 m ahead. From 400 m its image covers sea 1180 to 1490 m out.
    const TOWER: [f32; 6] = [80., 6., -1480., 120., 100., -1440.];
    const BEHIND: [f32; 6] = [80., 6., 1440., 120., 100., 1480.];

    #[test]
    fn only_water_that_can_show_the_tower_keeps_it() {
        let v = view(400., 0., 15., 0.);
        let ask = |c: Cover, open| {
            let mut w = Window::new(&c, &v, open).unwrap();
            w.unread(&TOWER)
        };
        assert!(!ask(cover(|_, _| true), false));
        assert!(ask(cover(|_, _| false), false));
        assert!(!ask(cover(|_, z| z == -1296.), false));
        assert!(ask(cover(|_, z| z < -8000.), false));
        // Null control: the same dry land, treated as open sea.
        assert!(!ask(cover(|_, _| false), true));
    }

    #[test]
    fn low_steep_and_foreign_cameras_draw_everything() {
        let c = cover(|_, _| false);
        assert!(Window::new(&c, &view(15., 0., 5., 0.), false).is_none());
        assert!(Window::new(&c, &view(17., 0., 5., 0.), false).is_some());
        assert!(Window::new(&c, &view(400., 0., 89., 0.), false).is_none());
        let mut hill = cover(|_, _| false);
        hill.peak.fill(390.);
        assert!(Window::new(&hill, &view(400., 0., 15., 0.), false).is_none());
        let mut v = view(400., 0., 15., 0.);
        v.reflected = v.vp;
        assert!(Window::new(&c, &v, false).is_none());
        let mut v = view(400., 0., 15., 0.);
        v.local.x += 1.;
        assert!(Window::new(&c, &v, false).is_none());
        let edits: [fn(&mut View); 8] = [
            |v| v.time = TimeOfDay::Day,
            |v| v.rays = false,
            |v| v.map = true,
            |v| v.quad = true,
            |v| v.arc49 = true,
            |v| v.camera = 1,
            |v| v.weather = 1,
            |v| v.visibility = 9000.,
        ];
        for edit in edits {
            let mut v = view(400., 0., 15., 0.);
            assert!(v.in_scope());
            edit(&mut v);
            assert!(!v.in_scope());
        }
    }

    #[test]
    fn a_page_answers_once_and_never_for_moving_tiles() {
        let run = |mode, wet: bool, other| {
            let f = Filter {
                cover: cover(|_, _| wet),
                mode,
                every_frame: false,
                totals: Cell::default(),
            };
            let tiles = [tile(0), tile(1), tile(2)];
            let page = collect(vec![Some(TOWER), None, Some(other)].into());
            let mut pass = f.begin(&view(400., 0., 15., 0.));
            let out = [0, 1, 2].map(|i| pass.omits(&tiles, &page, &tiles[i]));
            assert_eq!(pass.count.pages, 1);
            pass.finish();
            (out, f.totals.get())
        };
        // A page spanning both sides of the eye is not certifiably hidden.
        // On dry land, fine-grained queries can still discard its two static boxes.
        assert_eq!(run(Mode::Pages, false, BEHIND).0, [false; 3]);
        assert_eq!(run(Mode::Tiles, false, BEHIND).0, [true, false, true]);
        let (out, n) = run(Mode::Pages, false, TOWER);
        assert_eq!(out, [true, false, true]);
        assert_eq!((n.unread_pages, n.page_tiles, n.omitted_triangles), (1, 2, 2));
        assert_eq!(run(Mode::Pages, true, BEHIND).0, [false; 3]);
        assert_eq!(run(Mode::Tiles, true, BEHIND).0, [false, false, true]);
        let (out, n) = run(Mode::Audit, false, TOWER);
        assert_eq!(out, [false; 3]);
        assert_eq!((n.unread_pages, n.omitted_triangles), (1, 0));
        assert_eq!(run(Mode::Empty, false, TOWER).1.unread_pages, 0);
        assert_eq!(run(Mode::WrongOne, true, BEHIND).0, [true, false, true]);
        assert_eq!(run(Mode::WrongAll, true, BEHIND).1.wrong_pages, 1);
    }

    /// Does the texel ray at `ndc` hit the reflected box?
    fn hits(w: &Window, ndc: Vec2, b: &[f32; 6]) -> bool {
        let d = w.ahead + w.right * (ndc.x * w.lens.x) + w.up * (ndc.y * w.lens.y);
        let lo = Vec3::new(b[0], -b[4], b[2]) - w.eye;
        let hi = Vec3::new(b[3], -b[1].max(0.), b[5]) - w.eye;
        let (a, z) = (lo / d, hi / d);
        let (near, far) = (a.min(z).max_element(), a.max(z).min_element());
        near.max(0.55) <= far
    }

    /// Walks sea_fs forwards: a visible sea point, the largest ripple of either
    /// sign, clamp, smudge, four texels, repeat. None may show a box left out.
    #[test]
    fn no_sea_pixel_reads_a_box_left_out() {
        let mut seed = 7u32;
        let mut next = move || {
            seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
            (seed >> 8) as f32 / 16_777_216.
        };
        let shores: [fn(f32, f32) -> bool; 4] = [
            |x, z| x + 0.3 * z > 0.,
            |x, z| (z + 700.).abs() < 40. || x > 2500.,
            |x, z| (x / 400.).sin() + (z / 300.).cos() > 0.9,
            |_, z| z > -300.,
        ];
        let (mut left_out, mut pixels) = (0, 0);
        for wet in shores {
            let c = cover(wet);
            for n in 0..24 {
                let h = [17., 30., 90., 432., 900.][n % 5];
                let roll = [0., 45., 90., -135., 180., 3.][n % 6];
                let v = view(h, next() * 360., next() * 60. - 5., roll);
                let mut w = Window::new(&c, &v, false).unwrap();
                let mut gone = Vec::new();
                for _ in 0..60 {
                    let (a, r) = (next() * 6.2832, 60. + next() * next() * 6000.);
                    let (x, z, s) = (r * a.cos(), r * a.sin(), 5. + next() * 200.);
                    let b = [x - s, next() * 20., z - s, x + s, 25. + next() * 150., z + s];
                    if w.unread(&b) {
                        gone.push(b);
                    }
                }
                left_out += gone.len();
                for _ in 0..1500 {
                    let p = Vec2::new(next(), next()) * 2. - 1.;
                    let d = w.ahead + w.right * (p.x * w.lens.x) + w.up * (p.y * w.lens.y);
                    if d.y >= -1e-4 {
                        continue;
                    }
                    let sign = |v: f32| if v < 0.5 { -1. } else { 1. };
                    let flat = Vec2::new(d.x, d.z).length() * w.eye.y / -d.y;
                    let y = if flat < 1008. { 2.4 * sign(next()) } else { 0. };
                    let q = w.eye + d * ((y - w.eye.y) / d.y);
                    let cell = |v: f32| ((v + HALF) / 32.).floor() * 32. + 16. - HALF;
                    if q.x.abs().max(q.z.abs()) < HALF && !wet(cell(q.x), cell(q.z)) {
                        continue;
                    }
                    pixels += 1;
                    let far = (q - w.eye).length();
                    let k = chop(far, far, false) * Vec2::new(sign(next()), sign(next()));
                    let (r0, r1) = (v.vp.row(0), v.vp.row(1));
                    let warp = Vec2::new(k.x * r0.x + k.y * r0.z, k.x * r1.x + k.y * r1.z);
                    let uv = (p * Vec2::new(0.5, -0.5)
                        + 0.5
                        + warp * Vec2::new(0.079, 0.134)
                        + Vec2::new(0., y * 0.009))
                    .clamp(Vec2::splat(0.002), Vec2::splat(0.998));
                    let dim = Vec2::new(768., 541.);
                    for m in [-1., 0., 1.] {
                        let tap = (uv + Vec2::new(0.0005, 0.0035) * m) * dim - 0.5;
                        for o in [Vec2::ZERO, Vec2::X, Vec2::Y, Vec2::ONE] {
                            let i = tap.floor() + o;
                            let i = i - (i / dim).floor() * dim;
                            let n = ((i + 0.5) / dim * 2. - 1.) * Vec2::new(1., -1.);
                            for b in &gone {
                                assert!(!hits(&w, n, b), "{b:?} read from {q} roll {roll} height {h}");
                            }
                        }
                    }
                }
            }
        }
        assert!(left_out > 100 && pixels > 10_000, "{left_out} {pixels}");
    }
}
