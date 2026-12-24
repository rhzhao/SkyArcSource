#!/usr/bin/env python3
"""Materials 211 · STREAM (05): per-advance terrain streaming probe.

apply(root) rewrites only root/graphics/src/apple/geometry.rs of a temporary
copy of the repository. With SKYARC_STREAM211=<csv path> set at run time, every
Stream::advance appends one CSV row: generation (worker and inline settle),
queue wait, uploads, evictions, stale jobs, requests and bytes. Unset, no file
is opened, no clock is read and residency, budget and draw order are unchanged.

Standalone: python3 -B patch.py ROOT
"""
import pathlib
import sys

TARGET = ("graphics", "src", "apple", "geometry.rs")
MARK = "SKYARC_STREAM211"

PROBE = r'''
// Materials 211 STREAM probe. Off unless SKYARC_STREAM211 names a CSV path.
// One row per Stream::advance. It observes and never alters residency.
// disk_read_bytes is 0 by construction: release streaming expands embedded
// survey data and opens no file.
#[derive(Default)]
struct StreamRow {
    wait_ns: u64,
    gen_worker: u64,
    gen_worker_ns: u64,
    gen_inline: u64,
    gen_inline_ns: u64,
    stale: u64,
    stale_ns: u64,
    uploads: u64,
    upload_ns: u64,
    upload_resident: u64,
    upload_charged: u64,
    upload_skipped: u64,
    upload_failed: u64,
    rejected: u64,
    evicted: u64,
    evicted_bytes: u64,
    requested: u64,
    queue_full: u64,
}
struct StreamProbe {
    out: std::io::BufWriter<std::fs::File>,
    epoch: Instant,
    seq: u64,
    row: StreamRow,
}
fn ns(d: Duration) -> u64 {
    u64::try_from(d.as_nanos()).unwrap_or(u64::MAX)
}
fn us(ns: u64) -> f64 {
    ns as f64 / 1000.
}
impl StreamProbe {
    const HEAD: &'static str = "seq,t_ms,settle,steps,advance_us,disk_read_bytes,wait_us,\
gen_worker,gen_worker_us,gen_inline,gen_inline_us,stale,stale_gen_us,uploads,upload_us,\
upload_resident_bytes,upload_charged_bytes,upload_skipped,upload_failed,rejected,evicted,\
evicted_bytes,requested,queue_full,jobs_in_flight,active,charged_bytes,limit_bytes,pending,stopped\n";
    fn open() -> Option<Self> {
        use std::io::Write;
        let path = std::env::var_os("SKYARC_STREAM211").filter(|p| !p.is_empty())?;
        let opened = std::fs::File::create(&path).map(std::io::BufWriter::new);
        match opened.and_then(|mut out| out.write_all(Self::HEAD.as_bytes()).map(|()| out)) {
            Ok(out) => Some(Self {
                out,
                epoch: Instant::now(),
                seq: 0,
                row: StreamRow::default(),
            }),
            Err(e) => {
                eprintln!("SKYARC_STREAM211 {path:?}: {e}");
                None
            }
        }
    }
    #[allow(clippy::too_many_arguments)]
    fn emit(
        &mut self,
        settle: bool,
        steps: u32,
        began: Instant,
        jobs: usize,
        active: usize,
        bytes: u64,
        limit: u64,
        pending: bool,
        stopped: bool,
    ) -> std::io::Result<()> {
        use std::io::Write;
        let r = std::mem::take(&mut self.row);
        let t_ms = began.saturating_duration_since(self.epoch).as_secs_f64() * 1000.;
        writeln!(
            self.out,
            "{},{t_ms:.3},{},{steps},{:.1},0,{:.1},{},{:.1},{},{:.1},{},{:.1},{},{:.1},{},{},{},{},{},{},{},{},{},{jobs},{active},{bytes},{limit},{},{}",
            self.seq,
            u8::from(settle),
            us(ns(began.elapsed())),
            us(r.wait_ns),
            r.gen_worker,
            us(r.gen_worker_ns),
            r.gen_inline,
            us(r.gen_inline_ns),
            r.stale,
            us(r.stale_ns),
            r.uploads,
            us(r.upload_ns),
            r.upload_resident,
            r.upload_charged,
            r.upload_skipped,
            r.upload_failed,
            r.rejected,
            r.evicted,
            r.evicted_bytes,
            r.requested,
            r.queue_full,
            u8::from(pending),
            u8::from(stopped),
        )?;
        self.seq += 1;
        self.out.flush()
    }
}
'''

