"""C03 · Duo 219 R1 public wiring patch.

    apply(root: pathlib.Path, hooks: bool = True) -> list[str]
    revert(root: pathlib.Path) -> list[str]

`root` is a clone of D/baseline/src218 under D/work/. Composition order is
I2.apply -> I1.apply -> V1.apply -> C03.apply. With hooks=True, C03.apply first
calls I2 then I1 `apply_hooks(root)` (once each), then makes its own edits.
Every anchor must match exactly once or nothing is written. No top-level side
effects; no bytecode is written.
"""
from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
JOBS = HERE.parent  # D/jobs/01/R1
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


def _hooks(root: pathlib.Path, log: list[str]) -> None:
    for who in ("I2", "I1"):
        p = JOBS / who / "patch.py"
        if not p.is_file():
            raise RuntimeError(f"{who}/patch.py missing: run with hooks=False only if the main thread waives {who}")
        mod = _load(p, f"c03_hooks_{who.lower()}")
        fn = getattr(mod, "apply_hooks", None)
        if fn is None:
            raise RuntimeError(f"{who}/patch.py has no apply_hooks(root)")
        fn(root)
        log.append(f"hooks {who} applied")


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


def apply(root: pathlib.Path, hooks: bool = True) -> list[str]:
    root = pathlib.Path(root).resolve()
    if not (root / "graphics/src/apple/lab218.rs").is_file():
        raise RuntimeError(f"{root} is not a src218 clone")
    if "D/baseline" in str(root) or "/baseline/" in str(root):
        raise RuntimeError("refusing to patch the read-only baseline")
    for rel, _ in _creates():
        if rel.endswith(".rs") and (root / rel).exists():
            raise RuntimeError(f"{rel} exists (already applied?)")
    log: list[str] = []
    # Validate C03 anchors before touching anything, then run hooks, then re-plan.
    _plan(root, True)
    if hooks:
        _hooks(root, log)
    files = _plan(root, True)
    for p, t in files.items():
        p.write_text(t, encoding="utf-8")
        log.append(f"edit {p.relative_to(root)}")
    for rel, body in _creates():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.write_text(body, encoding="utf-8")
            log.append(f"create {rel}")
    return log


def revert(root: pathlib.Path) -> list[str]:
    """Undo C03 edits only (I1/I2 hooks are theirs to revert)."""
    root = pathlib.Path(root).resolve()
    files = _plan(root, False)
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
    """sha256 over this patch and its sources, for iterations.csv."""
    h = hashlib.sha256()
    for p in sorted([HERE / "patch.py", *SRC.rglob("*")]):
        if p.is_file():
            h.update(p.relative_to(HERE).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "apply" and len(sys.argv) >= 3:
        print("\n".join(apply(pathlib.Path(sys.argv[2]), hooks="--no-hooks" not in sys.argv)))
    elif cmd == "revert" and len(sys.argv) == 3:
        print("\n".join(revert(pathlib.Path(sys.argv[2]))))
    elif cmd == "fingerprint":
        print(fingerprint())
    else:
        print("usage: patch.py apply ROOT [--no-hooks] | revert ROOT | fingerprint", file=sys.stderr)
        sys.exit(2)
