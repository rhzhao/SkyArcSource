"""07/S5 R8. M2 is the only aggregator. No global mutation or host wiring.

with_branch() is M2's post-transform. with_floor() retains its R6 keys.
Bare A1 and the archived candidate experiment have no injection path.
"""
from hashlib import sha256
from pathlib import Path
import re

# Pinned by R02/baseline/A1.sha256. Includes the global ABI, all six ray
# kernels, the exact period specialization and the unmodified fade expression.
_NATIVE = frozenset({
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
})
_OTHER = frozenset({
    "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
})
_HEAD = "float town_sun(\n"
_SITE = ("    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), "
         "_e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n")
_FADE = ("    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * "
         "(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n")


PAYLOADS = ("residual07.metal", "enumerate07.metal")


def _source(name: str) -> Path:
    here = Path(__file__).absolute()
    if here.name != "patch.py" or here.parent.name != "S5" or name not in ("patch.py", *PAYLOADS):
        raise ValueError("S5: invalid source location")
    src = here.with_name(name)
    if (here.resolve(strict=True) != here or src.resolve(strict=True) != src or
            not src.is_file() or here.stat().st_nlink != 1 or src.stat().st_nlink != 1):
        raise ValueError("S5: unexpected link in snapshot")
    return src


def source_fingerprints():
    """A round, an input snapshot and a release have the same local layout."""
    return {name: sha256(_source(name).read_bytes()).hexdigest()
            for name in ("patch.py", *PAYLOADS)}


def _fragment(name: str) -> str:
    text = _source(name).read_text(encoding="utf-8")
    if "S5 R8" not in text.partition("\n")[0]:
        raise ValueError("S5: mixed payload revisions")
    return text


def _options(branch, *keys):
    if branch not in ("off", "split", "near", "full"):
        raise ValueError("S5: unknown branch")
    if any(type(k) is not bool for k in keys):
        raise ValueError("S5: expected boolean switches")


def msl(*, s5_ctx=False, s5_prune=False, s5_compact=False, s5_min=False,
        branch="near", live=False) -> str:
    """Emit only the requested M2 helper. Legacy reader keys have one ABI."""
    _options(branch, s5_ctx, s5_prune, s5_compact, s5_min, live)
    if s5_prune and branch != "near":
        raise ValueError("S5: prune needs a NEAR reader")
    if branch in ("off", "split"):
        return ""
    src = _fragment("residual07.metal")
    marker = "// S5_NEAR_BEGIN\n"
    dispatch = "// S5_DISPATCH_BEGIN\n"
    guard = "    // S5_PRUNE if (evidence.ceiling <= cut) return 0;\n"
    if src.count(marker) != 1 or src.count(dispatch) != 1:
        raise ValueError("S5: residual boundary changed")
    full, near = src.split(marker)
    near, legacy = near.split(dispatch)
    if branch == "full":
        return full
    if near.count("// S5_PRUNE ") != 1 or near.count(guard) != 1:
        raise ValueError("S5: negative guard changed")
    near = near.replace(guard, guard.replace("// S5_PRUNE ", "") if s5_prune else "")
    return full + near + ("" if live else legacy)


def enumeration_msl() -> str:
    """No candidate-stream contract. No standalone code is exported."""
    return ""


def transform(src: str, mode="on") -> str:
    """Compatibility only. Bare A1 never acquires an S5 experiment."""
    if mode == "off":
        return src
    if mode not in ("split", "on", "enumerate"):
        raise ValueError(f"S5: unknown mode {mode!r}")
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in _OTHER:
        return src
    if digest not in _NATIVE or src.count(_HEAD) != 1 or src.count(_SITE + _FADE) != 1:
        raise ValueError("S5 requires pristine hardware 218 (drift or duplicate)")
    return src


