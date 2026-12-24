"""R30 S4. Close both M2 arms against one original request before writing."""
from hashlib import sha256
from inspect import signature
from pathlib import Path
import json
import os
import re


_DIGESTS = {
    "lookup07.metal": "196466fda20521ab069329aa94a0e46d6639ee7aeec9199386d99a2c7198c244",
    "tiered07.metal": "5e1d7a54028668b87b9f2ccb2191d26ffb95109d10a0538191e9dffa3533d3a2",
    "order07.metal": "8a4aca42c0af57834cdc24a434f4d01ded130e900d2f5f1b038584a439051a1d",
    "shared07.metal": "083b3b8396ef64c11d732609ae33bb13a18bd4fdef0b2151d7756abd4b7b791f",
    "period07.metal": "217c4f80fedd46db4e88b9d3732ec6bdaea3b58677ff9634ecfbc849dc5fc510",
    "rows07.metal": "556308acf46d56fe31bc63baf31a6721a3af2572bc44e05a6d6f22a7e611ff3b",
    "coalesce07.metal": "2d3d25d37fad9b86751df6142876330685fabf82b0bab70ce56d16f2d38a2c03",
}
PAYLOADS = tuple(_DIGESTS)
_DEPTH_SHA = "68eb0d6727a8626b1f541ac3902062886a1c4a797c43a6efd3b0e6598d720522"

# Indexed by header_code, then the *requested* lean_code. These are the
# high 16 bits only. An impossible no-tail + forced AUX has no encoding.
_VERSIONS = ((0x0710, 0x0711, 0x0712),
             (0x0714, 0x0715, 0x0716),
             (0x0718, None, 0x071A))
_NEAR, _EMPTY, _COVER, _SUPER, _SOLO, _ROWS = 1, 2, 4, 8, 32, 64

# M2.LIBS selects "both" for exactly these three originals. The library
# label never selects a ray direction. The four remaining files stay A.
_SUN = {
    "hardware": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
}


def _read(name):
    script = Path(__file__).absolute()
    if (script.name != "patch.py" or script.parent.name != "S4" or name not in _DIGESTS or
            any(p.is_symlink() for p in reversed(script.parents)) or script.is_symlink() or
            not script.is_file() or script.lstat().st_nlink != 1 or script.resolve(strict=True) != script):
        raise ValueError("S4 requires one local snapshot")
    path = script.with_name(name)
    if path.is_symlink() or not path.is_file() or path.lstat().st_nlink != 1 or path.resolve(strict=True) != path:
        raise ValueError(f"S4 refuses linked or nonregular sources: {name}")
    data = path.read_bytes()
    if sha256(data).hexdigest() != _DIGESTS[name]:
        raise ValueError(f"S4 payload drift: {name}")
    return data.decode("utf-8")


def source_fingerprints():
    """The generator and all seven pinned inputs, including dormant alternatives."""
    result = {"patch.py": _digest(Path(__file__).absolute())}
    for name in PAYLOADS:
        _read(name)
        result[name] = _DIGESTS[name]
    return result


def _depth_source():
    """Use the checked MSL from this snapshot's P1, never a staged clone."""
    path = Path(__file__).absolute().parent.parent / "P1" / "layout219.metal"
    digest = _digest(path)
    data = path.read_bytes()
    begin, end = "// P1_DEPTH_READ07 BEGIN\n", "// P1_DEPTH_READ07 END\n"
    text = data.decode("utf-8")
    if (sha256(data).hexdigest() != digest or text.count(begin) != 1 or text.count(end) != 1 or
            text.count("inline bool p1_depth_read07(") != 1):
        raise ValueError("S4 requires one stable P1 depth source")
    source = text[text.index(begin):text.index(end) + len(end)]
    if sha256(source.encode()).hexdigest() != _DEPTH_SHA:
        raise ValueError("S4 unrecognized P1 depth predicate")
    return source, {path.name: digest}


def depth_fingerprints():
    return _depth_source()[1]


def _group_reads(src, fine_rounds, wave):
    group = _read("coalesce07.metal")
    begin, end = "// S4_READ_BEGIN", "// S4_READ_END"
    split = "// S4_UNIFORM_WORDS"
    rounds = "2u /* S4_FINE_ROUNDS */"
    for text, anchors in ((src, (begin, end)), (group, (split, rounds))):
        for anchor in anchors:
            if text.count(anchor) != 1:
                raise ValueError(f"S4 coalescing anchor drift: {anchor}")
    left = src.index(begin)
    right = src.index(end, left) + len(end)
    elected, uniform = group.replace(rounds, f"{fine_rounds}u").split(split)
    reads = uniform if wave else elected
    return src[:left] + reads.strip() + src[right:]


def _one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"S4 source anchor drift: {old!r}")
    return src.replace(old, new)


def _group_page(src):
    """Group raw words only, preserving the scalar reader's validity gate."""
    src = _one(src, "    if (pool[base] != code || pool[base + 1u] != ci) return 0u;",
               """    const metal::uint4 page = s4_record07(pool, base);
    if (page.x != code || page.y != ci) return 0u;""")
    src = _one(src, "pool[base + 2u] & pool[base + 3u]", "page.z & page.w")
    return _one(src, "pool[base + 2u + (k >> 5u)]", "page[2u + (k >> 5u)]")


def _tiered(src, order, shared_reader=None):
    """Keep the common proof rules, projection and public ABI exactly once."""
    alt = _read("order07.metal" if order else "tiered07.metal")
    anchors = ("BASE_READERS", "SHARED_AUX", "SCALAR_AUX", "SLOT", "BASE_COARSE",
               "SHARED_PROJECTION", "BASE_EVAL", "SHARED_ABI", "PUBLIC_ABI")
    offsets = []
    for key in anchors:
        marker = "// S4_" + key + "\n"
        if src.count(marker) != 1:
            raise ValueError(f"S4 tiered anchor drift: {key}")
        offsets.append(src.index(marker))
    if offsets != sorted(offsets):
        raise ValueError("S4 tiered section order changed")
    readers, aux, scalar, slot, coarse, projection, evaluator, abi, public = offsets
    if shared_reader is not None:
        # Select the ordered predicates only. Never construct a second
        # lookup or a second evaluator and remove it by signature later.
        marker = "// S4_ORDER_EVAL\n"
        if not order or alt.count(marker) != 1:
            raise ValueError("S4 missing ordered predicate boundary")
        alt = alt.partition(marker)[0] + shared_reader
        abi = public
    # One numeric predicate for all AUX readers, including selected halves.
    return (src[:readers] + src[aux:coarse] + src[projection:evaluator]
            + alt.rstrip() + "\n\n" + src[abi:])


