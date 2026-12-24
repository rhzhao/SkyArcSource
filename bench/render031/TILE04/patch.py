"""TILE04 · terrain readiness probe for an independent copy of D/template (or D/lab).

apply(root) inserts an observe-only probe. It never changes planning, requests,
uploads, eviction, drawing, shaders or images. Two independent switches, both
off by default so the original path is unchanged:

  TILE04_OUT=1            write tile04_*.csv into NORA_OUT (use with nora.py)
  TILE04_OUT=/abs/dir     write into an existing directory
  TILE04_PACE_HZ=30       pace the serial Nora loop to wall time (diagnostic only)

Neither name starts with SKYARC_ or NORA_, so nora.py passes them through.
Raises on anchor drift, on a second call, and on frozen masters or archives.

  python3 -B patch.py /path/to/independent/copy
"""
from pathlib import Path
import hashlib, json, os, sys

HERE = Path(__file__).resolve().parent
MARK = 'TILE04'
D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
S = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
FORBIDDEN = [D / 'frozen', D / 'lab', D / 'template', D / 'proof', D / 'bin', D / 'nora', S]

GEOMETRY = 'graphics/src/apple/geometry.rs'
SCENE = 'graphics/src/apple/scene.rs'
MOD = 'graphics/src/apple/mod.rs'
NORA = 'bench/render025/nora.rs'
MODULE = 'graphics/src/apple/tile04.rs'

# Lines the probe mirrors or depends on. Any drift aborts before writing.
GUARDS = {
    GEOMETRY: [
        "        let future = p + v.clamp_length_max(430.) * 1.15;\n",
        "            if dist < DETAIL + 350.\n"
        "                || ahead < DETAIL + 450.\n"
        "                || (dist < DETAIL + 810. && self.active.contains_key(&t.id))\n",
        "pub(super) const DETAIL: f32 = 6400.;\n",
        "    pub active: HashMap<usize, Geometry>,\n",
        "    jobs: HashSet<usize>,\n",
        "    candidates: Vec<(usize, f32)>,\n",
        "    costs: [Option<u64>; TILE_COUNT],\n",
    ],
    SCENE: [
        "        let visible = |sides: &[Vec4; 4], tile: &Tile| {\n"
        "            let c = tile.center - s.p;\n",
        "            if t.center.distance_squared(focus) < geometry::DETAIL.powi(2) {\n"
        "                if let Some(m) = self.stream.active.get(&t.id) {\n",
        "            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));\n",
        "                if tile.center.distance_squared(absolute) <= (tile.radius + 1250.).powi(2)\n",
        "        let (focus, _) = s.streaming_focus(v.camera, eye);\n",
        "    city: Vec<Geometry>,\n",
        "    land: Geometry,\n",
        "    stream: Stream,\n",
    ],
    NORA: [
        "                scene.encode(&d,cmd,&t,&v,Some(&flight),false);\n",
    ],
}

