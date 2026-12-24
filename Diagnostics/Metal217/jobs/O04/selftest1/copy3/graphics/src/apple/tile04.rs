//! TILE04 · terrain readiness probe for Metal217 diagnostic copies. Observe only.
//!
//! Off unless TILE04_OUT is "1" (write into NORA_OUT) or names an existing
//! directory. It never changes planning, requests, uploads, eviction, drawing,
//! shaders or images. Files are created with create_new and never overwritten.
//! One process-wide probe: the Nora harness builds exactly one Scene.
//!
//! tile04_frames.csv  one row per measured encode_snapshot (the presented frame)
//! tile04_events.csv  want_in/want_out/request/queue_full/gen_done/complete/
//!                    upload/upload_fail/skip/evict/resident/settle
//! tile04_static.csv  terrain and city tile bounds, written once
//!
//! "need" = exactly the main-pass rule for fine terrain: visible(&clip, t) and
//! |t.center - focus| < DETAIL. A needed tile without a resident page is drawn
//! from the base survey (degraded), and that is the only thing called "miss".
//! Stream::pending() is recorded but is never treated as lateness.
use super::geometry::{Geometry, Stream, DETAIL};
use crate::world::Tile;
use glam::{Mat4, Vec3};
use std::{
    collections::{HashMap, HashSet},
    fmt::Write as _,
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    path::{Path, PathBuf},
    sync::{Mutex, OnceLock},
    time::{Duration, Instant},
};

pub(super) const NEAR: u8 = 1;
pub(super) const AHEAD: u8 = 2;
pub(super) const HOLD: u8 = 4;
// Terrain pages are 1024 m survey squares (world::SIDE grid).
const HALF: f32 = 512.;
// Foliage sunlight key radius margin, as in Scene::encode_snapshot.
const FOLIAGE: f32 = 1250.;

const FRAME_HEAD: &str = "frame_seq,adv,t_ms,period,direct,px,py,pz,vx,vy,vz,ex,ey,ez,\
need,fine,fine_drawn,need_cov,miss,miss_cov,miss_inflight,miss_queued,miss_unplanned,\
fol_need,fol_miss,city_vis,city_drawn,bldg_on_miss,wanted,jobs,active,bytes,limit,pending,\
stopped,active_hash,probe_us,need_ids,miss_ids,bldg_miss_ids\n";
const EVENT_HEAD: &str = "adv,t_ms,event,id,bytes,dur_us,info\n";
const STATIC_HEAD: &str = "kind,page,id,cx,cy,cz,radius,reach\n";

/// Read-only snapshot of the stream after one advance.
pub(super) struct StreamView<'a> {
    /// (id, NEAR|AHEAD|HOLD, distance to p, distance to the 1.15 s point)
    pub(super) wanted: Vec<(usize, u8, f32, f32)>,
    pub(super) jobs: &'a HashSet<usize>,
    /// (id, charged bytes), sorted by id
    pub(super) active: Vec<(usize, u64)>,
}

struct Probe {
    dir: PathBuf,
    frames: BufWriter<File>,
    events: BufWriter<File>,
    epoch: Instant,
    /// Index of the advance in progress; frame rows name the one before them.
    adv: u64,
    frame: u64,
    wanted: HashMap<usize, u8>,
    jobs: HashSet<usize>,
    active: HashMap<usize, u64>,
    static_done: bool,
    spent: Duration,
    failed: bool,
}

fn create(dir: &Path, name: &str, head: &str) -> std::io::Result<BufWriter<File>> {
    let file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dir.join(name))?;
    let mut out = BufWriter::new(file);
    out.write_all(head.as_bytes())?;
    Ok(out)
}