def _periods(reader, day_empty, dusk_range, lean_page):
    """Select matching coarse and fine gates for each enabled period."""
    if not (day_empty or dusk_range):
        return reader
    # Specialize the two existing call sites. No new runtime selector,
    # second cell read, or change to the unselected period's floor gate.
    if day_empty:
        reader = _one(reader, "false /* S4_DAY_UPPER */", "true")
    if dusk_range:
        reader = _one(reader, "false /* S4_DUSK_UPPER */", "true")
    # Keep binding, projection, checked light mode and SUPER above both
    # arms. Only the coarse record and optional fine-first route differ.
    begin = "        // S4_PERIOD_BEGIN"
    end = "        // S4_PERIOD_END"
    if reader.count(begin) != 1 or reader.count(end) != 1 or reader.index(begin) >= reader.index(end):
        raise ValueError("S4 period reader boundaries changed")
    reference = reader[reader.index(begin):reader.index(end)]
    selected = """        const int entry = s4_period_entry07(dir + 32u + 4u * q.ci, q);
        if (entry != 4) return entry;
        const int coarseResult = s4_period_coarse07(dir, head, day,
                                                      version == 0x07219002u, wantFloor, q, page);
        if (coarseResult != 4) return coarseResult;
"""
    period, lean = _read("period07.metal").split("\n// S4_LEAN_PAGE\n")
    if lean_page:
        period += "\n" + lean
        selected += """        if (q.complete && page != 0u &&
            q.nearBase == 0u && head.columns.x != 0u) {
            return s4_lean_page07(dir, pool, head.columns.x, page, q, day);
        }
"""
    if not (day_empty and dusk_range):
        condition = "day" if day_empty else "!day"
        selected = (f"        if ({condition}) {{\n" + selected + "        } else {\n"
                    + reference + "        }\n")
    return period + "\n" + _one(reader, reference, selected + "\n")


def _shared(src, mono_period, day_empty, dusk_range, lean_page):
    """Reuse the ordered predicates, replace the entire evaluator and lookup."""
    reader = _periods(_read("shared07.metal"), day_empty, dusk_range, lean_page)
    if mono_period:
        # Specialize after the common loads. Both arms receive a checked address.
        reader = _one(reader, "inline int s4_shared_tail07(",
                      "template<bool day>\ninline int s4_shared_tail07(")
        reader = _one(reader, "thread float& hi, bool day) {", "thread float& hi) {")
        reader = _one(reader, "return s4_shared_tail07(pool, addr, f, hi, day);",
                      "if (day) return s4_shared_tail07<true>(pool, addr, f, hi);\n"
                      "    return s4_shared_tail07<false>(pool, addr, f, hi);")
    return _tiered(src, True, shared_reader=reader)


def _section(src, name, indent):
    begin = indent + "// S4_" + name + "_BEGIN\n"
    end = indent + "// S4_" + name + "_END\n"
    if src.count(begin) != 1 or src.count(end) != 1 or src.index(begin) >= src.index(end):
        raise ValueError(f"S4 header section drift: {name}")
    return src[src.index(begin):src.index(end) + len(end)]


def _no_tail(src):
    """A closed layout, with no deferred header or floor producer."""
    for name in ("SUPER", "AUX"):
        src = _one(src, _section(src, name, "        "), "")
    # The period-specific reader already declines a terminal Upper on hi.
    # Give the remaining ordered arm that same exit only in a closed layout.
    # A missing code can never prove light. For a positive result we still
    # require the original page/row gate and both Upper metadata words.
    if "s4_order_coarse07(dir," in src:
        anchor = """    q.code = seal >> 2u;
    uint rows;
    if (!s4_page07(e[2], q.code, q.state, q.pageCap, rowsABI, page, rows)) return -1;"""
        src = _one(src, anchor, """    q.code = seal >> 2u;
    uint rows;
    if (q.state == 2u && q.code == 0u) {
        const uint h = e[0];
        if (!s4_depth07(h)) return -1;
        if (as_type<float>(h) >= q.z + 0.49f) return 0;
        if (!s4_page07(e[2], q.code, q.state, q.pageCap, rowsABI, page, rows)) return -1;
        return s4_upper07(h, e[1], rows, page != 0u, q);
    }
    if (!s4_page07(e[2], q.code, q.state, q.pageCap, rowsABI, page, rows)) return -1;""")
    src = _one(src, "    q.nearBase = head.grid.w;", "    q.nearBase = 0u;")
    src = _one(src, "        f.nearWord = q.complete && q.nearBase >= 36u ? q.nearBase + q.ci : 0u;",
               "        f.nearWord = 0u;")
    src = _one(src, "    const bool keep = f.nearWord != 0u;", "    const bool keep = false;")
    # The no-tail S5 dispatcher admits no export, even on a private verdict.
    src = _one(src, """    if (verdict != 5) return verdict;
    s4_export07(ctx, f, hi);
    return 0;""", "    return s4_public07(verdict);")
    reduced = """    if (dir[28] != 0u) return false;
    if ((dir[26] | dir[27] | dir[29] | dir[30]) != 0u) return false;
    const uint nearBase = 0u, auxBase = 0u, superBase = 0u, rawMode = 0u;
"""
    return _one(src, _section(src, "TAIL", "    "), reduced)


def _lazy_head(src):
    """Defer the entire original tail, never the zero-column replacement."""
    tail = _section(src, "TAIL", "    ")
    # Move exactly the same predicate, including the raw mode and all
    # empty-tail checks. No second DIR read for count, logical, cw or ch.
    src = _one(src, tail, "")
    commit = """    head.grid = metal::uint4(cw, cap, flags, nearBase);
    head.columns = metal::uint4(auxBase, superBase, rawMode & 4u, expected);
    return true;
}"""
    partial = """    // Until s4_tail07 succeeds these are local shape values, not addresses.
    head.grid = metal::uint4(cw, cap, flags, ch);
    head.columns = metal::uint4(logical, count, 0u, expected);
    return true;
}

inline bool s4_tail07(device const uint* dir, metal::uint4 frame, thread S4Head07& head) {
    const uint cw = head.grid.x, cap = head.grid.y, flags = head.grid.z;
    const uint expected = head.columns.w;
    const uint ch = head.grid.w;
    const uint logical = head.columns.x, count = head.columns.y;
"""
    src = _one(src, commit, partial + tail + commit)
    checked = "    if (!s4_depth07(as_type<uint>(z))) return -1;\n    return 4;"
    return _one(src, checked, """    if (!s4_depth07(as_type<uint>(z))) return -1;
    if (!s4_tail07(dir, frame, head)) return -1;
    return 4;""")


