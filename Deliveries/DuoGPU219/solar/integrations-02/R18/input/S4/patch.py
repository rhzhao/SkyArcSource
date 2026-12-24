"""R18 S4. Stage one ABI-aware fragment for M2 and S5."""
from hashlib import sha256
from pathlib import Path
import re


_DIGESTS = {
    "lookup07.metal": "45f231cbde156bf780fd1f666781b2cf97b8aadde803470773387e6b236e2877",
    "tiered07.metal": "a39fcc169b18b693b2f61f58cfd7e0558b65bcdf78b86b095b05ba04e0750001",
    "order07.metal": "93669e343cb8f21409f22597f03cb18c46f89dabb9b165bf73e846f9c8d114e7",
    "shared07.metal": "02d0fbbdf8b9b34ef8a49ef73e8137f1a417da761acf93f41516ca5ca1c2993c",
    "period07.metal": "a9942d3e6e0a556fbcb68f370d6281770ee7aa9146e98a46ab12242790c1bd53",
    "rows07.metal": "53b301d0c1c507ecb83c38bd2a0afc7639885ff0f93306ac76641c65ccde87f9",
    "coalesce07.metal": "0b2d59b2a239d311498c672cbb347188c1d89be1ba720330b25bf6aa4be936e6",
}


def _read(name):
    script = Path(__file__).absolute()
    if (script.parent.name != "S4" or script.resolve(strict=True) != script or
            not script.is_file() or script.stat().st_nlink != 1 or name not in _DIGESTS):
        raise ValueError("S4 requires one local snapshot")
    path = script.with_name(name)
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"S4 refuses linked or nonregular sources: {name}")
    data = path.read_bytes()
    if sha256(data).hexdigest() != _DIGESTS[name]:
        raise ValueError(f"S4 payload drift: {name}")
    return data.decode("utf-8")


def _coalesced(src, fine_rounds):
    group = _read("coalesce07.metal")
    begin, end = "// S4_READ_BEGIN", "// S4_READ_END"
    point = "// S4_HEADER_POINT"
    call = "if (!s4_decode07(dir, ray, frame, head)) return -1;"
    split = "// S4_GROUP_HEADER"
    rounds = "2u /* S4_FINE_ROUNDS */"
    for text, anchors in ((src, (begin, end, point, call)), (group, (split, rounds))):
        for anchor in anchors:
            if text.count(anchor) != 1:
                raise ValueError(f"S4 coalescing anchor drift: {anchor}")
    left = src.index(begin)
    right = src.index(end, left) + len(end)
    reads, header = group.replace(rounds, f"{fine_rounds}u").split(split)
    src = src[:left] + reads.rstrip() + src[right:]
    return src.replace(point, header.strip()).replace(call, call.replace("s4_decode07", "s4_group_head07"))


def _one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"S4 source anchor drift: {old!r}")
    return src.replace(old, new)


def _group_page(src):
    """Keep the old four-word reader and its collective boundaries in SIMD drafts."""
    return _one(src, """    if (pool[base] != code || pool[base + 1u] != ci) return 0u;
    const uint valid = pool[base + 2u + (k >> 5u)];""",
                """    const metal::uint4 page = s4_record07(pool, base);
    if (page.x != code || page.y != ci) return 0u;
    const uint valid = page[2u + (k >> 5u)];""")


def _wave(src):
    # Independent R2 bypass. No export on a skipped fine read.
    src = _one(src, "    // S4_WAVE_POINT", """
    const uint unresolved = metal::simd_sum(uint(stage <= 0));
    const uint pending = metal::simd_sum(uint(stage == 4));
    const uint firstPage = metal::simd_min(stage == 4 ? q.slot : 0xffffffffu);
    const uint lastPage = metal::simd_max(stage == 4 ? q.slot : 0u);
    const bool spread = firstPage != lastPage;
    const bool bypass = day
        ? (unresolved > 0u && (pending <= 2u || (pending <= 4u && spread)))
        : (unresolved >= 8u && pending <= 2u && spread);
    if (stage == 4 && bypass) return 0;""")
    return _one(src, "    const metal::uint4 page = s4_record07(pool, base);", """
    const uint firstSlot = metal::simd_broadcast_first(slot);
    const bool sharedPage = metal::simd_all(slot == firstSlot);
    metal::uint4 page = metal::uint4(0u);
    if (!sharedPage || metal::simd_is_first()) page = s4_record07(pool, base);
    if (sharedPage) page = metal::simd_broadcast_first(page);""")


