"""O04 · ticket ledger for the TILE04 terrain probe. Independent copies of D/tile only.

apply(root) adds graphics/src/apple/o04.rs and observe-only hooks to a private
copy of D/tile (TILE04 already applied). It fixes the probe accounting found in
N04 without touching planning, requests, uploads, eviction, drawing, shaders,
images, the TILE04 files' format or the Nora harness:

  * unique ticket per job: q<n> = n-th successful try_send (FIFO, one producer,
    one consumer, id checked at every pairing); s<n> = settle inline generation
  * direct durations from Instants of the same ticket, taken at the event and
    outside the lock (send -> worker receive -> generate -> handoff -> render
    take -> upload). Nothing is derived from logged relative times. A negative
    difference is never clamped; the field stays empty and err names it.
  * every ticket written exactly once with its outcome (uploaded, skip_budget,
    skip_slots, skip_empty, skip_resident, upload_fail, stale); tickets still in
    flight are listed in each frame row, so nothing goes missing at the end
  * stale ledger: advance at which the tile left the plan while in flight, and
    whether it re-entered before the result was taken
  * frame miss split: queued / generating / handed / rejected this step /
    blocked by a full queue / unplanned / other (other > 0 means inconsistency)
  * probe cost per thread, lock wait included, attributed to the right row

Switch, off by default so the TILE04 path is byte-for-byte what it was:

  O04_OUT=1          write o04_*.csv into NORA_OUT (use with nora.py)
  O04_OUT=/abs/dir   write into an existing directory

Independent of TILE04_OUT and TILE04_PACE_HZ (all three may be combined).
Raises on anchor drift, on a second call, and on masters, D/tile itself or archives.

  python3 -B patch.py /path/to/independent/copy/of/D/tile
"""
from pathlib import Path
import hashlib, json, os, sys

HERE = Path(__file__).resolve().parent
MARK = 'O04'
D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
S = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
FORBIDDEN = [D / 'frozen', D / 'lab', D / 'template', D / 'proof', D / 'bin', D / 'nora',
             D / 'tile', S]

GEOMETRY = 'graphics/src/apple/geometry.rs'
SCENE = 'graphics/src/apple/scene.rs'
MOD = 'graphics/src/apple/mod.rs'
TILE04 = 'graphics/src/apple/tile04.rs'
MODULE = 'graphics/src/apple/o04.rs'

# TILE04 module as shipped in D/tile (K/TILE04/tile04.rs). The ledger reuses
# Stream::tile04_sets and must sit next to exactly this probe.
TILE04_SHA = '1a99a4fb3486841282b742d350fa41788217a5adcda7c5f547944cca66e48e7f'

# Lines the ledger mirrors or depends on. Any drift aborts before writing.
GUARDS = {
    GEOMETRY: [
        "        let (request, rx) = sync_channel(5);\n",
        "        let (tx, complete) = sync_channel(2);\n",
        "        let takes = if settle { self.jobs.len() } else { 2 };\n",
        "            self.jobs.remove(&id);\n",
        "            if keep[id] {\n"
        "                self.upload(d, id, m);\n"
        "                if !self.active.contains_key(&id) {\n"
        "                    rejected.insert(id);\n",
        "            if self.active.contains_key(&id) || rejected.contains(&id) {\n",
        "                        break;\n"
        "                    }\n"
        "                    Err(TrySendError::Disconnected(_)) => return self.stop(),\n"
        "                }\n"
        "                self.jobs.insert(id);\n",
        "        if size == 0\n"
        "            || self.active.contains_key(&id)\n"
        "            || self.active.len() >= SLOTS\n"
        "            || self.bytes + size > self.limit\n",
        "    pub(super) fn tile04_sets(&self) -> (&HashSet<usize>, &[(usize, f32)]) {\n",
        "pub(super) const DETAIL: f32 = 6400.;\n",
        "    pub active: HashMap<usize, Geometry>,\n",
    ],
    SCENE: [
        "            if t.center.distance_squared(focus) < geometry::DETAIL.powi(2) {\n"
        "                if let Some(m) = self.stream.active.get(&t.id) {\n",
        "        if measured && super::tile04::on() {\n",
    ],
    MOD: [
        "mod tile04; // TILE04 readiness probe, diagnostic copies only\n",
    ],
}