def _linked(fragment, shared, periods, lazy_head=False, no_tail=False):
    """Fail closed at the S4 splice, before writing any owner output.

    Pinned S4 source has inline definitions and no prototypes. Require a
    preceding definition for each local call, including mono specializations.
    Only the three known evidence types may supply overloads.
    """
    code = re.sub(r"//[^\n]*|/\*.*?\*/", "", fragment, flags=re.S)
    if re.search(r"\b(?:scene_ray|town_sun|city_query|m2_lookup07|M2Control07|"
                 r"dir07|pool07|k07|l07_\w+|s5_\w+)\b|\[\[buffer\(", code):
        raise ValueError("S4 owns no caller, binding, or foreign lookup")
    names = r"(?:s4_\w+|sun219\w*)"
    decl = re.compile(r"^inline\s+[\w:]+\s+(" + names + r")\(([^();{}]*)\)\s*\{", re.M)
    overloads = {"s4_candidate07", "s4_coarse_only07", "s4_order_near07", "s4_export07"}
    first, signatures = {}, set()
    for match in decl.finditer(code):
        name, args = match.groups()
        kind = None
        if name in overloads:
            arg = re.match(r"thread (uint|S07NearCtx|S07NearMin)&", args)
            if not arg:
                raise ValueError(f"S4 unknown evidence signature: {name}")
            kind = arg[1]
        if (name, kind) in signatures:
            raise ValueError(f"S4 duplicate definition: {name}")
        signatures.add((name, kind))
        first.setdefault(name, match.start(1))
    for use in re.finditer(r"\b(" + names + r")\s*(?:<(?:day|true|false)>)?\(", code):
        if use[1] not in first or first[use[1]] > use.start(1):
            raise ValueError(f"S4 missing or late definition: {use[1]}")
    for name in overloads.intersection(first):
        if any((name, kind) not in signatures for kind in ("uint", "S07NearCtx", "S07NearMin")):
            raise ValueError(f"S4 incomplete overload set: {name}")
    required = ("s4_binding07", "s4_decode07", "s4_project07", "s4_prepare07", "s4_page07", "s4_empty_record07",
                "s4_aux_open07", "s4_claim_pair07", "s4_confirm07",
                "s4_upper07", "s4_row_empty07", "s4_slot07", "s4_slot_address07",
                "s4_write_min07", "s4_finish_min07", "s4_coarse_only07",
                "s4_lookup07", "sun219_checked", "sun219", "sun219_checked_abi",
                "sun219_residual_min_abi", "sun219_residual_tag_abi")
    if (any(n not in first for n in required) or
            ("s4_shared_read07" in first) != shared or ("s4_eval07" in first) == shared or
            ("s4_period_coarse07" in first) != periods):
        raise ValueError("S4 selected reader or public ABI missing")
    # One definition and one call per link, also on asymmetric lean builds.
    for name in ("s4_binding07", "s4_decode07", "s4_project07", "s4_prepare07"):
        if len(re.findall(rf"\b{name}\s*\(", code)) != 2:
            raise ValueError(f"S4 expected a single checked query path through {name}")
    if ("s4_tail07" in first) != lazy_head:
        raise ValueError("S4 generated a different header mode")
    if lazy_head:
        project = code[first["s4_project07"]:first["s4_prepare07"]].partition("\n}")[0]
        exit_gate = ("if (!s4_depth07(as_type<uint>(z))) return -1; "
                     "if (!s4_tail07(dir, frame, head)) return -1; return 4;")
        if (not shared or no_tail or code.count("s4_tail07(") != 2 or
                project.count("return 4;") != 1 or
                not " ".join(project.split()).endswith(exit_gate)):
            raise ValueError("S4 deferred header must dominate projection success")
    if no_tail:
        # Definitions stay visible for the common ABI. No calls may remain.
        if (not shared or "s4_export07" not in first or "s4_lean_page07" in first or
                any(code.count(name + "(") != 1 for name in
                    ("s4_order_super07", "s4_aux_open07", "s4_order_aux07")) or
                code.count("const bool keep = false;") != 1 or
                "s4_export07(ctx," in code or code.count("return s4_public07(verdict);") != 1 or
                code.count("f.nearWord = 0u;") != 1 or
                "q.nearBase + q.ci" in code[first["s4_shared_read07"]:first["s4_export07"]] or
                code.count("if (dir[28] != 0u) return false;") != 1 or
                code.count("if ((dir[26] | dir[27] | dir[29] | dir[30]) != 0u) return false;") != 1):
            raise ValueError("S4 no_tail cannot name optional columns or export a floor")
    records = re.findall(r"^struct\s+(\w+)\s*\{", code, re.M)
    if len(records) != len(set(records)):
        raise ValueError("S4 duplicate record")
    args = ("device const uint* dir, device const uint* pool, metal::float3 o, "
            "metal::float3 ray, metal::uint4 frame, uint version")
    cursor = 0
    for anchor in ("struct S07NearMin { uint address; float ceiling, z; };",
                   "inline void s4_coarse_only07(thread S07NearMin&, S4Work07, float) {}",
                   "inline int sun219_checked_abi(" + args + ") {",
                   "inline int sun219_residual_min_abi(" + args + ", thread S07NearMin& outMin) {",
                   "struct S07Hit07 { uint tagAddr; float ceiling, z; };",
                   "inline S07Hit07 sun219_residual_tag_abi(" + args + ") {"):
        pattern = re.escape(anchor).replace(r"\ ", r"\s+")
        hits = list(re.finditer(pattern, code))
        if len(hits) != 1 or hits[0].start() < cursor:
            raise ValueError(f"S4/S5 anchor drift: {anchor}")
        cursor = hits[0].end()
    return fragment


def _entries(src, row_mask, shared, periods, lazy_head=False, no_tail=False):
    """Every build exports the same three versioned calls. The switch permits
    COL_ROWS; it neither changes the control argument nor selects tiered."""
    if row_mask:
        src = _one(src, "const bool allowRows = false; // S4_ABI_ROWS",
                   "const bool allowRows = true; // S4_ABI_ROWS")
    depth, _ = _depth_source()
    return _linked(depth + src.rstrip() + "\n\n" + _read("rows07.metal"), shared, periods,
                   lazy_head, no_tail)


def _mono(src, coalesce, tiered, order):
    """Specialize only the checked S4 fragment, never the frozen A1 library.

    Keep one projection and one public entry. Dispatch on the validated
    ray to preserve the same source across the three period libraries.
    """
    src = _one(src, "    return s4_eval07(dir, pool, head, coarse, q, ctx, day);",
               """    if (day) return s4_eval07<true>(dir, pool, head, coarse, q, ctx);
    return s4_eval07<false>(dir, pool, head, coarse, q, ctx);""")
    # All period-dependent functions have the same final argument. Restrict
    # substitutions to our pinned definitions and exact call multiplicities.
    calls = {"s4_eval07": 0, "s4_pair07": 2, "s4_summary07": 1}
    if order:
        # The two cell readers pass literal periods to s4_finish_cell07.
        calls = {"s4_eval07": 0, "s4_order_super07": 1, "s4_summary07": 1, "s4_order_aux07": 1}
    elif tiered:
        calls.update(s4_tier_super07=1, s4_order_aux07=1, s4_tier_fine07=1)
    else:
        calls.update(s4_coarse07=1, s4_fine07=1, s4_super07=1, s4_cell07=1,
                     s4_load2_07=2 if coalesce else 1)
    for name, expected in calls.items():
        declaration = rf"^(inline (?:int|metal::uint2) {name}\([^;{{}}]*?), bool day\) \{{"
        if name in ("s4_eval07", "s4_fine07", "s4_tier_fine07"):
            declaration = r"^template<typename Evidence>\n" + declaration[1:]
            replacement = r"template<bool day, typename Evidence>\n\1) {"
        else:
            replacement = r"template<bool day>\n\1) {"
        src, defs = re.subn(declaration, replacement, src, flags=re.M)
        call = rf"\b{name}\(([^;{{}}]*?), day\)"
        src, uses = re.subn(call, rf"{name}<day>(\1)", src)
        if defs != 1 or uses != expected:
            raise ValueError(f"S4 period specialization drift in {name}")
    return src


