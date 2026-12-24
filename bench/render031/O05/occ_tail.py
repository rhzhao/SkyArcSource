"""O05 · OCC05 tail closure and probe ledger (one item, observe bookkeeping only).

Applies to a NEW private clone of D/occView (for example D/occaudit2), never to
D/occView, D/occ, D/occd05 or any mother copy. Only graphics/src/apple/occ05.rs
changes. Rendering, command order, triangles and Skip decisions are untouched.

Confirmed defect (N05, recounted by O05 from the raw files):
  occ05.rs `finish` leaves the last frames pending; `collect` runs only in the
  next frame's `prepare`; `Drop` writes the summary without collecting. Run
  A-1-1-time-occobs1: 690 frames, 16,129 probe commands, 16,111 rows written,
  frame 689 (18 terrain probes, 92,247 triangles) missing, summary
  "verified 686 unverified 0".

Fix:
  * Drop drains every pending frame first: completed -> verified; committed or
    scheduled -> bounded wait (TAIL_WAIT) then verified or `tail_timeout`;
    not enqueued / enqueued / error -> unverified. No unbounded wait.
  * Every probe command is registered at encode time; uncounted (no slot, no
    buffer), error, timeout and write failures are counted per probe.
  * A new file occ05-ledger-<tag>.csv gets one row per frame part:
    frame,probes,status,rows  (status verified|uncounted|error|timeout|
    unsubmitted|tail_timeout). Existing CSV columns are unchanged.
  * The summary line keeps its old prefix and appends
    registered / checked_probes / unverified_probes / frames_probed /
    overflow_frames / tail_pending / tail_verified / write_errors / ledger.

apply(root) refuses masters, a second application and any anchor drift; it
checks the exact OCC05 module hash before writing.
"""
from pathlib import Path
import hashlib

V = Path('/Volumes/SkyArcStorage')
D = V / 'Diagnostics' / 'Metal217'
K = V / 'Workspace' / 'SkyArcEngine' / 'bench' / 'render031'
REL = 'graphics/src/apple/occ05.rs'
MARK = 'O05 tail'
# occ05.rs as shipped by K/OCC05 and present in D/occView and D/occ.
BASE_SHA = None  # filled from K/OCC05/occ05.rs at import (read-only)
REFUSE = [D / n for n in ('template', 'frozen', 'lab', 'proof', 'occ', 'occView', 'occd05')]


class PatchError(RuntimeError):
    pass


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _base_sha():
    return _sha((K / 'OCC05' / 'occ05.rs').read_text())


