"""C03 · Duo 219 R2 public wiring patch (full draft; independent of R1).

    apply(root, hooks="R2" | {"I2": path, "I1": path} | None) -> list[str]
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
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROUND = HERE.parent  # D/jobs/01/R2
D = HERE.parents[3]  # .../R02
HOOK_MARK = {  # file, marker that proves the hooks are in
    "I2": ("graphics/src/apple/render.rs", "// I2-219 submission"),
    "I1": ("graphics/src/apple/mod.rs", "mod meter;"),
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
            "        let bake = Bake::Survey;\n",
        ),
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
    if hooks == "R2":
        return {w: ROUND / w / "patch.py" for w in ("I2", "I1")}
    if isinstance(hooks, dict) and set(hooks) == {"I2", "I1"}:
        return {w: pathlib.Path(hooks[w]).resolve() for w in ("I2", "I1")}
    raise RuntimeError('hooks must be "R2", {"I2": path, "I1": path} or None')


def _hooks(root: pathlib.Path, hooks, log: list[str]) -> list:
    """Applies I2 then I1 hooks. Returns modules applied in this call."""
    paths = _hook_paths(hooks)
    for who, p in paths.items():
        if not p.is_file():
            raise RuntimeError(f"{who} hooks {p} missing (R1 is never used implicitly)")
        if "/R1/" in p.as_posix() and hooks == "R2":
            raise RuntimeError(f"{who} hooks resolve into R1: {p}")
    done = []
    for who, p in paths.items():
        rel, mark = HOOK_MARK[who]
        if mark in _read(root / rel):
            log.append(f"hooks {who} already present ({mark!r}), skipped")
            continue
        mod = _load(p, f"c03_hooks_{who.lower()}_{hashlib.sha256(str(p).encode()).hexdigest()[:8]}")
        fn = getattr(mod, "apply_hooks", None)
        if fn is None:
            raise RuntimeError(f"{who}: {p} has no apply_hooks(root)")
        try:
            fn(root)
        except Exception as e:
            for m in reversed(done):  # atomic: undo hooks applied in this call
                undo = getattr(m, "revert_hooks", None)
                if undo is None:
                    raise RuntimeError(f"{who} hooks failed ({e}); earlier hooks cannot be reverted, re-clone root") from e
                undo(root)
            raise RuntimeError(f"{who} hooks failed, earlier hooks reverted: {e}") from e
        if mark not in _read(root / rel):
            raise RuntimeError(f"{who} apply_hooks returned but marker {mark!r} is absent")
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


def apply(root: pathlib.Path, hooks="R2") -> list[str]:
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
    for p, t in files.items():
        p.write_text(t, encoding="utf-8")
        log.append(f"edit {p.relative_to(root)}")
    for rel, body in _creates():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.write_text(body, encoding="utf-8")
            log.append(f"create {rel}")
    log.append(f"c03 fingerprint {fingerprint()}")
    return log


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
    for p, t in files.items():
        p.write_text(t, encoding="utf-8")
        log.append(f"revert {p.relative_to(root)}")
    for rel, _ in _creates():
        p = root / rel
        if p.exists():
            p.unlink()
            log.append(f"remove {rel}")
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
        print("\n".join(apply(pathlib.Path(sys.argv[2]), hooks=None if "--no-hooks" in sys.argv else "R2")))
    elif cmd == "revert" and len(sys.argv) == 3:
        print("\n".join(revert(pathlib.Path(sys.argv[2]))))
    elif cmd == "fingerprint":
        print(fingerprint())
    else:
        print("usage: patch.py apply ROOT [--no-hooks] | revert ROOT | fingerprint", file=sys.stderr)
        sys.exit(2)