def _header_options(shared, lean_page, lazy_head, no_tail):
    if any(type(k) is not bool for k in (shared, lazy_head, no_tail)):
        raise ValueError("S4 requires boolean header switches")
    if lazy_head and no_tail:
        raise ValueError("S4 lazy_head and no_tail are mutually exclusive")
    if (lazy_head or no_tail) and not shared:
        raise ValueError("S4 header alternatives require shared=True")
    if no_tail and lean_page is True:
        raise ValueError("S4 explicit fine-first AUX requires a tail-capable reader")


def validate_options(*, tiered=False, mono_period=False, coalesce=False, wave=False, fine_rounds=2,
                     row_mask=False, order=False, shared=False, day_empty=False, dusk_range=False,
                     lean_page=None, lazy_head=False, no_tail=False) -> None:
    """Keep auto, lean and ordinary distinct within each header family."""
    _header_options(shared, lean_page, lazy_head, no_tail)
    if any(type(k) is not bool for k in (tiered, mono_period, coalesce, wave, row_mask, order,
                                         day_empty, dusk_range)):
        raise ValueError("S4 requires boolean switches")
    if (day_empty or dusk_range) and not shared:
        raise ValueError("S4 day_empty and dusk_range require explicit shared=True")
    if sum((shared, order, tiered, coalesce, wave)) > 1:
        raise ValueError("S4 select only one reader")
    if row_mask and (coalesce or wave):
        raise ValueError("S4 SIMD drafts require the base layout")
    if type(fine_rounds) is not int or fine_rounds not in (2, 4):
        raise ValueError("S4 fine_rounds must be 2 or 4")
    if lean_page is not None and type(lean_page) is not bool:
        raise ValueError("S4 lean_page must be None or boolean")
    if lean_page is True and not (mono_period and (day_empty or dusk_range)):
        raise ValueError("S4 lean_page requires mono_period and a shared period")
    # M2 calls this hook before the first owner writes. Its file list
    # alone cannot distinguish mixed revisions of the seven fragments.
    try:
        depth_fingerprints()
        for name in _DIGESTS:
            _read(name)
    except OSError as exc:
        raise ValueError("S4 incomplete source snapshot") from exc


def msl(*, tiered=False, mono_period=False, coalesce=False, wave=False, fine_rounds=2,
        row_mask=False, order=False, shared=False, day_empty=False, dusk_range=False,
        lean_page=None, lazy_head=False, no_tail=False) -> str:
    validate_options(tiered=tiered, mono_period=mono_period, coalesce=coalesce, wave=wave,
                     fine_rounds=fine_rounds, row_mask=row_mask, order=order, shared=shared,
                     day_empty=day_empty, dusk_range=dusk_range, lean_page=lean_page,
                     lazy_head=lazy_head, no_tail=no_tail)
    src = _read("lookup07.metal")
    if shared:
        lean = not no_tail and mono_period and (day_empty or dusk_range) and lean_page is not False
        src = _shared(src, mono_period, day_empty, dusk_range, lean)
        if lazy_head:
            src = _lazy_head(src)
        elif no_tail:
            src = _no_tail(src)
    elif tiered or order:
        src = _tiered(src, order)
    else:
        begin, end = "// S4_SCALAR_AUX\n", "// S4_SLOT\n"
        if src.count(begin) != 1 or src.count(end) != 1 or src.index(begin) >= src.index(end):
            raise ValueError("S4 scalar AUX boundary drift")
        src = src[:src.index(begin)] + src[src.index(end):]
        if coalesce or wave:
            src = _group_page(src)
            src = _group_reads(src, fine_rounds, wave)
    if mono_period and not shared:
        src = _mono(src, coalesce, tiered, order)
    return _entries(src, row_mask, shared, day_empty or dusk_range, lazy_head, no_tail)


def _reader_selection(fragment, options, lean):
    """Check the emitted calls, not just the presence of dormant helpers."""
    # The false arms carry an inline comment before the comma.
    plain = re.sub(r"//[^\n]*|/\*.*?\*/", " ", fragment, flags=re.S)
    code = " ".join(plain.split()).replace(" ,", ",")
    rows = "true" if options["row_mask"] else "false"
    if code.count(f"const bool allowRows = {rows};") != 1:
        raise ValueError("S4 reader and row request disagree")
    if not options["shared"]:
        return
    day, dusk = options["day_empty"], options["dusk_range"]
    entry = "const int entry = s4_period_entry07("
    if (code.count(entry) != int(day or dusk) or
            code.count("if (day) { " + entry) != int(day and not dusk) or
            code.count("if (!day) { " + entry) != int(dusk and not day) or
            code.count("return s4_lean_page07(") != int(lean)):
        raise ValueError("S4 selected a different coarse or fine route")
    for side, enabled in (("day", day), ("dusk", dusk)):
        flag = "true" if enabled else "false"
        call = f"return s4_{side}_cell07(pool + addr, f.span, f.z, f.lower, keep, {flag}, hi);"
        if code.count(call) != 1:
            raise ValueError(f"S4 wrong fine reader for {side}")


