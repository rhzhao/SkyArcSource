"""02/M3 R7 static checker for transformed A1 MSL (usable by G3/F3/F5/M1).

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


_RH_ORDER = ("intersector<triangle_data> opaque;", "opaque.intersect(r, nativeScene)",
             "hit.distance - 0.002f", "hit.distance + 0.002f",
             "params.force_opacity(forced_opacity::non_opaque);", "query.reset(r, nativeScene, params);",
             "while (query.next())",
             "(distance < closest || (distance == closest && candidate < index))",
             "closest = distance;", "index = candidate;",
             "return metal::float2(closest, float(index));")


def _rh_structure(text: str):
    """N02-R3-02 defence in depth, on comment-stripped code: ordered skeleton,
    exactly two returns (miss + final), no commit / goto / extra early exit."""
    code = _code(text)
    errs, at = [], 0
    for rule in _RH_ORDER:
        i = code.find(rule, at)
        if i < 0:
            errs.append(f"reflectedHit skeleton missing or out of order: {rule!r}")
            break
        at = i + len(rule)
    rets = re.findall(r"\breturn\b", code)
    if len(rets) != 2:
        errs.append(f"reflectedHit has {len(rets)} returns (expected 2: miss and final)")
    miss = "if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);"
    if miss not in code:
        errs.append("reflectedHit miss early-return changed")
    for banned in ("commit_triangle_intersection", "goto ", "break;", "continue;"):
        if banned in code:
            errs.append(f"reflectedHit contains {banned.strip()!r}")
    return errs


def _code(text: str) -> str:
    return "\n".join(_strip(l) for l in text.split("\n"))


_DIAG_PARAM = re.compile(r"^\s*thread\s+(GP219|G3Observation|G3Candidate)&\s+\w+,\s*$")
_DIAG_STMT = re.compile(r"^\s*(if\s*\((?P<cond>[^;{}]*)\)\s*)?(?P<lhs>(gp|obs)\.\w+)\s*(?P<op>\|=|\+=|=)\s*(?P<rhs>[^;{}]*)$")
# N02-R5-02: only approved diagnostic expressions may be stripped.
#   RHS: unsigned/float literals, gp./obs. fields, << | + * ( ) , and metal::min/max.
#   No other identifier (so `++index`, `index`, `hit.distance` are refused), no
#   ++/--, no assignment, no call other than metal::min/max (so query.next() is refused).
#   COND: read-only comparisons of identifiers/fields/literals; no call, no
#   assignment, no ++/--.
_RHS_TOKEN = re.compile(r"\s*(?:(?:gp|obs)\.\w+|metal::(?:min|max)(?=\s*\()|\d+(?:\.\d+)?[uUfF]?|<<|\||\+(?!\+)|\*|\(|\)|,)")
_COND_TOKEN = re.compile(r"\s*(?:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*(?!\s*\()|\d+(?:\.\d+)?[uUfF]?|==|!=|<=|>=|<(?!<)|>(?!>)|&&|\|\||!(?!=)|\(|\))")


def _tokens_only(text: str, pat) -> bool:
    i, text = 0, text.rstrip()
    while i < len(text):
        m = pat.match(text, i)
        if not m or m.end() == i:
            return False
        i = m.end()
    return True


def _diag_only(line: str) -> bool:
    """True only if every statement on the line is an approved diagnostic write."""
    code = _strip(line).strip()
    if not code:
        return False
    if _DIAG_PARAM.match(code):
        return True
    stmts = [x for x in code.split(";") if x.strip()]
    for st in stmts:
        m = _DIAG_STMT.match(st)
        if not m:
            return False
        if "++" in st or "--" in st:
            return False
        if not _tokens_only(m.group("rhs"), _RHS_TOKEN):
            return False
        cond = m.group("cond")
        if cond is not None and not _tokens_only(cond, _COND_TOKEN):
            return False
    return True


_OPEN_CTRL = re.compile(r"^(else|do)$|^(if|for|while)\s*\(.*\)$|^else\s+if\s*\(.*\)$")


def _restore(text: str) -> str:
    """Drop approved diagnostic lines. N02-R6-03: a line may only be dropped if
    the previous kept code line is a complete statement or brace (ends with
    ';', '{' or '}') and is not a brace-less control head (if/else/for/while/do);
    otherwise the diagnostic would capture or release a control body, so the
    line is kept and verbatim restoration fails."""
    out = []
    for line in text.split("\n"):
        if _diag_only(line):
            prev = out[-1].strip() if out else ""
            is_param = bool(_DIAG_PARAM.match(_strip(line).strip()))
            if is_param:
                if not prev.endswith(("(", ",")):        # parameter lists only
                    out.append(_strip(line).rstrip())
                continue
            if prev and (not prev.endswith((";", "{", "}")) or _OPEN_CTRL.match(prev)):
                out.append(_strip(line).rstrip())   # refuse to strip: forces a mismatch
            continue
        c = _strip(line).rstrip()
        if c.strip():
            out.append(c)
    return "\n".join(out)


_DERIV = re.compile(r"\b(dfdx|dfdy|fwidth|dfdx_fine|dfdy_fine|fwidth_fine|discard_fragment)\s*\(")


def _implicit_lod(text: str):
    code = _code(text)
    bad = []
    for m in re.finditer(r"\.sample\s*\(", code):
        depth, j = 0, m.end() - 1
        while j < len(code):
            if code[j] == "(":
                depth += 1
            elif code[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        call = code[m.start():j + 1]
        if "level(" not in call and "gradient2d(" not in call:
            bad.append(" ".join(call.split())[:60])
    return bad


def _writable_device(text: str):
    """Every `device` reference, pointer or cast must point to const memory.

    N02-R1-01: split on , ; ( ) { } so a later `const` cannot hide a writable one.
    N02-R2-02: the const must qualify the pointee, i.e. appear before the first
    `*` / `&` that follows `device`. Accepted: `device T const&`, `const device T*`,
    `device const T*`. Rejected: `device T* const p`, `device T& x`, `device T x`.
    """
    code = "\n".join(_strip(l) for l in text.split("\n"))
    bad = []
    # N02-R3-03: casts can launder a const device pointer into a writable one.
    for m in re.finditer(r"\b(const_cast|reinterpret_cast)\s*<[^<>]*\bdevice\b[^<>]*>", code):
        bad.append(" ".join(m.group(0).split())[:60])
    # Also split on = < > ? : so `const auto w = ...<device T*>` cannot lend its
    # const to the device type.
    for piece in re.split(r"[,;(){}=<>?:]", code):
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
            # M4: allowing the wrapper never waives the coplanar rule. Rules are
            # matched on comment-stripped code (a rule left in a comment counts
            # as removed).
            tc, uc = _code(t), _code(u)
            for rule in _COPLANAR:
                if rule in tc and rule not in uc:
                    errs.append(f"reflectedHit lost coplanar rule {rule!r}")
        if t != u and k in allow:
            # N02-R3-03: allowed rewrites may not add writable device access.
            new_bad = list(_writable_device(u))
            for x in _writable_device(t):
                if x in new_bad:
                    new_bad.remove(x)
            if new_bad:
                errs.append(f"allowed item {k} adds writable device reference(s): {new_bad}")
        if k == "reflectedHit" and t != u:
            errs += _rh_structure(u)
        if k in _RT and t != u and k in allow:
            # M4-R2-03 (adapted): an allowed hardware wrapper is accepted only if
            # removing diagnostic-only lines restores the original verbatim.
            if _restore(u) != _restore(t):
                errs.append(f"{k} is not a verbatim restoration of the original after removing diagnostic-only lines")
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
        # MSL rule (M4-R2): added code takes no derivatives and no implicit-LOD
        # samples, so moving it between control-flow regions cannot change them.
        if _DERIV.search(_code(t)):
            errs.append(f"new item {k} uses derivatives or discard")
        lod = _implicit_lod(t)
        if lod:
            errs.append(f"new item {k} samples with implicit LOD: {lod}")
    info = {}
    if m3_valid is not None:
        # N02-R3-06: the hook must be declared (--add) and defined before scene_ray.
        here0 = Path(__file__).resolve().parent
        sys.path.insert(0, str(here0))
        import patch as _p
        if m3_valid not in add:
            errs.append(f"--m3-valid {m3_valid} is not listed in --add")
        if not _p._has_valid_fn(new, m3_valid):
            errs.append(f"--m3-valid {m3_valid} is not defined exactly once before scene_ray")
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
            # N02-R3-06: definition order. Block after scene_ray, before its
            # first possible caller water_radiance.
            sr = new.find("\nBounce scene_ray(\n")
            wr = new.find("\nmetal::float3 water_radiance(\n")
            b0 = new.index(patch.BEGIN)
            if not (0 <= sr < b0 and (wr < 0 or b0 < wr)):
                errs.append("M3 block not between scene_ray and water_radiance")
            calls = [m.start() for m in re.finditer(r"\bm3_scene_(ray|hit|shade)\(", new)]
            if calls and min(calls) < b0:
                errs.append("M3 function used before the block defines it")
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