# (file, anchor, replacement). Each anchor must occur exactly once.
EDITS = [
    (MOD, "mod tile04; // TILE04 readiness probe, diagnostic copies only\n",
     "mod tile04; // TILE04 readiness probe, diagnostic copies only\n"
     "mod o04; // O04 ticket ledger, diagnostic copies only\n"),

    # Stream::new: read the switch once, like `timed`.
    (GEOMETRY, "        let timed = probe.is_some() || super::tile04::on();\n",
     "        let timed = probe.is_some() || super::tile04::on();\n"
     "        // O04: ticket ledger switch, observe only.\n"
     "        let o04_on = super::o04::on();\n"
     "        if o04_on {\n"
     "            super::o04::stream_new();\n"
     "        }\n"),

    # Worker loop: receive, generate and handoff brackets, outside any lock.
    (GEOMETRY,
     "            .spawn(move || {\n"
     "                while let Ok(id) = rx.recv() {\n"
     "                    let t = timed.then(Instant::now);\n"
     "                    let m = world::detailed_map(id, bake, ATLAS);\n"
     "                    let made = t.map_or(Duration::ZERO, |t| t.elapsed());\n"
     "                    // TILE04: observe only.\n"
     "                    if super::tile04::on() {\n"
     "                        super::tile04::generated(id, made);\n"
     "                    }\n"
     "                    if tx.send((id, m, made)).is_err() {\n"
     "                        break;\n"
     "                    }\n"
     "                }\n"
     "            });\n",
     "            .spawn(move || {\n"
     "                // O04: the n-th receive on this FIFO channel is ticket q<n>.\n"
     "                let mut o04_seq = 0_u64;\n"
     "                while let Ok(id) = rx.recv() {\n"
     "                    let o04_recv = o04_on.then(Instant::now);\n"
     "                    if let Some(at) = o04_recv {\n"
     "                        o04_seq += 1;\n"
     "                        super::o04::received(o04_seq, id, at);\n"
     "                    }\n"
     "                    let o04_gen = o04_on.then(Instant::now);\n"
     "                    let t = timed.then(Instant::now);\n"
     "                    let m = world::detailed_map(id, bake, ATLAS);\n"
     "                    let made = t.map_or(Duration::ZERO, |t| t.elapsed());\n"
     "                    let o04_made = o04_on.then(Instant::now);\n"
     "                    // TILE04: observe only.\n"
     "                    if super::tile04::on() {\n"
     "                        super::tile04::generated(id, made);\n"
     "                    }\n"
     "                    let o04_hand = o04_on.then(Instant::now);\n"
     "                    if tx.send((id, m, made)).is_err() {\n"
     "                        break;\n"
     "                    }\n"
     "                    // O04: observe only.\n"
     "                    if let (Some(gb), Some(ge), Some(hb)) = (o04_gen, o04_made, o04_hand) {\n"
     "                        super::o04::handed(o04_seq, id, gb, ge, hb, Instant::now());\n"
     "                    }\n"
     "                }\n"
     "            });\n"),

    # Stream::upload: refusal, same order as the condition.
    (GEOMETRY,
     "            if let Some(p) = self.probe.as_mut() {\n"
     "                p.row.upload_skipped += 1;\n",
     "            // O04: observe only, same order as the condition above.\n"
     "            if super::o04::on() {\n"
     "                let why = if size == 0 {\n"
     "                    \"empty\"\n"
     "                } else if self.active.contains_key(&id) {\n"
     "                    \"resident\"\n"
     "                } else if self.active.len() >= SLOTS {\n"
     "                    \"slots\"\n"
     "                } else {\n"
     "                    \"budget\"\n"
     "                };\n"
     "                super::o04::skip(id, size, why);\n"
     "            }\n"
     "            if let Some(p) = self.probe.as_mut() {\n"
     "                p.row.upload_skipped += 1;\n"),

    (GEOMETRY,
     "        let t = (self.probe.is_some() || super::tile04::on()).then(Instant::now);\n",
     "        let t = (self.probe.is_some() || super::tile04::on() || super::o04::on()).then(Instant::now);\n"),

    (GEOMETRY, "        let uploaded = Geometry::upload(d, m);\n",
     "        let uploaded = Geometry::upload(d, m);\n"
     "        // O04: upload time only, before any probe writes.\n"
     "        let o04_took = if super::o04::on() { t.map(|t| t.elapsed()) } else { None };\n"),

    (GEOMETRY,
     "            super::tile04::uploaded(id, size, t.elapsed(), resident);\n"
     "        }\n",
     "            super::tile04::uploaded(id, size, t.elapsed(), resident);\n"
     "        }\n"
     "        // O04: observe only.\n"
     "        if super::o04::on() {\n"
     "            super::o04::uploaded(id, size, o04_took, uploaded.is_ok());\n"
     "        }\n"),

    # Stream::advance end: plan diff for the stale ledger, rotate per-step sets.
    (GEOMETRY,
     "            super::tile04::advance(&self.tile04_view(tiles, p, v), settle, steps);\n"
     "        }\n",
     "            super::tile04::advance(&self.tile04_view(tiles, p, v), settle, steps);\n"
     "        }\n"
     "        // O04: observe only.\n"
     "        if super::o04::on() {\n"
     "            super::o04::advance(&self.candidates, settle, steps);\n"
     "        }\n"),

    # step(): take instant right after the receive returns.
    (GEOMETRY,
     "                self.complete.try_recv()\n"
     "            };\n",
     "                self.complete.try_recv()\n"
     "            };\n"
     "            // O04: take instant, before any probe work.\n"
     "            let o04_take = (tile.is_ok() && super::o04::on()).then(Instant::now);\n"),

    (GEOMETRY,
     "                super::tile04::complete(id, made, keep[id], cost(&m));\n"
     "            }\n",
     "                super::tile04::complete(id, made, keep[id], cost(&m));\n"
     "            }\n"
     "            // O04: observe only. keep[id] false means dropped as stale.\n"
     "            if let Some(at) = o04_take {\n"
     "                super::o04::take(id, at, keep[id], cost(&m));\n"
     "            }\n"),

    # step(): settle inline generation.
    (GEOMETRY,
     "            if settle {\n"
     "                let t = self.probe.is_some().then(Instant::now);\n"
     "                let m = world::detailed_map(id, self.bake, ATLAS);\n",
     "            if settle {\n"
     "                let o04_t = super::o04::on().then(Instant::now); // O04\n"
     "                let t = self.probe.is_some().then(Instant::now);\n"
     "                let m = world::detailed_map(id, self.bake, ATLAS);\n"
     "                // O04: observe only.\n"
     "                if let Some(t0) = o04_t {\n"
     "                    super::o04::inline(id, t0, Instant::now());\n"
     "                }\n"),

    # step(): the real send point. Same call, same match, same arms.
    (GEOMETRY,
     "            } else if !self.jobs.contains(&id) {\n"
     "                match self.request.try_send(id) {\n",
     "            } else if !self.jobs.contains(&id) {\n"
     "                // O04: bracket the real send. The call and its arms are unchanged.\n"
     "                let o04_t = super::o04::on().then(Instant::now);\n"
     "                let o04_sent = self.request.try_send(id);\n"
     "                if let Some(t0) = o04_t {\n"
     "                    let t1 = Instant::now();\n"
     "                    let state = match &o04_sent {\n"
     "                        Ok(()) => super::o04::Sent::Ok,\n"
     "                        Err(TrySendError::Full(_)) => super::o04::Sent::Full,\n"
     "                        Err(TrySendError::Disconnected(_)) => super::o04::Sent::Gone,\n"
     "                    };\n"
     "                    super::o04::send(id, t0, t1, state);\n"
     "                }\n"
     "                match o04_sent {\n"),

    # Measured frame: exact miss split next to the TILE04 row.
    (SCENE,
     "                fine.len(),\n"
     "            );\n"
     "        }\n",
     "                fine.len(),\n"
     "            );\n"
     "        }\n"
     "        // O04 ticket ledger: observe only, measured frames only.\n"
     "        if measured && super::o04::on() {\n"
     "            super::o04::frame(&self.stream, &self.land.tiles, |t| visible(&clip, t), focus);\n"
     "        }\n"),
]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _check_root(root) -> Path:
    root = Path(root).resolve()
    for bad in FORBIDDEN:
        bad = bad.resolve() if bad.exists() else bad
        if root == bad or bad in root.parents:
            raise RuntimeError(f'O04 refuses a master, D/tile itself, archive or workspace tree: {root}')
    if 'Sprint217' in root.parts:
        raise RuntimeError(f'O04 refuses Sprint217 archives: {root}')
    for rel in (GEOMETRY, SCENE, MOD, TILE04):
        if not (root / rel).is_file():
            raise RuntimeError(f'O04: {root / rel} missing, not a copy of D/tile')
    got = sha((root / TILE04).read_bytes())
    if got != TILE04_SHA:
        raise RuntimeError(f'O04: {TILE04} sha256 {got} differs from the D/tile TILE04 probe')
    return root


