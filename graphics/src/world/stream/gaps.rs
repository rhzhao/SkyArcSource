//! D03G. Which land is drawn from the coarse survey, and why.
//!
//! A near tile (centre within DETAIL of the focus) without a resident page is
//! drawn from the 32 m survey, which has no trees. The stream counts such tiles
//! but not where they are or what kept them out. This module only observes.
//! It is off unless SKY259_D03G names an existing directory, and it writes its
//! files when the scene is dropped, never during a frame.
use super::{Stream, DETAIL, MIN_CHARGE, SLOTS};
use crate::world::{lighting::Bake, Tile, SIDE, TILE_COUNT};
use glam::{Mat4, Vec3, Vec4};
use std::{
    cell::RefCell,
    fs,
    io::{self, BufWriter, Write},
    path::PathBuf,
    sync::atomic::{AtomicU32, Ordering},
};

/// The furthest any tree is drawn, measured from the eye to its root. Same as
/// grove_reach() in grove.wgsl for a tall tree that is thinned out last.
pub(super) const TREES: f32 = 5400.;
// Trees may stand this far outside the box of their tile's ground.
const CROWN: f32 = 40.;
// Shore patches and buried trunks may leave the height range of the survey.
const RELIEF: f32 = 8.;
// Crown shadows read resident tiles up to about this far in plan, see feeds()
// in gpu/crowns.rs: receivers, cast length, half a tile and one crown.
const SHADOW: f32 = 1351. + 700. + 725. + 40.;
const FRAMES: usize = 8192;
const ROWS: usize = 262_144;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub(super) enum Why {
    /// Not a gap. Beyond DETAIL, where the coarse survey is intended.
    Far,
    /// Surveyed before. Its charge exceeds what nearer tiles leave over.
    Budget,
    /// Never surveyed. Less is left over than the smallest tile needs.
    Unsized,
    /// Its charge alone exceeds the whole budget.
    TooBig,
    /// The budget would do, but all page slots are taken by nearer tiles.
    Slots,
    /// Surveyed as having no ground at all.
    Empty,
    /// Requested. The worker has not delivered it yet.
    Flight,
    /// Delivered, but held back by the copy limit of one frame.
    Held,
    /// Planned, not requested yet because the queue is full.
    Queued,
    /// The worker is gone. Nothing will arrive any more.
    Stopped,
    /// Planned, but a page could not be allocated in this frame.
    Failed,
    /// This view has another focus than the one the stream was planned for.
    Elsewhere,
    /// None of the above. The diagnosis itself is wrong.
    Unplanned,
}
pub(super) const WHY: [(Why, &str); 13] = [
    (Why::Far, "far"),
    (Why::Budget, "budget"),
    (Why::Unsized, "unsized"),
    (Why::TooBig, "toobig"),
    (Why::Slots, "slots"),
    (Why::Empty, "empty"),
    (Why::Flight, "flight"),
    (Why::Held, "held"),
    (Why::Queued, "queued"),
    (Why::Stopped, "stopped"),
    (Why::Failed, "failed"),
    (Why::Elsewhere, "elsewhere"),
    (Why::Unplanned, "unplanned"),
];

/// Repeats plan() and names the reason for each refusal. `note` gets the tile,
/// the reason or None if it was accepted, and the budget left at its turn.
pub(super) fn explain(
    wanted: &[(usize, f32)],
    costs: &[Option<u64>; TILE_COUNT],
    limit: u64,
    mut note: impl FnMut(usize, Option<Why>, u64),
) {
    let (mut left, mut kept) = (limit, 0);
    for &(id, _) in wanted {
        let cost = costs[id];
        let why = match cost {
            None if left < MIN_CHARGE => Some(Why::Unsized),
            Some(0) => Some(Why::Empty),
            Some(c) if c > limit => Some(Why::TooBig),
            Some(c) if c > left => Some(Why::Budget),
            _ if kept >= SLOTS => Some(Why::Slots),
            _ => None,
        };
        note(id, why, left);
        // plan() cuts to SLOTS last, so tiles past the cut still use budget.
        if matches!(why, None | Some(Why::Slots)) {
            left -= cost.unwrap_or(0);
        }
        kept += usize::from(why.is_none());
    }
}