def _tiered(src, order, shared_reader=None):
    """Keep the common proof rules, projection and public ABI exactly once."""
    alt = _read("order07.metal" if order else "tiered07.metal")
    anchors = ("BASE_READERS", "SHARED_AUX", "SLOT", "BASE_COARSE",
               "SHARED_PROJECTION", "BASE_EVAL", "SHARED_ABI", "PUBLIC_ABI")
    offsets = []
    for key in anchors:
        marker = "// S4_" + key + "\n"
        if src.count(marker) != 1:
            raise ValueError(f"S4 tiered anchor drift: {key}")
        offsets.append(src.index(marker))
    if offsets != sorted(offsets):
        raise ValueError("S4 tiered section order changed")
    readers, aux, slot, coarse, projection, evaluator, abi, public = offsets
    if shared_reader is not None:
        # Select the ordered predicates only. Never construct a second
        # lookup or a second evaluator and remove it by signature later.
        marker = "// S4_ORDER_EVAL\n"
        if not order or alt.count(marker) != 1:
            raise ValueError("S4 missing ordered predicate boundary")
        alt = alt.partition(marker)[0] + shared_reader
        abi = public
    # Ordered reads consume the selected AUX half directly.
    return (src[:readers] + src[(slot if order else aux):coarse] + src[projection:evaluator]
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
    begin = "        metal::uint2 coarse;" if lean_page else "        // S4_PERIOD_BEGIN"
    end = "        // S4_PERIOD_END"
    if reader.count(begin) != 1 or reader.count(end) != 1 or reader.index(begin) >= reader.index(end):
        raise ValueError("S4 period reader boundaries changed")
    reference = reader[reader.index(begin):reader.index(end)]
    selected = """        const int coarseResult = s4_period_coarse07(dir, head, seal, day,
                                                      version == 0x07219002u, wantFloor, q, page);
        if (coarseResult != 4) return coarseResult;
"""
    period, lean = _read("period07.metal").split("\n// S4_LEAN_PAGE\n")
    if lean_page:
        period += "\n" + lean
        selected = """        uint seal;
        const int first = s4_first07(dir, o, ray, frame, day, head, q, seal);
        if (first != 4) return first;
""" + selected + """        if (q.state == 2u && q.complete && page != 0u &&
            q.nearBase == 0u && head.columns.x != 0u) {
            return s4_lean_page07(dir, pool, head.columns.x, page, q, day);
        }
"""
    else:
        selected = "        const uint seal = dir[32u + 4u * q.ci + 3u];\n" + selected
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


def _linked(fragment, shared, periods):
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
    required = ("s4_binding07", "s4_project07", "s4_prepare07", "s4_page07", "s4_empty_record07",
                "s4_claim_pair07", "s4_confirm07",
                "s4_upper07", "s4_row_empty07", "s4_slot07", "s4_slot_address07",
                "s4_write_min07", "s4_finish_min07", "s4_coarse_only07",
                "s4_lookup07", "sun219_checked", "sun219", "sun219_checked_abi",
                "sun219_residual_min_abi")
    if (any(n not in first for n in required) or
            ("s4_shared_read07" in first) != shared or ("s4_eval07" in first) == shared or
            ("s4_period_coarse07" in first) != periods):
        raise ValueError("S4 selected reader or public ABI missing")
    records = re.findall(r"^struct\s+(\w+)\s*\{", code, re.M)
    if len(records) != len(set(records)):
        raise ValueError("S4 duplicate record")
    args = ("device const uint* dir, device const uint* pool, metal::float3 o, "
            "metal::float3 ray, metal::uint4 frame, uint version")
    cursor = 0
    for anchor in ("struct S07NearMin { uint address; float ceiling, z; };",
                   "inline void s4_coarse_only07(thread S07NearMin&, S4Work07, float) {}",
                   "inline int sun219_checked_abi(" + args + ") {",
                   "inline int sun219_residual_min_abi(" + args + ", thread S07NearMin& outMin) {"):
        pattern = re.escape(anchor).replace(r"\ ", r"\s+")
        hits = list(re.finditer(pattern, code))
        if len(hits) != 1 or hits[0].start() < cursor:
            raise ValueError(f"S4/S5 anchor drift: {anchor}")
        cursor = hits[0].end()
    return fragment


def _entries(src, row_mask, shared, periods):
    """Every build exports the same two versioned calls. The switch permits
    COL_ROWS; it neither changes the control argument nor selects tiered."""
    if row_mask:
        src = _one(src, "const bool allowRows = false; // S4_ABI_ROWS",
                   "const bool allowRows = true; // S4_ABI_ROWS")
    return _linked(src.rstrip() + "\n\n" + _read("rows07.metal"), shared, periods)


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
        calls = {"s4_eval07": 0, "s4_order_super07": 1, "s4_order_aux07": 1}
    elif tiered:
        calls.update(s4_tier_super07=1, s4_tier_aux07=2, s4_tier_fine07=1)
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


def validate_options(*, tiered=False, mono_period=False, coalesce=False, wave=False, fine_rounds=2,
                     row_mask=False, order=False, shared=False, day_empty=False, dusk_range=False,
                     lean_page=None) -> None:
    """None follows the selected mono periods. False disables both lean stages."""
    if any(type(k) is not bool for k in (tiered, mono_period, coalesce, wave, row_mask, order,
                                         shared, day_empty, dusk_range)):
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
    if lean_page and not (mono_period and (day_empty or dusk_range)):
        raise ValueError("S4 lean_page requires mono_period and a shared period")


def msl(*, tiered=False, mono_period=False, coalesce=False, wave=False, fine_rounds=2,
        row_mask=False, order=False, shared=False, day_empty=False, dusk_range=False,
        lean_page=None) -> str:
    validate_options(tiered=tiered, mono_period=mono_period, coalesce=coalesce, wave=wave,
                     fine_rounds=fine_rounds, row_mask=row_mask, order=order, shared=shared,
                     day_empty=day_empty, dusk_range=dusk_range, lean_page=lean_page)
    src = _read("lookup07.metal")
    if shared:
        lean = mono_period and (day_empty or dusk_range) and lean_page is not False
        src = _shared(src, mono_period, day_empty, dusk_range, lean)
    elif tiered or order:
        src = _tiered(src, order)
    elif coalesce or wave:
        src = _group_page(src)
        src = _coalesced(src, fine_rounds) if coalesce else _wave(src)
    if mono_period and not shared:
        src = _mono(src, coalesce, tiered, order)
    return _entries(src, row_mask, shared, day_empty or dusk_range)


def _directory(value):
    path = Path(value).absolute()
    if path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("S4 requires a direct directory")
    return path


def _digest(path):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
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
                "graphics/src/apple/intersection.metal", "graphics/src/apple/reflected_hit.metal"):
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
    if parts[0] == "app" or "packages" in parts:
        raise ValueError("S4 refuses public targets")
    if root == snapshot or root in snapshot.parents or snapshot in root.parents:
        raise ValueError("S4 source overlaps destination")
    _family(root, d)
    return root


