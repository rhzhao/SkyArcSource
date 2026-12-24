"""02/M3 R3 static checker for transformed A1 MSL (usable by G3/F3/F5/M1).

python3 -B check_msl.py ORIG NEW [--allow name,name] [--add name,name] [--m3]

Exit 0 pass, 1 fail. Checks, in order:
  1. Top-level items are split by brace depth (comments/strings stripped).
     Every item of ORIG exists in NEW in the same relative order.
  2. Items not listed in --allow are byte-identical.
  3. New items must be listed in --add (or be the M3 block items with --m3).
  4. Entry points (vertex/fragment/kernel) keep the exact signature text,
     even if allowed; the ordered list of [[...]] attributes of ORIG items is
     unchanged; added items carry no [[...]] attribute and no device writes.
  5. reflectedHit / nativeHit / nativeAny / reliefHit / airHit are byte-identical
     unless named in --allow (coplanar +-0.002 m, equal-distance lowest ID).
  6. --m3: exactly one M3 block, equal to patch.block(ORIG) (hash printed).
     --m3-valid NAME: same, for a block built with patch.block(..., valid_fn=NAME);
     NAME itself must be listed in --add (N02-R2-05).
No compilation, no GPU. Pure text.
"""
import re
import sys
from hashlib import sha256
from pathlib import Path

sys.dont_write_bytecode = True

_ENTRY = re.compile(r"^(vertex|fragment|kernel)\b")
_RT = ("reflectedHit", "nativeHit", "nativeAny", "reliefHit", "airHit")
_COPLANAR = ("hit.distance - 0.002f", "hit.distance + 0.002f",
             "(distance < closest || (distance == closest && candidate < index))",
             "params.force_opacity(forced_opacity::non_opaque);")
_M3_ITEMS = ("M3SceneHit", "m3_air_test", "m3_flying", "M3AirFrame", "m3_air_frame",
             "m3_air_shade", "m3_scene_hit", "m3_scene_shade", "m3_scene_ray")


def _strip(line: str) -> str:
    # Enough for Naga MSL plus the inline raytracing comments.
    line = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
    i = line.find("//")
    return line if i < 0 else line[:i]


def items(src: str):
    """Yield (name, text) for each top-level item. Unnamed items get '#n'."""
    out, buf, depth, n = [], [], 0, 0
    in_block = False
    for line in src.split("\n"):
        code = _strip(line)
        if "/*" in code or in_block:
            # Naga output has no block comments; refuse rather than guess.
            raise ValueError("block comments are not supported")
        buf.append(line)
        depth += code.count("{") - code.count("}")
        if depth < 0:
            raise ValueError("unbalanced braces")
        if depth == 0 and not code.strip() and not "".join(buf).strip(" \n/").strip():
            pass
        if depth == 0 and code.strip() and (code.rstrip().endswith("}") or code.rstrip().endswith("};")
                                             or code.rstrip().endswith(";") or code.startswith("#")):
            text = "\n".join(buf)
            out.append((_name(text, n), text))
            n += 1
            buf = []
    if depth:
        raise ValueError("unterminated item")
    tail = "\n".join(buf)
    if tail.strip():
        out.append((_name(tail, n), tail))
    seen, named = {}, []
    out = [(k, _trim(t)) for k, t in out]
    for k, t in out:
        seen[k] = seen.get(k, 0) + 1
        named.append((k if seen[k] == 1 else f"{k}~{seen[k]}", t))
    return named


def _trim(text: str) -> str:
    """Drop leading blank/comment-only lines: they belong to layout, not the item."""
    lines = text.split("\n")
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("//")):
        lines.pop(0)
    return "\n".join(lines)


def _name(text: str, n: int) -> str:
    body = "\n".join(l for l in text.split("\n") if l.strip() and not l.strip().startswith("//"))
    m = re.match(r"\s*struct\s+(\w+)", body)
    if m:
        return m.group(1)
    head = body.split("{", 1)[0]
    # N02-R2-01: `__attribute__((noinline)) metal::float2 reflectedHit(` must be
    # named reflectedHit, not __attribute__.
    head = re.sub(r"__attribute__\s*\(\((?:[^()]|\([^()]*\))*\)\)", " ", head)
    m = re.search(r"(\w+)\s*\(", head)
    if m and "(" in head and not body.lstrip().startswith(("#", "typedef", "constant ", "using ")):
        return m.group(1)
    return "#" + sha256(text.strip().encode()).hexdigest()[:12]