/// One main view as the renderer culled it. Positions of `planes`, `vp` and
/// `eye` are relative to `origin`.
pub(crate) struct View {
    pub(crate) origin: Vec3,
    pub(crate) eye: Vec3,
    pub(crate) focus: Vec3,
    pub(crate) vp: Mat4,
    pub(crate) planes: [Vec4; 4],
    pub(crate) cutoff: f32,
    pub(crate) size: [u32; 2],
    /// Resident tiles the renderer drew in detail. Checks this module.
    pub(crate) fine: usize,
}

#[derive(Clone, Copy)]
struct Verdict {
    step: u32,
    why: Option<Why>,
    left: u64,
}
/// What happened to one tile over the life of the scene.
#[derive(Clone, Copy)]
struct Life {
    /// Last scan that missed it, and the draw at which this gap began.
    seen: u32,
    since: u32,
    episode: u32,
    /// The latest eviction, and its cause.
    gone: Option<(u32, Why)>,
}

pub(super) struct Frame {
    pub(super) draw: u32,
    pub(super) view: u32,
    pub(super) frame: u32,
    pub(super) ok: bool,
    /// Drawn in detail, and drawn coarse because they are beyond DETAIL.
    pub(super) fine: u32,
    pub(super) far: u32,
    /// Of `far`, those close enough for a tree and on screen.
    pub(super) far_trees: u32,
    /// Near tiles without a page: all, drawn by the renderer (sphere test),
    /// on screen (box test), and also close enough for a tree.
    pub(super) missing: u32,
    pub(super) drawn: u32,
    pub(super) boxed: u32,
    pub(super) trees: u32,
    pub(super) by: [u32; WHY.len()],
    charged: u64,
    limit: u64,
    failed: bool,
    counter: usize,
    focus: Vec3,
    eye: Vec3,
    origin: Vec3,
    cutoff: f32,
    size: [u32; 2],
    vp: Mat4,
}
pub(super) struct Row {
    pub(super) draw: u32,
    pub(super) view: u32,
    pub(super) id: u32,
    pub(super) why: Why,
    pub(super) drawn: bool,
    pub(super) boxed: bool,
    pub(super) trees: bool,
    pub(super) shadow: bool,
    center: f32,
    nearest: f32,
    need: Option<u64>,
    left: Option<u64>,
    pub(super) since: u32,
    pub(super) episode: u32,
    pub(super) gone: Option<(u32, Why)>,
}

pub(crate) struct Gaps {
    /// Start of every file name. None in tests that read the tables directly.
    prefix: Option<String>,
    scene: String,
    limit: u64,
    // Calls of `advance`, plans made, and frames scanned plus two.
    frame: u32,
    step: u32,
    scans: u32,
    views: u32,
    focus: Vec3,
    misses: usize,
    plan_limit: u64,
    kept: usize,
    agree: bool,
    verdicts: Vec<Verdict>,
    lives: Vec<Life>,
    pub(super) frames: Vec<Frame>,
    pub(super) rows: Vec<Row>,
    pub(super) lost: [u32; 2],
}
pub(super) type Slot = Option<Box<RefCell<Gaps>>>;

pub(super) fn open(bake: Bake, atlas: Option<u8>, limit: u64) -> Slot {
    let dir = PathBuf::from(std::env::var_os("SKY259_D03G")?);
    if !dir.is_dir() {
        eprintln!("D03G is off, not a directory: {}", dir.display());
        return None;
    }
    static SCENE: AtomicU32 = AtomicU32::new(0);
    let scene = SCENE.fetch_add(1, Ordering::Relaxed);
    let name = format!("gaps-{}-{scene}", std::process::id());
    let prefix = dir.join(name).to_string_lossy().into_owned();
    Some(Gaps::new(Some(prefix), bake, atlas, limit))
}
/// Comparison pictures only. Test builds may raise the budget so that every
/// near tile fits. No other build reads the variable.
pub(super) fn limit(base: u64) -> u64 {
    #[cfg(test)]
    {
        if let Some(v) = std::env::var_os("SKY259_D03G_MIB") {
            let mib: u64 = v.to_str().and_then(|v| v.parse().ok()).expect("SKY259_D03G_MIB");
            assert!((112..=512).contains(&mib), "SKY259_D03G_MIB is {mib}");
            eprintln!("D03G comparison run with a terrain budget of {mib} MiB");
            return mib * 1024 * 1024;
        }
    }
    base
}