def apply(root):
    """Patch an independent copy of D/tile in place. Returns a manifest dict."""
    root = _check_root(root)
    module_src = (HERE / 'o04.rs').read_text()
    if (root / MODULE).exists():
        raise RuntimeError(f'O04 already applied: {root / MODULE} exists')
    texts = {}
    for rel in sorted({e[0] for e in EDITS} | set(GUARDS)):
        t = (root / rel).read_text()
        if 'o04' in t.lower():
            raise RuntimeError(f'O04 already applied or marker present: {rel}')
        texts[rel] = t
    for rel, lines in GUARDS.items():
        for g in lines:
            n = texts[rel].count(g)
            if n != 1:
                raise RuntimeError(f'O04 drift guard: {rel} has {n} copies of {g.strip()[:80]!r}')
    before = {rel: sha(t.encode()) for rel, t in texts.items()}
    for rel, old, new in EDITS:
        n = texts[rel].count(old)
        if n != 1:
            raise RuntimeError(f'O04 anchor drift: {rel} has {n} copies of {old.strip()[:80]!r}')
        texts[rel] = texts[rel].replace(old, new)
    changed = {rel: t for rel, t in texts.items() if sha(t.encode()) != before[rel]}
    # Everything verified in memory; write each file atomically, module last.
    for rel, t in changed.items():
        dst = root / rel
        tmp = dst.with_name(dst.name + '.o04.tmp')
        with open(tmp, 'x') as f:
            f.write(t)
        os.replace(tmp, dst)
    with open(root / MODULE, 'x') as f:
        f.write(module_src)
    return {
        'task': MARK,
        'root': str(root),
        'module': {'path': MODULE, 'sha256': sha(module_src.encode())},
        'files': {rel: {'before': before[rel], 'after': sha(changed[rel].encode())}
                  for rel in sorted(changed)},
        'switches': {'O04_OUT': 'unset = off; 1 = NORA_OUT; /dir = existing dir'},
    }


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: patch.py ROOT')
    print(json.dumps(apply(sys.argv[1]), indent=2))
