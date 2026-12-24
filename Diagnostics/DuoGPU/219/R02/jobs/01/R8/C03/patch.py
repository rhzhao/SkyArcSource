"""C03 · Duo 219 R8 public wiring patch (full draft; independent of earlier rounds' files).

    apply(root, hooks="R8" | "R7" | "R6" | "R5" | "R4" | "R3" | "R2" | {"I2": path, "I1": path} | None) -> list[str]
    revert(root) -> list[str]

`root` is a clone of D/baseline/src218 strictly below D/work/. Composition
order is I2.apply -> I1.apply -> V1.apply -> C03.apply. C03.apply calls the
same-round (or explicitly given) I2 then I1 `apply_hooks(root)` once each,
skipping one whose marker is already present, and undoes I2's hooks if I1's
fail. R1 hooks are never read implicitly. Every anchor must match exactly once
or nothing is written. No top-level side effects; no bytecode is written.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROUND = HERE.parent  # D/jobs/01/R8
JOBS01 = HERE.parents[1]  # D/jobs/01
D = HERE.parents[3]  # .../R02
# N01-R2-05: every marker of a hook set, not one. A hook module may override
# with its own HOOK_MARKERS = {relative path: [markers...]}.
HOOK_MARKS = {
    "I2": {"graphics/src/apple/render.rs": ["// I2-219 submission", "// I2-220 postcommit"]},
    "I1": {
        "graphics/src/apple/mod.rs": ["mod meter;"],
        "graphics/src/apple/host.rs": ["// I1 meter memory"],
        "graphics/src/apple/render.rs": ["fn meter_streaming(", "meter_notice: Option<&super::meter::Notice>"],
    },
}
SRC = HERE / "src"
EDITS = SRC / "edits"
TAIL_MARK = "// 219 (C03) · library choice, frozen fingerprints and device RT log."
README = (
    "# bench219\n\nMain thread writes <ARM>/<lib>.metal here (ARM in G GS FS F F2 GP,\n"
    "lib in hardware daylight clear_dusk nocturnal night). graphics/lab219_build.rs\n"
    "validates each file at build time; invalid or missing files fall back to A.\n"
)


def _read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8")


def _edits() -> list[tuple[str, str, str]]:
    """(relative path, old, new). Each old must occur exactly once."""
    e = lambda n: _read(EDITS / n)  # noqa: E731
    return [
        ("graphics/src/apple/lab218.rs", e("10_lab_head.old"), e("10_lab_head.new")),
        ("graphics/src/apple/lab218.rs", e("11_lab_test.old"), e("11_lab_test.new")),
        ("graphics/src/apple/pipeline.rs", e("20_pipe_libs.old"), e("20_pipe_libs.new")),
        (
            "graphics/src/apple/scene.rs",
            "        let can_trace = ray::supported(d);\n",
            "        let can_trace = super::lab218::log_rt(d, ray::support(d));\n",
        ),
        (
            "graphics/src/apple/scene.rs",
            "            land.len / 3,\n            start.elapsed()\n        );\n        Ok(Self {\n",
            "            land.len / 3,\n            start.elapsed()\n        );\n"
            "        // 219 (C03): frozen scene resource fingerprint, read back by trials.\n"
            "        super::lab218::freeze_resources([\n"
            "            pages.len() as u64,\n"
            "            pages.iter().map(|p| p.len as u64).sum::<u64>() / 3,\n"
            "            land.len as u64 / 3,\n"
            "            block_count as u64,\n"
            "            rt.is_some() as u64,\n"
            "        ]);\n"
            "        Ok(Self {\n",
        ),
        (
            "graphics/src/apple/scene.rs",
            "        let start = Instant::now();\n        let bake = Bake::Survey;\n",
            "        let start = Instant::now();\n        super::lab218::mark(\"scene_build_start\", \"\");\n"
            "        super::lab218::digest_begin();\n        let _build219 = super::lab218::build_begin(); // C03 R8: scope of this build\n"
            "        let bake = Bake::Survey;\n",
        ),
        # J01-R2-02 content seal: hash each CPU source mesh once, before it
        # feeds both BLAS (builder.add) and the upload (main/shadow/mirror).
        (
            "graphics/src/apple/scene.rs",
            "        world::kovik::districts(&mut city, |m| {\n            if let Some(b) = builder.as_mut() {\n",
            "        world::kovik::districts(&mut city, |m| {\n            super::lab218::digest_mesh(1, &m);\n"
            "            if let Some(b) = builder.as_mut() {\n",
        ),
        (
            "graphics/src/apple/scene.rs",
            "        let mut blocks = city.reflection_grid();\n",
            "        super::lab218::digest_mesh(2, &city);\n        let mut blocks = city.reflection_grid();\n",
        ),
        (
            "graphics/src/apple/scene.rs",
            "        let (terrain, heights) = world::terrain_for(bake);\n",
            "        let (terrain, heights) = world::terrain_for(bake);\n        super::lab218::digest_mesh(3, &terrain);\n",
        ),
        # N05-R4-01: one public close point, after Duo done and every
        # finalizer of the trial-finished block (V1/V3 edit other lines).
        (
            "graphics/src/apple/mod.rs",
            "                    self.action(Action::Home);\n                }\n                return;\n            }\n            self.ui.period = t.period;\n",
            "                    lab218::trial_closed(); // C03 R4: last statement after all finalizers\n"
            "                    self.action(Action::Home);\n                }\n                return;\n            }\n            self.ui.period = t.period;\n",
        ),
        # J01-R5-01: actual-use credentials (instance seq + build generation).
        ("graphics/src/apple/lab218.rs", "    pub selected: u64,\n}\n",
         "    pub selected: u64,\n    /// J01-R5-01: sequence and build generation of the Programs instance used.\n"
         "    pub seq: u64,\n    pub gen: u64,\n}\n"),
        # N01-R6-01: between headlights and post, so G1 R5's exact anchors
        # (struct head, `Ok(Self {` + air, and the `post: ...?,\n        })` tail)
        # stay byte-identical.
        ("graphics/src/apple/pipeline.rs", "    pub headlights: Pipe,\n    pub post: Pipe,\n}\n",
         "    pub headlights: Pipe,\n    /// J01-R5-01: 0 until a construction succeeds (see Programs::library).\n"
         "    pub seq219: u64,\n    pub gen219: u64,\n    pub post: Pipe,\n}\n"),
        ("graphics/src/apple/pipeline.rs",
         "            headlights: alpha(\"headlights_vs\", \"headlights_fs\")?,\n            post: make(d, &post, \"vs\", \"fs\", false)?,\n",
         "            headlights: alpha(\"headlights_vs\", \"headlights_fs\")?,\n            seq219: 0,\n            gen219: 0,\n"
         "            post: make(d, &post, \"vs\", \"fs\", false)?,\n"),
        ("graphics/src/apple/scene.rs",
         "        if self.nocturnal.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) { self.experiment218.library=4; }\n",
         "        if self.nocturnal.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) { self.experiment218.library=4; }\n"
         "        // J01-R5-01: the instance really used, never rebuilt from the request.\n"
         "        self.experiment218.seq = pipes.seq219;\n        self.experiment218.gen = pipes.gen219;\n"
         "        super::lab218::note_use(&self.experiment218);\n"),
        ("graphics/build.rs", "mod cloud_map;\n", "mod cloud_map;\nmod lab219_build;\n"),
        (
            "graphics/build.rs",
            "    #[cfg(feature = \"apple-native\")]\n    native_shaders::generate();\n}",
            "    #[cfg(feature = \"apple-native\")]\n    native_shaders::generate();\n"
            "    // 219 (C03): after the A libraries exist in OUT_DIR.\n"
            "    lab219_build::generate();\n}",
        ),
    ]


def _appends() -> list[tuple[str, str]]:
    return [("graphics/src/apple/lab218.rs", _read(SRC / "lab218_tail.rs"))]


def _creates() -> list[tuple[str, str]]:
    return [
        ("graphics/lab219_build.rs", _read(SRC / "lab219_build.rs")),
        ("graphics/src/apple/bench219/README.md", README),
    ]


def _load(path: pathlib.Path, name: str):
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = old


def _hook_paths(hooks) -> dict[str, pathlib.Path]:
    if hooks in ("R8", "R7", "R6", "R5", "R4", "R3", "R2"):  # a named round, never a silent fallback to another
        return {w: JOBS01 / hooks / w / "patch.py" for w in ("I2", "I1")}
    if isinstance(hooks, dict) and set(hooks) == {"I2", "I1"}:
        return {w: pathlib.Path(hooks[w]).resolve() for w in ("I2", "I1")}
    raise RuntimeError('hooks must be "R8", "R7", "R6", "R5", "R4", "R3", "R2", {"I2": path, "I1": path} or None')


def _marks(who: str, mod) -> dict[str, list[str]]:
    own = getattr(mod, "HOOK_MARKERS", None)
    return own if isinstance(own, dict) and own else HOOK_MARKS[who]


def _hook_state(root: pathlib.Path, marks: dict[str, list[str]]) -> str:
    """'all' | 'none' | 'partial:<missing>' over every marker of the set."""
    have, missing = 0, []
    for rel, ms in marks.items():
        text = _read(root / rel) if (root / rel).is_file() else ""
        for m in ms:
            n = text.count(m)
            if n == 1:
                have += 1
            elif n == 0:
                missing.append(f"{rel}:{m}")
            else:
                return f"partial:{rel}:{m} x{n}"
    total = sum(len(v) for v in marks.values())
    return "all" if have == total else "none" if have == 0 else "partial:" + ",".join(missing)


def _hooks(root: pathlib.Path, hooks, log: list[str]) -> list:
    """Applies I2 then I1 hooks. Returns modules applied in this call."""
    paths = _hook_paths(hooks)
    for who, p in paths.items():
        if not p.is_file():
            raise RuntimeError(f"{who} hooks {p} missing (no implicit fallback to another round)")
        if isinstance(hooks, str) and f"/{hooks}/" not in p.as_posix():
            raise RuntimeError(f"{who} hooks resolve outside {hooks}: {p}")
    done = []
    for who, p in paths.items():
        mod = _load(p, f"c03_hooks_{who.lower()}_{hashlib.sha256(str(p).encode()).hexdigest()[:8]}")
        marks = _marks(who, mod)
        state = _hook_state(root, marks)
        if state == "all":
            log.append(f"hooks {who} already complete, skipped")
            continue
        if state != "none":
            for m in reversed(done):
                getattr(m, "revert_hooks", lambda r: None)(root)
            raise RuntimeError(f"{who} hooks incomplete in tree ({state}); re-clone root")
        fn = getattr(mod, "apply_hooks", None)
        if fn is None:
            raise RuntimeError(f"{who}: {p} has no apply_hooks(root)")
        try:
            fn(root)
            after = _hook_state(root, marks)
            if after != "all":
                raise RuntimeError(f"markers after apply_hooks: {after}")
        except Exception as e:
            undo_self = getattr(mod, "revert_hooks", None)
            if undo_self is not None and _hook_state(root, marks) == "all":
                undo_self(root)
            for m in reversed(done):  # atomic: undo hooks applied in this call
                undo = getattr(m, "revert_hooks", None)
                if undo is None:
                    raise RuntimeError(f"{who} hooks failed ({e}); earlier hooks cannot be reverted, re-clone root") from e
                undo(root)
            raise RuntimeError(f"{who} hooks failed, earlier hooks reverted: {e}") from e
        done.append(mod)
        log.append(f"hooks {who} applied {p} sha256={hashlib.sha256(p.read_bytes()).hexdigest()}")
    return done


def _guard(root: pathlib.Path) -> None:
    """root must be a real directory strictly below D/work (N01-R1-05)."""
    work = D / "work"
    r = pathlib.Path(root).absolute()
    if r.resolve() != r or work.resolve() != work or work not in r.parents:
        raise RuntimeError(f"{root}: expected a non-linked clone below {work}")


def _private(p: pathlib.Path) -> None:
    if p.is_symlink() or p.resolve() != p or (p.exists() and p.stat().st_nlink != 1):
        raise RuntimeError(f"{p}: not a private clone file (link)")


def _plan(root: pathlib.Path, forward: bool) -> dict[pathlib.Path, str]:
    files: dict[pathlib.Path, str] = {}

    def text(rel: str) -> str:
        p = root / rel
        if p not in files:
            if not p.is_file():
                raise RuntimeError(f"missing {rel}")
            files[p] = _read(p)
        return files[p]

    for rel, old, new in _edits():
        a, b = (old, new) if forward else (new, old)
        t = text(rel)
        n = t.count(a)
        if n != 1:
            state = "already applied" if forward and t.count(b) == 1 else "anchor drift"
            raise RuntimeError(f"{rel}: expected 1 match, found {n} ({state}): {a[:60]!r}")
        files[root / rel] = t.replace(a, b, 1)
    for rel, add in _appends():
        t = text(rel)
        if forward:
            if TAIL_MARK in t:
                raise RuntimeError(f"{rel}: tail already applied")
            files[root / rel] = t + add
        else:
            if not t.endswith(add):
                raise RuntimeError(f"{rel}: tail changed, refusing revert")
            files[root / rel] = t[: -len(add)]
    return files


def apply(root: pathlib.Path, hooks="R8") -> list[str]:
    root = pathlib.Path(root).absolute()
    _guard(root)
    if not (root / "graphics/src/apple/lab218.rs").is_file():
        raise RuntimeError(f"{root} is not a src218 clone")
    for rel, _ in _creates():
        if rel.endswith(".rs") and (root / rel).exists():
            raise RuntimeError(f"{rel} exists (already applied?)")
    log: list[str] = []
    # Validate C03 anchors before touching anything, then hooks, then re-plan.
    for p in _plan(root, True):
        _private(p)
    applied = _hooks(root, hooks, log) if hooks is not None else []
    try:
        files = _plan(root, True)
    except Exception:
        for m in reversed(applied):
            getattr(m, "revert_hooks", lambda r: None)(root)
        raise
    _commit(root, files, applied, log)
    log.append(f"c03 fingerprint {fingerprint()}")
    return log


_TMP_SEQ = [0]


def _atomic(p: pathlib.Path, text: str) -> None:
    """N01-R4-06b: a unique temporary created exclusively (O_EXCL) next to the
    target, then os.replace; only the temporary this call created is removed."""
    _TMP_SEQ[0] += 1
    tmp = p.with_name(f".{p.name}.c03tmp.{os.getpid()}.{_TMP_SEQ[0]}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    made = True
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, p)
        made = False
    finally:
        if made:
            tmp.unlink(missing_ok=True)


def _commit(root: pathlib.Path, files: dict, applied: list, log: list[str]) -> None:
    """N01-R3-06b: every file goes through a temporary and os.replace; any
    failure restores the originals, removes created files and reverts the
    hooks applied in this call, so the clone is never left half-patched."""
    originals = {p: _read(p) for p in files}
    done: list[pathlib.Path] = []
    created: list[pathlib.Path] = []
    try:
        for p, t in files.items():
            _atomic(p, t)
            done.append(p)
            log.append(f"edit {p.relative_to(root)}")
        for rel, body in _creates():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                _atomic(p, body)
                created.append(p)
                log.append(f"create {rel}")
    except Exception:
        for p in reversed(done):
            _atomic(p, originals[p])
        for p in created:
            p.unlink(missing_ok=True)
        for m in reversed(applied):
            getattr(m, "revert_hooks", lambda r: None)(root)
        raise


def revert(root: pathlib.Path) -> list[str]:
    """Undo C03 edits only (I1/I2 hooks are theirs to revert)."""
    root = pathlib.Path(root).absolute()
    _guard(root)
    files = _plan(root, False)
    for p in files:
        _private(p)
    for rel, body in _creates():
        p = root / rel
        if p.exists() and _read(p) != body:
            raise RuntimeError(f"{rel} changed since apply, refusing revert")
    log: list[str] = []
    # N01-R4-06b: symmetric rollback. Originals and created bodies are kept so
    # a failure half way restores the applied state exactly.
    originals = {p: _read(p) for p in files}
    removed: list[tuple[pathlib.Path, str]] = []
    done: list[pathlib.Path] = []
    try:
        for p, t in files.items():
            _atomic(p, t)
            done.append(p)
            log.append(f"revert {p.relative_to(root)}")
        for rel, body in _creates():
            p = root / rel
            if p.exists():
                p.unlink()
                removed.append((p, body))
                log.append(f"remove {rel}")
    except Exception:
        for p in reversed(done):
            _atomic(p, originals[p])
        for p, body in removed:
            _atomic(p, body)
        raise
    d = root / "graphics/src/apple/bench219"
    if d.is_dir() and not any(d.iterdir()):
        d.rmdir()
    return log


def fingerprint() -> str:
    """sha256 over this patch and its sources (tests excluded), for iterations.csv."""
    h = hashlib.sha256()
    for p in sorted([HERE / "patch.py", *SRC.rglob("*")]):
        if p.is_file():
            h.update(p.relative_to(HERE).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "apply" and len(sys.argv) >= 3:
        print("\n".join(apply(pathlib.Path(sys.argv[2]), hooks=None if "--no-hooks" in sys.argv else ("R7" if "--r7-hooks" in sys.argv else "R8"))))
    elif cmd == "revert" and len(sys.argv) == 3:
        print("\n".join(revert(pathlib.Path(sys.argv[2]))))
    elif cmd == "fingerprint":
        print(fingerprint())
    else:
        print("usage: patch.py apply ROOT [--no-hooks] | revert ROOT | fingerprint", file=sys.stderr)
        sys.exit(2)