impl Probe {
    fn open() -> Option<Self> {
        let raw = std::env::var_os("TILE04_OUT").filter(|v| !v.is_empty() && v.as_os_str() != "0")?;
        let dir = if raw == "1" {
            match std::env::var_os("NORA_OUT") {
                Some(d) => PathBuf::from(d),
                None => {
                    eprintln!("TILE04_OUT=1 without NORA_OUT, probe off");
                    return None;
                }
            }
        } else {
            PathBuf::from(raw)
        };
        if !dir.is_dir() {
            eprintln!("TILE04 {dir:?} is not a directory, probe off");
            return None;
        }
        let opened = create(&dir, "tile04_frames.csv", FRAME_HEAD)
            .and_then(|f| create(&dir, "tile04_events.csv", EVENT_HEAD).map(|e| (f, e)));
        match opened {
            Ok((frames, events)) => {
                eprintln!("TILE04 probe on, writing {dir:?}");
                Some(Self {
                    dir,
                    frames,
                    events,
                    epoch: Instant::now(),
                    adv: 0,
                    frame: 0,
                    wanted: HashMap::new(),
                    jobs: HashSet::new(),
                    active: HashMap::new(),
                    static_done: false,
                    spent: Duration::ZERO,
                    failed: false,
                })
            }
            Err(e) => {
                eprintln!("TILE04 {dir:?}: {e}, probe off");
                None
            }
        }
    }
    fn event(
        &mut self,
        event: &str,
        id: usize,
        bytes: u64,
        dur: Duration,
        info: &str,
    ) -> std::io::Result<()> {
        let t = self.epoch.elapsed().as_secs_f64() * 1e3;
        writeln!(
            self.events,
            "{},{t:.3},{event},{id},{bytes},{:.1},{info}",
            self.adv,
            dur.as_secs_f64() * 1e6
        )
    }
}

fn cell() -> Option<&'static Mutex<Probe>> {
    static CELL: OnceLock<Option<Mutex<Probe>>> = OnceLock::new();
    CELL.get_or_init(|| Probe::open().map(Mutex::new)).as_ref()
}

pub(super) fn on() -> bool {
    cell().is_some()
}

fn with(f: impl FnOnce(&mut Probe) -> std::io::Result<()>) {
    let Some(m) = cell() else {
        return;
    };
    let mut p = match m.lock() {
        Ok(p) => p,
        Err(poisoned) => poisoned.into_inner(),
    };
    if p.failed {
        return;
    }
    let began = Instant::now();
    let result = f(&mut *p);
    p.spent += began.elapsed();
    if let Err(e) = result {
        eprintln!("TILE04 write failed, probe off: {e}");
        p.failed = true;
    }
}

fn reasons(why: u8) -> String {
    let mut s = String::new();
    for (bit, c) in [(NEAR, 'n'), (AHEAD, 'a'), (HOLD, 'h')] {
        if why & bit != 0 {
            s.push(c);
        }
    }
    if s.is_empty() {
        s.push('-');
    }
    s
}

/// Worker thread, after generating one tile.
pub(super) fn generated(id: usize, made: Duration) {
    with(|p| p.event("gen_done", id, 0, made, ""));
}
/// Render thread, a finished job was taken. `kept` false: dropped as stale.
pub(super) fn complete(id: usize, made: Duration, kept: bool, bytes: u64) {
    with(|p| p.event("complete", id, bytes, made, if kept { "kept" } else { "stale" }));
}
pub(super) fn queue_full(id: usize) {
    with(|p| p.event("queue_full", id, 0, Duration::ZERO, ""));
}
pub(super) fn skip(id: usize, bytes: u64, reason: &'static str) {
    with(|p| p.event("skip", id, bytes, Duration::ZERO, reason));
}
pub(super) fn uploaded(id: usize, charged: u64, took: Duration, resident: Option<u64>) {
    with(|p| match resident {
        Some(r) => p.event("upload", id, charged, took, &r.to_string()),
        None => p.event("upload_fail", id, charged, took, ""),
    });
}

