"""C03 · Duo 219 packaging checks. Read-only; prints JSON, exit 1 on failure.

    python3 -B check.py src ROOT [--d D]     # patched work clone, before build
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


def _find_d() -> pathlib.Path:
    """D from --d, else the nearest parent holding baseline/A1.sha256 (N01-R1-11)."""
    if "--d" in sys.argv:
        return pathlib.Path(sys.argv[sys.argv.index("--d") + 1]).resolve()
    for p in HERE.parents:
        if (p / "baseline/A1.sha256").is_file():
            return p
    raise SystemExit("cannot locate D (pass --d D)")


D = _find_d()
A1 = D / "baseline" / "A1"
A1_SUM = D / "baseline" / "A1.sha256"
A1_SUM_SHA = "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"
ARMS = ["G", "GS", "FS", "F", "F2", "GP"]
LIBS = ["hardware", "daylight", "clear_dusk", "nocturnal", "night"]
A_FILES = ["apple", *LIBS, "post"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def normalize(src: str) -> str:
    """Mirror of lab219_build::normalize: drop // and /* */ comments (strings
    kept) and join whitespace before '('."""
    o, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            j = min(j + 1, n)
            o.append(src[i:j]); i = j
        elif src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
        elif src.startswith("/*", i):
            k = src.find("*/", i + 2)
            i = n if k < 0 else k + 2
            o.append(" ")
        else:
            o.append(c); i += 1
    return re.sub(r"\s+\(", "(", "".join(o))


def strip_attributes(t: str) -> str:
    return re.sub(r"\[\[.*?\]\]", " ", t, flags=re.S)


def squash(t: str) -> str:
    return re.sub(r"\s+", "", t)


def join_continuations(t: str) -> str:
    """N01-R3-05: mirror of lab219_build::join_continuations."""
    return t.replace("\\\r\n", " ").replace("\\\n", " ")


def order_key(t: str) -> str:
    return re.sub(r"[\s()]", "", t)


def code_mask(t: str) -> list:
    m, i = [True] * len(t), 0
    while i < len(t):
        if t[i] in "\"'":
            q, st = t[i], i
            i += 1
            while i < len(t) and t[i] != q:
                i += 2 if t[i] == "\\" else 1
            e = min(i + 1, len(t))
            for x in range(st, e):
                m[x] = False
            i = e
        else:
            i += 1
    return m


def balanced(t, mask, at, o, c):
    if at >= len(t) or t[at] != o:
        return None
    d = 0
    for j in range(at, len(t)):
        if not mask[j]:
            continue
        if t[j] == o:
            d += 1
        elif t[j] == c:
            d -= 1
            if d == 0:
                return at, j + 1
    return None


def is_ident(ch):
    return ch.isalnum() or ch == "_"


def reflected_body(t: str):
    """Mirror of lab219_build::reflected_body (stand-alone name, literals skipped)."""
    mask, frm = code_mask(t), 0
    while True:
        i = t.find("reflectedHit(", frm)
        if i < 0:
            return None
        frm = i + len("reflectedHit")
        if not mask[i] or (i > 0 and is_ident(t[i - 1])):
            continue
        r = balanced(t, mask, frm, "(", ")")
        if r is None:
            return None
        k = r[1] + len(t[r[1]:]) - len(t[r[1]:].lstrip())
        if t[k:k + 1] == "{":
            r2 = balanced(t, mask, k, "{", "}")
            return t[r2[0]:r2[1]] if r2 else None


def call(body, mask, kw):
    frm = 0
    while True:
        i = body.find(kw, frm)
        if i < 0:
            return None
        frm = i + len(kw)
        if not mask[i] or (i > 0 and is_ident(body[i - 1])):
            continue
        k = i + len(kw)
        while k < len(body) and body[k].isspace():
            k += 1
        r = balanced(body, mask, k, "(", ")")
        if r:
            return r


def order_scope(v: str):
    """Mirror of lab219_build::order_scope; None when accepted, else reason."""
    t = join_continuations(v)
    fk = order_key(t)
    if "#if0" in fk or "#iffalse" in fk:
        return "strict: #if 0 present"
    body = reflected_body(t)
    if body is None:
        return "strict: no reflectedHit definition"
    key = order_key(body)
    for dead in ("iffalse", "if0&&", "if0||", "if0{", "if0;", "whilefalse", "while0", "false&&", "&&false"):
        if dead in key:
            return f"strict: constant-false guard {dead!r} in reflectedHit"
    if any(i == 0 or (not is_ident(key[i - 1]) and key[i - 1] != ".") for i in range(len(key)) if key.startswith("0&&", i)):
        return "strict: constant-false guard '0&&' in reflectedHit"
    mask = code_mask(body)
    r = call(body, mask, "query.reset")
    if r is None:
        return "strict: no query.reset in reflectedHit"
    if "nativeScene" not in re.split(r"[^A-Za-z0-9_]", body[r[0] + 1:r[1] - 1]):
        return "strict: query.reset without nativeScene argument"
    frm = r[1]
    while True:
        sub = body[frm:]
        c = call(sub, code_mask(sub), "while")
        if c is None:
            return "strict: no while(query.next()) loop after query.reset"
        cond, after = order_key(sub[c[0]:c[1]]), frm + c[1]
        if cond == "query.next":
            rest = body[after:]
            k = after + len(rest) - len(rest.lstrip())
            blk = balanced(body, mask, k, "{", "}")
            if blk is None:
                return "strict: hit loop has no braced block"
            return None if ORDER in order_key(body[blk[0]:blk[1]]) else "strict: equal-distance order not inside the hit loop"
        frm = after


def entries(src: str) -> list[str]:
    body = "\n".join(l for l in join_continuations(normalize(src)).splitlines() if not l.lstrip().startswith("#"))
    words = strip_attributes(body).split()
    out = set()
    for k, w in enumerate(words):
        kw = w.lstrip("[];}")
        if kw not in ("vertex", "fragment", "kernel"):
            continue
        if k:
            p = words[k - 1]
            if not (p.endswith(";") or p.endswith("}") or p.endswith("]]") or p.startswith("#") or p.endswith("{")):
                continue
        for w2 in words[k + 1:k + 6]:
            if "(" in w2:
                name = re.split(r"[^A-Za-z0-9_]", w2.split("(", 1)[0])[-1]
                if name:
                    out.add(name)
                break
    return sorted(out)


ORDER = "distance==closest&&candidate<index"


STRICT = "--strict-order" in sys.argv  # J01-R3-03 opt-in, same as SKYARC_ORDER_SCOPE=strict


def validate(v: bytes, a: str) -> tuple[bool, str]:
    ok, why = validate_legacy(v, a)
    if ok and STRICT and order_scope(normalize(a)) is None:
        r = order_scope(normalize(v.decode("utf-8", "replace")))
        if r:
            return False, r
    return ok, why


def validate_legacy(v: bytes, a: str) -> tuple[bool, str]:
    """Python mirror of lab219_build::validate."""
    try:
        raw = v.decode("utf-8")
    except UnicodeDecodeError:
        return False, "not utf-8"
    if not raw.strip():
        return False, "empty"
    s, an = normalize(raw), normalize(a)
    if not s.strip():
        return False, "only comments"
    if "flight_hit(" in s or "relief_hit(" in s:
        return False, "software tracing"
    if "commit_triangle_intersection(" in s:
        return False, "commit_triangle_intersection"
    if "metal_raytracing" not in s:
        return False, "no metal_raytracing"
    for n in ("nativeScene", "nativeRelief", "nativeVehicle"):
        k = f"primitive_acceleration_structure {n}"
        if k in an and k not in s:
            return False, f"missing {n}"
    if ORDER in order_key(an) and ORDER not in order_key(s):
        return False, "missing equal-distance id order"
    have = set(entries(raw))
    for e in entries(a):
        if e not in have:
            return False, f"missing entry {e}"
    warn = []
    for pat in ("tracer.intersect(", "opaque.intersect(", "intersection_query<triangle_data>",
                "accept_any_intersection(true)", "forced_opacity::non_opaque"):
        x, y, r = an.count(pat), s.count(pat), raw.count(pat)
        if x != y:
            warn.append(f"warn:{pat.rstrip('(')}={y}/A{x}")
        if r != y:
            warn.append(f"warn:{pat.rstrip('(')}-in-comments={r - y}")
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
                    if not f.name.startswith(".") and f.name not in {f"{l}.metal" for l in LIBS}:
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
        (pipe, "if lab::freeze(lib, used)", 1), (lab, "fn partial()", 1), (lab, "fn seal()", 1),
        (lab, "fn json_escape(", 1), (scene, 'super::lab218::mark("scene_build_start"', 1),
        (scene, "super::lab218::digest_mesh(", 3), (scene, "super::lab218::digest_begin();", 1),
        (lab, "SEAL_VERSION: u32 = 2", 1), (lab, "fn trial_closed()", 1), (lab, "fn hash_ms()", 1),
        (lab, "fn close_part(", 1), (lab, "fn close_part_artifacts(", 1), (lab, "fn note_use(", 1), (lab, "pub seq: u64,", 1),
        (pipe, "p.seq219 = super::lab218::next_programs_seq();", 1), (scene, "super::lab218::note_use(&self.experiment218);", 1),
        (scene, "let _build219 = super::lab218::build_begin();", 1), (lab, "fn use_completed(", 1),
        (lab, "fn use_presented(", 1), (lab, "impl Drop for BuildScope", 1), (pipe, "super::lab218::constructed(lib, p.seq219)", 1), (lab, "\\\"unexpected\\\":[{}]", 1), (lab, "fn expect_part(", 1),
        (lab, "fn settle_state(", 1), (lab, "\"lock\\\":\\\"{lock}", 1), (lab, "fn compile_error(", 1), (pipe, "lab::compile_error(lib, &e);", 1),
        (scene, "super::lab218::log_rt(d, ray::support(d))", 1),
        (scene, "super::lab218::freeze_resources([", 1),
        (build, "mod lab219_build;", 1), (build, "lab219_build::generate();", 1),
    ]
    for text, pat, n in must:
        c = text.count(pat)
        if c != n:
            errs.append(f"expected {n}x {pat!r}, found {c}")
    modrs = (g / "src/apple/mod.rs").read_text(encoding="utf-8")
    if modrs.count("lab218::trial_closed();") != 1:
        errs.append("mod.rs: expected exactly one lab218::trial_closed();")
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