EDITS = [
    (
        "    sync::mpsc::{sync_channel, Receiver, SyncSender, TryRecvError, TrySendError},\n};\n",
        "    sync::mpsc::{sync_channel, Receiver, SyncSender, TryRecvError, TrySendError},\n"
        "    time::{Duration, Instant},\n};\n",
    ),
    (
        "const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;\n",
        "const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;\n" + PROBE,
    ),
    (
        "    complete: Receiver<(usize, Mesh)>,\n",
        "    complete: Receiver<(usize, Mesh, Duration)>,\n",
    ),
    (
        "    bytes: u64,\n    limit: u64,\n}\n",
        "    bytes: u64,\n    limit: u64,\n    probe: Option<StreamProbe>,\n}\n",
    ),
    (
        "        let (request, rx) = sync_channel(5);\n",
        "        let probe = StreamProbe::open();\n"
        "        let timed = probe.is_some();\n"
        "        let (request, rx) = sync_channel(5);\n",
    ),
    (
        "                    if tx.send((id, world::detailed_map(id, bake, ATLAS))).is_err() {\n",
        "                    let t = timed.then(Instant::now);\n"
        "                    let m = world::detailed_map(id, bake, ATLAS);\n"
        "                    let made = t.map_or(Duration::ZERO, |t| t.elapsed());\n"
        "                    if tx.send((id, m, made)).is_err() {\n",
    ),
    (
        "            limit: LIMIT,\n        }\n",
        "            limit: LIMIT,\n            probe,\n        }\n",
    ),
    (
        "            || self.bytes + size > self.limit\n"
        "        {\n"
        "            return;\n"
        "        }\n"
        "        match Geometry::upload(d, m) {\n"
        "            Ok(g) => {\n"
        "                self.bytes += size;\n"
        "                self.active.insert(id, g);\n"
        "            }\n",
        "            || self.bytes + size > self.limit\n"
        "        {\n"
        "            if let Some(p) = self.probe.as_mut() {\n"
        "                p.row.upload_skipped += 1;\n"
        "            }\n"
        "            return;\n"
        "        }\n"
        "        let t = self.probe.is_some().then(Instant::now);\n"
        "        let uploaded = Geometry::upload(d, m);\n"
        "        if let (Some(p), Some(t)) = (self.probe.as_mut(), t) {\n"
        "            p.row.upload_ns += ns(t.elapsed());\n"
        "            match &uploaded {\n"
        "                Ok(g) => {\n"
        "                    p.row.uploads += 1;\n"
        "                    p.row.upload_charged += size;\n"
        "                    p.row.upload_resident += g.v.length() + g.i.length();\n"
        "                }\n"
        "                Err(_) => p.row.upload_failed += 1,\n"
        "            }\n"
        "        }\n"
        "        match uploaded {\n"
        "            Ok(g) => {\n"
        "                self.bytes += size;\n"
        "                self.active.insert(id, g);\n"
        "            }\n",
    ),
    (
        "    pub fn advance(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {\n"
        "        if self.stopped {\n"
        "            return;\n"
        "        }\n"
        "        self.step(d, tiles, p, v, settle);\n"
        "        // Each further pass knows more tile costs, or has a smaller limit.\n"
        "        while settle && self.pending() {\n"
        "            self.step(d, tiles, p, v, true);\n"
        "        }\n"
        "    }\n",
        "    pub fn advance(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {\n"
        "        let began = self.probe.is_some().then(Instant::now);\n"
        "        let mut steps = 0_u32;\n"
        "        if !self.stopped {\n"
        "            self.step(d, tiles, p, v, settle);\n"
        "            steps += 1;\n"
        "            // Each further pass knows more tile costs, or has a smaller limit.\n"
        "            while settle && self.pending() {\n"
        "                self.step(d, tiles, p, v, true);\n"
        "                steps += 1;\n"
        "            }\n"
        "        }\n"
        "        if let Some(began) = began {\n"
        "            self.report(settle, steps, began);\n"
        "        }\n"
        "    }\n"
        "    fn report(&mut self, settle: bool, steps: u32, began: Instant) {\n"
        "        let pending = self.pending();\n"
        "        let (jobs, active) = (self.jobs.len(), self.active.len());\n"
        "        let (bytes, limit, stopped) = (self.bytes, self.limit, self.stopped);\n"
        "        let Some(p) = self.probe.as_mut() else {\n"
        "            return;\n"
        "        };\n"
        "        let written = p.emit(\n"
        "            settle, steps, began, jobs, active, bytes, limit, pending, stopped,\n"
        "        );\n"
        "        if let Err(e) = written {\n"
        "            eprintln!(\"SKYARC_STREAM211 write failed, probe off: {e}\");\n"
        "            self.probe = None;\n"
        "        }\n"
        "    }\n",
    ),
    (
        "            if !keep[*id] {\n"
        "                self.bytes -= self.costs[*id].unwrap_or(0);\n"
        "            }\n",
        "            if !keep[*id] {\n"
        "                self.bytes -= self.costs[*id].unwrap_or(0);\n"
        "                if let Some(p) = self.probe.as_mut() {\n"
        "                    p.row.evicted += 1;\n"
        "                    p.row.evicted_bytes += self.costs[*id].unwrap_or(0);\n"
        "                }\n"
        "            }\n",
    ),
    (
        "            let tile = if settle {\n"
        "                self.complete.recv().map_err(|_| TryRecvError::Disconnected)\n"
        "            } else {\n"
        "                self.complete.try_recv()\n"
        "            };\n"
        "            let (id, m) = match tile {\n"
        "                Ok(tile) => tile,\n"
        "                Err(TryRecvError::Empty) => break,\n"
        "                Err(TryRecvError::Disconnected) => return self.stop(),\n"
        "            };\n"
        "            self.jobs.remove(&id);\n"
        "            if keep[id] {\n"
        "                self.upload(d, id, m);\n"
        "                if !self.active.contains_key(&id) {\n"
        "                    rejected.insert(id);\n"
        "                }\n"
        "            }\n",
        "            let waited = self.probe.is_some().then(Instant::now);\n"
        "            let tile = if settle {\n"
        "                self.complete.recv().map_err(|_| TryRecvError::Disconnected)\n"
        "            } else {\n"
        "                self.complete.try_recv()\n"
        "            };\n"
        "            if let (Some(p), Some(t)) = (self.probe.as_mut(), waited) {\n"
        "                p.row.wait_ns += ns(t.elapsed());\n"
        "            }\n"
        "            let (id, m, made) = match tile {\n"
        "                Ok(tile) => tile,\n"
        "                Err(TryRecvError::Empty) => break,\n"
        "                Err(TryRecvError::Disconnected) => return self.stop(),\n"
        "            };\n"
        "            self.jobs.remove(&id);\n"
        "            if let Some(p) = self.probe.as_mut() {\n"
        "                p.row.gen_worker += 1;\n"
        "                p.row.gen_worker_ns += ns(made);\n"
        "                // Finished after leaving the plan: dropped, never written back.\n"
        "                if !keep[id] {\n"
        "                    p.row.stale += 1;\n"
        "                    p.row.stale_ns += ns(made);\n"
        "                }\n"
        "            }\n"
        "            if keep[id] {\n"
        "                self.upload(d, id, m);\n"
        "                if !self.active.contains_key(&id) {\n"
        "                    rejected.insert(id);\n"
        "                    if let Some(p) = self.probe.as_mut() {\n"
        "                        p.row.rejected += 1;\n"
        "                    }\n"
        "                }\n"
        "            }\n",
    ),
    (
        "            if settle {\n"
        "                self.upload(d, id, world::detailed_map(id, self.bake, ATLAS));\n"
        "            } else if !self.jobs.contains(&id) {\n",
        "            if settle {\n"
        "                let t = self.probe.is_some().then(Instant::now);\n"
        "                let m = world::detailed_map(id, self.bake, ATLAS);\n"
        "                if let (Some(p), Some(t)) = (self.probe.as_mut(), t) {\n"
        "                    p.row.gen_inline += 1;\n"
        "                    p.row.gen_inline_ns += ns(t.elapsed());\n"
        "                }\n"
        "                self.upload(d, id, m);\n"
        "            } else if !self.jobs.contains(&id) {\n",
    ),
    (
        "                    Ok(()) => {}\n"
        "                    Err(TrySendError::Full(_)) => break,\n",
        "                    Ok(()) => {\n"
        "                        if let Some(p) = self.probe.as_mut() {\n"
        "                            p.row.requested += 1;\n"
        "                        }\n"
        "                    }\n"
        "                    Err(TrySendError::Full(_)) => {\n"
        "                        if let Some(p) = self.probe.as_mut() {\n"
        "                            p.row.queue_full += 1;\n"
        "                        }\n"
        "                        break;\n"
        "                    }\n",
    ),
]


def transform(src: str) -> str:
    if MARK in src:
        raise SystemExit("STREAM: geometry.rs already carries the probe; refusing a second apply")
    out = src
    for n, (old, new) in enumerate(EDITS):
        found = out.count(old)
        if found != 1:
            raise SystemExit(f"STREAM: anchor {n} found {found} times, expected 1")
        out = out.replace(old, new, 1)
    for n, (_, new) in enumerate(EDITS):
        if new not in out:
            raise SystemExit(f"STREAM: edit {n} missing after apply")
    return out


def apply(root) -> None:
    path = pathlib.Path(root).joinpath(*TARGET)
    if not path.is_file():
        raise SystemExit(f"STREAM: {path} not found")
    path.write_text(transform(path.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B patch.py ROOT")
    apply(pathlib.Path(sys.argv[1]))
    print("STREAM: patched", pathlib.Path(sys.argv[1]).joinpath(*TARGET))