/// End of Stream::advance: diff plan, jobs and residency.
pub(super) fn advance(view: &StreamView<'_>, settle: bool, steps: u32) {
    with(|p| {
        let now: HashMap<usize, u8> = view.wanted.iter().map(|w| (w.0, w.1)).collect();
        for &(id, why, dist, ahead) in &view.wanted {
            if !p.wanted.contains_key(&id) {
                let info = format!("{}:{dist:.0}:{ahead:.0}", reasons(why));
                p.event("want_in", id, 0, Duration::ZERO, &info)?;
            }
        }
        let mut gone: Vec<usize> = p.wanted.keys().filter(|id| !now.contains_key(*id)).copied().collect();
        gone.sort_unstable();
        for id in gone {
            p.event("want_out", id, 0, Duration::ZERO, "")?;
        }
        p.wanted = now;
        let mut fresh: Vec<usize> = view.jobs.iter().filter(|id| !p.jobs.contains(*id)).copied().collect();
        fresh.sort_unstable();
        for id in fresh {
            p.event("request", id, 0, Duration::ZERO, "")?;
        }
        p.jobs = view.jobs.clone();
        let act: HashMap<usize, u64> = view.active.iter().copied().collect();
        let mut left: Vec<(usize, u64)> = p
            .active
            .iter()
            .filter(|(id, _)| !act.contains_key(*id))
            .map(|(&id, &b)| (id, b))
            .collect();
        left.sort_unstable();
        for (id, bytes) in left {
            p.event("evict", id, bytes, Duration::ZERO, "")?;
        }
        for &(id, bytes) in &view.active {
            if !p.active.contains_key(&id) {
                // Cross-check of the upload hook, same advance.
                p.event("resident", id, bytes, Duration::ZERO, "")?;
            }
        }
        p.active = act;
        if settle {
            p.event("settle", steps as usize, 0, Duration::ZERO, "")?;
        }
        p.adv += 1;
        Ok(())
    });
}

/// Bounding-sphere screen fraction, clipped to the viewport. An upper-bound
/// estimate: overlaps and depth occlusion are not removed. 0 when the sphere
/// lies wholly behind the eye plane, 1 when it straddles it.
fn coverage(vp: Mat4, c: Vec3, r: f32, sx: f32, sy: f32) -> f32 {
    let clip = vp * c.extend(1.);
    if clip.w < -r {
        return 0.;
    }
    if clip.w <= r {
        return 1.;
    }
    let (x, y) = (clip.x / clip.w, clip.y / clip.w);
    let (rx, ry) = (r * sx / clip.w, r * sy / clip.w);
    let w = ((x + rx).min(1.) - (x - rx).max(-1.)).max(0.);
    let h = ((y + ry).min(1.) - (y - ry).max(-1.)).max(0.);
    (w * h * 0.25 * std::f32::consts::FRAC_PI_4).min(1.)
}

fn ids(list: &[usize]) -> String {
    let mut s = String::new();
    for (i, id) in list.iter().enumerate() {
        if i > 0 {
            s.push(';');
        }
        let _ = write!(s, "{id}");
    }
    s
}

fn write_static(dir: &Path, land: &[Tile], city: &[Geometry]) -> std::io::Result<()> {
    let mut f = create(dir, "tile04_static.csv", STATIC_HEAD)?;
    for t in land {
        let c = t.center;
        writeln!(f, "terrain,-1,{},{},{},{},{},{}", t.id, c.x, c.y, c.z, t.radius, t.reach)?;
    }
    for (page, m) in city.iter().enumerate() {
        for t in &m.scenery {
            let c = t.center;
            writeln!(f, "city,{page},{},{},{},{},{},{}", t.id, c.x, c.y, c.z, t.radius, t.reach)?;
        }
    }
    f.flush()
}