# (file, anchor, replacement). Each anchor must occur exactly once.
EDITS = [
    (MOD, "mod geometry;\n",
     "mod geometry;\nmod tile04; // TILE04 readiness probe, diagnostic copies only\n"),

    (GEOMETRY, "        let timed = probe.is_some();\n",
     "        // TILE04: the readiness probe also needs per-tile generation time.\n"
     "        let timed = probe.is_some() || super::tile04::on();\n"),

    (GEOMETRY,
     "                    let made = t.map_or(Duration::ZERO, |t| t.elapsed());\n",
     "                    let made = t.map_or(Duration::ZERO, |t| t.elapsed());\n"
     "                    // TILE04: observe only.\n"
     "                    if super::tile04::on() {\n"
     "                        super::tile04::generated(id, made);\n"
     "                    }\n"),

    (GEOMETRY,
     "        {\n"
     "            if let Some(p) = self.probe.as_mut() {\n"
     "                p.row.upload_skipped += 1;\n",
     "        {\n"
     "            // TILE04: observe only, same order as the condition above.\n"
     "            if super::tile04::on() {\n"
     "                let why = if size == 0 {\n"
     "                    \"empty\"\n"
     "                } else if self.active.contains_key(&id) {\n"
     "                    \"resident\"\n"
     "                } else if self.active.len() >= SLOTS {\n"
     "                    \"slots\"\n"
     "                } else {\n"
     "                    \"budget\"\n"
     "                };\n"
     "                super::tile04::skip(id, size, why);\n"
     "            }\n"
     "            if let Some(p) = self.probe.as_mut() {\n"
     "                p.row.upload_skipped += 1;\n"),

    (GEOMETRY,
     "        let t = self.probe.is_some().then(Instant::now);\n"
     "        let uploaded = Geometry::upload(d, m);\n",
     "        let t = (self.probe.is_some() || super::tile04::on()).then(Instant::now);\n"
     "        let uploaded = Geometry::upload(d, m);\n"),

    (GEOMETRY, "        match uploaded {\n",
     "        // TILE04: observe only.\n"
     "        if let (true, Some(t)) = (super::tile04::on(), t) {\n"
     "            let resident = uploaded.as_ref().ok().map(|g| g.v.length() + g.i.length());\n"
     "            super::tile04::uploaded(id, size, t.elapsed(), resident);\n"
     "        }\n"
     "        match uploaded {\n"),

    (GEOMETRY,
     "        if let Some(began) = began {\n"
     "            self.report(settle, steps, began);\n"
     "        }\n"
     "    }\n",
     "        if let Some(began) = began {\n"
     "            self.report(settle, steps, began);\n"
     "        }\n"
     "        // TILE04: observe only.\n"
     "        if super::tile04::on() {\n"
     "            super::tile04::advance(&self.tile04_view(tiles, p, v), settle, steps);\n"
     "        }\n"
     "    }\n"),

    (GEOMETRY, "            self.jobs.remove(&id);\n",
     "            self.jobs.remove(&id);\n"
     "            // TILE04: observe only. keep[id] false means dropped as stale.\n"
     "            if super::tile04::on() {\n"
     "                super::tile04::complete(id, made, keep[id], cost(&m));\n"
     "            }\n"),

    (GEOMETRY,
     "                    Err(TrySendError::Full(_)) => {\n",
     "                    Err(TrySendError::Full(_)) => {\n"
     "                        // TILE04: observe only.\n"
     "                        if super::tile04::on() {\n"
     "                            super::tile04::queue_full(id);\n"
     "                        }\n"),

    (GEOMETRY, "\n#[cfg(test)]\nmod tests {\n",
     "\n"
     "// TILE04 read-only views for the readiness probe (bench/render031/TILE04).\n"
     "// Same predicate as step(). Never mutates the stream.\n"
     "impl Stream {\n"
     "    pub(super) fn tile04_sets(&self) -> (&HashSet<usize>, &[(usize, f32)]) {\n"
     "        (&self.jobs, &self.candidates)\n"
     "    }\n"
     "    pub(super) fn tile04_budget(&self) -> (u64, u64, bool) {\n"
     "        (self.bytes, self.limit, self.stopped)\n"
     "    }\n"
     "    pub(super) fn tile04_view(&self, tiles: &[Tile], p: Vec3, v: Vec3) -> super::tile04::StreamView<'_> {\n"
     "        use super::tile04::{AHEAD, HOLD, NEAR};\n"
     "        let future = p + v.clamp_length_max(430.) * 1.15;\n"
     "        let planned: HashSet<usize> = self.candidates.iter().map(|c| c.0).collect();\n"
     "        let mut wanted = Vec::with_capacity(planned.len());\n"
     "        for t in tiles.iter().filter(|t| planned.contains(&t.id)) {\n"
     "            let dist = (t.center - p).length();\n"
     "            let ahead = (t.center - future).length();\n"
     "            let mut why = 0_u8;\n"
     "            if dist < DETAIL + 350. {\n"
     "                why |= NEAR;\n"
     "            }\n"
     "            if ahead < DETAIL + 450. {\n"
     "                why |= AHEAD;\n"
     "            }\n"
     "            if dist < DETAIL + 810. && self.active.contains_key(&t.id) {\n"
     "                why |= HOLD;\n"
     "            }\n"
     "            wanted.push((t.id, why, dist, ahead));\n"
     "        }\n"
     "        let mut active: Vec<(usize, u64)> = (self.active.keys())\n"
     "            .map(|&id| (id, self.costs[id].unwrap_or(0)))\n"
     "            .collect();\n"
     "        active.sort_unstable();\n"
     "        super::tile04::StreamView {\n"
     "            wanted,\n"
     "            jobs: &self.jobs,\n"
     "            active,\n"
     "        }\n"
     "    }\n"
     "}\n"
     "\n#[cfg(test)]\nmod tests {\n"),

    (SCENE,
     "        e.set_render_pipeline_state(&pipes.land);\n"
     "        for (_, m) in &fine {\n",
     "        // TILE04 readiness probe: observe only, measured frames only.\n"
     "        if measured && super::tile04::on() {\n"
     "            super::tile04::frame(\n"
     "                &self.stream,\n"
     "                &self.land.tiles,\n"
     "                &self.city,\n"
     "                |t| visible(&clip, t),\n"
     "                |t| range(t, detail),\n"
     "                v.vp,\n"
     "                s.p,\n"
     "                s.v,\n"
     "                absolute,\n"
     "                focus,\n"
     "                v.period,\n"
     "                direct,\n"
     "                fine.len(),\n"
     "            );\n"
     "        }\n"
     "        e.set_render_pipeline_state(&pipes.land);\n"
     "        for (_, m) in &fine {\n"),

    (NORA, "        let mut images=Vec::new();\n",
     "        let mut images=Vec::new();\n"
     "        // TILE04_PACE_HZ: optional wall pacing of this serial loop. Diagnostic only.\n"
     "        let tile04_pace=env::var(\"TILE04_PACE_HZ\").ok().and_then(|v|v.parse::<f64>().ok()).filter(|hz|hz.is_finite()&&*hz>0.);\n"
     "        let tile04_from=Instant::now();\n"
     "        let mut tile04_paced=0u32;\n"),

    (NORA,
     "            });\n"
     "        }\n"
     "        rows.flush().unwrap();\n",
     "            });\n"
     "            if let Some(hz)=tile04_pace {\n"
     "                tile04_paced+=1;\n"
     "                let due=tile04_from+std::time::Duration::from_secs_f64(f64::from(tile04_paced)/hz);\n"
     "                let now=Instant::now();\n"
     "                if due>now {std::thread::sleep(due-now);}\n"
     "            }\n"
     "        }\n"
     "        rows.flush().unwrap();\n"),
]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _check_root(root: Path) -> Path:
    root = Path(root).resolve()
    for bad in FORBIDDEN:
        bad = bad.resolve() if bad.exists() else bad
        if root == bad or bad in root.parents:
            raise RuntimeError(f'TILE04 refuses a master, archive or workspace tree: {root}')
    if 'Sprint217' in root.parts:
        raise RuntimeError(f'TILE04 refuses Sprint217 archives: {root}')
    for rel in (GEOMETRY, SCENE, MOD, NORA):
        if not (root / rel).is_file():
            raise RuntimeError(f'TILE04: {root / rel} missing, not a template copy')
    return root