def _render(opts, *, period=0):
    """Hash the very fragment returned for writing, with explicit defaults."""
    if type(period) is not int or period not in (0, 1, 2):
        raise ValueError("S4 unknown reader direction")
    bound = signature(msl).bind(**opts)
    bound.apply_defaults()
    selected = dict(bound.arguments)
    fragment = msl(**selected)
    if period:
        # Source-only, one selection for the entire M2.chain. The ray and
        # projection have passed S4; this exit precedes SUPER and evidence.
        if selected != _period_options():
            raise ValueError("S4 period trial requires the exact shared recipe")
        anchor = "        day = head.columns.w == 1u;\n"
        guard = _PERIOD_GUARD[period]
        fragment = _one(fragment, anchor, anchor + "        " + guard + "\n")
    # M2.snippet appends exactly one LF before its glue. S5 checks that
    # byte range and the landed file against this same digest.
    if fragment != fragment.rstrip("\n") + "\n":
        raise ValueError("S4 reader would change at the M2 splice")
    header = 1 if selected["lazy_head"] else 2 if selected["no_tail"] else 0
    lean = selected["lean_page"]
    lean_code = 0 if lean is None else 1 if lean else 2
    tag = _VERSIONS[header][lean_code]
    enabled = "inline int s4_lean_page07(" in fragment
    eligible = (header != 2 and selected["shared"] and selected["mono_period"] and
                (selected["day_empty"] or selected["dusk_range"]))
    if tag is None or enabled != (eligible and lean is not False):
        raise ValueError("S4 emitted reader disagrees with its recipe")
    if not header:
        _reader_selection(fragment, selected, enabled)
    record = {
        "schema": "S4-R30",
        "p1_depth": depth_fingerprints(),
        "depth_sha256": _DEPTH_SHA,
        "header_mode": ("regular", "lazy_head", "no_tail")[header],
        "header_code": header,
        "lean_code": lean_code,
        "lean_enabled": enabled,
        "version_tag": tag,
        "options": selected,
        "sources": source_fingerprints(),
        "msl_sha256": sha256(fragment.encode("utf-8")).hexdigest(),
    }
    if period:
        record.update(period=period, issuable=False)
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    record["recipe_sha256"] = sha256(canonical).hexdigest()
    return fragment, record


_PERIOD_GUARD = {1: "if (!day) return 0;", 2: "if (day) return 0;"}


def _period_options():
    args = signature(msl).bind(shared=True, mono_period=True, day_empty=True, dusk_range=True)
    args.apply_defaults()
    return dict(args.arguments)


def _period_reader(period, options):
    if type(period) is not int or period not in (1, 2):
        raise ValueError("S4 period candidate requires day or dusk")
    return _render(options, period=period)


def period_manifest(*, period, **opts):
    """The version_tag describes the parent ABI only. No S6 ticket."""
    return _period_reader(period, opts or _period_options())[1]


def reader_manifest(*, lazy_head=False, no_tail=False, **opts):
    """M2 discovers both header keywords by name, even for a false value."""
    return _render(dict(opts, lazy_head=lazy_head, no_tail=no_tail))[1]


def host_manifest(*, s5_branch, columns=None, lazy_head=False, no_tail=False, **opts):
    """Use the resolved S5 branch, including implicit floor and isolation.

    None means assembly preflight only. A real attempt must check its own
    P1 columns again with S6, even if the reader supports both layouts.
    The S5 branch and columns have separate fields in the host key.
    """
    if type(s5_branch) is not str or s5_branch not in ("off", "split", "full", "near"):
        raise ValueError("S4 requires the resolved S5 branch")
    if columns is not None:
        allowed = _NEAR | _EMPTY | _COVER | _SUPER | _SOLO | _ROWS
        if type(columns) is not int or columns < 0 or columns & ~allowed:
            raise ValueError("S4 unknown P1 column mask")
        aux = columns & (_EMPTY | _COVER)
        if aux == (_EMPTY | _COVER) or (columns & _SOLO and not aux):
            raise ValueError("S4 inconsistent P1 AUX selection")
    record = reader_manifest(lazy_head=lazy_head, no_tail=no_tail, **opts)
    if lazy_head and s5_branch == "split":
        raise ValueError("S4 lazy_head conflicts with M2's split selection")
    if record["header_mode"] == "no_tail":
        if s5_branch == "near" or columns not in (None, 0, _ROWS):
            raise ValueError("S4 no_tail cannot carry optional columns or near evidence")
    if columns is not None and columns & _ROWS and not record["options"]["row_mask"]:
        raise ValueError("S4 basic reader cannot consume row ABI")
    return record


def _post_output(text, digest, header, branch, split_site, call):
    """S5 checks the incoming glue. Its site edits must preserve the reader."""
    footer, glue = "// ---- end light07 v9 ----\n", "// 07/M2 "
    town = "float town_sun(\n"
    if type(text) is not str or any(text.count(k) != 1 for k in (footer, glue, town)):
        raise ValueError("S4 expected one embedded on-arm reader")
    start = text.index(footer) + len(footer)
    stop = text.index(glue)
    if (not start < stop < text.index(town) or not text.endswith(header, 0, start) or
            sha256(text[start:stop].encode()).hexdigest() != digest):
        raise ValueError("S4 embedded reader differs from the selected source")
    near = int(branch == "near")
    if (text.count("inline bool p1_depth_read07(") != 1 or
            text.count("inline bool s4_depth07(") != 1 or
            text.count("inline bool s5_depth07(") != near or
            text.count("inline bool s5_depth07(uint bits) { return p1_depth_read07(bits); }") != near):
        raise ValueError("S4 requires a single P1 depth predicate for all active readers")
    # S5's local proof failure can legitimately leave the entire site on A.
    # Only the explicit split recipe may sign that text as its intended path.
    sun = text[text.index(town):]
    if branch == "split":
        if call in text or sun.count(split_site) != 1:
            raise ValueError("S4 split must preserve the original query at the C02 site")
        return "original"
    if sun.count(call) != 1 or text.count(call) != 1:
        raise ValueError("S4 active reader lost its lookup; select split or A")
    return "near" if near else "visibility"


_REQUEST_KEYS = (
    "floor", "outline_fence", "s5_ctx", "s4_wave", "s4_coalesce", "mono_period",
    "zero_mul_guard", "s4_tiered", "s5_prune", "s2_local_dusk", "s3_score_cap",
    "s5_compact", "s2_page_dusk", "s4_row_mask", "s5_split", "s5_near", "s5_full",
    "s4_order", "s5_live", "s2_strip_reuse", "s4_shared", "s5_lazy", "s4_day_empty",
    "s4_dusk_range",
)
_READER = {3: "wave", 4: "coalesce", 5: "mono_period", 7: "tiered", 13: "row_mask",
           17: "order", 20: "shared", 22: "day_empty", 23: "dusk_range"}
_CONSUMER = {0: "enabled", 1: "outline_fence", 2: "s5_ctx", 6: "zero_mul_guard",
             8: "s5_prune", 11: "s5_compact", 18: "live", 21: "lazy"}
_BRANCH = {14: "split", 15: "near", 16: "full"}


def _assembly_selection(bits, x4, x5):
    """Compare M2's requested fields, including raw off + floor versus near."""
    if type(bits) is not int or not 0 <= bits <= 0xff_ffff:
        raise ValueError("S4 requires the complete 24-bit M2 assembly")
    raw = x5.get("s5_branch", "off")
    selected = {i: x4[name] for i, name in _READER.items()}
    selected.update({i: x5.get(name, False) for i, name in _CONSUMER.items()})
    selected.update({i: raw == name for i, name in _BRANCH.items()})
    request = {name: bool(bits & (1 << i)) for i, name in enumerate(_REQUEST_KEYS)}
    if any(bool(bits & (1 << i)) is not choice for i, choice in selected.items()):
        raise ValueError("S4 assembly differs from the reader or its S5 consumer")
    # S2 and S3 own bits 9, 10, 12 and 19. Unencoded source-only experiments
    # cannot share the M2 runtime key with this assembly.
    if x4["fine_rounds"] != 2 or x5.get("s5_min") or x5.get("s5_scope") or any(
            x5.get(n) is not None for n in ("direct_residual", "defer_nearest", "narrow_proof",
                                            "packed_s5_res", "site_proof", "s4_ray_proof")):
        raise ValueError("S4 unversioned experimental option in M2 callback")
    # A floor alias and an explicit near can generate identical MSL. Keep
    # the caller's original bits in both receipts even in that case.
    s5_bits = sum(1 << i for i, choice in selected.items() if i not in _READER and choice)
    return request, s5_bits


