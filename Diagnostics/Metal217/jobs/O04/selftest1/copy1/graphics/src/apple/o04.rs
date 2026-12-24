//! O04 · per-ticket ledger for terrain stream jobs. Metal217 diagnostic copies only.
//!
//! Observe only. It never changes planning, requests, uploads, eviction,
//! drawing, shaders or images. Off unless O04_OUT is "1" (write into NORA_OUT)
//! or names an existing directory. Independent of TILE04_OUT. Files are
//! created with create_new and never overwritten.
//!
//! o04_jobs.csv    one row per ticket, written once the render thread and the
//!                 worker are both done with it
//! o04_frames.csv  one row per measured frame: exact miss split, open tickets,
//!                 probe cost per thread
//! o04_error.txt   only if the ledger stopped (pairing mismatch, write error)
//!
//! Ticket q<n> is the n-th successful try_send on the request channel. Both
//! channels are FIFO with one producer and one consumer, so the n-th send, the
//! n-th worker receive and the n-th completion taken by the render thread are
//! the same job. Every pairing is checked against the tile id; a mismatch stops
//! the ledger instead of guessing. s<n> is the n-th inline generation during
//! settle (no channel, no queue time). Tickets never repeat within a process.
//!
//! Every duration is the difference of two Instants of the same ticket, taken
//! where the event happens and outside the probe lock, with endpoints chosen so
//! causality makes it non-negative (queue = worker receive - start of try_send,
//! ready = render take - start of the worker's handoff). No duration is derived
//! from logged relative times or from another row. A negative difference is
//! never clamped: the field stays empty and `err` names it.
use super::geometry::{Stream, DETAIL};
use crate::world::Tile;
use glam::Vec3;
use std::{
    collections::{BTreeMap, HashSet},
    error::Error,
    fmt::{Display, Write as _},
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    path::{Path, PathBuf},
    sync::{Mutex, OnceLock},
    time::{Duration, Instant},
};

type R = Result<(), Box<dyn Error>>;

const JOB_HEAD: &str = "ticket,kind,id,send_adv,take_adv,send_t_ms,send_try_us,queue_us,\
recv_probe_us,gen_us,probe_gap_us,handoff_us,ready_us,total_us,outcome,charged,upload_us,\
left_plan_adv,reentered,err\n";
const FRAME_HEAD: &str = "frame_seq,adv,t_ms,need,miss,miss_queued,miss_gen,miss_ready,\
miss_rejected,miss_blocked,miss_unplanned,miss_other,full_last,sent_last,taken_last,settle_last,\
open,render_prev_us,render_wait_prev_us,worker_prev_us,worker_wait_prev_us,self_wait_us,self_us,\
open_tickets,miss_ids\n";

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Stage {
    Sent,
    Recv,
    Handed,
    Taken,
}

impl Stage {
    fn letter(self) -> char {
        match self {
            Stage::Sent => 's',
            Stage::Recv => 'r',
            Stage::Handed => 'h',
            Stage::Taken => 't',
        }
    }
}

struct Job {
    kind: char,
    n: u64,
    id: usize,
    stage: Stage,
    send_adv: Option<u64>,
    take_adv: Option<u64>,
    send_t_ms: Option<f64>,
    send_begin: Option<Instant>,
    send_end: Option<Instant>,
    recv: Option<Instant>,
    gen_begin: Option<Instant>,
    gen_end: Option<Instant>,
    hand_begin: Option<Instant>,
    hand_end: Option<Instant>,
    take: Option<Instant>,
    worker_done: bool,
    outcome: Option<String>,
    charged: u64,
    upload: Option<Duration>,
    left_plan_adv: Option<u64>,
    reentered: bool,
}

impl Job {
    fn new(kind: char, n: u64, id: usize) -> Self {
        Self {
            kind,
            n,
            id,
            stage: Stage::Sent,
            send_adv: None,
            take_adv: None,
            send_t_ms: None,
            send_begin: None,
            send_end: None,
            recv: None,
            gen_begin: None,
            gen_end: None,
            hand_begin: None,
            hand_end: None,
            take: None,
            worker_done: false,
            outcome: None,
            charged: 0,
            upload: None,
            left_plan_adv: None,
            reentered: false,
        }
    }
}

enum Current {
    Chan(u64),
    Inline(Job),
}

/// Result of one try_send, as seen by the render thread.
pub(super) enum Sent {
    Ok,
    Full,
    Gone,
}