def apply(root: Path, *, expected=None):
    """Stage unique source fragments only. Run after S4 and before S6."""
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).absolute()
    if root.resolve(strict=True) != root or work not in root.parents or work.resolve(strict=True) != work:
        raise ValueError("S5: not a research clone under R02/work")
    target = root / "graphics/src/apple/solar219"
    if target.resolve() != target or not target.parent.is_dir():
        raise ValueError("S5: unexpected destination")
    for rel, baseline_hash in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
        ("graphics/src/apple/ray.rs", "c4c05614634834bdcc82fe0178ab1a110313324e75a01df6d76eeb4979a9664d"),
    ):
        path = root / rel
        if path.resolve(strict=True) != path or sha256(path.read_bytes()).hexdigest() != baseline_hash:
            raise ValueError(f"S5: baseline drift in {rel}")
    before = source_fingerprints()
    if expected is not None and before != expected:
        raise ValueError("S5: frozen source mismatch")
    # Keep both payloads under the frozen fingerprint. The isolated arm
    # cannot enter a research clone via this staging path.
    fragments = {target / "residual07.metal": _fragment("residual07.metal")}
    if (any(sha256(text.encode("utf-8")).hexdigest() != before[p.name]
            for p, text in fragments.items()) or source_fingerprints() != before):
        raise ValueError("S5: source changed before staging")
    if any((target / name).exists() or (target / name).is_symlink() for name in PAYLOADS):
        raise ValueError("S5: refusing duplicate or partial staging")
    target.mkdir(exist_ok=True)
    for path, text in fragments.items():
        with path.open("x", encoding="utf-8") as output:
            output.write(text)
    return list(fragments)


# M2 has already checked the frozen A1 digest and rewritten the call graph.
# Preserve its optics, period, per-frame and S4 guards verbatim.
_LOOKUP = "inline int m2_lookup07("
# The gate requires current sun strength as well as optics. The old six-argument
# call does not meet the gate contract even if all other anchors still match.
_CALL = "m2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x)"
_READ_ABI = "return sun219_checked_abi(dir07, pool07, o, ray, k07.frame, k07.version);"
_READ_MIN_ABI = "return s5_lookup_min07(dir07, pool07, o, ray, k07.frame, k07.version);"
_ORIGINAL = ("_e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, "
             "surfaceColors, _buffer_sizes);")
# The exact, gated M2 ternary is required by _variant. A rejected lane
# cannot yield verdict 3, including -0, a negative distance or a bad float.
_DISTANCE = ("_e60.d = s5_distance(o07, _e57.xyz, c07, g, nativeScene, "
             "surfaceColors, _buffer_sizes);")
_RT = "__attribute__((noinline)) float s07_residual_rt_outlined("
_CERT = "__attribute__((noinline)) int s07_certify_outlined("
_FULL_CALL = ("_e60.d = s5_full_query07(o07, _e57.xyz, g, nativeScene, "
              "surfaceColors, _buffer_sizes);")
_M2_GATE = "(as_type<uint>(dist_5) <= 0x454b2000u)"
_C02_GATE = "l07_gate(g.optics.x, _e57.w, _e57.xyz, dist_5)"
_C02_ORIGIN = "l07_gate_o(g.optics.x, _e57.w, _e57.xyz, dist_5, o07)"
_BLOCK = ("    metal::float3 o07 = p_24 + metal::float3(0.0, 0.12, 0.0);\n"
          "    const int c07 = " + _M2_GATE + " ? " + _CALL + " : -1;\n"
          "    CityHit _e60 = CityHit {1150.0, {}, metal::float3(0.0), metal::float4(0.0)};\n"
          "    if (c07 == 2) {\n        _e60.d = 0.58;\n    } else if (c07 != 1) {\n"
          "        " + _ORIGINAL + "\n    }\n")