def reader_post(*, manifest, expected_version, expected_assembly, s5, s5_options, s4, c02,
                manifest_sources):
    """One M2 variants callback. S5 alone rewrites the site and proves POOL."""
    return _reader_batch(manifest, expected_version, expected_assembly, s5, s5_options,
                         s4, c02, manifest_sources, 0)


def _raw_request(keys, lean_page):
    if (type(keys) is not dict or keys.keys() != set(_REQUEST_KEYS) or
            any(type(v) is not bool for v in keys.values()) or
            (lean_page is not None and type(lean_page) is not bool)):
        raise ValueError("S4 requires M2's exact 24 booleans and raw lean choice")
    return {name: keys[name] for name in _REQUEST_KEYS}


def terminal_post(*, keys, lean_page, s4, s5, c02, manifest_sources):
    """M2 owns both variant passes. This callback only signs their final text."""
    original = _raw_request(keys, lean_page)
    bits = sum(1 << i for i, name in enumerate(_REQUEST_KEYS) if original[name])
    branches = [name for i, name in _BRANCH.items() if original[_REQUEST_KEYS[i]]]
    if len(branches) > 1 or original["zero_mul_guard"] or original["s5_ctx"]:
        raise ValueError("S4 conflicting or unsupported terminal branch")
    x4 = {name: original[_REQUEST_KEYS[i]] for i, name in _READER.items()}
    x5 = {name: original[_REQUEST_KEYS[i]] for i, name in _CONSUMER.items()}
    x5["s5_branch"] = branches[0] if branches else "off"
    branch = s5.validate_options(**x5)
    manifest = host_manifest(s5_branch=branch, lean_page=lean_page, **x4)
    tag = 0x0710 + (0 if lean_page is None else 1 if lean_page else 2)
    check_split = getattr(s5, "checked_split", None)
    if not callable(check_split):
        raise ValueError("S4 needs the same S5 checker for the independent split arm")
    reader = reader_post(manifest=manifest, expected_version=tag, expected_assembly=bits,
                         s5=s5, s5_options=x5, s4=s4, c02=c02, manifest_sources=manifest_sources)
    frozen_lean = lean_page
    closed = False

    def post(text, *, a_lib=None):
        if closed:
            raise ValueError("S4 terminal batch is closed")
        return reader(text, a_lib=a_lib)

    def finish_arms(on, split, *, a_libs, chain, keys, lean_page):
        nonlocal closed
        if closed:
            raise ValueError("S4 terminal batch was consumed or failed")
        closed = True
        if _raw_request(keys, lean_page) != original or lean_page is not frozen_lean:
            raise ValueError("S4 request changed before write")
        if any(type(arm) is not dict or arm.keys() != _SUN.keys() or
               any(type(t) is not str for t in arm.values()) for arm in (on, split)):
            raise ValueError("S4 requires two complete final triplets")
        receipt = reader.finish(on, chain=chain)
        if (receipt["request"] != original or receipt["assembly"] != bits or
                receipt["version_tag"] != tag or receipt["lean_code"] != tag - 0x0710 or
                receipt["lean_enabled"] is not manifest["lean_enabled"] or
                receipt["row_mask"] is not original["s4_row_mask"] or
                receipt["msl_sha256"] != manifest["msl_sha256"] or
                receipt["recipe_sha256"] != manifest["recipe_sha256"] or
                receipt["s5_branch"] != branch):
            raise ValueError("S4 terminal receipt differs from preflight")
        hashes = check_split(split, a_libs=a_libs, on_receipt=receipt, chain=chain,
                             on=on, expected_assembly=bits)
        # S5 rechecks the pending on bytes after its last external call.
        # M2 compares both digest maps with the queued files before writing.
        if (type(hashes) is not dict or hashes.keys() != _SUN.keys() or
                _raw_request(keys, lean_page) != original):
            raise ValueError("S4 split receipt or original request changed at close")
        return receipt, hashes

    # Never expose the one-arm finish on this path. Even S5 off must
    # consume both receipts. The source-only period trial stays separate.
    post.allow_a = False
    post.finish_arms = finish_arms
    return post


def period_candidate(*, period, s4, s5, c02, m2, manifest_sources):
    """One source-only triplet. Never write it or allocate an S6 key for it."""
    fragment, record = _period_reader(period, _period_options())
    script = Path(__file__).absolute().parent.parent / "M2" / "patch.py"
    if (Path(m2.__file__).absolute() != script or
            _digest(script) != manifest_sources["M2"]["patch.py"] or
            _digest(script.with_name("m2_219.metal")) != manifest_sources["M2"]["m2_219.metal"]):
        raise ValueError("S4 trial needs the same M2 generator and glue")
    post = _reader_batch(record, None, None, s5, {}, s4, c02, manifest_sources, period)
    libs = m2.variants(fragment, post=post, rows=False, embed=m2.c02_embed(c02))
    return libs, post.finish(libs, chain=m2.chain)