EDITS = [
    # 1. Totals: ledger counters.
    ("""    skipped: u64,
    tris_skipped: u64,
}

pub(super) struct State {""",
     """    skipped: u64,
    tris_skipped: u64,
    // O05 tail: every probe command of every measured frame is registered
    // and ends either checked or unverified.
    registered: u64,
    probes_unverified: u64,
    frames_probed: u64,
    overflow_frames: u64,
    tail_pending: u64,
    tail_verified: u64,
    write_errors: u64,
}

pub(super) struct State {"""),
    # 2. Bounded tail wait.
    ("""const MAX_PENDING: usize = 8;
const MAX_AGE: u64 = 240;
""",
     """const MAX_PENDING: usize = 8;
const MAX_AGE: u64 = 240;
/// O05 tail: longest wait for committed command buffers when the State drops.
const TAIL_WAIT: Duration = Duration::from_secs(5);
"""),
    # 3. Output gets a ledger file.
    ("""    frames: BufWriter<File>,
    probes: BufWriter<File>,
}
""",
     """    frames: BufWriter<File>,
    probes: BufWriter<File>,
    ledger: BufWriter<File>,
}
"""),
    ("""            let probes = open("probes", "frame,page,tile,reason,tris,samples")?;
            self.out = Some(Output { dir, tag, frames, probes });
""",
     """            let probes = open("probes", "frame,page,tile,reason,tris,samples")?;
            let ledger = open("ledger", "frame,probes,status,rows")?;
            self.out = Some(Output { dir, tag, frames, probes, ledger });
"""),
    # 4. Overflow frames are counted separately (their probes are uncounted).
    ("""        if self.pending.len() >= MAX_PENDING {
            self.totals.unverified_frames += 1;
            return None;
        }
""",
     """        if self.pending.len() >= MAX_PENDING {
            self.totals.unverified_frames += 1;
            self.totals.overflow_frames += 1;
            return None;
        }
"""),
    # 5. Register every probe command at encode time.
    ("""            } else {
                self.pending.push(Pending {
                    cmd: cmd.to_owned(),
                    buf,
                    probes: std::mem::take(&mut f.probes),
                    frame: self.frame,
                });
            }
        }
        self.totals.frames += 1;
""",
     """            } else {
                self.totals.frames_probed += 1;
                self.pending.push(Pending {
                    cmd: cmd.to_owned(),
                    buf,
                    probes: std::mem::take(&mut f.probes),
                    frame: self.frame,
                });
            }
        }
        // O05 tail: probes drawn without a counter slot are unverified now.
        self.totals.registered += f.stats.probes + f.stats.unverified_probes;
        if f.stats.unverified_probes > 0 {
            self.totals.probes_unverified += f.stats.unverified_probes;
            let frame = self.frame;
            self.ledger(frame, f.stats.unverified_probes, "uncounted", 0);
        }
        self.totals.frames += 1;
"""),
    # 6. Error or stale frames: count their probes.
    ("""            } else if status == MTLCommandBufferStatus::Error || age > MAX_AGE {
                // Never reuse a buffer whose command buffer did not complete.
                self.pending.swap_remove(i);
                self.totals.unverified_frames += 1;
            } else {
""",
     """            } else if status == MTLCommandBufferStatus::Error || age > MAX_AGE {
                // Never reuse a buffer whose command buffer did not complete.
                let p = self.pending.swap_remove(i);
                self.totals.unverified_frames += 1;
                self.totals.probes_unverified += p.probes.len() as u64;
                let why = if status == MTLCommandBufferStatus::Error { "error" } else { "timeout" };
                self.ledger(p.frame, p.probes.len() as u64, why, 0);
            } else {
"""),
    # 7. Verified frames: ledger row, short read and write failures.
    ("""        self.totals.verified_frames += 1;
        if let Some(o) = self.output() {
            let _ = o.probes.write_all(rows.as_bytes());
        }
""",
     """        self.totals.verified_frames += 1;
        let read = p.probes.len().min(counts.len()) as u64;
        self.totals.probes_unverified += p.probes.len() as u64 - read;
        let failed = match self.output() {
            Some(o) => o.probes.write_all(rows.as_bytes()).is_err(),
            None => false,
        };
        if failed {
            self.totals.write_errors += 1;
        }
        self.ledger(p.frame, p.probes.len() as u64, "verified", read);
"""),
    # 8. Ledger writer and tail drain, before output().
    ("""    fn output(&mut self) -> Option<&mut Output> {
""",
     """    /// O05 tail: one ledger row per frame part.
    fn ledger(&mut self, frame: u64, probes: u64, status: &str, rows: u64) {
        let line = format!("{frame},{probes},{status},{rows}\\n");
        let failed = match self.output() {
            Some(o) => o.ledger.write_all(line.as_bytes()).is_err(),
            None => false,
        };
        if failed {
            self.totals.write_errors += 1;
        }
    }

    /// O05 tail: close every pending frame before the summary. Completed
    /// buffers are verified in frame order; committed or scheduled ones get a
    /// bounded wait; anything else is unverified with its reason.
    fn drain(&mut self) {
        self.pending.sort_by_key(|p| p.frame);
        self.totals.tail_pending = self.pending.len() as u64;
        let deadline = std::time::Instant::now() + TAIL_WAIT;
        while !self.pending.is_empty() {
            let mut i = 0;
            while i < self.pending.len() {
                let status = self.pending[i].cmd.status();
                let running = matches!(
                    status,
                    MTLCommandBufferStatus::Committed | MTLCommandBufferStatus::Scheduled
                );
                if status == MTLCommandBufferStatus::Completed {
                    let p = self.pending.remove(i);
                    self.verify(&p);
                    self.totals.tail_verified += 1;
                } else if running && std::time::Instant::now() < deadline {
                    i += 1;
                } else {
                    let p = self.pending.remove(i);
                    self.totals.unverified_frames += 1;
                    self.totals.probes_unverified += p.probes.len() as u64;
                    let why = match status {
                        MTLCommandBufferStatus::Error => "error",
                        MTLCommandBufferStatus::NotEnqueued | MTLCommandBufferStatus::Enqueued => "unsubmitted",
                        _ => "tail_timeout",
                    };
                    self.ledger(p.frame, p.probes.len() as u64, why, 0);
                }
            }
            if !self.pending.is_empty() {
                std::thread::sleep(Duration::from_millis(1));
            }
        }
    }

    fn output(&mut self) -> Option<&mut Output> {
"""),
    # 9. Drop: drain, flush with error accounting, extended summary.
    ("""impl Drop for State {
    fn drop(&mut self) {
        if self.mode == Mode::Off {
            return;
        }
        let t = &self.totals;
        let line = format!(
            "OCC05 summary mode {:?} terrain {:?} frames {} verified {} unverified {} probes {} \\
             misjudged {} terrain_samples {} skipped_tiles {} skipped_tris {} poisoned {}",
            self.mode,
            self.terrain,
            t.frames,
            t.verified_frames,
            t.unverified_frames,
            t.probes_checked,
            t.misjudged,
            t.terrain_samples,
            t.skipped,
            t.tris_skipped,
            self.poisoned
        );
        eprintln!("{line}");
        if let Some(o) = self.out.as_mut() {
            let _ = o.frames.flush();
            let _ = o.probes.flush();
            let _ = std::fs::write(o.dir.join(format!("occ05-summary-{}.txt", o.tag)), line + "\\n");
        }
    }
}
""",
     """impl Drop for State {
    fn drop(&mut self) {
        if self.mode == Mode::Off {
            return;
        }
        // O05 tail: no frame leaves the process unaccounted.
        self.drain();
        let mut flush_errors = 0u64;
        if let Some(o) = self.out.as_mut() {
            for w in [&mut o.frames, &mut o.probes, &mut o.ledger] {
                flush_errors += u64::from(w.flush().is_err());
            }
        }
        self.totals.write_errors += flush_errors;
        let t = &self.totals;
        let closed = t.probes_checked + t.probes_unverified == t.registered
            && t.verified_frames + t.unverified_frames == t.frames_probed + t.overflow_frames;
        let line = format!(
            "OCC05 summary mode {:?} terrain {:?} frames {} verified {} unverified {} probes {} \\
             misjudged {} terrain_samples {} skipped_tiles {} skipped_tris {} poisoned {} \\
             registered {} checked_probes {} unverified_probes {} frames_probed {} overflow_frames {} \\
             tail_pending {} tail_verified {} write_errors {} ledger {}",
            self.mode,
            self.terrain,
            t.frames,
            t.verified_frames,
            t.unverified_frames,
            t.probes_checked,
            t.misjudged,
            t.terrain_samples,
            t.skipped,
            t.tris_skipped,
            self.poisoned,
            t.registered,
            t.probes_checked,
            t.probes_unverified,
            t.frames_probed,
            t.overflow_frames,
            t.tail_pending,
            t.tail_verified,
            t.write_errors,
            if closed { "closed" } else { "OPEN" }
        );
        eprintln!("{line}");
        if let Some(o) = self.out.as_mut() {
            let _ = std::fs::write(o.dir.join(format!("occ05-summary-{}.txt", o.tag)), line + "\\n");
        }
    }
}
"""),
]


