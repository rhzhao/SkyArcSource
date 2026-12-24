"""07/S5 R30. M2 is the only aggregator. No global mutation or host wiring.

make_post() binds one reader and checks each final library after embedding.
Bare A1 and the archived candidate experiment have no injection path.
"""
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import stat

# Pinned by R02/baseline/A1.sha256. Includes the global ABI, all six ray
# kernels, the exact period specialization and the unmodified fade expression.
_SUN_BY_NAME = {
    "hardware": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
}
_SUN_A1 = frozenset(_SUN_BY_NAME.values())
_NATIVE = _SUN_A1 | frozenset({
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


# The two unchanged files in the R20 intake. In particular, losing a ray
# check from the residual source must not silently widen a shared site.
_PAYLOAD_DIGESTS = {
    "residual07.metal": "4ca6c73dcf885ead6e48546c3984fee29053c344b8a316503e3fb80d28bf95cc",
    "enumerate07.metal": "90c5b966386f408df67d526873d443f9bf71bf984930cc17f49b0529f13a363c",
}
PAYLOADS = tuple(_PAYLOAD_DIGESTS)


def _source(name: str) -> Path:
    here = Path(__file__).absolute()
    if here.name != "patch.py" or here.parent.name != "S5" or name not in ("patch.py", *PAYLOADS):
        raise ValueError("S5: invalid source location")
    src = here.with_name(name)
    if (any(p.is_symlink() for p in reversed(here.parents)) or here.is_symlink() or src.is_symlink() or
            not here.is_file() or not src.is_file() or
            here.lstat().st_nlink != 1 or src.lstat().st_nlink != 1 or
            here.resolve(strict=True) != here or src.resolve(strict=True) != src):
        raise ValueError("S5: unexpected link in snapshot")
    return src


def source_fingerprints():
    """A round, an input snapshot and a release have the same local layout."""
    return {name: sha256(_source(name).read_bytes()).hexdigest()
            for name in ("patch.py", *PAYLOADS)}


def _fragment(name: str) -> str:
    data = _source(name).read_bytes()
    if sha256(data).hexdigest() != _PAYLOAD_DIGESTS[name]:
        raise ValueError(f"S5: unrecognized payload: {name}")
    text = data.decode("utf-8")
    if not text.startswith("// 07/S5 R16."):
        raise ValueError("S5: mixed payload revisions")
    # M2's clear pass counts literal occurrences, including comments.
    if any(field in text for field in ("g.sun.w", "g.climate.x", "g.atmosphere.x")):
        raise ValueError("S5: fragment would change the period chain")
    return text


def _options(branch, *keys):
    if branch not in ("off", "split", "near", "full"):
        raise ValueError("S5: unknown branch")
    if any(type(k) is not bool for k in keys):
        raise ValueError("S5: expected boolean switches")


def validate_options(*, enabled=False, outline_fence=False, s5_ctx=False,
                     s5_prune=False, s5_compact=False, s5_min=False,
                     s5_branch="off", live=False, s5_scope=False, lazy=False,
                     zero_mul_guard=False, direct_residual=None, defer_nearest=None,
                     narrow_proof=None, packed_s5_res=None, site_proof=None,
                     s4_ray_proof=None, s4_lazy_head=False, s4_no_tail=False,
                     s4_shared=None, s4_lean_page=None) -> str:
    """Resolve the same request before M2 stages any owner, including all-off."""
    _options(s5_branch, enabled, outline_fence, s5_ctx, s5_prune, s5_compact,
             s5_min, live, s5_scope, lazy, zero_mul_guard, s4_lazy_head, s4_no_tail)
    if s4_lazy_head and s4_no_tail:
        raise ValueError("S5: select one S4 header layout")
    for name, value in (("shared", s4_shared), ("lean_page", s4_lean_page)):
        if value is not None and type(value) is not bool:
            raise ValueError("S5: expected a boolean or None for S4 " + name)
    if (s4_lazy_head or s4_no_tail or s4_lean_page) and s4_shared is False:
        raise ValueError("S5: alternate headers and lean pages require S4 shared")
    if s4_no_tail and s4_lean_page:
        raise ValueError("S5: no_tail cannot read the lean AUX column")
    if zero_mul_guard:
        raise ValueError("S5: preserve every caller's original multiply and query")
    # S4 exposes checked and three-word readers with an explicit version.
    # The old context reader hardcodes the base version, even in a row build.
    if s5_ctx:
        raise ValueError("S5: s5_ctx has no versioned S4 reader")
    branch = s5_branch
    if enabled or s5_min:
        if branch not in ("off", "near"):
            raise ValueError("S5: floor/s5_min conflicts with full or split")
        branch = "near"
    isolate = live or s5_scope or outline_fence
    if branch == "split" and isolate:
        raise ValueError("S5: pure split cannot isolate")
    if branch == "split" and s4_lazy_head:
        raise ValueError("S5: M2 split excludes lazy_head")
    if branch == "off" and isolate:
        branch = "full"
    if (s5_prune or lazy or s5_compact) and branch != "near":
        raise ValueError("S5: prune, lazy and compact require near")
    if s4_no_tail and branch == "near":
        raise ValueError("S5: no_tail has no allMin column")
    if direct_residual is not None and type(direct_residual) is not bool:
        raise ValueError("S5: direct_residual must be None or a boolean")
    if direct_residual and not ((live or s5_scope) and outline_fence and not s5_compact):
        raise ValueError("S5: direct_residual requires live + outline without compact")
    if defer_nearest is not None and type(defer_nearest) is not bool:
        raise ValueError("S5: defer_nearest must be None or a boolean")
    if defer_nearest and (branch != "near" or live or s5_scope or s5_compact):
        raise ValueError("S5: defer_nearest requires near without live or compact")
    if narrow_proof is not None and type(narrow_proof) is not bool:
        raise ValueError("S5: narrow_proof must be None or a boolean")
    if narrow_proof and not ((live or s5_scope) and s5_compact and outline_fence and lazy):
        raise ValueError("S5: narrow_proof needs live + compact + outline + lazy on near")
    if packed_s5_res is not None and type(packed_s5_res) is not bool:
        raise ValueError("S5: packed_s5_res must be None or a boolean")
    if packed_s5_res and not (s5_compact and lazy):
        raise ValueError("S5: packed_s5_res needs compact + lazy on near")
    if site_proof is not None and type(site_proof) is not bool:
        raise ValueError("S5: site_proof must be None or a boolean")
    if s4_ray_proof is not None and type(s4_ray_proof) is not bool:
        raise ValueError("S5: s4_ray_proof must be None or a boolean")
    if s4_ray_proof and site_proof is False:
        raise ValueError("S5: s4_ray_proof requires this invocation's site gate")
    if (site_proof or s4_ray_proof) and (not (s5_compact and lazy) or
                                         packed_s5_res is False or narrow_proof is False):
        raise ValueError("S5: site_proof requires tagged compact + lazy near and the site gate")
    return branch


def msl(*, s5_ctx=False, s5_prune=False, s5_compact=False, s5_min=False,
        branch="near", live=False, lazy=False) -> str:
    """Emit only the requested M2 helper. s5_min selects the three-word ABI."""
    resolved = validate_options(s5_branch=branch, s5_ctx=s5_ctx, s5_prune=s5_prune,
                                s5_compact=s5_compact, s5_min=s5_min, live=live, lazy=lazy)
    if branch == "off" and not s5_min:
        return ""  # Standalone fragment requests retain the off contract.
    return _fragment_for(resolved, s5_prune, s5_compact, live, lazy)


def _fragment_for(branch, s5_prune, s5_compact, live, lazy):
    if branch in ("off", "split"):
        return ""
    src = _fragment("residual07.metal")
    marker = "// S5_NEAR_BEGIN\n"
    dispatch = "// S5_DISPATCH_BEGIN\n"
    guard = "        // S5_PRUNE if (ceiling <= cut) return 0;\n"
    if any(src.count(key) != 1 for key in (marker, dispatch)):
        raise ValueError("S5: residual boundary changed")
    full, near = src.split(marker)
    near, legacy = near.split(dispatch)
    if branch == "full":
        return full
    leaf = "inline float s5_far_checked07("
    field = "        // S5_LAZY if (!sameField) return 0;\n"
    reader = "inline int s5_min_at07("
    if any(near.count(key) != 1 for key in (guard, field, reader, leaf, "/*S5_GAIN*/")):
        raise ValueError("S5: negative guard changed")
    near = near.replace(guard, guard.replace("// S5_PRUNE ", "") if s5_prune or lazy else "")
    near = near.replace(field, field.replace("// S5_LAZY ", "") if lazy else "")
    near = near.replace("/*S5_GAIN*/", ", bool sameField" if lazy else "")
    if lazy:
        near = near.replace(reader, "__attribute__((noinline)) int s5_min_at07(")
    if s5_compact:
        return full + near.replace(leaf, _FAR_RT)
    return full + near + ("" if live else legacy)


def enumeration_msl() -> str:
    """No candidate-stream contract. No standalone code is exported."""
    return ""


def transform(src: str, mode="on") -> str:
    """Compatibility only. Bare A1 never acquires an S5 experiment."""
    if mode == "off":
        return src
    if mode == "enumerate":
        raise ValueError("S5: candidate enumeration is disabled")
    if mode not in ("split", "on"):
        raise ValueError(f"S5: unknown mode {mode!r}")
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in _OTHER:
        return src
    if digest not in _NATIVE or src.count(_HEAD) != 1 or src.count(_SITE + _FADE) != 1:
        raise ValueError("S5 requires pristine hardware 218 (drift or duplicate)")
    return src


def _directory(path):
    path = Path(path).absolute()
    if (any(p.is_symlink() for p in reversed(path.parents)) or path.is_symlink() or
            path.resolve(strict=True) != path or not path.is_dir()):
        raise ValueError("S5: expected a direct directory")
    return path


def _digest(path):
    if (any(p.is_symlink() for p in reversed(path.parents)) or path.is_symlink() or
            not path.is_file() or path.lstat().st_nlink != 1 or path.resolve(strict=True) != path):
        raise ValueError(f"S5: expected an unlinked file: {path}")
    return sha256(path.read_bytes()).hexdigest()


_TRACES = {
    "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960": "baseline/src218",
    "a086da5902ed178e9d55da1ff462b37593f5e714632aa51bc5a98cd8b9ace104": "packages/dev221c/proof/src",
}


def _clone(root, work, src, d):
    snapshot = _source("patch.py").parent.parent
    if src is not None and _directory(src) != snapshot:
        raise ValueError("S5: source is not the loaded snapshot")
    # Neither the caller's work root nor an environment variable selects D.
    if d is None:
        d = next((p for p in (snapshot, *snapshot.parents)
                  if (p / "baseline/A1.sha256").is_file()), None)
    if d is None:
        raise ValueError("S5: missing frozen baseline root")
    d = _directory(d)
    if d not in snapshot.parents or snapshot.relative_to(d).parts[0].casefold() in {
            "work", "baseline", "packages"}:
        raise ValueError("S5: source and baseline must share the same diagnostics root")
    if (_digest(d / "baseline/A1.sha256") !=
            "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513" or
            _digest(d / "baseline/218.sha256") !=
            "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"):
        raise ValueError("S5: unexpected frozen baseline")
    base = _directory(d / "work")
    work = base if work is None else _directory(work)
    root = _directory(root)
    if (work != base and base not in work.parents) or work not in root.parents:
        raise ValueError("S5: target outside D/work")
    parts = tuple(p.casefold() for p in root.relative_to(base).parts)
    if "app" in parts or "packages" in parts:
        raise ValueError("S5: refusing a public or package target")
    if root == snapshot or root in snapshot.parents or snapshot in root.parents:
        raise ValueError("S5: source and target overlap")
    return root, d


def _baseline(root, d):
    # One trace chooses the entire family; never mix per-file alternatives.
    trace = "graphics/src/apple/trace.rs"
    key = _digest(root / trace)
    if key not in _TRACES:
        raise ValueError("S5: unknown trace source")
    frozen = _directory(d / _TRACES[key])
    if _digest(frozen / trace) != key:
        raise ValueError("S5: frozen trace drift")
    # native_shaders.rs includes the nativeAny/nativeHit bodies separately.
    for rel in ("graphics/src/apple/scene.rs", "graphics/src/apple/render.rs",
                "graphics/src/apple/pipeline.rs", "graphics/src/apple/mod.rs",
                "graphics/src/apple/lab218.rs", "graphics/shaders/city_rays.wgsl",
                "graphics/shaders/sun.wgsl", "graphics/src/apple/lighting.wgsl",
                "graphics/src/apple/intersection.metal", "graphics/src/apple/reflected_hit.metal",
                "graphics/src/apple/ray.rs", "graphics/native_shaders.rs"):
        if _digest(root / rel) != _digest(frozen / rel):
            raise ValueError(f"S5: mixed or changed input: {rel}")


def _destination(root):
    target = _directory(root / "graphics/src/apple") / "solar219"
    try:
        entry = target.lstat()
    except FileNotFoundError:
        return target
    if not stat.S_ISDIR(entry.st_mode):
        raise ValueError("S5: linked or non-directory solar219")
    # M2 embeds the result into BOTH arms in this directory. Never follow
    # an existing arm (even an empty directory or a dangling link). Before
    # S4 the reader can be absent; after S4 it must be a direct file.
    try:
        (target / "sun219.metal").lstat()
    except FileNotFoundError:
        pass
    else:
        _digest(target / "sun219.metal")
    for name in (*PAYLOADS, "S07", "S07S", "s07_manifest.json"):
        try:
            item = (target / name).lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(item.st_mode) or item.st_nlink != 1:
            raise ValueError(f"S5: linked destination: {name}")
        raise ValueError(f"S5: destination already exists: {name}")
    return target


def preflight_destination(root: Path, *, work=None, src=None, d=None) -> None:
    """Read only. Valid both before the first owner and after S4."""
    root, d = _clone(root, work, src, d)
    _destination(root)
    for name in PAYLOADS:
        if _digest(_source(name)) != _PAYLOAD_DIGESTS[name]:
            raise ValueError(f"S5: unrecognized payload: {name}")
    _baseline(root, d)


def apply(root: Path, *, work=None, src=None, d=None, expected=None, s4_msl_sha256=None):
    """Stage unique source fragments only. Run after S4 and before S6."""
    preflight_destination(root, work=work, src=src, d=d)
    before = source_fingerprints()
    if expected is not None and before != expected:
        raise ValueError("S5: frozen source mismatch")
    # Keep both payloads under the frozen fingerprint. The isolated arm
    # cannot enter a research clone via this staging path.
    name = "residual07.metal"
    text = _fragment(name)
    if sha256(text.encode("utf-8")).hexdigest() != before[name] or source_fingerprints() != before:
        raise ValueError("S5: source changed before staging")
    target = _destination(_directory(root))
    if s4_msl_sha256 is not None and (
            type(s4_msl_sha256) is not str or _digest(target / "sun219.metal") != s4_msl_sha256):
        raise ValueError("S5: staged S4 does not match the selected reader")
    # Pin each ancestor without following links. Never reopen the checked
    # destination via an absolute pathname after creating the directory.
    with ExitStack() as stack:
        directory = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        parent = os.open(target.anchor, directory)
        stack.callback(os.close, parent)
        for component in target.parent.parts[1:]:
            parent = os.open(component, directory, dir_fd=parent)
            stack.callback(os.close, parent)
        try:
            os.mkdir(target.name, dir_fd=parent)
        except FileExistsError:
            pass
        parent = os.open(target.name, directory, dir_fd=parent)
        stack.callback(os.close, parent)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(name, flags, 0o666, dir_fd=parent), "w", encoding="utf-8") as output:
            created = os.fstat(output.fileno())
            if not stat.S_ISREG(created.st_mode) or created.st_nlink != 1:
                raise ValueError("S5: unsafe output inode")
            output.write(text)
    return [target / name]


# M2 has already checked the frozen A1 digest and rewritten the call graph.
# Preserve its optics, period, per-frame and S4 guards verbatim.
_LOOKUP = "inline int m2_lookup07("
# The gate requires current sun strength as well as optics. The old six-argument
# call does not meet the gate contract even if all other anchors still match.
_CALL = "m2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x)"
_READ_ABI = "return sun219_checked_abi(dir07, pool07, o, ray, k07.frame, k07.version);"
_READ_MIN_ABI = "return s5_lookup_min07(dir07, pool07, o, ray, k07.frame, k07.version);"
_READ_LAZY = ("return s5_lookup_min07(dir07, pool07, o, ray, k07.frame, k07.version, "
              "day == (as_type<uint>(sunw) > 0x3f000000u));")
_ORIGINAL = ("_e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, "
             "surfaceColors, _buffer_sizes);")
# The exact, gated M2 ternary is required by _variant. A rejected lane
# cannot yield verdict 3, including -0, a negative distance or a bad float.
_FULL_CALL = ("_e60.d = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, "
              "surfaceColors, _buffer_sizes).d;")
_DISTANCE = ("_e60.d = s5_distance(o07, _e57.xyz, c07, g, nativeScene);\n"
             "        if (_e60.d < 0.0f) {\n            " + _FULL_CALL + "\n        }")
_RT = "__attribute__((noinline)) float s5_distance("
_FAR_RT = "__attribute__((noinline)) float s5_far_checked07("
_CERT = "__attribute__((noinline)) int m2_lookup07("
_C02_SITE = "l07_site_open(o07, _e57, g.optics.x, dist_5)"
_SITE_BLOCK = ("    const metal::float3 o07 = l07_origin(p_24);\n"
               "    const int c07 = " + _C02_SITE + " ? (" + _CALL + ") : -1;\n"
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


def _declaration(code, expected):
    """Match one complete header. Ignore whitespace, not names or address spaces."""
    head = expected.partition("(")[0].split()[-1]
    hits = list(re.finditer(r"\b" + re.escape(head) + r"\s*\(", code))
    tokens = r"\w+|[^\s\w]"
    want = re.findall(tokens, expected)
    found = []
    for hit in hits:
        start = code.rfind("\n", 0, hit.start()) + 1
        stop = code.find(")", hit.end())
        if stop < 0 or re.findall(tokens, code[start:stop + 1]) != want:
            continue
        if code[stop + 1:].lstrip().startswith("{"):
            found.append(start)
    if len(found) != 1:
        raise ValueError(f"S5: missing or ambiguous signature: {head}")
    return found[0]


def _variant(code, state, *, require_near=False):
    """Match the C02 site embedded by M2, before RT edits or outlining."""
    # An input arm must not bring its own candidate traversal or S5 leaf.
    # Check names, not just call spellings (whitespace and macros matter).
    if re.search(r"\b(?:s5_try_enumerate|s5_enumerated_distance|S5Candidate07|"
                 r"S5QueryFacts07|s07_certify_outlined|s07_residual_rt_outlined|"
                 r"s5_full_query07|s5_closest07|s5_consume_tag07)\b", code):
        raise ValueError("S5: unregistered or duplicate residual path")
    if state in ("on", "split") and re.search(r"\b(?:s5_\w+|S5[A-Z]\w*)\b", code):
        raise ValueError("S5: expected an untouched input arm")
    if re.search(r"(?m)^\s*#\s*(?:define|undef)\s+(?:sun219_\w+|s4_\w+|"
                 r"S07Hit07|S07NearMin|nativeHit|nativeAny|city_query|m2_lookup07)\b", code):
        raise ValueError("S5: lookup or hardware query shadowed by a macro")
    near = state == "near"
    attached = near or state == "full"
    call = _DISTANCE if near else _FULL_CALL if attached else _ORIGINAL
    if state == "split":
        block = _SITE
    else:
        origin = _declaration(code, "inline metal::float3 l07_origin(metal::float3 p)")
        gate = _declaration(code, "inline bool l07_site_open(metal::float3 o07, "
                                  "metal::float4 sun, float optics, float dist)")
        if not origin < gate < _one(code, "inline int sun219_checked_abi("):
            raise ValueError("S5: expected C02 before S4")
        block = _SITE_BLOCK.replace(_ORIGINAL, call)
    anchors = ["CityHit city_query(\n", "struct M2Control07 {"]
    if near:
        anchors.extend(("inline int s5_lookup_min07(", "inline float s5_distance("))
    anchors.append(_LOOKUP)
    if state != "split":
        residual = _READ_LAZY if _READ_LAZY in code else _READ_MIN_ABI
        anchors.append(residual if near else _READ_ABI)
    anchors.extend((_HEAD, "if (p_24.y >= (static_cast<float>(packed_1) - 8.0))",
                    "    metal::float4 _e57 = g.sun;\n" + block + _FADE))
    offsets = [_one(code, a) for a in anchors]
    if offsets != sorted(offsets):
        raise ValueError("S5: M2 call order changed")
    counts = {"s5_far_checked07(": 2 if near else 0,
              "s5_exact_id07(": 2 if near else 0,
              "s5_ray_ok(": 2 if near else 0, "s5_depth07(": 4 if near else 0,
              "S5SunDistance07": 0,
              "s5_min_at07(": 2 if near else 0,
              "s5_lookup_min07(": 2 if near else 0, "s5_distance(": 2 if near else 0,
              "m2_lookup07(": 1 if state == "split" else 2}
    if any(len(_positions(code, token)) != n for token, n in counts.items()) or any(
            len(re.findall(r"\b" + token[:-1] + r"\s*\(", code)) != n
            for token, n in counts.items() if token.endswith("(")):
        raise ValueError("S5: duplicate or unexpected query path")
    if state != "split":
        _binding(code, near or require_near)
    return block


_DEPTH_BEGIN = "// P1_DEPTH_READ07 BEGIN"
_DEPTH_END = "// P1_DEPTH_READ07 END"
# Same fragment as S4 R27, including the LF after the end marker.
_DEPTH_SHA = "68eb0d6727a8626b1f541ac3902062886a1c4a797c43a6efd3b0e6598d720522"


def _depth_slice(text):
    start = _one(text, _DEPTH_BEGIN)
    stop = _one(text, _DEPTH_END)
    if start >= stop:
        raise ValueError("S5: invalid P1 depth boundaries")
    return text[start:stop + len(_DEPTH_END)]


def _depth_source(src, code):
    """R26 standalone readers retain their own checks. Do not mix generations."""
    if not any(marker in src for marker in (_DEPTH_BEGIN, _DEPTH_END, "p1_depth_read07",
                                             "P1_DEPTH_READ07")):
        return False
    path = _source("patch.py").parent.parent / "P1" / "layout219.metal"
    digest = _digest(path)
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("S5: P1 depth source changed")
    block = _depth_slice(data.decode("utf-8"))
    if sha256((block + "\n").encode()).hexdigest() != _DEPTH_SHA or _depth_slice(src) != block:
        raise ValueError("S5: foreign P1 depth function")
    start = _one(src, _DEPTH_BEGIN)
    end = start + len(block)
    alias = _s4_anchor(code, "inline bool s4_depth07(uint bits) { return p1_depth_read07(bits); }")
    if not (_one(src, "// ---- end light07 v9 ----") < start <
            _one(code, "inline bool p1_depth_read07(") < end <= alias < _one(src, "// 07/M2 ")):
        raise ValueError("S5: misplaced depth function or alias")
    outside = code[:start] + code[end:]
    if re.search(r"(?m)^\s*#\s*(?:define|undef)\s+(?:P1_DEPTH_\w+|p1_depth_read07|"
                 r"s[45]_depth07)\b", outside):
        raise ValueError("S5: shadowed depth function")
    return True


def _depth_adapter(fragment):
    # The input is the pinned residual, with possible S5 scope edits.
    # Only replace this definition. Keep every call, including raw allMin.
    masked = _mask(fragment)
    start = _one(masked, "inline bool s5_depth07(uint bits) {")
    stop = masked.index("\n}", start) + 2
    replacement = "inline bool s5_depth07(uint bits) { return p1_depth_read07(bits); }"
    return fragment[:start] + replacement + fragment[stop:]


def _same_library(src, block, a_lib, s4_msl_sha256=None):
    """Undo only M2's fixed splices in memory. Do not guess the period.

    Requiring the whole frozen text also pins nativeAny, nativeHit,
    city_query, the original blocks test and both smoothstep expressions.
    """
    marker = "// 07/M2 " if block == _SITE else "// ---- 07 C02 light07 semantics v9 "
    start = _one(src, marker)
    town = _one(src, _HEAD)
    if not start < _one(src, _LOOKUP) < town or not src[start:town].rstrip().endswith("}"):
        raise ValueError("S5: unexpected M2 insertion point")
    if s4_msl_sha256 is not None:
        if block == _SITE:
            raise ValueError("S5: pure split has no embedded S4 reader")
        # M2 joins C02.rstrip, S4.rstrip and its own glue with one LF.
        # S4's pinned rows07.metal terminates the reader with one LF.
        footer = "// ---- end light07 v9 ----\n"
        begin = _one(src, footer) + len(footer)
        end = _one(src, "// 07/M2 ")
        if (not start < begin < end < town or type(s4_msl_sha256) is not str or
                sha256(src[begin:end].encode("utf-8")).hexdigest() != s4_msl_sha256):
            raise ValueError("S5: embedded S4 differs from the selected reader")
    work = src[:start] + src[town:]
    if block != _SITE:
        work = _edit(work, _mask(work), ((block, _SITE),))
    sizes = ", constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]\n"
    entry = (", device const uint* dir07 [[buffer(8)]]\n"
             ", device const uint* pool07 [[buffer(9)]]\n"
             ", constant M2Control07& k07 [[buffer(10)]]\n")
    decl = ("device const uint* dir07,\n    device const uint* pool07,\n"
            "    constant M2Control07& k07,\n    ")
    args = "dir07, pool07, k07, "
    entries = {"air_fs", "facade_clip_fs", "facade_fs", "land_fs", "mirror_land_fs",
               "sea_fs", "skin_fs", "terrain_fs", "traffic_fs", "tree_fs"}
    # Counting ten splices alone would also accept moving a binding from
    # one entry to a different fragment. Pin each of the actual consumers.
    masked = _mask(work)
    bound = [m[1] for m in re.finditer(r"^fragment [\w:<>]+ (\w+)\(\n[^{]*\{", masked, re.M)
             if sizes + entry in m[0]]
    if work.count(sizes + entry) != len(entries) or set(bound) != entries:
        raise ValueError("S5: wrong DIR/POOL/control destinations")
    work = work.replace(sizes + entry, sizes)
    for name in ("town_sun", "landscape"):
        fn = name + "("
        head = fn + "\n    "
        if work.count(head + decl) != 1 or work.count(fn + args) == 0:
            raise ValueError("S5: missing helper binding for " + name)
        if len(re.findall(r"\b" + name + r"\s*\(", _mask(work))) != 1 + work.count(fn + args):
            raise ValueError("S5: unbound helper call to " + name)
        work = work.replace(head + decl, head).replace(fn + args, fn)
    if sha256(work.encode("utf-8")).hexdigest() not in _SUN_A1:
        raise ValueError("S5: cannot reconstruct the original solar library")
    if a_lib is not None and (type(a_lib) is not str or work != a_lib):
        raise ValueError("S5: A reference is from a different library")


def _s4_anchor(code, anchor):
    # Mirror S4._linked on whitespace, including wrapped record members.
    pattern = re.escape(anchor).replace(r"\ ", r"\s+")
    hits = list(re.finditer(r"(?<![\w.])" + pattern, code))
    if len(hits) != 1:
        raise ValueError("S5: expected one S4 anchor " + anchor[:48])
    return hits[0].start()


def _binding(code, near):
    control = _one(code, "struct M2Control07 {")
    lookup = _declaration(code, "inline int m2_lookup07(device const uint* dir07, "
                          "device const uint* pool07, constant M2Control07& k07, "
                          "metal::float3 o, metal::float3 ray, float sunw, float optics)")
    layout = code[control:lookup].partition("};")[0] + "};"
    if "};" not in code[control:lookup] or " ".join(layout.split()) != (
            "struct M2Control07 { metal::uint4 frame; uint flags; uint version; uint pad1; uint pad2; };"):
        raise ValueError("S5: unknown control layout")
    args = ("device const uint* dir, device const uint* pool, metal::float3 o, "
            "metal::float3 ray, metal::uint4 frame, uint version")
    checked = _declaration(code, "inline int sun219_checked_abi(" + args + ")")
    if not checked < control < lookup:
        raise ValueError("S5: missing versioned S4 before M2")
    if near:
        # Only near injects a direct nearest call. Require the frozen A1
        # definition to precede the original query and the inserted helper.
        native = _declaration(code, "metal::float2 nativeHit(metal::float3 rayStart_2, "
                              "metal::float3 rayVector_2, float rayBound_2, float rayBias_2, "
                              "metal::raytracing::primitive_acceleration_structure nativeScene)")
        if native >= _one(code, "CityHit city_query(\n"):
            raise ValueError("S5: nearest hardware definition out of order")
        record = _s4_anchor(code, "struct S07NearMin { uint address; float ceiling, z; };")
        # R8 could export a coarse-only address. Require the R9 no-op
        # overload before accepting three words, even with lazy disabled.
        page = _s4_anchor(code, "inline void s4_coarse_only07(thread S07NearMin&, S4Work07, float) {}")
        reader = _declaration(code, "inline int sun219_residual_min_abi(" + args +
                              ", thread S07NearMin& outMin)")
        if not record < page < checked < reader < control:
            raise ValueError("S5: missing current-page S4 before M2")


def with_outline(src: str, *, enabled: bool = False, a_lib=None) -> str:
    """Outline lookup and optional nearest RT. Leave A's query untouched."""
    validate_options(outline_fence=enabled)
    if not enabled:
        return src
    code = _mask(src)
    if _FULL_CALL not in code:
        return with_branch(src, branch="full", outline_fence=True, a_lib=a_lib)
    if "S5SunDistance07" in code and "s5Version07" in code:
        # Legacy direct callers may still outline a plain near result in a
        # second step. Do not accept an already outlined or compact site.
        origin, route, _ = _SITE_BLOCK.split("\n", 2)
        block = _residual_site(origin, route, False, True)
        _one(code, block + _FADE)
        _same_library(src, block, a_lib)
        _one(code, "const uint s5Version07 = k07.version;")
        _one(code, "return s5_lookup_min07(dir07, pool07, o, ray, k07.frame, s5Version07")
        _binding(code, True)
        return _edit(src, code, ((_LOOKUP, _CERT),
                                 ("inline float s5_far_checked07(", _FAR_RT)))
    near = _DISTANCE in code
    _same_library(src, _variant(code, "near" if near else "full"), a_lib)
    edits = [(_LOOKUP, _CERT)]
    if near:
        edits.append(("inline float s5_distance(", _RT))
    return _edit(src, code, edits)


def _version_gate(code):
    """Return the exact M2 guard only after matching the whole reader."""
    start = code.index("{", _one(code, _LOOKUP)) + 1
    end = code.index("}", start)
    body = " ".join(code[start:end].split())
    day = "const bool day = as_type<uint>(ray.y) > 0x3f000000u;"
    flags = "if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;"
    periods = ("", "if (!day) return -1;", "if (day) return -1;")
    versions = ("if (k07.version != 0x07219001u) return -1;",
                "if (k07.version != 0x07219001u && k07.version != 0x07219002u) return -1;")
    for period in periods:
        for gate in versions:
            if body == " ".join(filter(None, (day, period, flags, gate, _READ_ABI))):
                return gate
    raise ValueError("S5: unrecognized M2 ray path")


def _frame_checked(code, export, no_tail, rows):
    """Only reuse S4's stronger frame gate if it dominates the actual read."""
    # Match the complete binding and both possible prefixes. Ignore comments
    # and formatting only. Unknown producers cannot authorize a near arm.
    start = code.find("inline bool s4_binding07(")
    if start < 0 or start >= export:
        return False
    reader = " ".join(code[start:export].split())
    binding = ("inline bool s4_binding07(device const uint* dir, metal::uint4 frame, uint version) { "
               "const bool allowRows = %s; "
               "if (version != 0x07219001u && !(allowRows && version == 0x07219002u)) return false; "
               "if (frame.x == 0u || frame.y == 0u || frame.z < 36u || frame.w < 4u) return false; "
               "return dir[20] == version; }")
    args = ("device const uint* dir, device const uint* pool, metal::float3 o, "
            "metal::float3 ray, metal::uint4 frame, ")
    entry = ("template<typename Evidence> inline int s4_lookup07(" + args +
             "thread Evidence& ctx, uint version) { ")
    gate = "if (!s4_binding07(dir, frame, version)) return -1;"
    if reader.count(entry) != 1 or reader.count("inline bool s4_binding07(") != 1:
        return False
    prefix, body = reader.split(entry)
    if (binding % ("true" if rows else "false")) not in prefix:
        return False
    if body.startswith(gate):
        return True
    shared = ("inline int s4_shared_read07(" + args +
              "uint version, bool wantFloor, thread S4Fine07& f, thread float& hi) { " + gate)
    selector = "inline uint s4_order_near07(thread S07NearMin&, uint base) { return base; }"
    finish = ("return s4_public07(verdict); }" if no_tail else
              "if (verdict != 5) return verdict; s4_export07(ctx, f, hi); return 0; }")
    return (prefix.count(selector) == 1 and prefix.count(shared) == 1 and body.startswith(
        "S4Fine07 f = {}; float hi = 0.0f; const bool wantFloor = s4_order_near07(ctx, 1u) != 0u; "
        "const int verdict = s4_shared_read07(dir, pool, o, ray, frame, version, wantFloor, f, hi); "
        + finish))


def _head_path(lazy_head, no_tail):
    """Literal control-flow anchors, never an alternate implementation.

    Match the capacity and all column checks in order, including the
    provisional shape-only head when a second stage is selected.
    """
    shape = """
        const uint flags = dir[23];
        if ((flags & ~1u) != 2u) return false;
        const uint logical = dir[24], cap = dir[21];
        if (logical < 32u || logical > frame.z || cap >= (1u << 24u)) return false;
        if (cap * 132u > frame.w) return false;
        const uint cw = dir[18], ch = dir[19];
        const uint widthBits = dir[12], heightBits = dir[13];
        if (cw == 0u || ch == 0u || cw > 2048u || ch > 2048u) return false;
        const uint count = cw * ch;
        if (logical != 32u + 4u * count ||
            widthBits != as_type<uint>(float(cw << 3u)) ||
            heightBits != as_type<uint>(float(ch << 3u))) return false;
        const uint expected = sun.y > 0x3f000000u ? 1u : 2u;
    """
    tail = """
        const uint used = dir[28];
        if (used != 0u && (used <= logical || used > frame.z)) return false;
        const uint nearBase = dir[26], auxBase = dir[27], rawMode = dir[29];
        const uint superBase = dir[30];
        if (used == 0u) {
            if ((nearBase | auxBase | rawMode | superBase) != 0u) return false;
        } else {
            uint end = logical;
            if (nearBase != 0u) {
                if (nearBase != end) return false;
                end += count;
            }
            if (auxBase != 0u) {
                if (auxBase != end || (rawMode & ~4u) != expected ||
                    (expected == 2u && (flags & 1u) == 0u)) return false;
                end += 4u * count;
            } else if (rawMode != 0u) return false;
            if (superBase != 0u) {
                if (superBase != end) return false;
                end += 4u * ((cw + 3u) >> 2u) * ((ch + 3u) >> 2u);
            }
            if (end != used) return false;
        }
    """
    if no_tail:
        tail = """
            if (dir[28] != 0u) return false;
            if ((dir[26] | dir[27] | dir[29] | dir[30]) != 0u) return false;
            const uint nearBase = 0u, auxBase = 0u, superBase = 0u, rawMode = 0u;
        """
    basis = """
        const metal::uint4 ub(dir[4], dir[5], dir[6], dir[7]);
        const metal::uint4 vb(dir[8], dir[9], dir[10], dir[11]);
        const metal::uint4 db(widthBits, heightBits, dir[14], dir[15]);
        if (!s4_axis07(ub.xyz) || !s4_axis07(vb.xyz) ||
            !s4_finite4_07(metal::uint4(ub.w, vb.w, db.zw))) return false;
        const metal::float4 dim = as_type<metal::float4>(db);
        if (metal::any(dim.zw < metal::float2(0.125f)) ||
            metal::any(dim.zw > metal::float2(16.0f)) ||
            metal::any(dim.xy * dim.zw > metal::float2(65536.0f))) return false;
        head.u = ub; head.v = vb; head.dim = db;
    """
    commit = """
        head.grid = metal::uint4(cw, cap, flags, nearBase);
        head.columns = metal::uint4(auxBase, superBase, rawMode & 4u, expected);
        return true; }
    """
    if lazy_head:
        split = """
            head.grid = metal::uint4(cw, cap, flags, ch);
            head.columns = metal::uint4(logical, count, 0u, expected);
            return true; }
            inline bool s4_tail07(device const uint* dir, metal::uint4 frame, thread S4Head07& head) {
            const uint cw = head.grid.x, cap = head.grid.y, flags = head.grid.z;
            const uint expected = head.columns.w;
            const uint ch = head.grid.w;
            const uint logical = head.columns.x, count = head.columns.y;
        """
        return " ".join((shape + basis + split + tail + commit).split())
    return " ".join((shape + tail + basis + commit).split())


def _pool_checked(text):
    """Link slot validation to the cap already checked against frame.w."""
    page = ("inline bool s4_page07(uint encoded, uint code, uint state, uint cap, bool readRows, "
            "thread uint& page, thread uint& rows) { page = encoded & 0x00ffffffu; rows = encoded >> 24u; "
            "if (page > cap || ((page == 0u) != (code == 0u))) return false; "
            "if (rows == 0u) return true; "
            "return readRows && rows != 0xffu && state == 2u && page != 0u; }")
    # AUX can return before the ordinary fine-address path. Its POOL
    # confirmation must use this same owner, cap and complete-page mask.
    confirm = ("inline int s4_confirm07(device const uint* pool, uint page, bool solo, S4Work07 q, int claim) { "
               "if (!q.complete || (claim != 1 && claim != 2)) return 0; "
               "if (page == 0u) return solo && q.code == 0u ? claim : 0; "
               "const uint addr = s4_slot_address07(pool, page - 1u, q.pageCap, q.code, q.ci, q.k, true); "
               "if (addr == 0u) return 0; return s4_claim_pair07(claim, pool[addr], pool[addr + 1u], q); }")
    slot = ("inline bool s4_slot07(uint slot, uint cap, uint code, uint k) { "
            "return slot < cap && code != 0u && k < 64u; }")
    start = ("inline uint s4_slot_address07(device const uint* pool, uint slot, uint cap, "
             "uint code, uint ci, uint k, bool complete) { "
             "if (!s4_slot07(slot, cap, code, k)) return 0u; const uint base = slot * 132u; ")
    scalar = ("if (pool[base] != code || pool[base + 1u] != ci) return 0u; "
              "if (complete) { if ((pool[base + 2u] & pool[base + 3u]) != 0xffffffffu) return 0u; "
              "} else if ((pool[base + 2u + (k >> 5u)] & (1u << (k & 31u))) == 0u) return 0u; ")
    grouped = ("const metal::uint4 page = s4_record07(pool, base); "
               "if (page.x != code || page.y != ci) return 0u; "
               "if (complete) { if ((page.z & page.w) != 0xffffffffu) return 0u; "
               "} else if ((page[2u + (k >> 5u)] & (1u << (k & 31u))) == 0u) return 0u; ")
    end = "return base + 4u + 2u * k; }"
    return (text.count(page) == 1 and text.count(confirm) == 1 and
            text.count(slot) == 1 and text.count(start) == 1 and
            any(start + body + end in text for body in (scalar, grouped)) and
            text.count("q.pageCap = ") == 1)


def _ray_checked(code, export, lazy_head, no_tail):
    """Only after _frame_checked: prove the exact S4 path from tag to decode.

    A matching guard somewhere in a library is insufficient. Check the
    prefix up to the mandatory call at each step. R22 specializes the
    lean arms after projection. An unrecognized path has no near authority.
    """
    part = code[code.index("inline bool s4_binding07("):export]
    if "#" in part:
        return False
    text = " ".join(part.split())
    if not _pool_checked(text):
        return False

    def after(header):
        name = header.split("(")[0].split()[-1]
        if text.count(header) != 1 or len(re.findall(r"\binline \w+ " + name + r"\s*\(", text)) != 1:
            return ""
        return text.partition(header)[2].lstrip()

    decode = after("inline bool s4_decode07(device const uint* dir, metal::float3 ray, "
                   "metal::uint4 frame, thread S4Head07& head) {")
    identity = (
            "const metal::uint3 sun = as_type<metal::uint3>(ray); "
            "if (sun.y < as_type<uint>(0.0523f) || sun.y >= 0x40000000u) return false; "
            "const metal::uint2 xz = sun.xz & metal::uint2(0x7fffffffu); "
            "if (metal::any((xz >= metal::uint2(0x40000000u)) | "
            "((xz != metal::uint2(0u)) & (xz < metal::uint2(0x00800000u))))) return false; "
            "if (dir[16] != frame.x || dir[17] != frame.y || dir[3] != as_type<uint>(32.0f) || "
            "dir[22] != 132u) return false; "
            "if (metal::any(sun != metal::uint3(dir[0], dir[1], dir[2])) || "
            "metal::abs(metal::dot(ray, ray) - 1.0f) > 4e-6f) return false; ")
    if decode.partition("inline int s4_project07(")[0].rstrip() != identity + _head_path(lazy_head, no_tail):
        return False
    args = "(device const uint* dir, metal::float3 o, metal::float3 ray, metal::uint4 frame, "
    project = after("inline int s4_project07" + args +
                    "thread S4Head07& head, thread metal::uint2& fine, thread float& z) {")
    projection = (
            "const metal::uint3 mag = as_type<metal::uint3>(o) & metal::uint3(0x7fffffffu); "
            "if (metal::any((mag >= metal::uint3(0x47000000u)) | "
            "((mag != metal::uint3(0u)) & (mag < metal::uint3(0x00800000u))))) return -1; "
            "if (!s4_decode07(dir, ray, frame, head)) return -1; "
            "const metal::float4 u = as_type<metal::float4>(head.u); "
            "const metal::float4 v = as_type<metal::float4>(head.v); "
            "const metal::float4 dim = as_type<metal::float4>(head.dim); "
            "const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz)) "
            "- metal::float2(u.w, v.w)) / dim.zw; const metal::uint2 coord = as_type<metal::uint2>(cell); "
            "if (!s4_depth07(coord.x) || !s4_depth07(coord.y) || "
            "!metal::all((cell >= metal::float2(0.0f)) & (cell < dim.xy))) return -1; "
            "fine = static_cast<metal::uint2>(cell); "
            "if (metal::any(fine >= static_cast<metal::uint2>(dim.xy))) return -1; "
            "z = metal::dot(o, ray); if (!s4_depth07(as_type<uint>(z))) return -1; ")
    if lazy_head:
        projection += "if (!s4_tail07(dir, frame, head)) return -1; "
    if project.partition("inline int s4_prepare07(")[0].rstrip() != projection + "return 4; }":
        return False
    prepare = after("inline int s4_prepare07" + args +
                    "thread S4Head07& head, thread metal::uint2& coarse, thread S4Work07& q) {")
    if not prepare.startswith(
            "metal::uint2 fine; if (s4_project07(dir, o, ray, frame, head, fine, q.z) != 4) return -1; "
            "const uint cw = head.grid.x; coarse = fine >> 3u; q.ci = coarse.y * cw + coarse.x; "
            "q.k = ((fine.y & 7u) << 3u) | (fine.x & 7u); q.pageCap = head.grid.y; "
            "q.lower = (head.grid.z & 1u) != 0u; q.nearBase = " +
            ("0u" if no_tail else "head.grid.w") + "; return 4; }"):
        return False
    inputs = "(device const uint* dir, device const uint* pool, metal::float3 o, metal::float3 ray, metal::uint4 frame, "
    entry = after("inline int s4_lookup07" + inputs + "thread Evidence& ctx, uint version) {")
    gate = "if (!s4_binding07(dir, frame, version)) return -1; "
    regular = "if (s4_prepare07(dir, o, ray, frame, head, coarse, q) != 4) return -1;"
    page = ("inline uint s4_cell_address07(device const uint* pool, uint page, S4Work07 q) { "
            "if (page == 0u) return 0u; "
            "return s4_slot_address07(pool, page - 1u, q.pageCap, q.code, q.ci, q.k, q.complete); }")
    if entry.startswith(gate):
        prefix = (gate + "S4Head07 head = {}; S4Work07 q = {}; metal::uint2 coarse = metal::uint2(0u); "
                  + regular + " q.readRows = version == 0x07219002u; const bool day = head.columns.w == 1u; ")
        calls = ("return s4_eval07(dir, pool, head, coarse, q, ctx, day); }",
                 "if (day) return s4_eval07<true>(dir, pool, head, coarse, q, ctx); "
                 "return s4_eval07<false>(dir, pool, head, coarse, q, ctx); }")
        if lazy_head or no_tail or not any(entry.startswith(prefix + call) for call in calls):
            return False
        base = ("inline uint s4_base_address07(device const uint* pool, S4Work07 q) { "
                "return s4_slot_address07(pool, q.slot, q.pageCap, q.code, q.ci, q.k, q.complete); }")
        ordered = "s4_cell_address07(" in text
        address = "s4_cell_address07(pool, page, q)" if ordered else "s4_base_address07(pool, q)"
        return (text.count(page if ordered else base) == 1 and
                text.count("const uint addr = " + address + "; if (addr == 0u) return 0;") == 1)
    if not entry.startswith("S4Fine07 f = {};"):
        return False
    # _frame_checked pins the entire shared dispatcher, including verdict 5.
    shared = after("inline int s4_shared_read07" + inputs +
                   "uint version, bool wantFloor, thread S4Fine07& f, thread float& hi) {")
    if not shared.startswith(gate + "bool day; uint addr; { S4Work07 q = {}; uint page; "
                             "S4Head07 head = {}; metal::uint2 coarse; " + regular +
                             " day = head.columns.w == 1u;"):
        return False
    body = shared.partition("inline void s4_export07(")[0].rstrip()
    if "s4_lean_page07(" in body and (
            "if (q.complete && page != 0u && q.nearBase == 0u && head.columns.x != 0u) { "
            "return s4_lean_page07(dir, pool, head.columns.x, page, q, day); }" not in body or
            "inline int s4_lean_page07(device const uint* dir, device const uint* pool, "
            "uint auxBase, uint page, S4Work07 q, bool day) { "
            "const uint addr = s4_cell_address07(pool, page, q); if (addr == 0u) return 0;" not in text or
            body.count("s4_lean_page07(") != 1):
        return False
    if no_tail:
        if any(s in body for s in ("s4_order_super07(", "s4_aux_open07(", "s4_lean_page07(")):
            return False
        if text.count("const bool keep = false;") != 1 or "s4_export07(ctx," in text:
            return False
    elif ("inline void s4_export07(thread S07NearMin& dst, S4Fine07 f, float hi) { "
          "s4_write_min07(dst, f.nearWord, f.span.y, hi, f.z); }") not in text:
        return False
    word = "0u" if no_tail else "q.complete && q.nearBase >= 36u ? q.nearBase + q.ci : 0u"
    fine = ("if (page == 0u) return 0; addr = s4_cell_address07(pool, page, q); "
            "if (addr == 0u) return 0; f.span = s4_span07(q); f.z = q.z; f.lower = q.lower; "
            "f.nearWord = " + word + "; f.owner = q.ci; } ")
    endings = ("return s4_shared_tail07(pool, addr, f, hi, day); }",
               "if (day) return s4_shared_tail07<true>(pool, addr, f, hi); "
               "return s4_shared_tail07<false>(pool, addr, f, hi); }")
    return (text.count(page) == 1 and body.count("f.nearWord = ") == 1 and
            any(body.endswith(fine + end) for end in endings))


def _shared_guards(code, fragment, lazy, reuse_frame, reuse_ray):
    """Only specialize the anchored, version-gated M2 call, never bare msl()."""
    # Both M2 forms already reject unknown versions. S4 still checks the
    # actual DIR binding and the frame lengths before accessing a record.
    edits = [("    if (version != 0x07219001u && version != 0x07219002u) return -1;\n", "")]
    if "s4_finish_min07" in code:
        # R16: pin the entire producer chain, not just the helper name.
        _one(code, "inline int s4_finish_min07(")
        if "inline int s4_shared_read07(" not in code:
            _s4_anchor(code, "inline void s4_candidate07(thread S07NearMin& lite, S4Work07 q, float hi) { "
                       "if (!q.complete || q.code == 0u || q.nearBase < 36u || !s4_depth07(q.coarseHiBits) || "
                       "!s4_depth07(as_type<uint>(hi)) || hi > as_type<float>(q.coarseHiBits)) return; "
                       "if (q.state == 2u) { if (q.coarseLoBits != 0xff800000u) return; "
                       "} else if (q.state == 3u) { if (!q.lower || q.coarseLoBits == 0xff800000u || "
                       "s4_zero_pair07(q.coarseHiBits, q.coarseLoBits)) return; } else return; "
                       "s4_write_min07(lite, q.nearBase + q.ci, q.coarseLoBits, hi, q.z); }")
        # Even a locally rechecked ray must have a certified producer.
        public = _s4_anchor(code, "inline int s4_public07(int c) { "
                            "return c == 0 || c == 1 || c == 2 ? c : -1; }")
        writer = _s4_anchor(code, "inline void s4_write_min07(thread S07NearMin& dst, "
                            "uint address, uint bottom, float hi, float z) { "
                            "if (address < 36u || !s4_depth07(as_type<uint>(hi)) || "
                            "!s4_depth07(as_type<uint>(z))) return; if (bottom != 0xff800000u) { "
                            "if (!s4_depth07(bottom) || as_type<float>(bottom) > hi) return; "
                            "hi = as_type<float>(bottom); } if (hi <= z + 966.15f) return; "
                            "dst.ceiling = hi; dst.z = z; dst.address = address; }")
        finish = _s4_anchor(code, "inline int s4_finish_min07(int result, uint words, "
                            "thread S07NearMin& dst) { const int c = s4_public07(result); "
                            "if (c != 0 || dst.address < 36u || dst.address >= words) "
                            "dst = S07NearMin{}; return c; }")
        export = _s4_anchor(code, "inline int sun219_residual_min_abi(device const uint* dir, "
                            "device const uint* pool, metal::float3 o, metal::float3 ray, "
                            "metal::uint4 frame, uint version, thread S07NearMin& outMin) { "
                            "outMin = S07NearMin{}; const int result = s4_lookup07(dir, pool, "
                            "o, ray, frame, outMin, version); "
                            "return s4_finish_min07(result, frame.z, outMin); }")
        if not public < writer < finish < export < _one(code, _LOOKUP):
            raise ValueError("S5: S4 evidence checks must precede the lookup")
        # with_floor has already checked the exact dispatch and pool.
        if reuse_frame:
            edits.append(("    if (frame.x == 0u || frame.y == 0u || "
                          "frame.z < 32u || frame.w < 4u) return -1;\n", ""))
        edits.extend((
            ("S07NearMin evidence = {};", "S07NearMin evidence;"),
            ("if (c != 0) return (c == 1 || c == 2) ? c : -1;", "if (c != 0) return c;"),
            ("if (address < 36u || address >= frame.z) return 0;", "if (address == 0u) return 0;"),
        ))
    else:
        return None, False
    if lazy:
        # A 3 can only come from allMin after the sameField gate. The
        # caller and the check use the same immutable sun and direction.
        _one(_mask(fragment), "if (!sameField) return 0;")
        edits.append(("        ((bits.y > 0x3f000000u) != (power > 0x3f000000u)) ||\n", ""))
    return _edit(fragment, _mask(fragment), edits), reuse_frame and reuse_ray


def _pin_narrow_site(src, code):
    """Require the C02 v9 header M2 actually embedded, not a similarly named gate."""
    start = _one(src, "// ---- 07 C02 light07 semantics v9 ")
    footer = "// ---- end light07 v9 ----"
    end = _one(src, footer) + len(footer)
    site = _one(code, "inline bool l07_site_open(")
    if not start < site < end < _one(code, "inline int sun219_checked_abi("):
        raise ValueError("S5: misplaced C02 gate")
    # M2 normalizes the header's terminal newline at the splice.
    header = src[start:end].encode("utf-8")
    digest = "6f59d1288ad6197235ee3489964bae950474a61263ace81297bc40c7cf353c23"
    if all(sha256(text).hexdigest() != digest for text in (header + b"\n", header)):
        raise ValueError("S5: unknown C02 domain contract")
    # A second caller, even with whitespace before '(', could bypass the
    # ternary which authorizes the narrow reader. No host flag substitutes
    # for this invocation's origin, power, optics and view-distance gate.
    if (len(re.findall(r"\bm2_lookup07\s*\(", code)) != 2 or
            len(re.findall(r"\bl07_site_open\s*\(", code)) != 2 or
            re.search(r"(?m)^\s*#\s*(?:define|undef)\s+(?:L07_SEMANTICS|l07_site_open|m2_lookup07)\b",
                      code[:start] + code[end:])):
        raise ValueError("S5: the C02 site must be the sole lookup caller")


def _tag_reader(code, requested):
    """R19 has neither tag symbol. Never accept a partially changed ABI."""
    if requested is False:
        return False
    if "sun219_residual_tag_abi" not in code and "S07Hit07" not in code:
        if requested:
            raise ValueError("S5: missing S4 tagged reader")
        return False
    record = _s4_anchor(code, "struct S07Hit07 { uint tagAddr; float ceiling, z; };")
    reader = _s4_anchor(code, "inline S07Hit07 sun219_residual_tag_abi(device const uint* dir, "
                        "device const uint* pool, metal::float3 o, metal::float3 ray, "
                        "metal::uint4 frame, uint version) { S07NearMin proof = {}; "
                        "const int result = s4_lookup07(dir, pool, o, ray, frame, proof, version); "
                        "const int c = s4_finish_min07(result, frame.z, proof); "
                        "if (c != 0) return S07Hit07{c == 1 || c == 2 ? uint(c) : 3u, 0.0f, 0.0f}; "
                        "return S07Hit07{proof.address, proof.ceiling, proof.z}; }")
    if not _one(code, "inline int sun219_residual_min_abi(") < record < reader < _one(code, _LOOKUP):
        raise ValueError("S5: unexpected S4 tagged reader order")
    # The upper address bound below belongs exclusively to this finish.
    # No second producer, overload, prior caller or conditional definition.
    if (len(re.findall(r"\bsun219_residual_tag_abi\s*\(", code)) != 1 or
            len(re.findall(r"\binline\s+int\s+s4_finish_min07\s*\(", code)) != 1 or
            "#" in code[record:_one(code, _LOOKUP)]):
        raise ValueError("S5: ambiguous tag or conditional export")
    return True


def _tagged_lookup(fragment, narrow, args, share_site):
    """Replace the sole residual producer. Never turn invalid tag 3 into proof 3."""
    old = ("        S07NearMin evidence;\n"
           "        const int c = sun219_residual_min_abi(dir, pool, o, ray, frame, version, evidence);\n"
           "        if (c != 0) return c;\n"
           "        address = evidence.address;\n"
           "        if (address == 0u) return 0;\n")
    new = ("        const S07Hit07 evidence = sun219_residual_tag_abi(dir, pool, o, ray, frame, version);\n"
           "        address = evidence.tagAddr;\n"
           "        if (address <= 2u) return int(address);\n"
           "        if (address < 36u || address >= frame.z) return -1;\n")
    # The identity/field and both finite depth checks precede the cut.
    # Run the remaining ray guard before forming the sole device address.
    cut = "        if (ceiling <= cut) return 0;\n"
    if share_site:
        # M2 already computed day for flags. Consume the one field match
        # before the S4 call, including its lit and dark early returns.
        # A disagreement never authorizes a lookup, even on a stale host.
        field = "        if (!sameField) return 0;\n"
        old += field
        new = field + new
    if args is None:
        # Only _fenced_lookup's proven ray reaches here. s4_finish_min07
        # has just cleared addresses outside [36, frame.z). A return of
        # 3 is still the invalid tag, never the far-only verdict.
        if not (share_site and narrow):
            raise ValueError("S5: detached tag requires the checked site")
        header = ("inline int s5_lookup_min07(device const uint* dir, device const uint* pool,\n"
                  "                           metal::float3 o, metal::float3 ray, metal::uint4 frame,\n"
                  "                           uint version, bool sameField) {\n")
        consumer = "inline int s5_consume_tag07(device const uint* dir, S07Hit07 evidence) {\n"
        checked = ("        address = evidence.tagAddr;\n"
                   "        if (address <= 2u) return int(address);\n"
                   "        if (address < 36u) return -1;\n")
        _one(_mask(fragment), cut)
        fragment = _edit(fragment, _mask(fragment), ((header, consumer), (old, checked)))
        # Flags and version still dominate. Don't fetch the frame to pass
        # it through a wrapper on a field mismatch. Only DIR and the three
        # checked words enter the consumer, only its int reaches town_sun.
        read = ("if (day != (as_type<uint>(sunw) > 0x3f000000u)) return 0;\n"
                "    return s5_consume_tag07(dir07, sun219_residual_tag_abi("
                "dir07, pool07, o, ray, k07.frame, k07.version));")
        return fragment, read
    edits = [(old, new), (cut, cut + "        if (!s5_ray_ok(" + args + ")) return 0;\n")]
    read = _READ_LAZY
    if not narrow:
        edits.append(("uint version, bool sameField) {",
                      "uint version, bool sameField, float sunw, float optics) {"))
        read = read[:-2] + ", sunw, optics);"
    return _edit(fragment, _mask(fragment), edits), read


def _fenced_lookup(fragment, read, narrow, tagged, share_site, ray_checked):
    """Only after _variant and _shared_guards pin the seven unchanged arguments."""
    if read not in (_READ_MIN_ABI, _READ_LAZY):
        raise ValueError("S5: expected one residual reader")
    signature = "inline bool s5_ray_ok(metal::float3 o, metal::float3 ray, constant Globals& g) {"
    if ray_checked:
        if not (narrow and tagged and share_site and read == _READ_LAZY):
            raise ValueError("S5: shared ray requires the checked tagged site")
        # Remove only our duplicate helper from the pinned residual. The
        # mandatory S4 decode, origin and table checks remain untouched.
        masked = _mask(fragment)
        begin = _one(masked, signature)
        end = _one(masked, "inline bool s5_depth07(")
        if begin >= end:
            raise ValueError("S5: residual helper order changed")
        return _tagged_lookup(fragment[:begin] + fragment[end:], True, None, True)
    inputs = ("    const uint optics = as_type<uint>(g.optics.x);\n"
              "    const metal::float4 sun = g.sun;\n"
              "    const uint power = as_type<uint>(sun.w);")
    identity = "        metal::any(bits != as_type<metal::uint3>(sun.xyz)) ||\n"
    if narrow:
        # Only lazy's sameField gate can release the power argument. C02
        # already checked origin, optics and power on this very invocation.
        if read != _READ_LAZY:
            raise ValueError("S5: missing same-field admission")
        edits = (
            (signature, "inline bool s5_ray_ok(metal::float3 ray) {"),
            (inputs + "\n"
             "    if (optics <= 0x3f000000u || optics >= 0x7f800000u ||\n"
             "        power < 0x00800000u || power >= 0x7f800000u) return false;\n", ""),
            ("        metal::any(mag.xz >= metal::uint2(0x40000000u)) ||\n" + identity +
             "        metal::any((as_type<metal::uint3>(o) & mask) >= metal::uint3(0x47000000u)))",
             "        metal::any(mag.xz >= metal::uint2(0x40000000u)))"),
        )
        args = "ray"
    else:
        edits = (
            (signature, "inline bool s5_ray_ok(metal::float3 o, metal::float3 ray, float sunw, float rt) {"),
            (inputs, "    const uint optics = as_type<uint>(rt);\n"
                     "    const uint power = as_type<uint>(sunw);"),
            (identity, ""),
        )
        args = "o, ray, sunw, optics"
    fragment = _edit(fragment, _mask(fragment), edits)
    if tagged:
        return _tagged_lookup(fragment, narrow, args, share_site)
    # Neither the S4 record nor the allMin address crosses this call.
    tail = ("const int proof07 = " + read[len("return "):] + "\n"
            "    if (proof07 != 3) return proof07;\n"
            "    return s5_ray_ok(" + args + ") ? 3 : 0;")
    return fragment, tail


def _residual_site(origin, route, fenced, near):
    """Dispatch before creating any nearest-query arguments.

    Consume the last use of c07 before RT. A failed nearest attempt leaves
    its local scope before the single original call. No switch fallthrough.
    """
    admitted = "c07 == 3" if fenced else "c07 == 3 && s5_ray_ok(o07, _e57.xyz, g)"
    site = (origin + "\n"
            "    S5SunDistance07 _e60;\n"
            "    {\n"
            "    " + route + "\n"
            "        switch (c07) {\n"
            "            case 1: _e60.d = 1150.0; break;\n"
            "            case 2: _e60.d = 0.58; break;\n"
            "            default:\n")
    if near:
        site += (
            "                if (" + admitted + ") {\n"
            "                    const float nearest07 = s5_far_checked07(o07, _e57.xyz, nativeScene);\n"
            "                    if (nearest07 >= 0.0f) {\n"
            "                        _e60.d = nearest07;\n"
            "                        break;\n"
            "                    }\n"
            "                }\n")
    return (site + "                " + _FULL_CALL + "\n"
            "                break;\n"
            "        }\n"
            "    }\n")


def _scoped(src, code, original, branch, fragment, outline, read, compact, live, gate,
            narrow_proof, tagged, share_site, ray_checked):
    """Consume the return value of the lookup in a switch.

    Keep the actual M2/C02 predicate and all seven arguments verbatim.
    The RT bodies accept neither evidence nor a verdict. Only the distance
    leaves this lexical scope for the unchanged FP32 return expression.
    """
    origin, route, _ = original.split("\n", 2)
    prefix = "    const int c07 = "
    if not route.startswith(prefix) or not route.endswith(" ? (" + _CALL + ") : -1;"):
        raise ValueError("S5: unexpected lookup expression")
    header = "struct S5SunDistance07 { float d; };\n"
    if outline and branch == "near" and not compact:
        fragment = _edit(fragment, _mask(fragment), [
            ("inline float s5_far_checked07(", _FAR_RT)
        ])
    if tagged or (live and compact) or gate is not None:
        near = branch == "near"
        fenced = tagged or (live and compact and outline)
        edits = []
        if fenced:
            narrow = share_site or (live and outline and read == _READ_LAZY and narrow_proof is not False)
            fragment, read = _fenced_lookup(fragment, read, narrow, tagged, share_site, ray_checked)
        if gate is not None:
            # R17 live + outline and R18 deferred near: load after the flags
            # gate, use it for both admission and the one selected S4 read.
            version = "const uint s5Version07 = k07.version;\n    "
            edits.append((gate, version + gate.replace("k07.version", "s5Version07")))
            read = (read if near else _READ_ABI).replace("k07.version", "s5Version07")
        edits.extend((
            (_LOOKUP, header + fragment + "\n" + (_CERT if live or outline else _LOOKUP)),
            (_READ_ABI, read),
            (original, _residual_site(origin, route, fenced, near)),
        ))
        return _edit(src, code, edits)
    condition = route[len(prefix):-1]
    # In live mode o07 belongs to the ray, outside the short table scope.
    # The only table-dependent output is one distance or the retry sentinel.
    opening = origin + "\n    {\n" if live else "    {\n    " + origin + "\n"
    result = ("    S5SunDistance07 _e60;\n" + opening +
              "        switch (" + condition + ") {\n"
              "            case 1: _e60.d = 1150.0; break;\n"
              "            case 2: _e60.d = 0.58; break;\n")
    if branch == "near":
        result += ("            case 3:\n"
                   "                _e60.d = s5_ray_ok(o07, _e57.xyz, g)\n"
                   "                    ? s5_far_checked07(o07, _e57.xyz, nativeScene) : -1.0f;\n"
                   "                break;\n")
    result += ("            default: _e60.d = -1.0f; break;\n"
               "        }\n")
    # A rejected site, ambiguous cell, bad code or contradictory native
    # result reaches the original query once. Full never accepts code 3.
    if live:
        result += "    }\n"
    indent = "    " if live else "        "
    result += (indent + "if (_e60.d < 0.0f) {\n" +
               indent + "    " + _FULL_CALL + "\n" +
               indent + "}\n")
    if not live:
        result += "    }\n"

    isolate = _CERT if live or outline else _LOOKUP
    edits = [(_LOOKUP, header + fragment + "\n" + isolate), (original, result)]
    if branch == "near":
        edits.append((_READ_ABI, read))
    return _edit(src, code, edits)


def _check_glue(src, split, rows=None):
    """Pin the entire gap between S4 and town_sun, including unused S07S glue."""
    start = _one(src, "// 07/M2 ")
    end = _one(src, _HEAD)
    glue = " ".join(_mask(src[start:end]).split())
    prefix = ("struct M2Control07 { metal::uint4 frame; uint flags; uint version; "
              "uint pad1; uint pad2; }; inline int m2_lookup07(device const uint* dir07, "
              "device const uint* pool07, constant M2Control07& k07, metal::float3 o, "
              "metal::float3 ray, float sunw, float optics) { "
              "const bool day = as_type<uint>(ray.y) > 0x3f000000u;")
    flags = "if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;"
    if split:
        return glue == " ".join((prefix, flags, "return -1; }"))
    gate = _version_gate(glue)
    if type(rows) is not bool or rows != ("0x07219002u" in gate):
        return False
    # All three libraries must start from the same dual-direction glue.
    # The isolated non-issuable trial restricts it only after this check.
    return glue == " ".join((prefix, flags, gate, _READ_ABI, "}"))


_PERIOD_FIELD = {1: "(as_type<uint>(_e57.w) > 0x3f000000u)",
                 2: "(as_type<uint>(_e57.w) <= 0x3f000000u)"}
_PERIOD_RAY = {1: "if (!day) return 0;", 2: "if (day) return 0;"}


def _period_request(period):
    if type(period) is not int or period not in (0, 1, 2):
        raise ValueError("S5: expected 0 (both), 1 (day) or 2 (dusk)")


def _period_site(period):
    # C02 selects the effective light by sun.w. A false arm is unresolved,
    # never a zero visibility or a return from town_sun.
    return _SITE_BLOCK.replace(_CALL, _PERIOD_FIELD[period] + " ? (" + _CALL + ") : 0")


def _period_reader(code, period):
    """The specialised S4 guard must precede even a SUPER or row verdict."""
    head = "inline int s4_shared_read07("
    if head not in code:
        if period:
            raise ValueError("S5: period candidate requires the shared reader")
        return
    begin = _one(code, head)
    body = " ".join(code[begin:_one(code, _LOOKUP)].split())
    pivot = "day = head.columns.w == 1u;"
    _, found, rest = body.partition(pivot)
    matched = [p for p, guard in _PERIOD_RAY.items() if rest.startswith(" " + guard)]
    if matched != ([period] if period else []):
        raise ValueError("S5: S4 direction and site selection disagree")
    if period and (not found or body.count(pivot) != 1 or
                   not rest.startswith(" " + _PERIOD_RAY[period] + " if (head.columns.y != 0u) {") or
                   "p1_depth_read07(" not in code or "s4_lean_page07(" not in code):
        raise ValueError("S5: incomplete one-direction reader")


def _restrict_period(src, period):
    """Source trial only. Keep all three libraries on the same period."""
    code = _mask(src)
    selector = "const bool day = as_type<uint>(ray.y) > 0x3f000000u;"
    gate = "if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;"
    if not (_one(code, _LOOKUP) < _one(code, selector) < _one(code, gate) <
            _one(code, _READ_ABI) < _one(code, _HEAD) < _one(code, _SITE_BLOCK + _FADE)):
        raise ValueError("S5: misplaced period check")
    # The first predicate tests the live C02 gain. In clear_dusk the
    # earlier blocks selector is frozen, so the host must independently
    # prove the library selection. The second predicate tests M2's ray.
    # Neither predicate grants any table authority.
    return _edit(src, code, (
        (_SITE_BLOCK, _period_site(period)),
        (selector, selector + "\n    " + _PERIOD_RAY[period]),
    ))


def checked_post(src: str, *, a_lib: str, s4_msl_sha256, s4_rows=None, period=0, **options):
    """Return one generated library and C02's one-argument POOL predicate.

    The predicate is scoped to this immutable output, not a remembered
    successful check or a search for a slot helper in some other library.
    This is source provenance only. M2 must still bind the acquired pair.
    """
    if (type(src) is not str or type(a_lib) is not str or
            sha256(a_lib.encode("utf-8")).hexdigest() not in _SUN_A1):
        raise ValueError("S5: checked post requires this library's frozen A")
    # Off still uses the S4 lookup. A missing request cannot be inferred
    # from the emitted gate, even if the text would be valid in one ABI.
    if (s4_msl_sha256 is not None or s4_rows is not None) and type(s4_rows) is not bool:
        raise ValueError("S5: an embedded reader requires its explicit row request")
    _period_request(period)
    if period and (s4_msl_sha256 is None or s4_rows is not False or
                   validate_options(**options) != "off" or options.get("s4_shared") is not True or
                   options.get("s4_lazy_head") or options.get("s4_no_tail") or
                   options.get("s4_lean_page") is not None):
        raise ValueError("S5: period trial requires shared, regular, base ABI and S5 off")
    if s4_msl_sha256 is None:
        # Bare A is distinct from both S5-off over S4 and M2's interface arm.
        branch = validate_options(**options)
        if (s4_rows or options.get("s4_shared") or options.get("s4_lean_page") is not None or
                options.get("s4_lazy_head") or options.get("s4_no_tail")):
            raise ValueError("S5: no reader options on a readerless arm")
        if src == a_lib:
            if branch != "off":
                raise ValueError("S5: active branch cannot consume bare A")
        elif branch != "split" or _SITE not in _mask(src) or not _check_glue(src, True):
            raise ValueError("S5: missing S4 reader identity for the on arm")
    elif not _check_glue(src, False, s4_rows):
        raise ValueError("S5: wrong M2 control, flags, period or row gate")
    else:
        _period_reader(_mask(src), period)
    final = with_floor(src, a_lib=a_lib, s4_msl_sha256=s4_msl_sha256, **options)
    if period:
        if final != src:
            raise ValueError("S5: period trial lost the original certified lookup")
        final = _restrict_period(final, period)
    if s4_msl_sha256 is not None:
        # The old M2 callback only consumes this predicate. C02 still sees
        # a valid 'site' when a local proof failure replaced the call by 0.
        # Never endorse that safe fallback under a requested lookup key.
        expected = 0 if validate_options(**options) == "split" else 1
        if _mask(final).count(_CALL) != expected:
            raise ValueError("S5: lookup request lost, rebuild explicitly as split or A")

    def pool_check(lib):
        return type(lib) is str and lib == final

    return final, pool_check


def _registered_inputs(s4, c02, manifest, record):
    """Keep owner names on both patch.py files. Never trust loose payload text."""
    root = _source("patch.py").parent.parent
    for owner, module in (("C02", c02), ("S4", s4)):
        path = root / owner / "patch.py"
        if (Path(module.__file__).absolute() != path or
                _digest(path) != manifest[owner]["patch.py"]):
            raise ValueError("S5: foreign or changed owner " + owner)
    if _digest(root / "C02" / "light07.metal") != manifest["C02"]["light07.metal"]:
        raise ValueError("S5: C02 site source drift")
    inputs = {"S4": s4.source_fingerprints(), "S5": source_fingerprints()}
    if "p1_depth" in record or hasattr(s4, "depth_fingerprints"):
        depth = s4.depth_fingerprints()
        if ("layout219.metal" not in depth or depth != record.get("p1_depth") or
                set(depth) - {"layout219.metal", "layout.rs", "patch.py"}):
            raise ValueError("S5: incomplete or foreign P1 depth manifest")
        inputs["P1"] = depth
    if (inputs["S4"] != record["sources"] or
            set(inputs["S4"]) != {"patch.py", *s4.PAYLOADS} or
            any(inputs["S5"][name] != value for name, value in _PAYLOAD_DIGESTS.items())):
        raise ValueError("S5: mixed reader sources")
    texts, hashes = {}, {}
    for owner, names in inputs.items():
        for name, digest in names.items():
            if Path(name).name != name or digest != manifest[owner][name]:
                raise ValueError("S5: mismatched source manifest")
            key = owner + "/" + name
            path = root / key
            if owner == "P1" and _digest(path) != digest:
                raise ValueError("S5: P1 depth input drift")
            data = path.read_bytes()
            if sha256(data).hexdigest() != digest:
                raise ValueError("S5: source changed during registration")
            texts[key], hashes[key] = data.decode("utf-8"), digest
    if "P1" in inputs:
        fragment = _depth_slice(texts["P1/layout219.metal"]) + "\n"
        if record.get("depth_sha256") != _DEPTH_SHA or sha256(fragment.encode()).hexdigest() != _DEPTH_SHA:
            raise ValueError("S5: P1 fragment and S4 receipt disagree")
    return texts, hashes


def _final_path(final, bare, period, branch):
    """Classify actual output, never infer a successful proof from options."""
    if bare:
        return "original"
    code = _mask(final)
    head = _one(code, _HEAD)
    town = code[head:_one(code, _FADE) + len(_FADE)]
    if _CALL not in town:
        _one(town, _SITE_BLOCK.replace(_CALL, "0") + _FADE)
        return "original"
    _one(town, _CALL)
    _one(town, _period_site(period) if period else _C02_SITE + " ? (" + _CALL + ") : -1")
    if town.count(_ORIGINAL) + town.count(_FULL_CALL) != 1:
        raise ValueError("S5: missing the original fallback in town_sun")
    # Both off and full report visibility, but only off keeps the CityHit
    # assignment. A key change must not relabel one as the other.
    if (_ORIGINAL in town) != (branch == "off"):
        raise ValueError("S5: wrong original-query form for the selected branch")
    # Both flags may be withdrawn after construction. Even outlined readers
    # must return unresolved before loading a version, frame or table word.
    lookup = " ".join(code[_one(code[:head], "m2_lookup07("):head].split())
    day = "const bool day = as_type<uint>(ray.y) > 0x3f000000u;"
    flags = "if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;"
    prefix = " ".join(filter(None, (day, _PERIOD_RAY.get(period), flags)))
    if not lookup.partition("{ ")[2].startswith(prefix + " "):
        raise ValueError("S5: final lookup lost the per-direction shutdown")
    # A fenced reader can assign proof07 instead of returning it directly.
    # The shared, tagged consumer has no s5_lookup_min07 wrapper at all.
    residual = lookup.count("s5_lookup_min07(") + lookup.count("s5_consume_tag07(")
    near = residual == 1
    if (lookup.count("return sun219_checked_abi(") + residual != 1 or
            code.count("s5_far_checked07(") != (2 if near else 0) or
            code.count("s5_exact_id07(") != (2 if near else 0)):
        raise ValueError("S5: residual read and nearest leaf disagree")
    if near:
        _one(code[:head], "nativeHit(o, ray, 1150.0, 0.58, nativeScene)")
    return "near" if near else "visibility"


_PATHS = {"split": "original", "off": "visibility", "full": "visibility", "near": "near"}

# M2.ASSEMBLY_KEYS uses the request, not the branch after resolving aliases.
# For example, floor + off and explicit near can emit the same site.
_S5_FLAGS = {0: "enabled", 1: "outline_fence", 2: "s5_ctx", 6: "zero_mul_guard",
             8: "s5_prune", 11: "s5_compact", 18: "live", 21: "lazy"}
_S5_BRANCHES = {14: "split", 15: "near", 16: "full"}
_S5_MASK = sum(1 << i for i in (*_S5_FLAGS, *_S5_BRANCHES))


def _requested_bits(options):
    bits = sum(1 << i for i, key in _S5_FLAGS.items() if options.get(key, False))
    return bits | sum(1 << i for i, key in _S5_BRANCHES.items() if options.get("s5_branch") == key)


def _receipt_branch(assembly, bits):
    if type(bits) is not int or bits != (assembly & _S5_MASK):
        raise ValueError("S5: assembly differs from the original S5 switches")
    explicit = [key for i, key in _S5_BRANCHES.items() if bits & (1 << i)]
    if len(explicit) > 1:
        raise ValueError("S5: multiple explicit branches in final assembly")
    flags = {key: bool(bits & (1 << i)) for i, key in _S5_FLAGS.items()}
    return validate_options(s5_branch=explicit[0] if explicit else "off", **flags)


def make_post(*, s4, c02, s4_options, s5_options, manifest_sources, reader=None, period=0):
    """Return M2.variants' per-library callback, including S5-off and either head."""
    x4, x5 = dict(s4_options), dict(s5_options)
    for name in ("shared", "lean_page", "lazy_head", "no_tail"):
        value = x4.get(name, None if name == "lean_page" else False)
        if x5.setdefault("s4_" + name, value) is not value:
            raise ValueError("S5: conflicting S4 option " + name)
    branch = validate_options(**x5)
    _period_request(period)
    if period:
        if (branch != "off" or c02.site_block(_CALL) != _SITE_BLOCK or
                c02.site_block(_CALL, period=period) != _period_site(period)):
            raise ValueError("S5: incompatible C02 period site")
        record = s4.period_manifest(period=period, **x4)
        if (record.get("period") != period or record.get("issuable") is not False or
                not record.get("p1_depth") or not record["lean_enabled"]):
            raise ValueError("S5: missing non-issuable period recipe")
    else:
        record = s4.host_manifest(s5_branch=branch, **x4)
    if reader is not None and json.dumps(reader, sort_keys=True) != json.dumps(record, sort_keys=True):
        raise ValueError("S5: reader changed since preflight")
    selected = record["options"]
    header = 1 if x5["s4_lazy_head"] else 2 if x5["s4_no_tail"] else 0
    lean = x5["s4_lean_page"]
    lean_code = 0 if lean is None else 1 if lean else 2
    if (record["header_code"] != header or record["lean_code"] != lean_code or
            record["version_tag"] != 0x0710 + 4 * header + lean_code or
            any(selected[key] != value for key, value in x4.items() if key != "columns")):
        raise ValueError("S5: reader recipe mismatch")
    sources, fingerprints = _registered_inputs(s4, c02, manifest_sources, record)
    digest = record["msl_sha256"]
    rows = selected["row_mask"]
    check = c02.check_variants
    bare_ok = (not period and branch == "off" and lean is None and not x4.get("columns") and
               selected["fine_rounds"] == 2 and
               all(value is False for key, value in selected.items()
                   if key not in ("fine_rounds", "lean_page")))

    root = _source("patch.py").parent.parent
    pins = dict(fingerprints)
    for owner, name in (("C02", "patch.py"), ("C02", "light07.metal"),
                        ("M2", "patch.py"), ("M2", "m2_219.metal")):
        pins[owner + "/" + name] = manifest_sources[owner][name]
    outputs, paths = {}, {}
    closed = False

    def post(text, a_lib=None):
        nonlocal closed
        if closed:
            raise ValueError("S5: failed or consumed library batch")
        closed = True
        original = sha256(a_lib.encode()).hexdigest() if type(a_lib) is str else None
        name = next((n for n, h in _SUN_BY_NAME.items() if h == original), None)
        if name is None or name in outputs:
            raise ValueError("S5: unrecognized or repeated original library")
        bare = type(text) is str and text == a_lib
        if bare and not bare_ok:
            raise ValueError("S5: missing M2 site for the selected reader")
        final, pool_check = checked_post(text, a_lib=a_lib, s4_rows=rows, period=period,
                                         s4_msl_sha256=None if bare else digest, **x5)
        # A successful return from a checker which never asked about POOL
        # is insufficient. The receipt lives for this one call only.
        consumed = False

        def exact_pool(lib):
            nonlocal consumed
            if consumed or bare or not pool_check(lib):
                raise ValueError("S5: unexpected POOL consumer")
            consumed = True
            return True

        result = check({name: final}, a_lib, sources=sources,
                       fingerprints=fingerprints, pool_check=exact_pool)
        if result != {name: "A" if bare else "site"} or consumed != (not bare):
            raise ValueError("S5: C02 did not attest this final library")
        paths[name] = _final_path(final, bare, period, branch)
        outputs[name] = sha256(final.encode()).hexdigest()
        closed = False
        return final

    def finish(libraries):
        """Only S4 closes the on arm. No partial or downgraded runtime key."""
        nonlocal closed
        if closed:
            raise ValueError("S5: batch already consumed or invalid")
        closed = True
        if (outputs.keys() != _SUN_BY_NAME.keys() or libraries.keys() != outputs.keys() or
                any(type(libraries[n]) is not str or sha256(libraries[n].encode()).hexdigest() != h
                    for n, h in outputs.items())):
            raise ValueError("S5: missing, swapped or post-edited sun library")
        if set(paths.values()) != {_PATHS[branch]}:
            raise ValueError("S5: actual site differs from the request, select split or A")
        if any(_digest(root / key) != h for key, h in pins.items()):
            raise ValueError("S5: source changed before final receipt")
        return {"libraries": dict(outputs), "a1_sha256": dict(_SUN_BY_NAME),
                "paths": dict(paths), "s5_branch": branch, "period": period,
                "msl_sha256": digest, "recipe_sha256": record["recipe_sha256"],
                "m2_sha256": pins["M2/patch.py"], "s5_bits": _requested_bits(x5),
                "lean_code": lean_code, "lean_enabled": record["lean_enabled"],
                "row_mask": rows, "version_tag": record["version_tag"]}

    post.finish = finish
    return post


def checked_split(split, *, a_libs, on_receipt, chain, on, expected_assembly):
    """Bind both final arms to the original request after S4's single finish."""
    r = on_receipt
    if type(r) is not dict or type(r.get("s5")) is not dict:
        raise ValueError("S5: incomplete terminal reader receipt")
    inner = r["s5"]
    branch = r.get("s5_branch")
    exact = {"period": 0, "header_code": 0}
    if (any(type(r.get(k)) is not int or r[k] != value for k, value in exact.items()) or
            type(r.get("lean_code")) is not int or r["lean_code"] not in (0, 1, 2) or
            type(r.get("version_tag")) is not int or r["version_tag"] != 0x0710 + r["lean_code"] or
            type(r.get("assembly")) is not int or not 0 <= r["assembly"] <= 0xff_ffff or
            type(r.get("row_mask")) is not bool or r["row_mask"] != bool(r["assembly"] & (1 << 13)) or
            r.get("issuable") is False or type(branch) is not str or branch not in _PATHS):
        raise ValueError("S5: expected a regular dual-direction assembly")
    if _receipt_branch(r["assembly"], inner.get("s5_bits")) != branch:
        raise ValueError("S5: resolved branch differs from the request")
    if type(expected_assembly) is not int or expected_assembly != r["assembly"]:
        raise ValueError("S5: assembly changed after reader preflight")
    if type(on) is not dict or type(split) is not dict or on.keys() != _SUN_BY_NAME.keys():
        raise ValueError("S5: both final arm dictionaries are required")
    if (type(r.get("lean_enabled")) is not bool or
            (r["lean_code"] and r["lean_enabled"] != (r["lean_code"] == 1))):
        raise ValueError("S5: actual reader disagrees with requested lean selection")
    for key in ("libraries", "a1_sha256", "paths", "s5_branch", "period", "msl_sha256",
                "recipe_sha256", "lean_code", "lean_enabled", "row_mask", "version_tag"):
        if key not in r or type(inner.get(key)) is not type(r[key]) or inner[key] != r[key]:
            raise ValueError("S5: inconsistent final receipt for " + key)
    if (r["a1_sha256"] != _SUN_BY_NAME or type(r["libraries"]) is not dict or
            r["libraries"].keys() != _SUN_BY_NAME.keys() or
            r["paths"] != {n: _PATHS[branch] for n in _SUN_BY_NAME} or
            r.get("depth_sha256") != _DEPTH_SHA or split.keys() != _SUN_BY_NAME.keys()):
        raise ValueError("S5: mismatched originals, paths, depth or split inventory")
    for digest in (r["recipe_sha256"], r["msl_sha256"], *r["libraries"].values()):
        if type(digest) is not str or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("S5: incomplete reader digest")
    root = _source("patch.py").parent.parent
    script = root / "M2" / "patch.py"
    if (getattr(chain, "__name__", None) != "chain" or
            Path(chain.__code__.co_filename).absolute() != script or
            _digest(script) != inner.get("m2_sha256") or
            _digest(root / "M2" / "m2_219.metal") != r.get("glue_sha256") or
            _digest(root / "C02" / "light07.metal") != r.get("c02_header_sha256")):
        raise ValueError("S5: changed M2 chain, glue or C02 header")
    keys = chain.__globals__.get("ASSEMBLY_KEYS")
    request = r.get("request")
    if (type(keys) is not tuple or len(keys) != 24 or len(set(keys)) != 24 or
            type(request) is not dict or request.keys() != set(keys) or
            any(request[key] is not bool(expected_assembly & (1 << i))
                for i, key in enumerate(keys))):
        raise ValueError("S5: pending assembly differs from the 24 requested switches")
    texts = dict(split)
    hashes = {}
    for name, expected in _SUN_BY_NAME.items():
        original = a_libs.get(name)
        if type(original) is not str or sha256(original.encode()).hexdigest() != expected:
            raise ValueError("S5: wrong S07S original for " + name)
        text = texts[name]
        final, accepts = checked_post(text, a_lib=original, s4_msl_sha256=None, s5_branch="split")
        if final != text or not accepts(text):
            raise ValueError("S5: changed S07S output for " + name)
        hashes[name] = sha256(text.encode()).hexdigest()
    chain(dict(texts))
    # Re-read the pending dictionaries after the final external callback.
    # No second S4 finish and no regeneration from a derived branch.
    if split != texts or on.keys() != _SUN_BY_NAME.keys():
        raise ValueError("S5: changed terminal library set")
    for name, text in on.items():
        if type(text) is not str or sha256(text.encode()).hexdigest() != r["libraries"][name]:
            raise ValueError("S5: changed on library after finish: " + name)
    return hashes


def with_branch(src: str, *, branch="off", outline_fence=False, s5_prune=False,
                live=False, s5_scope=False, lazy=False, s5_compact=False,
                direct_residual=None, defer_nearest=None, narrow_proof=None,
                packed_s5_res=None, site_proof=None, s4_ray_proof=None, s5_ctx=False,
                s4_lazy_head=False, s4_no_tail=False, a_lib=None,
                s4_shared=None, s4_lean_page=None, s4_msl_sha256=None) -> str:
    """One M2 post-transform. Split preserves the original town_sun computation."""
    return with_floor(src, s5_branch=branch, outline_fence=outline_fence, s5_prune=s5_prune,
                      live=live, s5_scope=s5_scope, lazy=lazy, s5_compact=s5_compact,
                      direct_residual=direct_residual, defer_nearest=defer_nearest,
                      narrow_proof=narrow_proof, packed_s5_res=packed_s5_res, site_proof=site_proof,
                      s4_ray_proof=s4_ray_proof, s5_ctx=s5_ctx, a_lib=a_lib,
                      s4_lazy_head=s4_lazy_head, s4_no_tail=s4_no_tail,
                      s4_shared=s4_shared, s4_lean_page=s4_lean_page, s4_msl_sha256=s4_msl_sha256)


def with_floor(src: str, *, enabled: bool = False, outline_fence: bool = False,
               s5_ctx: bool = False, s5_prune: bool = False,
               s5_compact: bool = False, s5_min: bool = False,
               s5_branch: str = "off", live: bool = False, s5_scope: bool = False,
               lazy: bool = False, direct_residual=None, defer_nearest=None,
               narrow_proof=None, packed_s5_res=None, site_proof=None, s4_ray_proof=None,
               s4_lazy_head=False, s4_no_tail=False, a_lib=None, zero_mul_guard=False,
               s4_shared=None, s4_lean_page=None, s4_msl_sha256=None) -> str:
    """Use exactly the same option resolution as M2 preflight."""
    branch = validate_options(enabled=enabled, outline_fence=outline_fence, s5_ctx=s5_ctx,
                              s5_prune=s5_prune, s5_compact=s5_compact, s5_min=s5_min,
                              s5_branch=s5_branch, live=live, s5_scope=s5_scope, lazy=lazy,
                              direct_residual=direct_residual, defer_nearest=defer_nearest,
                              narrow_proof=narrow_proof, packed_s5_res=packed_s5_res, site_proof=site_proof,
                              s4_ray_proof=s4_ray_proof, s4_lazy_head=s4_lazy_head,
                              s4_no_tail=s4_no_tail, zero_mul_guard=zero_mul_guard,
                              s4_shared=s4_shared, s4_lean_page=s4_lean_page)
    live = live or s5_scope
    if branch == "off" and not (s4_lazy_head or s4_no_tail or s4_lean_page is True):
        # Bare A stays byte-identical. A selected reader with S5 off still
        # has a real M2 site: validate its origin, binding and reader first.
        if a_lib is None and s4_msl_sha256 is None and s4_shared is None and s4_lean_page is None:
            return src
        if type(a_lib) is str and a_lib == src and type(src) is str and s4_msl_sha256 is None:
            if sha256(src.encode("utf-8")).hexdigest() not in (_NATIVE | _OTHER):
                raise ValueError("S5: not a frozen unmodified A library")
            return src
    code = _mask(src)
    if branch in ("off", "split") and _SITE in code:
        if s4_lazy_head or s4_no_tail or s4_lean_page is True:
            raise ValueError("S5: a pure M2 split has no S4 header")
        _same_library(src, _variant(code, "split"), a_lib, s4_msl_sha256)
        return src
    original = _variant(code, "on")
    _same_library(src, original, a_lib, s4_msl_sha256)
    shared_depth = _depth_source(src, code)
    # Wiring/recipe conflicts are errors. Missing positive evidence on
    # an otherwise well-formed arm never upgrades an ambiguous site.
    tail = bool(re.search(r"\bs4_tail07\b", code))
    closed = bool(re.search(r"\bf\.nearWord\s*=\s*0u\s*;", code))
    if (tail, closed) != (s4_lazy_head, s4_no_tail):
        raise ValueError("S5: S4 header does not match this recipe")
    shared = "inline int s4_shared_read07(" in code
    if s4_shared is not None and s4_shared != shared:
        raise ValueError("S5: S4 shared flag does not match the reader")
    if (tail or closed) and not shared:
        raise ValueError("S5: alternate S4 headers require shared")
    lean = "inline int s4_lean_page07(" in code
    if (lean and (closed or not shared)) or (s4_lean_page is not None and lean != s4_lean_page):
        raise ValueError("S5: S4 lean page selection does not match the reader")
    forced = any((s4_ray_proof, site_proof, packed_s5_res, narrow_proof,
                  direct_residual, defer_nearest))
    version_gate = _version_gate(code)
    _pin_narrow_site(src, code)
    if branch == "split":
        # M2's on-arm retains the pinned origin and domain gate. Both
        # unresolved (0) and excluded (-1) take this library's A query.
        return _edit(src, code, ((_CALL, "0"),))
    # Structural and same-library failures above are not recoverable. Once
    # A is pinned, a missing *local* producer proof only disables this site.
    try:
        checked = _s4_anchor(code, "inline int sun219_checked_abi(device const uint* dir, "
                             "device const uint* pool, metal::float3 o, metal::float3 ray, "
                             "metal::uint4 frame, uint version) { uint unused = 0u; "
                             "return s4_public07(s4_lookup07(dir, pool, o, ray, frame, unused, version)); }")
        rows = "0x07219002u" in version_gate
        if not _frame_checked(code, checked, closed, rows) or not _ray_checked(code, checked, tail, closed):
            raise ValueError("S5: missing mandatory S4 path or pool proof")
    except ValueError:
        if forced:
            raise
        return _edit(src, code, ((_CALL, "0"),))
    if branch == "off" and not (tail or closed):
        return src
    read = _READ_LAZY if lazy else _READ_MIN_ABI
    # R18: the unscoped near path used to call s5_distance even on -1/0.
    # Generate only the nearest leaf and dispatch at the original site.
    defer = branch == "near" and not live and not s5_compact and defer_nearest is not False
    fragment = _fragment_for(branch, s5_prune, s5_compact, live or defer, lazy)
    direct = live and outline_fence and not s5_compact and direct_residual is not False
    gate = version_gate if branch == "near" or direct else None
    # Resolve the reader exactly once. Only this complete three-word chain
    # can share the C02 site without the legacy live + outline restriction.
    # Retain the ray checks (including dot) before the sole allMin load.
    tag_request = True if site_proof or s4_ray_proof else packed_s5_res
    tagged = share_site = False
    ray_checked = False
    if branch == "near":
        try:
            _binding(code, True)
            tagged = s5_compact and lazy and _tag_reader(code, tag_request)
            if s5_compact and lazy and tag_request is not False and not tagged:
                raise ValueError("S5: missing tagged producer on this arm")
            share_site = tagged and site_proof is not False and narrow_proof is not False
            fragment, ray_checked = _shared_guards(code, fragment, lazy, defer or share_site,
                                                   share_site and s4_ray_proof is not False)
        except ValueError:
            if forced:
                raise
            fragment = None
        if fragment is None:
            if forced:
                raise ValueError("S5: required near producer is not certified")
            # No inferred authority from a local direction check. Keep the
            # original C02 site and its CityHit and fade, without any read.
            return _edit(src, code, ((_CALL, "0"),))
        if s4_ray_proof and not ray_checked:
            raise ValueError("S5: missing mandatory S4 ray checks")
        if shared_depth:
            fragment = _depth_adapter(fragment)
        if lazy and not share_site:
            # Preserve the compatibility signature and use its existing
            # sameField value once, before either type of S4 lookup.
            field = "        if (!sameField) return 0;\n"
            start = "        S07NearMin evidence;\n"
            fragment = _edit(fragment, _mask(fragment), ((field, ""), (start, field + start)))
    if not lazy:
        # Both visibility-only and non-lazy near paths must reject a
        # different blocks field before even an early S4 lit/dark verdict.
        pre = "if (day != (as_type<uint>(sunw) > 0x3f000000u)) return 0;\n    "
        src = _edit(src, code, ((_READ_ABI, pre + _READ_ABI),))
        if branch == "off":
            return src
        code = _mask(src)
    if live or s5_compact or defer:
        return _scoped(src, code, original, branch, fragment, outline_fence, read,
                       s5_compact, live, gate if direct or defer or share_site else None,
                       narrow_proof, tagged, share_site, ray_checked)
    # Apply attributes at the original splice. Never rediscover a transformed
    # call or rename M2's seven-argument function in the post callback.
    if outline_fence and branch == "near":
        fragment = _edit(fragment, _mask(fragment), [("inline float s5_distance(", _RT)])
    edits = [(_LOOKUP, fragment + "\n" + (_CERT if outline_fence else _LOOKUP))]
    if branch == "near":
        edits.extend(((_READ_ABI, read), (_ORIGINAL, _DISTANCE)))
    else:
        edits.append((_ORIGINAL, _FULL_CALL))
    return _edit(src, code, edits)