def _reader_batch(manifest, expected_version, expected_assembly, s5, s5_options,
                  s4, c02, manifest_sources, period):
    if type(manifest) is not dict or type(manifest.get("options")) is not dict:
        raise ValueError("S4 requires a frozen reader manifest")
    here = Path(__file__).absolute().parent.parent
    for name, module in (("S4", s4), ("S5", s5), ("C02", c02)):
        script = here / name / "patch.py"
        if (Path(module.__file__).absolute() != script or
                _digest(script) != manifest_sources[name]["patch.py"]):
            raise ValueError(f"S4 mixed callback source: {name}")
    x4, x5 = dict(manifest["options"]), dict(s5_options)
    for name in ("lazy_head", "no_tail", "shared", "lean_page"):
        key = "s4_" + name
        if x5.setdefault(key, x4[name]) is not x4[name]:
            raise ValueError(f"S4 conflicting S5 option: {key}")
    branch = s5.validate_options(**x5)
    if period:
        if branch != "off" or expected_version is not None or expected_assembly is not None:
            raise ValueError("S4 period trial has no runtime key or residual path")
        pinned = period_manifest(period=period, **x4)
    else:
        pinned = host_manifest(s5_branch=branch, **x4)
        if pinned["header_code"]:
            raise ValueError("S4 independent headers have no production receipt")
        request, s5_bits = _assembly_selection(expected_assembly, x4, x5)
        if type(expected_version) is not int or expected_version != pinned["version_tag"]:
            raise ValueError("S4 wrong host version")
    if json.dumps(manifest, sort_keys=True) != json.dumps(pinned, sort_keys=True):
        raise ValueError("S4 stale reader")
    if any(manifest_sources["P1"].get(n) != h for n, h in pinned["p1_depth"].items()):
        raise ValueError("S4 unpinned P1 depth source")
    if any(manifest_sources["S4"].get(n) != h for n, h in pinned["sources"].items()):
        raise ValueError("S4 unpinned reader payload")
    if not callable(getattr(s5, "make_post", None)):
        raise ValueError("S4 needs S5's final-library callback")
    # S5.finish re-reads the joint source inventory once. Here bind the
    # actual C02 bytes at the splice and the M2 chain to those same pins.
    m2_pin = manifest_sources["M2"]["patch.py"]
    glue_pin = manifest_sources["M2"]["m2_219.metal"]
    header_pin = manifest_sources["C02"]["light07.metal"]
    raw_header = c02.m2_embed()["header"]
    if (sha256(raw_header.encode()).hexdigest() != header_pin or
            _digest(here / "M2" / "m2_219.metal") != glue_pin):
        raise ValueError("S4 foreign C02 header or M2 glue")
    header = raw_header.rstrip("\n") + "\n"
    call = "m2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x)"
    split_site = c02.site_block(call).rstrip("\n").replace(call, "0")
    process = s5.make_post(s4=s4, c02=c02, s4_options=x4, s5_options=x5,
                           manifest_sources=manifest_sources, reader=pinned,
                           **({"period": period} if period else {}))
    consume = getattr(process, "finish", None)
    if not callable(consume):
        raise ValueError("S4 requires S5's final triplet receipt")
    outputs, paths = {}, {}
    closed = False

    def post(text, *, a_lib=None):
        nonlocal closed
        if closed:
            raise ValueError("S4 requires a fresh same-library callback")
        closed = True  # any exception invalidates this entire assembly
        if type(a_lib) is not str or type(text) is not str or text == a_lib:
            raise ValueError("S4 needs both the on-arm text and its original library")
        digest = sha256(a_lib.encode()).hexdigest()
        name = next((n for n, h in _SUN.items() if digest == h), None)
        if name is None or name in outputs:
            raise ValueError("S4 unexpected or repeated A1 library")
        result = process(text, a_lib=a_lib)
        paths[name] = _post_output(result, pinned["msl_sha256"], header, branch, split_site, call)
        if period:
            site = c02.site_block(call, period=period).rstrip("\n")
            if site == c02.site_block(call).rstrip("\n") or result.count(site) != 1:
                raise ValueError("S4 trial missing the C02 same-library field gate")
            ray = "const bool day = as_type<uint>(ray.y) > 0x3f000000u;"
            flags = "if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;"
            glue = result[result.index("inline int m2_lookup07("):result.index("float town_sun(\n")]
            if " ".join(glue.split()).count(" ".join((ray, _PERIOD_GUARD[period], flags))) != 1:
                raise ValueError("S4 trial missing the direction exit before flags")
        outputs[name] = sha256(result.encode()).hexdigest()
        closed = False
        return result

    def finish(libraries, *, chain):
        nonlocal closed
        if closed:
            raise ValueError("S4 callback failed or was already consumed")
        closed = True
        if outputs.keys() != _SUN.keys() or libraries.keys() != _SUN.keys():
            raise ValueError("S4 requires exactly the three post-processed sun libraries")
        if any(type(libraries[n]) is not str or
               sha256(libraries[n].encode()).hexdigest() != outputs[n] for n in _SUN):
            raise ValueError("S4 post output changed or belongs to another period")
        # Reuse the real M2 expansion. Never manufacture one library from
        # another, and never stamp a partial batch or a different checkout.
        script = here / "M2" / "patch.py"
        if (getattr(chain, "__name__", None) != "chain" or
                Path(chain.__code__.co_filename).absolute() != script or _digest(script) != m2_pin):
            raise ValueError("S4 needs the same M2 expansion")
        if not period and chain.__globals__.get("ASSEMBLY_KEYS") != _REQUEST_KEYS:
            raise ValueError("S4 and M2 do not share the same assembly key ordering")
        chain(dict(libraries))
        sub = consume(dict(libraries))
        fields = dict(libraries=dict(outputs), a1_sha256=dict(_SUN), paths=dict(paths),
                      s5_branch=branch, period=period, msl_sha256=pinned["msl_sha256"],
                      recipe_sha256=pinned["recipe_sha256"])
        if (type(sub) is not dict or sub.get("m2_sha256") != m2_pin or type(sub.get("period")) is not int or
                any(sub.get(k) != v for k, v in fields.items())):
            raise ValueError("S4 and S5 disagree on the final libraries or selected path")
        receipt = dict(**fields, s5=sub, p1_depth=dict(pinned["p1_depth"]), depth_sha256=_DEPTH_SHA,
                       lean_code=pinned["lean_code"], header_code=pinned["header_code"],
                       row_mask=x4["row_mask"], c02_header_sha256=header_pin, glue_sha256=glue_pin)
        if period:
            return {**receipt, "issuable": False}
        selection = dict(s5_bits=s5_bits, version_tag=expected_version, row_mask=x4["row_mask"],
                         lean_code=pinned["lean_code"], lean_enabled=pinned["lean_enabled"])
        if any(type(sub.get(k)) is not type(v) or sub[k] != v for k, v in selection.items()):
            raise ValueError("S4 and S5 disagree on the raw request, ABI or actual reader")
        return {**receipt, "version_tag": expected_version, "assembly": expected_assembly,
                "request": request, "lean_enabled": pinned["lean_enabled"]}

    # M2.variants otherwise defaults to accepting bare A for callbacks.
    # Even split here retains the C02 site. S07S is checked separately.
    post.allow_a = False
    post.finish = finish
    return post


def _directory(value):
    path = Path(value).absolute()
    if (any(p.is_symlink() for p in reversed(path.parents)) or path.is_symlink() or
            path.resolve(strict=True) != path or not path.is_dir()):
        raise ValueError("S4 requires a direct directory")
    return path


def _digest(path):
    if (any(p.is_symlink() for p in reversed(path.parents)) or path.is_symlink() or
            not path.is_file() or path.lstat().st_nlink != 1 or path.resolve(strict=True) != path):
        raise ValueError(f"S4 requires a regular unlinked file: {path}")
    return sha256(path.read_bytes()).hexdigest()


_TARGETS = {
    "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960": "baseline/src218",
    "a086da5902ed178e9d55da1ff462b37593f5e714632aa51bc5a98cd8b9ace104": "packages/dev221c/proof/src",
}