def _guard(root: Path) -> Path:
    r = root.resolve()
    if not r.is_dir():
        raise PatchError(f'{r} is not a directory')
    if 'Sprint217' in r.parts or r == V / 'Workspace' or (V / 'Workspace') in r.parents:
        raise PatchError(f'refusing archive or workspace tree {r}')
    for m in REFUSE:
        if r == m or m in r.parents:
            raise PatchError(f'refusing mother or shared clone {r}; make a new private clone')
    return r


def plan(root):
    """Return the new occ05.rs text without writing; raises on any drift."""
    r = _guard(Path(root))
    p = r / REL
    if not p.is_file():
        raise PatchError(f'missing {p}: root must be a clone of D/occView (OCC05 applied)')
    text = p.read_text()
    if MARK in text:
        raise PatchError(f'{p}: O05 tail already applied')
    if _sha(text) != _base_sha():
        raise PatchError(f'{p}: occ05.rs differs from K/OCC05/occ05.rs (sha {_sha(text)[:16]})')
    for old, new in EDITS:
        n = text.count(old)
        if n != 1:
            raise PatchError(f'{REL}: anchor found {n} times: {old[:80]!r}')
        text = text.replace(old, new)
    for o, c in ('()', '[]', '{}'):
        if text.count(o) - text.count(c) != (p.read_text().count(o) - p.read_text().count(c)):
            raise PatchError(f'{REL}: bracket balance changed for {o}{c}')
    return p, text


def apply(root):
    """Patch one new private clone of D/occView. Not idempotent by design."""
    p, text = plan(root)
    p.write_text(text)
    return {'file': str(p), 'sha256': _sha(text)}


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 2:
        sys.exit('usage: occ_tail.py <new private clone of D/occView>')
    print(apply(sys.argv[1]))