_NONCODE = re.compile(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''',
                      re.DOTALL | re.VERBOSE)


def _mask(src):
    return _NONCODE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), src)


def _positions(code, token):
    # Only match names at identifier boundaries. Offsets refer to the
    # original text because the mask leaves newlines and lengths intact.
    prefix = r"(?<![\w.])" if token[0].isalnum() or token[0] == "_" else ""
    return [m.start() for m in re.finditer(prefix + re.escape(token), code)]


def _edit(src, code, replacements):
    edits = []
    for old, new in replacements:
        hits = _positions(code, old)
        if len(hits) != 1 or not src.startswith(old, hits[0]):
            raise ValueError("S5: ambiguous or masked anchor " + old[:48])
        edits.append((hits[0], old, new))
    for i, old, new in sorted(edits, reverse=True):
        src = src[:i] + new + src[i + len(old):]
    return src


def _one(code, anchor):
    hits = _positions(code, anchor)
    if len(hits) != 1:
        raise ValueError("S5: expected one anchor " + anchor[:48])
    return hits[0]


def _variant(code, state):
    """Match only the agreed M2 block, before C02 edits or outlining."""
    near = state == "near"
    attached = near or state == "full"
    call = _DISTANCE if near else _FULL_CALL if attached else _ORIGINAL
    if state == "split":
        block = _SITE
    else:
        block = _BLOCK.replace(_ORIGINAL, call)
        for gate in (_C02_ORIGIN, _C02_GATE):
            if gate in code:
                definition = "inline bool " + gate.partition("(")[0] + "("
                if _one(code, definition) >= _one(code, _HEAD):
                    raise ValueError("S5: missing C02 gate before town_sun")
                grouped = "(" + gate + ")"
                block = block.replace(_M2_GATE, grouped if grouped in code else gate)
                break
    anchors = ["CityHit city_query(\n", "struct M2Control07 {"]
    if attached:
        anchors.append("inline float s5_full_query07(")
    if near:
        anchors.extend(("inline int s5_lookup_min07(", "inline float s5_distance("))
    anchors.append(_LOOKUP)
    if state != "split":
        anchors.append(_READ_MIN_ABI if near else _READ_ABI)
    anchors.extend((_HEAD, "if (p_24.y >= (static_cast<float>(packed_1) - 8.0))",
                    block + _FADE))
    offsets = [_one(code, a) for a in anchors]
    if offsets != sorted(offsets):
        raise ValueError("S5: M2 call order changed")
    counts = {"s07_certify_outlined(": 0, "s07_residual_rt_outlined(": 0,
              "s5_try_enumerate(": 0, "s5_enumerated_distance(": 0,
              "s5_full_query07(": 3 if near else 2 if attached else 0,
              "s5_closest07(": 2 if near else 0, "S5SunDistance07": 0,
              "s5_lookup_min07(": 2 if near else 0, "s5_distance(": 2 if near else 0,
              "m2_lookup07(": 1 if state == "split" else 2}
    if any(len(_positions(code, token)) != n for token, n in counts.items()):
        raise ValueError("S5: duplicate or unexpected query path")
    if state != "split":
        _binding(code, near)
    return block


def _binding(code, near):
    control = _one(code, "struct M2Control07 {")
    if "uint version;" not in code[control:_one(code, _LOOKUP)].partition("}")[0]:
        raise ValueError("S5: missing control version")
    if _one(code, "inline int sun219_checked_abi(") >= control:
        raise ValueError("S5: missing versioned S4 before M2")
    if near:
        record = _one(code, "struct S07NearMin { uint address; float ceiling, z; };")
        reader = _one(code, "inline int sun219_residual_min_abi(")
        if not record < reader < control:
            raise ValueError("S5: missing three-word S4 before M2")


def with_outline(src: str, *, enabled: bool = False) -> str:
    """Outline the certificate and distance boundaries exactly once."""
    _options("off", enabled)
    if not enabled:
        return src
    code = _mask(src)
    if _DISTANCE in code:
        state, call, symbol = "near", _DISTANCE, "s5_distance("
    elif _FULL_CALL in code:
        state, call, symbol = "full", _FULL_CALL, "s5_full_query07("
    else:
        return with_branch(src, branch="full", outline_fence=True)
    _variant(code, state)
    return _edit(src, code, (
        (_LOOKUP, _CERT),
        (_CALL, _CALL.replace("m2_lookup07(", "s07_certify_outlined(")),
        ("inline float " + symbol, _RT),
        (call, call.replace(symbol, "s07_residual_rt_outlined(")),
    ))


def _scoped(src, code, original, branch, fragment, outline):
    """Consume the return value of the isolated lookup in a switch.

    Keep the actual M2/C02 predicate and all seven arguments verbatim.
    The RT bodies accept neither evidence nor a verdict. Only the distance
    leaves this lexical scope for the unchanged FP32 return expression.
    """
    origin, route, _ = original.split("\n", 2)
    prefix = "    const int c07 = "
    if not route.startswith(prefix) or not route.endswith(" ? " + _CALL + " : -1;"):
        raise ValueError("S5: unexpected lookup expression")
    condition = route[len(prefix):-1]
    result = ("    S5SunDistance07 _e60;\n"
              "    {\n    " + origin + "\n"
              "        switch (" + condition + ") {\n"
              "            case 1: _e60.d = 1150.0; break;\n"
              "            case 2: _e60.d = 0.58; break;\n")
    if branch == "near":
        closest = _FULL_CALL.replace("s5_full_query07(", "s5_closest07(")
        result += "            case 3: " + closest + " break;\n"
    result += ("            default: " + _FULL_CALL + " break;\n"
               "        }\n"
               "    }\n")

    if outline:
        functions = ["inline float s5_full_query07("]
        if branch == "near":
            functions.append("inline float s5_closest07(")
        fragment = _edit(fragment, _mask(fragment), [
            (fn, fn.replace("inline ", "__attribute__((noinline)) ")) for fn in functions
        ])
    isolate = "__attribute__((noinline)) int m2_lookup07("
    header = "struct S5SunDistance07 { float d; };\n"
    edits = [(_LOOKUP, header + fragment + "\n" + isolate), (original, result)]
    if branch == "near":
        edits.append((_READ_ABI, _READ_MIN_ABI))
    return _edit(src, code, edits)


def with_branch(src: str, *, branch="off", outline_fence=False, s5_prune=False,
                live=False, s5_scope=False) -> str:
    """One M2 post-transform. Split preserves the original town_sun computation."""
    _options(branch, outline_fence, s5_prune, live, s5_scope)
    live = live or s5_scope
    if branch == "off" and (live or outline_fence):
        branch = "full"
    if branch == "split" and (live or outline_fence):
        raise ValueError("S5: pure split cannot isolate lookup or RT")
    if s5_prune and branch != "near":
        raise ValueError("S5: prune requires near")
    if branch == "off":
        return src
    code = _mask(src)
    if branch == "split" and _SITE in code:
        _variant(code, "split")
        return src
    original = _variant(code, "on")
    if branch == "split":
        return _edit(src, code, ((original + _FADE, _SITE + _FADE),))
    if branch == "near":
        _binding(code, True)
    fragment = msl(branch=branch, s5_prune=s5_prune, live=live)
    if live:
        return _scoped(src, code, original, branch, fragment, outline_fence)
    edits = [(_LOOKUP, fragment + "\n" + _LOOKUP)]
    if branch == "near":
        edits.extend(((_READ_ABI, _READ_MIN_ABI), (_ORIGINAL, _DISTANCE)))
    else:
        edits.append((_ORIGINAL, _FULL_CALL))
    return with_outline(_edit(src, code, edits), enabled=outline_fence)


def with_floor(src: str, *, enabled: bool = False, outline_fence: bool = False,
               s5_ctx: bool = False, s5_prune: bool = False,
               s5_compact: bool = False, s5_min: bool = False,
               s5_branch: str = "off", live: bool = False, s5_scope: bool = False) -> str:
    """One M2 assembly bit. The initial API spelling is an alias of live."""
    _options(s5_branch, enabled, outline_fence, s5_ctx, s5_prune, s5_compact, s5_min,
             live, s5_scope)
    if s5_branch == "split" and (enabled or s5_ctx or s5_compact or s5_min):
        raise ValueError("S5: pure split cannot request a reader")
    if s5_branch == "off" and enabled:
        s5_branch = "near"
    return with_branch(src, branch=s5_branch, outline_fence=outline_fence,
                       s5_prune=s5_prune, live=live or s5_scope)
