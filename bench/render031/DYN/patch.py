"""DYN (Metal217) · dynamic world revisions through the real Metal scene.

apply(root, live=True) patches an independent copy of D/lab (never a master):

  1. graphics/src/world/revision.rs (new) and `pub(crate) mod revision;`
     One revision edits the source meshes inside the scene build: add a test
     tower, remove or move one real building (faces, shell, lamps, beacons).
  2. Scene::build -> Scene::build_world(d, q, gate, None). `None` runs the
     unchanged 217 body. `Some(rev)` holds decoded district pages, resolves
     the revision against every shell, cuts/moves faces, then feeds the same
     edited meshes to raster pages, the TraceBuilder (BLAS), the reflection
     grid and sun bounds, beacons and lamps. Scene keeps the revision ledger.
  3. graphics/src/apple/dyn_world.rs (new, child of scene): Nora-anchored
     revisions, newest-only arbiter, opt-in live switch, and the offscreen
     test apple::scene::dyn_world::rebuild::dyn_world_rebuild (ignored).
  4. Test-only buffer accessors in geometry.rs, trace.rs, inputs.rs for the
     snapshot identity digest (cfg(all(test, target_os = "macos"))).
  5. live=True only: render.rs installs a finished revision at the frame
     boundary after draining in-flight command buffers (SKYARC_DYN_LIVE).

Every anchor must occur exactly once. A drifted anchor, an existing new file
or a second application raises before anything is written.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = "DYN (Metal217)"
D = Path("/Volumes/SkyArcStorage/Diagnostics/Metal217")
PROTECTED = [D / n for n in ("frozen", "template", "lab", "repro", "proof")] + [
    Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine")
]

BUILD_OLD = """    pub fn build(d: &DeviceRef, q: &CommandQueueRef, gate: Gate) -> Result<Self, String> {
        let start = Instant::now();
        let bake = Bake::Survey;
        let can_trace = ray::supported(d);
        let mut builder = can_trace.then(|| TraceBuilder::new(d));
        let mut city = world::map_settlements(true, bake, Some(127));
        let mut pages = vec![];
        world::kovik::districts(&mut city, |m| {
            if let Some(b) = builder.as_mut() {
                b.add(&m, false)
            }
            pages.push(Geometry::district(d, m));
        });
        let mut pages = pages.into_iter().collect::<Result<Vec<_>, _>>()?;
        if let Some(b) = builder.as_mut() {
            b.add(&city, false)
        }
"""
BUILD_NEW = """    pub fn build(d: &DeviceRef, q: &CommandQueueRef, gate: Gate) -> Result<Self, String> {
        Self::build_world(d, q, gate, None)
    }
    /// DYN (Metal217): `None` is the unchanged 217 build. `Some` applies one
    /// world revision to the source meshes before any consumer is derived:
    /// main view, mirror, district depth, BLAS, sun bounds, shells, beacons.
    pub(super) fn build_world(
        d: &DeviceRef,
        q: &CommandQueueRef,
        gate: Gate,
        revision: Option<&world::revision::Revision>,
    ) -> Result<Self, String> {
        let start = Instant::now();
        let bake = Bake::Survey;
        let can_trace = ray::supported(d);
        let mut builder = can_trace.then(|| TraceBuilder::new(d));
        let mut city = world::map_settlements(true, bake, Some(127));
        let mut pages = vec![];
        // A revision needs every district's shells before it can cut faces,
        // so it holds the decoded pages until the base mesh is complete.
        let mut held: Vec<world::Mesh> = vec![];
        world::kovik::districts(&mut city, |m| {
            if revision.is_some() {
                held.push(m);
                return;
            }
            if let Some(b) = builder.as_mut() {
                b.add(&m, false)
            }
            pages.push(Geometry::district(d, m));
        });
        let ledger = match revision {
            None => None,
            Some(rev) => {
                let mut plan = rev.resolve(&city)?;
                for m in held.drain(..) {
                    let m = plan.page(m);
                    if let Some(b) = builder.as_mut() {
                        b.add(&m, false)
                    }
                    pages.push(Geometry::district(d, m));
                }
                plan.base(&mut city);
                for m in plan.extra() {
                    if let Some(b) = builder.as_mut() {
                        b.add(&m, false)
                    }
                    pages.push(Geometry::district(d, m));
                }
                Some(plan.finish()?)
            }
        };
        let mut pages = pages.into_iter().collect::<Result<Vec<_>, _>>()?;
        if let Some(b) = builder.as_mut() {
            b.add(&city, false)
        }
"""

TEST_ONLY = '    // DYN (Metal217): snapshot identity in the offscreen rebuild test.\n    #[cfg(all(test, target_os = "macos"))]\n'

EDITS = {
    "graphics/src/world.rs": [
        (
            "\nmod reflection;\n",
            "\nmod reflection;\n// DYN (Metal217): one world revision applied inside Scene::build_world.\npub(crate) mod revision;\n",
        ),
    ],
    "graphics/src/apple/scene.rs": [
        (
            "pub(super) struct Scene {\n    pub(super) mist_test: MistTest,\n",
            "pub(super) struct Scene {\n    pub(super) mist_test: MistTest,\n"
            "    // DYN (Metal217): ledger of the world revision behind this snapshot.\n"
            "    #[cfg_attr(not(test), allow(dead_code))]\n"
            "    pub(super) revision: Option<world::revision::Ledger>,\n",
        ),
        (BUILD_OLD, BUILD_NEW),
        (
            "        Ok(Self {\n            mist_test: MistTest::Normal,\n",
            "        Ok(Self {\n            mist_test: MistTest::Normal,\n            revision: ledger,\n",
        ),
    ],
    "graphics/src/apple/geometry.rs": [
        (
            "    pub(super) fn has_trees(&self) -> bool {\n",
            TEST_ONLY + "    pub(super) fn index_buffer(&self) -> &Buffer {\n        &self.i\n    }\n"
            "    pub(super) fn has_trees(&self) -> bool {\n",
        ),
    ],
    "graphics/src/apple/trace.rs": [
        (
            "    pub fn triangles(&self) -> usize {\n        self.rays.triangles() + self.terrain.triangles()\n    }\n",
            "    pub fn triangles(&self) -> usize {\n        self.rays.triangles() + self.terrain.triangles()\n    }\n"
            + TEST_ONLY + "    pub(super) fn surface_buffer(&self) -> &Buffer {\n        &self.surfaces\n    }\n",
        ),
    ],
    "graphics/src/apple/inputs.rs": [
        (
            "    pub fn bind(&self, enc: &RenderCommandEncoderRef) {\n",
            TEST_ONLY + "    pub(super) fn blocks_buffer(&self) -> &Buffer {\n        &self.blocks\n    }\n"
            "    pub fn bind(&self, enc: &RenderCommandEncoderRef) {\n",
        ),
    ],
}
LIVE = {
    "graphics/src/apple/render.rs": [
        (
            "    submitted: VecDeque<CommandBuffer>,\n    no_fx: bool,\n}\n",
            "    submitted: VecDeque<CommandBuffer>,\n    no_fx: bool,\n"
            "    // DYN (Metal217): opt-in live world revisions (SKYARC_DYN_LIVE). None by default.\n"
            "    live: Option<super::scene::dyn_world::Live>,\n}\n",
        ),
        (
            "            submitted: VecDeque::new(),\n            no_fx: false,\n        })\n",
            "            submitted: VecDeque::new(),\n            no_fx: false,\n"
            "            live: super::scene::dyn_world::Live::from_env(),\n        })\n",
        ),
        (
            "        changed\n    }\n    pub fn pump(&mut self) -> bool {\n",
            """        // DYN (Metal217): install a finished revision only at this frame
        // boundary, after every in-flight command buffer of the old snapshot.
        let ready = self.scene.is_some() && !self.failed;
        if let Some(live) = self.live.as_mut() {
            if let Some((id, next)) = live.poll(&self.d, &self.gate, ready) {
                self.drain();
                #[cfg(target_os = "ios")]
                let next = {
                    let mut next = next;
                    next.display_queue(&self.q);
                    next
                };
                self.scene = Some(next);
                eprintln!("DYN live: revision {id} installed");
                changed = true;
            }
        }
        changed
    }
    pub fn pump(&mut self) -> bool {
""",
        ),
    ],
}
NEW_FILES = {
    "graphics/src/world/revision.rs": HERE / "src/revision.rs",
    "graphics/src/apple/dyn_world.rs": HERE / "src/dyn_world.rs",
}
SCENE_TAIL = '\n// DYN (Metal217): world revisions, live switch, offscreen rebuild test.\n#[path = "dyn_world.rs"]\npub(super) mod dyn_world;\n'


def plan(root, live=True):
    """Return {path: new_text} for every file, validating all anchors."""
    root = Path(root).resolve()
    for p in (q.resolve() for q in PROTECTED):
        if root == p or p in root.parents:
            raise RuntimeError(f"refusing to patch master, workspace or archive: {root}")
    if "Sprint217" in root.parts:
        raise RuntimeError(f"refusing to patch master, workspace or archive: {root}")
    edits = dict(EDITS)
    if live:
        edits.update(LIVE)
    out = {}
    for rel, pairs in edits.items():
        path = root / rel
        text = path.read_text()
        if MARK in text:
            raise RuntimeError(f"already applied: {rel}")
        for old, new in pairs:
            n = text.count(old)
            if n != 1:
                raise RuntimeError(f"anchor drift in {rel}: found {n}x {old.splitlines()[0]!r}")
            text = text.replace(old, new)
        out[path] = text
    scene = root / "graphics/src/apple/scene.rs"
    out[scene] = out[scene].rstrip("\n") + "\n" + SCENE_TAIL
    for rel, src in NEW_FILES.items():
        dst = root / rel
        if dst.exists():
            raise RuntimeError(f"already applied or conflicting file: {rel}")
        out[dst] = src.read_text()
    return out


def apply(root, live=True):
    files = plan(root, live)
    for path, text in files.items():
        path.write_text(text)
    return sorted(str(p) for p in files)


if __name__ == "__main__":
    import sys

    for p in apply(sys.argv[1], live="--no-live" not in sys.argv):
        print(p)