def apply(root):
    """Patch an independent copy in place. Returns a manifest dict."""
    root = _check_root(root)
    module_src = (HERE / 'tile04.rs').read_text()
    if (root / MODULE).exists():
        raise RuntimeError(f'TILE04 already applied: {root / MODULE} exists')
    texts = {}
    for rel in {e[0] for e in EDITS}:
        t = (root / rel).read_text()
        if MARK in t:
            raise RuntimeError(f'TILE04 already applied or marker present: {rel}')
        texts[rel] = t
    for rel, lines in GUARDS.items():
        for g in lines:
            n = texts[rel].count(g)
            if n != 1:
                raise RuntimeError(f'TILE04 drift guard: {rel} has {n} copies of {g.strip()[:80]!r}')
    before = {rel: sha(t.encode()) for rel, t in texts.items()}
    for rel, old, new in EDITS:
        n = texts[rel].count(old)
        if n != 1:
            raise RuntimeError(f'TILE04 anchor drift: {rel} has {n} copies of {old.strip()[:80]!r}')
        texts[rel] = texts[rel].replace(old, new)
    # Everything verified; write each file atomically.
    for rel, t in texts.items():
        dst = root / rel
        tmp = dst.with_name(dst.name + '.tile04.tmp')
        tmp.write_text(t)
        os.replace(tmp, dst)
    with open(root / MODULE, 'x') as f:
        f.write(module_src)
    return {
        'task': MARK,
        'root': str(root),
        'module': {'path': MODULE, 'sha256': sha(module_src.encode())},
        'files': {rel: {'before': before[rel], 'after': sha(texts[rel].encode())} for rel in sorted(texts)},
        'switches': {'TILE04_OUT': 'unset = off; 1 = NORA_OUT; /dir = existing dir',
                     'TILE04_PACE_HZ': 'unset = original unpaced loop'},
    }


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: patch.py ROOT')
    print(json.dumps(apply(sys.argv[1]), indent=2))