#[derive(Clone, Copy)]
enum Side {
    Render,
    Worker,
}

struct Ledger {
    dir: PathBuf,
    jobs: BufWriter<File>,
    frames: BufWriter<File>,
    epoch: Instant,
    adv: u64,
    frame: u64,
    streams: u32,
    sent: u64,
    taken: u64,
    inline: u64,
    open: BTreeMap<u64, Job>,
    current: Option<Current>,
    rejected_cur: HashSet<usize>,
    rejected_last: HashSet<usize>,
    full_cur: u32,
    full_last: u32,
    sent_cur: u32,
    sent_last: u32,
    taken_cur: u32,
    taken_last: u32,
    settle_last: bool,
    render_spent: Duration,
    render_wait: Duration,
    worker_spent: Duration,
    worker_wait: Duration,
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

fn opt<T: Display>(v: Option<T>) -> String {
    v.map_or_else(String::new, |v| v.to_string())
}

fn us(d: Duration) -> String {
    format!("{:.1}", d.as_secs_f64() * 1e6)
}

/// b - a for two Instants of one ticket. Empty and flagged when b < a.
fn span(a: Option<Instant>, b: Option<Instant>, err: &mut String, name: &str) -> String {
    let (Some(a), Some(b)) = (a, b) else {
        return String::new();
    };
    match b.checked_duration_since(a) {
        Some(d) => us(d),
        None => {
            if !err.is_empty() {
                err.push(';');
            }
            err.push_str(name);
            String::new()
        }
    }
}

impl Ledger {
    fn open() -> Option<Self> {
        let raw = std::env::var_os("O04_OUT").filter(|v| !v.is_empty() && v.as_os_str() != "0")?;
        let dir = if raw == "1" {
            match std::env::var_os("NORA_OUT") {
                Some(d) => PathBuf::from(d),
                None => {
                    eprintln!("O04_OUT=1 without NORA_OUT, ledger off");
                    return None;
                }
            }
        } else {
            PathBuf::from(raw)
        };
        if !dir.is_dir() {
            eprintln!("O04 {dir:?} is not a directory, ledger off");
            return None;
        }
        let opened = create(&dir, "o04_jobs.csv", JOB_HEAD)
            .and_then(|j| create(&dir, "o04_frames.csv", FRAME_HEAD).map(|f| (j, f)));
        match opened {
            Ok((jobs, frames)) => {
                eprintln!("O04 ledger on, writing {dir:?}");
                Some(Self {
                    dir,
                    jobs,
                    frames,
                    epoch: Instant::now(),
                    adv: 0,
                    frame: 0,
                    streams: 0,
                    sent: 0,
                    taken: 0,
                    inline: 0,
                    open: BTreeMap::new(),
                    current: None,
                    rejected_cur: HashSet::new(),
                    rejected_last: HashSet::new(),
                    full_cur: 0,
                    full_last: 0,
                    sent_cur: 0,
                    sent_last: 0,
                    taken_cur: 0,
                    taken_last: 0,
                    settle_last: false,
                    render_spent: Duration::ZERO,
                    render_wait: Duration::ZERO,
                    worker_spent: Duration::ZERO,
                    worker_wait: Duration::ZERO,
                    failed: false,
                })
            }
            Err(e) => {
                eprintln!("O04 {dir:?}: {e}, ledger off");
                None
            }
        }
    }

    fn ms(&self, t: Instant) -> f64 {
        t.saturating_duration_since(self.epoch).as_secs_f64() * 1e3
    }

    fn stop(&mut self, why: &str) {
        eprintln!("O04 ledger stopped: {why}");
        self.failed = true;
        let _ = self.jobs.flush();
        let _ = self.frames.flush();
        if let Ok(mut f) = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(self.dir.join("o04_error.txt"))
        {
            let _ = writeln!(f, "adv {} frame {}: {why}", self.adv, self.frame);
        }
    }

    /// Write a channel ticket once both threads are done with it.
    fn finish(&mut self, n: u64) -> R {
        let done = self
            .open
            .get(&n)
            .is_some_and(|j| j.worker_done && j.outcome.is_some());
        if done {
            if let Some(job) = self.open.remove(&n) {
                self.write_job(&job)?;
            }
        }
        Ok(())
    }