def _family(root, d):
    # One trace chooses the frozen family for BOTH the reflection and
    # shadow paths. No editing or generating shader sources in this step.
    trace = "graphics/src/apple/trace.rs"
    key = _digest(root / trace)
    if key not in _TARGETS:
        raise ValueError("S4 unknown trace source")
    frozen = _directory(d / _TARGETS[key])
    if _digest(frozen / trace) != key:
        raise ValueError("S4 frozen trace drift")
    for rel in ("graphics/native_shaders.rs", "graphics/shaders/city_rays.wgsl",
                "graphics/shaders/sun.wgsl", "graphics/src/apple/lighting.wgsl",
                "graphics/src/apple/intersection.metal", "graphics/src/apple/reflected_hit.metal",
                "graphics/src/apple/ray.rs"):
        if _digest(root / rel) != _digest(frozen / rel):
            raise ValueError(f"S4 mixed or changed shader input: {rel}")


def _clone(root, work, src, d):
    owner = _directory(Path(__file__).absolute().parent)
    snapshot = owner.parent
    if owner.name != "S4" or (src is not None and _directory(src) != snapshot):
        raise ValueError("S4 source must be the loaded same-round tree")
    if d is None:
        d = next((p for p in owner.parents if (p / "baseline/A1.sha256").is_file()), None)
    if d is None:
        raise ValueError("S4 detached snapshot requires d")
    d = _directory(d)
    if d not in snapshot.parents or snapshot.relative_to(d).parts[0].casefold() in {
            "work", "baseline", "packages"}:
        raise ValueError("S4 requires its own source tree within this diagnostics root")
    if (_digest(d / "baseline/A1.sha256") !=
            "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513" or
            _digest(d / "baseline/218.sha256") !=
            "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"):
        raise ValueError("S4 unexpected baseline manifests")
    base = _directory(d / "work")
    work = base if work is None else _directory(work)
    root = _directory(root)
    if (work != base and base not in work.parents) or work not in root.parents:
        raise ValueError("S4 requires a clone below D/work")
    # M2 can narrow work to a subdirectory. Never narrow the exclusions.
    parts = tuple(part.casefold() for part in root.relative_to(base).parts)
    if "app" in parts or "packages" in parts:
        raise ValueError("S4 refuses public targets")
    if root == snapshot or root in snapshot.parents or snapshot in root.parents:
        raise ValueError("S4 source overlaps destination")
    _family(root, d)
    return root


def preflight_destination(root, *, work=None, src=None, d=None):
    """No writes. A broken link occupies a destination just like a regular file."""
    root = _clone(root, work, src, d)
    depth_fingerprints()
    for name in _DIGESTS:
        _read(name)
    folder = _directory(root / "graphics/src/apple") / "solar219"
    dst = folder / "sun219.metal"
    try:
        folder.lstat()
    except FileNotFoundError:
        return dst
    _directory(folder)
    try:
        dst.lstat()
    except FileNotFoundError:
        return dst
    raise ValueError("S4 requires an absent sun219.metal, including link targets")


def apply(root: Path, *, work=None, src=None, d=None, tiered=False, mono_period=False,
          coalesce=False, wave=False, fine_rounds=2, row_mask=False, order=False, shared=False,
          day_empty=False, dusk_range=False, lean_page=None, lazy_head=False, no_tail=False,
          expected_recipe=None, expected_version=None):
    """Add source only to the designated research clone, before S5 and M2."""
    fragment, record = _render(dict(tiered=tiered, mono_period=mono_period, coalesce=coalesce,
                                    wave=wave, fine_rounds=fine_rounds, row_mask=row_mask,
                                    order=order, shared=shared, day_empty=day_empty,
                                    dusk_range=dusk_range, lean_page=lean_page,
                                    lazy_head=lazy_head, no_tail=no_tail))
    if record["header_code"]:
        raise ValueError("S4 independent headers are source-only")
    if expected_version is not None and (type(expected_version) is not int or
                                         expected_version != record["version_tag"]):
        raise ValueError("S4 host version differs from the selected reader")
    if expected_recipe is not None and (type(expected_recipe) is not str or
                                        expected_recipe != record["recipe_sha256"]):
        raise ValueError("S4 recipe changed after preflight")
    dst = preflight_destination(root, work=work, src=src, d=d)
    # M2 stages P1 first. A standalone S4 fragment also works without
    # staging, but it cannot sit beside an unrelated copy of the layout.
    layout = dst.with_name("layout219.metal")
    if layout.is_symlink() or (layout.exists() and
            _digest(layout) != record["p1_depth"][layout.name]):
        raise ValueError("S4 staged P1 differs from the selected depth source")
    # Pin each directory, opening even the last component without following
    # links. Never truncate an existing file or follow a new alias.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(dst.anchor, flags)
    try:
        parts = dst.parent.parts[1:]
        for i, part in enumerate(parts, 1):
            if i == len(parts):
                try:
                    os.mkdir(part, dir_fd=parent)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(dst.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o644, dir_fd=parent)
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            if os.fstat(fd).st_nlink != 1:
                raise ValueError("S4 refuses a multiply linked output")
            output.write(fragment)
    finally:
        os.close(parent)
    return [dst]


def transform(src: str, mode="on", *, tiered=False, mono_period=False, row_mask=False, order=False,
              shared=False, day_empty=False, dusk_range=False, lean_page=None,
              lazy_head=False, no_tail=False) -> str:
    """Source-only embedding. For actual variants pass msl() to M2 instead."""
    _header_options(shared, lean_page, lazy_head, no_tail)
    if mode == "off":
        return src
    if mode == "split" and (lazy_head or no_tail):
        raise ValueError("S4 split has no shared header reader")
    if mode not in ("split", "on"):
        raise ValueError(mode)
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in {
        "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
        "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
        "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
        "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    }:
        return src  # frozen apple/post/night/nocturnal
    if digest not in _SUN.values():
        raise ValueError("S4 requires pristine A1 source (drift or duplicate)")
    anchor = "float town_sun(\n"
    chain = ("CityHit city_query(\n", "CityHit city_ray(\n", "Bounce scene_ray(\n", anchor)
    if any(src.count(name) != 1 for name in chain):
        raise ValueError("S4: missing or duplicate full ray / solar definitions")
    if not src.index(chain[0]) < src.index(chain[1]) < src.index(chain[2]) < src.index(anchor):
        raise ValueError("S4: unexpected full ray / solar declaration order")
    fragment = msl(tiered=tiered, mono_period=mono_period, row_mask=row_mask, order=order,
                   shared=shared, day_empty=day_empty, dusk_range=dusk_range,
                   lean_page=lean_page, lazy_head=lazy_head, no_tail=no_tail) if mode == "on" else """
inline int sun219_checked(device const uint*, device const uint*, metal::float3,
                          metal::float3, metal::uint4) {
    return -1;
}
"""
    return src.replace(anchor, fragment + "\n" + anchor)