/// Stays the same if the map grows, unlike the tile number.
pub(super) fn name(id: usize) -> String {
    let half = SIDE as i32 / 2;
    let (i, j) = ((id % SIDE) as i32 - half, (id / SIDE) as i32 - half);
    format!("x{i:+03}z{j:+03}")
}
/// Lowest and highest corner of the ground of a tile, from the base survey.
pub(super) fn bounds(t: &Tile) -> (Vec3, Vec3) {
    // terrain_for() sets the radius to 790 m plus half the height range.
    let half = Vec3::new(512., (t.radius - 790.).max(0.) + RELIEF, 512.);
    (t.center - half, t.center + half)
}
pub(super) fn nearest(p: Vec3, (lo, hi): (Vec3, Vec3)) -> f32 {
    p.distance(p.clamp(lo, hi))
}
fn on_screen(planes: &[Vec4; 4], origin: Vec3, (lo, hi): (Vec3, Vec3)) -> bool {
    let (center, half) = ((lo + hi) * 0.5 - origin, (hi - lo) * 0.5);
    planes.iter().all(|p| {
        p.dot(center.extend(1.)) + p.truncate().abs().dot(half) >= -CROWN
    })
}

impl Gaps {
    pub(super) fn new(
        prefix: Option<String>,
        bake: Bake,
        atlas: Option<u8>,
        limit: u64,
    ) -> Box<RefCell<Self>> {
        let atlas = atlas.map_or("none".into(), |a| a.to_string());
        let files = prefix.is_some();
        Box::new(RefCell::new(Self {
            prefix,
            scene: format!("bake={bake:?}\natlas={atlas}\nlimit={limit}\nside={SIDE}\n"),
            limit,
            frame: 0,
            step: 0,
            scans: 1,
            views: 0,
            focus: Vec3::ZERO,
            misses: 0,
            plan_limit: limit,
            kept: 0,
            agree: true,
            verdicts: vec![Verdict { step: 0, why: None, left: 0 }; TILE_COUNT],
            lives: vec![Life { seen: 0, since: 0, episode: 0, gone: None }; TILE_COUNT],
            frames: Vec::with_capacity(if files { FRAMES } else { 0 }),
            rows: Vec::with_capacity(if files { ROWS } else { 0 }),
            lost: [0; 2],
        }))
    }
    /// At the top of `advance`, before anything can return.
    pub(super) fn begin(&mut self, focus: Vec3, misses: usize) {
        self.frame += 1;
        self.views = 0;
        self.focus = focus;
        self.misses = misses;
        self.agree = true;
    }
    /// The candidates in order, just before plan() cuts them.
    pub(super) fn planned(
        &mut self,
        wanted: &[(usize, f32)],
        costs: &[Option<u64>; TILE_COUNT],
        limit: u64,
    ) {
        self.step += 1;
        self.plan_limit = limit;
        let (step, verdicts, mut kept) = (self.step, &mut self.verdicts, 0);
        explain(wanted, costs, limit, |id, why, left| {
            verdicts[id] = Verdict { step, why, left };
            kept += usize::from(why.is_none());
        });
        self.kept = kept;
    }
    /// What plan() really kept. Any difference makes the reasons worthless.
    pub(super) fn checked(&mut self, wanted: &[(usize, f32)]) {
        self.agree &= wanted.len() == self.kept
            && wanted.iter().all(|&(id, _)| {
                let v = self.verdicts[id];
                v.step == self.step && v.why.is_none()
            });
    }
    /// A page is dropped by the latest plan.
    pub(super) fn evicted(&mut self, id: usize) {
        let v = self.verdicts[id];
        let by = if v.step == self.step { v.why.unwrap_or(Why::Unplanned) } else { Why::Far };
        self.lives[id].gone = Some((self.frame, by));
    }
    fn why<G>(&self, s: &Stream<G>, id: usize, focus: Vec3) -> Why {
        let v = self.verdicts[id];
        if s.stopped {
            Why::Stopped
        } else if self.step == 0 || v.step != self.step {
            if focus == self.focus { Why::Unplanned } else { Why::Elsewhere }
        } else if let Some(why) = v.why {
            why
        } else if s.limit < self.plan_limit {
            Why::Failed
        } else if s.batch.iter().any(|b| b.0 == id) {
            Why::Held
        } else if s.jobs.contains(&id) {
            Why::Flight
        } else {
            Why::Queued
        }
    }
    /// Once for each main view, after the renderer chose its tiles.
    pub(super) fn scan<G>(&mut self, s: &Stream<G>, tiles: &[Tile], v: &View) {
        let first = self.views == 0;
        self.scans += u32::from(first);
        let (draw, view) = (self.scans - 2, self.views);
        self.views += 1;
        let eye = v.origin + v.eye;
        let start = self.rows.len();
        let mut full = false;
        let mut f = Frame {
            draw,
            view,
            frame: self.frame,
            ok: true,
            fine: 0,
            far: 0,
            far_trees: 0,
            missing: 0,
            drawn: 0,
            boxed: 0,
            trees: 0,
            by: [0; WHY.len()],
            charged: s.bytes,
            limit: s.limit,
            failed: s.limit < self.limit,
            counter: s.misses - self.misses,
            focus: v.focus,
            eye,
            origin: v.origin,
            cutoff: v.cutoff,
            size: v.size,
            vp: v.vp,
        };
        for t in tiles {
            // Both tests repeat the renderer, operation for operation.
            let near = (t.center - v.focus).length_squared() < DETAIL * DETAIL;
            let center = t.center - v.origin;
            let drawn = (center - v.eye).length_squared() <= (v.cutoff + t.radius).powi(2)
                && v.planes.iter().all(|p| p.dot(center.extend(1.)) >= -t.radius);
            if near && s.active.contains_key(&t.id) {
                f.fine += u32::from(drawn);
                continue;
            }
            f.far += u32::from(drawn && !near);
            if !near && !drawn {
                continue;
            }
            let area = bounds(t);
            let reach = nearest(eye, area);
            let trees = reach < TREES;
            let boxed = drawn && on_screen(&v.planes, v.origin, area);
            let why = if near {
                let why = self.why(s, t.id, v.focus);
                f.missing += 1;
                f.drawn += u32::from(drawn);
                f.boxed += u32::from(boxed);
                f.trees += u32::from(boxed && trees);
                f.by[why as usize] += 1;
                if first {
                    let l = &mut self.lives[t.id];
                    if l.seen + 1 != self.scans {
                        l.since = draw;
                        l.episode += 1;
                    }
                    l.seen = self.scans;
                }
                why
            } else if boxed && trees {
                f.far_trees += 1;
                Why::Far
            } else {
                continue;
            };
            if self.rows.len() == ROWS {
                full = true;
                continue;
            }
            let (life, verdict) = (self.lives[t.id], self.verdicts[t.id]);
            self.rows.push(Row {
                draw,
                view,
                id: t.id as u32,
                why,
                drawn,
                boxed,
                trees,
                shadow: (t.center - eye).with_y(0.).length() < SHADOW,
                center: t.center.distance(v.focus),
                nearest: reach,
                need: s.costs[t.id],
                left: (self.step > 0 && verdict.step == self.step).then_some(verdict.left),
                since: life.since,
                episode: life.episode,
                gone: life.gone,
            });
        }
        // The stream does not count once its worker is gone, and it counted
        // around its own focus.
        let counted = s.stopped || v.focus != self.focus || f.counter == f.missing as usize;
        f.ok = self.agree
            && counted
            && f.fine as usize == v.fine
            && f.by[Why::Unplanned as usize] == 0;
        // Never leave half a frame behind.
        if full || self.frames.len() == FRAMES {
            self.rows.truncate(start);
            self.lost[usize::from(full)] += 1;
            return;
        }
        self.frames.push(f);
    }
    pub(super) fn write_frames(&self, out: &mut impl Write) -> io::Result<()> {
        write!(out, "draw,view,frame,ok,fine,far,far_trees,missing,drawn,boxed,trees")?;
        for (_, name) in &WHY[1..] {
            write!(out, ",{name}")?;
        }
        write!(out, ",charged,limit,lowered,counter")?;
        for name in ["focus", "eye", "origin"] {
            write!(out, ",{name}_x,{name}_y,{name}_z")?;
        }
        write!(out, ",cutoff,width,height")?;
        for i in 0..16 {
            write!(out, ",vp{i}")?;
        }
        writeln!(out)?;
        for f in &self.frames {
            write!(
                out,
                "{},{},{},{},{},{},{},{},{},{},{}",
                f.draw,
                f.view,
                f.frame,
                u8::from(f.ok),
                f.fine,
                f.far,
                f.far_trees,
                f.missing,
                f.drawn,
                f.boxed,
                f.trees
            )?;
            for n in &f.by[1..] {
                write!(out, ",{n}")?;
            }
            write!(out, ",{},{},{},{}", f.charged, f.limit, u8::from(f.failed), f.counter)?;
            for p in [f.focus, f.eye, f.origin] {
                write!(out, ",{},{},{}", p.x, p.y, p.z)?;
            }
            write!(out, ",{},{},{}", f.cutoff, f.size[0], f.size[1])?;
            for v in f.vp.to_cols_array() {
                write!(out, ",{v}")?;
            }
            writeln!(out)?;
        }
        Ok(())
    }
    pub(super) fn write_rows(&self, out: &mut impl Write) -> io::Result<()> {
        writeln!(
            out,
            "draw,view,tile,name,why,drawn,boxed,trees,shadow,center_m,nearest_m,\
             need,left,since,episode,gone,by"
        )?;
        let number = |v: Option<u64>| v.map_or(String::new(), |v| v.to_string());
        for r in &self.rows {
            let (gone, by) = r.gone.map_or((None, "never"), |(at, why)| {
                (Some(u64::from(at)), WHY[why as usize].1)
            });
            writeln!(
                out,
                "{},{},{},{},{},{},{},{},{},{:.1},{:.1},{},{},{},{},{},{by}",
                r.draw,
                r.view,
                r.id,
                name(r.id as usize),
                WHY[r.why as usize].1,
                u8::from(r.drawn),
                u8::from(r.boxed),
                u8::from(r.trees),
                u8::from(r.shadow),
                r.center,
                r.nearest,
                number(r.need),
                number(r.left),
                r.since,
                r.episode,
                number(gone),
            )?;
        }
        Ok(())
    }
    pub(super) fn save(&self, prefix: &str) -> io::Result<()> {
        let file = |name: &str| fs::File::create(format!("{prefix}-{name}")).map(BufWriter::new);
        let mut out = file("frames.csv")?;
        self.write_frames(&mut out)?;
        out.flush()?;
        let mut out = file("tiles.csv")?;
        self.write_rows(&mut out)?;
        out.flush()?;
        // Last, so that its presence means the other two are complete.
        let mut out = file("scene.txt")?;
        write!(out, "{}lost_frames={}\nlost_rows={}\n", self.scene, self.lost[0], self.lost[1])?;
        out.flush()
    }
}
impl Drop for Gaps {
    fn drop(&mut self) {
        if let Some(prefix) = &self.prefix {
            let bad = self.frames.iter().filter(|f| !f.ok).count();
            match self.save(prefix) {
                Ok(()) => eprintln!(
                    "D03G {} views, {} rows, {bad} inconsistent, {:?} lost: {prefix}",
                    self.frames.len(),
                    self.rows.len(),
                    self.lost
                ),
                Err(e) => eprintln!("D03G could not write {prefix}: {e}"),
            }
        }
    }
}

#[cfg(test)]
#[path = "gaps_tests.rs"]
mod tests;