    fn write_job(&mut self, j: &Job) -> R {
        let mut err = String::new();
        let send_try = span(j.send_begin, j.send_end, &mut err, "send_try");
        let queue = span(j.send_begin, j.recv, &mut err, "queue");
        let recv_probe = span(j.recv, j.gen_begin, &mut err, "recv_probe");
        let gen = span(j.gen_begin, j.gen_end, &mut err, "gen");
        let gap = span(j.gen_end, j.hand_begin, &mut err, "probe_gap");
        let handoff = span(j.hand_begin, j.hand_end, &mut err, "handoff");
        let ready = span(j.hand_begin, j.take, &mut err, "ready");
        let total = span(j.send_begin, j.take, &mut err, "total");
        let send_t = j.send_t_ms.map(|t| format!("{t:.3}"));
        writeln!(
            self.jobs,
            "{}{},{},{},{},{},{},{send_try},{queue},{recv_probe},{gen},{gap},{handoff},{ready},{total},\
{},{},{},{},{},{err}",
            j.kind,
            j.n,
            j.kind,
            j.id,
            opt(j.send_adv),
            opt(j.take_adv),
            opt(send_t),
            j.outcome.as_deref().unwrap_or(""),
            j.charged,
            opt(j.upload.map(us)),
            opt(j.left_plan_adv),
            u8::from(j.reentered),
        )?;
        Ok(())
    }

    /// The upload decision for the ticket the render thread is holding.
    fn resolve(&mut self, id: usize, outcome: &str, bytes: u64, took: Option<Duration>) -> R {
        match self.current.take() {
            Some(Current::Chan(n)) => {
                let job = self.open.get_mut(&n).ok_or("current ticket vanished")?;
                if job.id != id {
                    return Err(format!("q{n}: upload of tile {id}, ticket holds {}", job.id).into());
                }
                job.outcome = Some(outcome.to_string());
                job.charged = bytes;
                job.upload = took;
                self.finish(n)
            }
            Some(Current::Inline(mut job)) => {
                if job.id != id {
                    return Err(format!("s{}: upload of tile {id}, ticket holds {}", job.n, job.id).into());
                }
                job.outcome = Some(outcome.to_string());
                job.charged = bytes;
                job.upload = took;
                self.write_job(&job)
            }
            None => Err(format!("upload of tile {id} without a ticket").into()),
        }
    }
}

fn cell() -> Option<&'static Mutex<Ledger>> {
    static CELL: OnceLock<Option<Mutex<Ledger>>> = OnceLock::new();
    CELL.get_or_init(|| Ledger::open().map(Mutex::new)).as_ref()
}

pub(super) fn on() -> bool {
    cell().is_some()
}

/// `entry` is taken by the caller before the lock, so lock wait is counted.
fn with(side: Side, entry: Instant, f: impl FnOnce(&mut Ledger) -> R) {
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
    let locked = Instant::now();
    let result = f(&mut *p);
    let spent = entry.elapsed();
    let wait = locked.saturating_duration_since(entry);
    match side {
        Side::Render => {
            p.render_spent += spent;
            p.render_wait += wait;
        }
        Side::Worker => {
            p.worker_spent += spent;
            p.worker_wait += wait;
        }
    }
    if let Err(e) = result {
        p.stop(&e.to_string());
    }
}

/// Stream::new. Ordinals are per channel, so a second stream stops the ledger.
pub(super) fn stream_new() {
    with(Side::Render, Instant::now(), |p| {
        p.streams += 1;
        if p.streams > 1 {
            return Err("more than one Stream in this process, ticket ordinals would mix".into());
        }
        Ok(())
    });
}

/// Render thread, right after try_send. `begin` and `end` bracket the call.
pub(super) fn send(id: usize, begin: Instant, end: Instant, sent: Sent) {
    with(Side::Render, end, |p| {
        match sent {
            Sent::Ok => {
                p.sent += 1;
                p.sent_cur += 1;
                let (n, adv, t) = (p.sent, p.adv, p.ms(begin));
                // The worker may already have received it and opened the entry.
                let job = p.open.entry(n).or_insert_with(|| Job::new('q', n, id));
                if job.id != id {
                    return Err(format!("q{n}: render sent tile {id}, worker received {}", job.id).into());
                }
                job.send_adv = Some(adv);
                job.send_t_ms = Some(t);
                job.send_begin = Some(begin);
                job.send_end = Some(end);
            }
            Sent::Full => p.full_cur += 1,
            Sent::Gone => {}
        }
        Ok(())
    });
}

