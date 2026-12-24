"""C03 · Duo 219 packaging checks. Read-only; prints JSON, exit 1 on failure.

    python3 -B check.py src ROOT            # patched work clone, before build
    python3 -B check.py app EXECUTABLE [--root ROOT] [--off]
                                            # built Mach-O (or .app dir) after build

src: C03 edits present exactly once, no bench218 include, lab219_build.rs equals
     the C03 copy, D/baseline/A1 matches A1.sha256, and a preview of which
     bench219 files the build will accept (same rules as lab219_build.rs).
app: the binary embeds all seven A1 libraries byte-for-byte; every variant the
     preview accepts is embedded and every rejected/absent one is not; with
     --off no variant may be embedded (SKYARC_EXPERIMENT219=off build).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parents[3]  # .../R02
A1 = D / "baseline" / "A1"
A1_SUM = D / "baseline" / "A1.sha256"
A1_SUM_SHA = "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
ARMS = ["G", "GS", "FS", "F", "F2", "GP"]
LIBS = ["hardware", "daylight", "clear_dusk", "nocturnal", "night"]
A_FILES = ["apple", *LIBS, "post"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def entries(src: str) -> list[str]:
    out = set()
    for line in src.splitlines():
        for p in ("vertex ", "fragment ", "kernel "):
            if line.startswith(p):
                head = line[len(p):].split("(")[0].split()
                if head:
                    out.add(head[-1])
    return sorted(out)


def validate(v: bytes, a: str) -> tuple[bool, str]:
    """Python mirror of lab219_build::validate."""
    try:
        s = v.decode("utf-8")
    except UnicodeDecodeError:
        return False, "not utf-8"
    if not s.strip():
        return False, "empty"
    if "flight_hit(" in s or "relief_hit(" in s:
        return False, "software tracing"
    if "commit_triangle_intersection(" in s:
        return False, "commit_triangle_intersection"
    if "metal_raytracing" not in s:
        return False, "no metal_raytracing"
    for n in ("nativeScene", "nativeRelief", "nativeVehicle"):
        k = f"primitive_acceleration_structure {n}"
        if k in a and k not in s:
            return False, f"missing {n}"
    have = set(entries(s))
    for e in entries(a):
        if e not in have:
            return False, f"missing entry {e}"
    warn = []
    for pat in ("tracer.intersect(", "opaque.intersect(", "intersection_query<triangle_data>",
                "accept_any_intersection(true)", "forced_opacity::non_opaque"):
        x, y = a.count(pat), s.count(pat)
        if x != y:
            warn.append(f"warn:{pat.rstrip('(')}={y}/A{x}")
    return True, " ".join(warn)


def baseline() -> tuple[dict, list[str]]:
    errs = []
    raw = A1_SUM.read_bytes()
    if sha(raw) != A1_SUM_SHA:
        errs.append("A1.sha256 manifest hash differs from CONTRACT")
    want = {l.split()[1]: l.split()[0] for l in raw.decode().splitlines() if l.strip()}
    got = {}
    for f in A_FILES:
        b = (A1 / f"{f}.metal").read_bytes()
        got[f] = sha(b)
        if want.get(f"{f}.metal") != got[f]:
            errs.append(f"A1 {f}.metal differs from manifest")
    return got, errs


def preview(root: pathlib.Path) -> dict:
    d = root / "graphics/src/apple/bench219"
    res = {}
    for arm in ARMS:
        for lib in LIBS:
            p = d / arm / f"{lib}.metal"
            if not p.is_file():
                res[f"{arm}/{lib}"] = {"state": "missing"}
                continue
            b = p.read_bytes()
            ok, why = validate(b, (A1 / f"{lib}.metal").read_text(encoding="utf-8"))
            res[f"{arm}/{lib}"] = {"state": "accept" if ok else "reject", "why": why, "sha256": sha(b),
                                  "same_as_A": b == (A1 / f"{lib}.metal").read_bytes()}
    if d.is_dir():
        for x in sorted(d.iterdir()):
            if x.name.startswith(".") or x.suffix == ".md":
                continue
            if x.name not in ARMS:
                res[x.name] = {"state": "reject", "why": "unknown arm directory"}
            elif x.is_dir():
                for f in sorted(x.iterdir()):
                    if not f.name.startswith(".") and f.stem not in LIBS:
                        res[f"{x.name}/{f.name}"] = {"state": "reject", "why": "unknown file"}
    return res


def check_src(root: pathlib.Path) -> dict:
    errs: list[str] = []
    g = root / "graphics"
    lab = (g / "src/apple/lab218.rs").read_text(encoding="utf-8")
    pipe = (g / "src/apple/pipeline.rs").read_text(encoding="utf-8")
    scene = (g / "src/apple/scene.rs").read_text(encoding="utf-8")
    build = (g / "build.rs").read_text(encoding="utf-8")
    must = [
        (lab, 'v.as_str() == "--experiment219"', 1), (lab, "// 219 (C03) · library choice", 1),
        (lab, '"/lab219_table.rs"', 1), (lab, "VS,\n    VO,\n    V,\n    G,", 1),
        (pipe, "fn picked<T>(", 1), (pipe, "Self::library(d, ", 5), (pipe, "Lib::Night", 1),
        (scene, "super::lab218::log_rt(d, ray::support(d))", 1),
        (scene, "super::lab218::freeze_resources([", 1),
        (build, "mod lab219_build;", 1), (build, "lab219_build::generate();", 1),
    ]
    for text, pat, n in must:
        c = text.count(pat)
        if c != n:
            errs.append(f"expected {n}x {pat!r}, found {c}")
    for name, text in (("pipeline.rs", pipe), ("scene.rs", scene), ("lab218.rs", lab)):
        if re.search(r'include_str!\("bench218/', text):
            errs.append(f"{name} still includes bench218 MSL")
    if "terrain() { include_str" in pipe:
        errs.append("pipeline.rs still selects 218 terrain arm")
    b = g / "lab219_build.rs"
    if not b.is_file() or b.read_bytes() != (HERE / "src/lab219_build.rs").read_bytes():
        errs.append("graphics/lab219_build.rs missing or differs from C03 source")
    a1, e2 = baseline()
    errs += e2
    return {"mode": "src", "root": str(root), "ok": not errs, "errors": errs,
            "A1": a1, "bench219": preview(root)}


def check_app(exe: pathlib.Path, root: pathlib.Path | None, off: bool) -> dict:
    if exe.is_dir():  # .app bundle: main executable named in Info.plist; fall back to largest Mach-O
        cands = [p for p in exe.rglob("*") if p.is_file() and p.stat().st_size > 1 << 20
                 and p.read_bytes()[:4] in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")]
        if not cands:
            return {"mode": "app", "ok": False, "errors": ["no Mach-O found"]}
        exe = max(cands, key=lambda p: p.stat().st_size)
    data = exe.read_bytes()
    errs: list[str] = []
    a1, e2 = baseline()
    errs += e2
    present = {}
    for f in A_FILES:
        b = (A1 / f"{f}.metal").read_bytes()
        present[f"A/{f}"] = data.find(b) >= 0
        if not present[f"A/{f}"]:
            errs.append(f"A1 {f}.metal not embedded byte-for-byte")
        if a1[f].encode() not in data:
            errs.append(f"A1 {f} sha256 constant not embedded")
    if "experiment219".encode() not in data:
        errs.append("selector string missing")
    var = {}
    if root is not None:
        for key, r in preview(root).items():
            if "/" not in key or r["state"] == "missing" or key.split("/")[1].endswith(".metal"):
                continue
            arm, lib = key.split("/")
            p = root / "graphics/src/apple/bench219" / arm / f"{lib}.metal"
            b = p.read_bytes()
            inside = data.find(b) >= 0
            var[key] = {"state": r["state"], "embedded": inside, "sha_const": r["sha256"].encode() in data}
            if r.get("same_as_A"):
                continue  # identical bytes are always present via A
            should = r["state"] == "accept" and not off
            if inside != should:
                errs.append(f"{key}: embedded={inside} but expected {should} ({r['state']} {r.get('why','')})")
            if should and not var[key]["sha_const"]:
                errs.append(f"{key}: sha256 constant not embedded")
    return {"mode": "app", "exe": str(exe), "ok": not errs, "errors": errs, "A": present, "variants": var,
            "exe_sha256": sha(data)}


def main(argv: list[str]) -> int:
    sys.dont_write_bytecode = True
    if len(argv) >= 3 and argv[1] == "src":
        r = check_src(pathlib.Path(argv[2]).resolve())
    elif len(argv) >= 3 and argv[1] == "app":
        root = None
        if "--root" in argv:
            root = pathlib.Path(argv[argv.index("--root") + 1]).resolve()
        r = check_app(pathlib.Path(argv[2]).resolve(), root, "--off" in argv)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(r, indent=1, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