/// One presented (measured) frame. `visible` and `drawn` are the main pass
/// closures themselves, so the predicate cannot drift from the draw.
#[allow(clippy::too_many_arguments)]
pub(super) fn frame(
    stream: &Stream,
    land: &[Tile],
    city: &[Geometry],
    visible: impl Fn(&Tile) -> bool,
    drawn: impl Fn(&Tile) -> bool,
    vp: Mat4,
    pose_p: Vec3,
    pose_v: Vec3,
    camera: Vec3,
    focus: Vec3,
    period: u8,
    direct: bool,
    fine_drawn: usize,
) {
    let (jobs, wanted) = stream.tile04_sets();
    let pending = stream.pending();
    with(|p| {
        if !p.static_done {
            p.static_done = true;
            write_static(&p.dir, land, city)?;
        }
        let sx = vp.row(0).truncate().length();
        let sy = vp.row(1).truncate().length();
        let planned: HashSet<usize> = wanted.iter().map(|w| w.0).collect();
        let detail = DETAIL.powi(2);
        let (mut need, mut miss) = (Vec::new(), Vec::new());
        let (mut need_cov, mut miss_cov) = (0_f64, 0_f64);
        let (mut inflight, mut queued, mut unplanned) = (0_u32, 0_u32, 0_u32);
        let mut missing: Vec<&Tile> = Vec::new();
        for t in land {
            if !visible(t) || t.center.distance_squared(focus) >= detail {
                continue;
            }
            need.push(t.id);
            let cov = f64::from(coverage(vp, t.center - pose_p, t.radius, sx, sy));
            need_cov += cov;
            if stream.active.contains_key(&t.id) {
                continue;
            }
            miss.push(t.id);
            missing.push(t);
            miss_cov += cov;
            if jobs.contains(&t.id) {
                inflight += 1;
            } else if planned.contains(&t.id) {
                queued += 1;
            } else {
                unplanned += 1;
            }
        }
        let (mut fol_need, mut fol_miss) = (0_u32, 0_u32);
        for t in land {
            if t.center.distance_squared(camera) <= (t.radius + FOLIAGE).powi(2) {
                fol_need += 1;
                if !stream.active.contains_key(&t.id) {
                    fol_miss += 1;
                }
            }
        }
        let (mut city_vis, mut city_drawn, mut on_miss) = (0_u32, 0_u32, 0_u32);
        let mut under: Vec<usize> = Vec::new();
        for m in city {
            for t in &m.scenery {
                if !visible(t) {
                    continue;
                }
                city_vis += 1;
                if !drawn(t) {
                    continue;
                }
                city_drawn += 1;
                for g in &missing {
                    if (t.center.x - g.center.x).abs() <= HALF && (t.center.z - g.center.z).abs() <= HALF {
                        on_miss += 1;
                        if !under.contains(&g.id) {
                            under.push(g.id);
                        }
                    }
                }
            }
        }
        under.sort_unstable();
        let mut keys: Vec<usize> = stream.active.keys().copied().collect();
        keys.sort_unstable();
        let mut hash: u64 = 0xcbf2_9ce4_8422_2325;
        for id in &keys {
            for b in (*id as u64).to_le_bytes() {
                hash = (hash ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3);
            }
        }
        let (bytes, limit, stopped) = stream.tile04_budget();
        let t_ms = p.epoch.elapsed().as_secs_f64() * 1e3;
        let probe_us = std::mem::take(&mut p.spent).as_secs_f64() * 1e6;
        let seq = p.frame;
        let adv = p.adv.saturating_sub(1);
        let direct = u8::from(direct);
        let [px, py, pz] = pose_p.to_array();
        let [vx, vy, vz] = pose_v.to_array();
        let [ex, ey, ez] = camera.to_array();
        let (n_need, n_miss) = (need.len(), miss.len());
        let n_fine = n_need - n_miss;
        let (n_wanted, n_jobs, n_active) = (planned.len(), jobs.len(), keys.len());
        let pending = u8::from(pending);
        let stopped = u8::from(stopped);
        let (need_ids, miss_ids, under_ids) = (ids(&need), ids(&miss), ids(&under));
        writeln!(
            p.frames,
            "{seq},{adv},{t_ms:.3},{period},{direct},{px},{py},{pz},{vx},{vy},{vz},{ex},{ey},{ez},\
{n_need},{n_fine},{fine_drawn},{need_cov:.6},{n_miss},{miss_cov:.6},{inflight},{queued},{unplanned},\
{fol_need},{fol_miss},{city_vis},{city_drawn},{on_miss},{n_wanted},{n_jobs},{n_active},{bytes},{limit},\
{pending},{stopped},{hash:016x},{probe_us:.1},{need_ids},{miss_ids},{under_ids}"
        )?;
        p.frame += 1;
        p.frames.flush()?;
        p.events.flush()
    });
}