/// Worker thread, right after rx.recv(). `seq` counts receives on the worker.
pub(super) fn received(seq: u64, id: usize, at: Instant) {
    with(Side::Worker, at, |p| {
        let job = p.open.entry(seq).or_insert_with(|| Job::new('q', seq, id));
        if job.id != id {
            return Err(format!("q{seq}: worker received tile {id}, render sent {}", job.id).into());
        }
        job.recv = Some(at);
        job.stage = job.stage.max(Stage::Recv);
        Ok(())
    });
}

/// Worker thread, after tx.send returned. Generation and handoff brackets.
pub(super) fn handed(seq: u64, id: usize, gen_begin: Instant, gen_end: Instant, hand_begin: Instant, hand_end: Instant) {
    with(Side::Worker, hand_end, |p| {
        let job = p.open.get_mut(&seq).ok_or_else(|| format!("q{seq}: handed but never received"))?;
        if job.id != id {
            return Err(format!("q{seq}: worker handed tile {id}, ticket holds {}", job.id).into());
        }
        job.gen_begin = Some(gen_begin);
        job.gen_end = Some(gen_end);
        job.hand_begin = Some(hand_begin);
        job.hand_end = Some(hand_end);
        job.worker_done = true;
        job.stage = job.stage.max(Stage::Handed);
        p.finish(seq)
    });
}

/// Render thread, a finished job was taken. `kept` false: dropped as stale.
pub(super) fn take(id: usize, at: Instant, kept: bool, bytes: u64) {
    with(Side::Render, at, |p| {
        if p.current.is_some() {
            return Err(format!("tile {id} taken before the previous ticket was resolved").into());
        }
        p.taken += 1;
        p.taken_cur += 1;
        let (n, adv) = (p.taken, p.adv);
        let job = p.open.get_mut(&n).ok_or_else(|| format!("q{n}: taken but never sent"))?;
        if job.id != id {
            return Err(format!("q{n}: render took tile {id}, ticket holds {}", job.id).into());
        }
        job.take = Some(at);
        job.take_adv = Some(adv);
        job.stage = Stage::Taken;
        job.charged = bytes;
        if kept {
            // In the plan again after leaving it while in flight.
            if job.left_plan_adv.is_some() {
                job.reentered = true;
            }
            p.current = Some(Current::Chan(n));
            Ok(())
        } else {
            // keep[] is this step's plan, so it may have left during this advance.
            if job.left_plan_adv.is_none() {
                job.left_plan_adv = Some(adv);
            }
            job.outcome = Some("stale".to_string());
            p.finish(n)
        }
    });
}

/// Render thread, settle generated a tile inline (no channel).
pub(super) fn inline(id: usize, begin: Instant, end: Instant) {
    with(Side::Render, end, |p| {
        if p.current.is_some() {
            return Err(format!("inline tile {id} before the previous ticket was resolved").into());
        }
        p.inline += 1;
        let mut job = Job::new('s', p.inline, id);
        job.send_adv = Some(p.adv);
        job.send_t_ms = Some(p.ms(begin));
        job.gen_begin = Some(begin);
        job.gen_end = Some(end);
        job.stage = Stage::Taken;
        p.current = Some(Current::Inline(job));
        Ok(())
    });
}

/// Stream::upload refused the tile. Same reasons and order as TILE04.
pub(super) fn skip(id: usize, bytes: u64, why: &'static str) {
    with(Side::Render, Instant::now(), |p| {
        // "resident": already active, so step() does not mark it rejected.
        if why != "resident" {
            p.rejected_cur.insert(id);
        }
        p.resolve(id, &format!("skip_{why}"), bytes, None)
    });
}

/// Stream::upload tried the GPU upload. `took` brackets Geometry::upload only.
pub(super) fn uploaded(id: usize, charged: u64, took: Option<Duration>, ok: bool) {
    with(Side::Render, Instant::now(), |p| {
        if !ok {
            p.rejected_cur.insert(id);
        }
        p.resolve(id, if ok { "uploaded" } else { "upload_fail" }, charged, took)
    });
}