def _writable_device(text: str):
    """Every `device` reference, pointer or cast must point to const memory.

    N02-R1-01: split on , ; ( ) { } so a later `const` cannot hide a writable one.
    N02-R2-02: the const must qualify the pointee, i.e. appear before the first
    `*` / `&` that follows `device`. Accepted: `device T const&`, `const device T*`,
    `device const T*`. Rejected: `device T* const p`, `device T& x`, `device T x`.
    """
    code = "\n".join(_strip(l) for l in text.split("\n"))
    bad = []
    for piece in re.split(r"[,;(){}]", code):
        for m in re.finditer(r"\bdevice\b", piece):
            after = piece[m.start():]
            stop = re.search(r"[*&]", after)
            qual = piece[:m.start()] + (after[:stop.start()] if stop else after)
            if not re.search(r"\bconst\b", qual):
                bad.append(" ".join(piece.split())[:60])
    return bad


def _attrs(text: str):
    return re.findall(r"\[\[[^\]]*\]\]", text)


def _sig(text: str) -> str:
    return text.split("{", 1)[0]


def check(orig: str, new: str, allow=(), add=(), m3=False, m3_valid=None):
    errs = []
    a, b = items(orig), items(new)
    an = [k for k, _ in a]
    bn = [k for k, _ in b]
    bmap = dict(b)
    dup = sorted(k for k in bn if "~" in k and not k.startswith("#"))
    if dup:
        errs.append(f"duplicate named items in NEW: {dup}")
    extra_ok = set(add) | (set(_M3_ITEMS) if m3 else set())
    pos = [bn.index(k) for k in an if k in bmap]
    if pos != sorted(pos):
        errs.append("ORIG item order changed")
    for k, t in a:
        if k not in bmap:
            errs.append(f"missing item {k}")
            continue
        u = bmap[k]
        if _ENTRY.match(t.lstrip()) and _sig(t) != _sig(u):
            errs.append(f"entry signature changed: {k}")
        if _attrs(t) != _attrs(u):
            errs.append(f"[[...]] attributes changed in {k}")
        if t != u and k not in allow:
            errs.append(f"item changed without --allow: {k}")
        if t != u and k in _RT and k not in allow:
            errs.append(f"hardware query wrapper changed: {k}")
        if k == "reflectedHit":
            # M4: allowing the wrapper never waives the coplanar rule.
            for rule in _COPLANAR:
                if rule in t and rule not in u:
                    errs.append(f"reflectedHit lost coplanar rule {rule!r}")
    for k, t in b:
        if k in dict(a):
            continue
        if k not in extra_ok:
            errs.append(f"unexpected new item {k}")
        if _attrs(t):
            errs.append(f"new item {k} declares [[...]] attributes")
        bad = _writable_device(t)
        if bad:
            errs.append(f"new item {k} has writable device reference(s): {bad}")
    info = {}
    if m3:
        here = Path(__file__).resolve().parent
        sys.path.insert(0, str(here))
        import patch  # noqa: E402  same directory, no pycache
        if new.count(patch.BEGIN) != 1 or new.count(patch.END) != 1:
            errs.append("M3 block missing or duplicated")
        else:
            have = new[new.index(patch.BEGIN): new.index(patch.END) + len(patch.END) + 1]
            want = None
            for fn in ("building_light",) + tuple(x for x in (*allow, *add) if x.startswith("f3_")):
                cand = patch.block(orig, fn, valid_fn=m3_valid)
                if cand == have:
                    want = cand
            if want is None:
                errs.append("M3 block differs from patch.block(ORIG)")
            info["m3_block_sha256"] = sha256(have.encode()).hexdigest()
    return errs, info


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    orig = Path(argv[1]).read_text()
    new = Path(argv[2]).read_text()
    allow, add, m3, m3_valid = (), (), False, None
    i = 3
    while i < len(argv):
        if argv[i] == "--allow":
            allow = tuple(x for x in argv[i + 1].split(",") if x)
            i += 2
        elif argv[i] == "--add":
            add = tuple(x for x in argv[i + 1].split(",") if x)
            i += 2
        elif argv[i] == "--m3-valid":
            m3, m3_valid = True, argv[i + 1]
            i += 2
        elif argv[i] == "--m3":
            m3 = True
            i += 1
        else:
            print(f"unknown argument {argv[i]}")
            return 1
    errs, info = check(orig, new, allow, add, m3, m3_valid)
    nb = dict(items(new))
    changed = sorted(k for k, t in items(orig) if nb.get(k, t) != t)
    print(f"orig {sha256(orig.encode()).hexdigest()[:16]} new {sha256(new.encode()).hexdigest()[:16]} changed={changed} {info}")
    for e in errs:
        print("FAIL", e)
    print("PASS" if not errs else "FAIL")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