def apply(root: Path, *, work=None, src=None, d=None, tiered=False, mono_period=False,
          coalesce=False, wave=False, fine_rounds=2, row_mask=False, order=False, shared=False,
          day_empty=False, dusk_range=False, lean_page=None):
    """Add source only to the designated research clone, before S5 and M2."""
    root = _clone(root, work, src, d)
    apple = _directory(root / "graphics/src/apple")
    fragment = msl(tiered=tiered, mono_period=mono_period, coalesce=coalesce,
                   wave=wave, fine_rounds=fine_rounds, row_mask=row_mask, order=order, shared=shared,
                   day_empty=day_empty, dusk_range=dusk_range, lean_page=lean_page)
    folder = apple / "solar219"
    if folder.is_symlink() or folder.resolve() != folder:
        raise ValueError("unsafe solar219 directory")
    folder.mkdir(exist_ok=True)
    dst = folder / "sun219.metal"
    with dst.open("x", encoding="utf-8") as output:
        output.write(fragment)
    return [dst]


def transform(src: str, mode="on", *, tiered=False, mono_period=False, row_mask=False, order=False,
              shared=False, day_empty=False, dusk_range=False, lean_page=None) -> str:
    """Source-only embedding. For actual variants pass msl() to M2 instead."""
    if mode == "off":
        return src
    if mode not in ("split", "on"):
        raise ValueError(mode)
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in {
        "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
        "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
    }:
        return src  # frozen apple/post
    if digest not in {
        "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
        "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
        "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
        "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
        "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    }:
        raise ValueError("S4 requires pristine A1 source (drift or duplicate)")
    anchor = "float town_sun(\n"
    chain = ("CityHit city_query(\n", "CityHit city_ray(\n", "Bounce scene_ray(\n", anchor)
    if any(src.count(name) != 1 for name in chain):
        raise ValueError("S4: missing or duplicate full ray / solar definitions")
    if not src.index(chain[0]) < src.index(chain[1]) < src.index(chain[2]) < src.index(anchor):
        raise ValueError("S4: unexpected full ray / solar declaration order")
    fragment = msl(tiered=tiered, mono_period=mono_period, row_mask=row_mask, order=order,
                   shared=shared, day_empty=day_empty, dusk_range=dusk_range,
                   lean_page=lean_page) if mode == "on" else """
inline int sun219_checked(device const uint*, device const uint*, metal::float3,
                          metal::float3, metal::uint4) {
    return -1;
}
"""
    return src.replace(anchor, fragment + "\n" + anchor)