/// End of Stream::advance. `plan` is the stream's candidate list.
pub(super) fn advance(plan: &[(usize, f32)], settle: bool, steps: u32) {
    let _ = steps;
    with(Side::Render, Instant::now(), |p| {
        if p.current.is_some() {
            return Err("advance ended with an unresolved ticket".into());
        }
        let planned: HashSet<usize> = plan.iter().map(|c| c.0).collect();
        let adv = p.adv;
        for job in p.open.values_mut() {
            if job.stage == Stage::Taken {
                continue;
            }
            if planned.contains(&job.id) {
                if job.left_plan_adv.is_some() {
                    job.reentered = true;
                }
            } else if job.left_plan_adv.is_none() {
                job.left_plan_adv = Some(adv);
            }
        }
        p.rejected_last = std::mem::take(&mut p.rejected_cur);
        p.full_last = std::mem::take(&mut p.full_cur);
        p.sent_last = std::mem::take(&mut p.sent_cur);
        p.taken_last = std::mem::take(&mut p.taken_cur);
        p.settle_last = settle;
        p.adv += 1;
        Ok(())
    });
}

/// One measured frame. `visible` is the main-pass closure, so `need` and
/// `miss` are the same sets TILE04 records.
pub(super) fn frame(stream: &Stream, land: &[Tile], visible: impl Fn(&Tile) -> bool, focus: Vec3) {
    let entry = Instant::now();
    let Some(m) = cell() else {
        return;
    };
    let (jobs, plan) = stream.tile04_sets();
    let mut p = match m.lock() {
        Ok(p) => p,
        Err(poisoned) => poisoned.into_inner(),
    };
    if p.failed {
        return;
    }
    let locked = Instant::now();
    let planned: HashSet<usize> = plan.iter().map(|c| c.0).collect();
    let stages: Vec<(usize, Stage)> = p
        .open
        .values()
        .filter(|j| j.stage < Stage::Taken)
        .map(|j| (j.id, j.stage))
        .collect();
    let detail = DETAIL.powi(2);
    let mut need = 0_u32;
    let mut miss: Vec<usize> = Vec::new();
    // queued, gen, ready, rejected, blocked, unplanned, other
    let mut c = [0_u32; 7];
    for t in land {
        if !visible(t) || t.center.distance_squared(focus) >= detail {
            continue;
        }
        need += 1;
        if stream.active.contains_key(&t.id) {
            continue;
        }
        miss.push(t.id);
        let k = if jobs.contains(&t.id) {
            match stages.iter().find(|s| s.0 == t.id).map(|s| s.1) {
                Some(Stage::Sent) => 0,
                Some(Stage::Recv) => 1,
                Some(Stage::Handed) => 2,
                _ => 6,
            }
        } else if p.rejected_last.contains(&t.id) {
            3
        } else if planned.contains(&t.id) {
            // step() leaves a planned tile unsent only after a full queue.
            if p.full_last > 0 {
                4
            } else {
                6
            }
        } else {
            5
        };
        c[k] += 1;
    }
    let mut open = String::new();
    for j in p.open.values() {
        if !open.is_empty() {
            open.push(';');
        }
        let _ = write!(open, "{}{}:{}:{}", j.kind, j.n, j.id, j.stage.letter());
    }
    let mut ids = String::new();
    for (i, id) in miss.iter().enumerate() {
        if i > 0 {
            ids.push(';');
        }
        let _ = write!(ids, "{id}");
    }
    let render_prev = us(std::mem::take(&mut p.render_spent));
    let render_wait = us(std::mem::take(&mut p.render_wait));
    let worker_prev = us(std::mem::take(&mut p.worker_spent));
    let worker_wait = us(std::mem::take(&mut p.worker_wait));
    let self_wait = us(locked.saturating_duration_since(entry));
    let seq = p.frame;
    let adv = p.adv.saturating_sub(1);
    let t_ms = p.ms(locked);
    let (full, sent, taken, settle) = (p.full_last, p.sent_last, p.taken_last, u8::from(p.settle_last));
    let n_open = p.open.len();
    let n_miss = miss.len();
    // Everything up to here is this row; the write and flush go to the next.
    let write_at = Instant::now();
    let self_us = us(write_at.saturating_duration_since(entry));
    let written = writeln!(
        p.frames,
        "{seq},{adv},{t_ms:.3},{need},{n_miss},{},{},{},{},{},{},{},{full},{sent},{taken},{settle},\
{n_open},{render_prev},{render_wait},{worker_prev},{worker_wait},{self_wait},{self_us},{open},{ids}",
        c[0], c[1], c[2], c[3], c[4], c[5], c[6],
    )
    .and_then(|_| p.frames.flush())
    .and_then(|_| p.jobs.flush());
    p.frame += 1;
    p.render_spent += write_at.elapsed();
    if let Err(e) = written {
        p.stop(&format!("write: {e}"));
    }
}
