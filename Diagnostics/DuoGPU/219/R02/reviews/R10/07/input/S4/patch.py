"""R10 S4. Stage one ABI-aware fragment for M2 and S5."""
from hashlib import sha256
from pathlib import Path
import os
import re


_DIGESTS = {
    "lookup07.metal": "1308747e82902581e0b307789a5b87ffd9f8a315060b0c20dfa7fad34d27d8aa",
    "tiered07.metal": "0b716cf5c8967f9a5d6b0a0e63c051d54e1e019ef41ce816eb0725e82a1cc2dd",
    "order07.metal": "69956c7e099765e4598d4f0bdcb3cf4bb544024be6b683e9a509d47bd06911d7",
    "shared07.metal": "80b63f03b41fa68777f445c7370b7b8308e146969635c70cf4c2aa9239094c40",
    "period07.metal": "52a4aa8679d0cd72d0236794e40f660c4c3d8b30296701b5878f4f297759915c",
    "rows07.metal": "b97ddf715dbdf3443de7dd6e7afb8cbd9a28500df3fbb5095e684e5681855f58",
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
    const uint firstSlot = metal::simd_broadcast_first(q.slot);
    const bool sharedPage = metal::simd_all(q.slot == firstSlot);
    metal::uint4 page = metal::uint4(0u);
    if (!sharedPage || metal::simd_is_first()) page = s4_record07(pool, base);
    if (sharedPage) page = metal::simd_broadcast_first(page);""")


def _tiered(src, order):
    """Keep the common proof rules, projection and public ABI exactly once."""
    alt = _read("order07.metal" if order else "tiered07.metal")
    anchors = ("BASE_READERS", "SHARED_AUX", "BASE_COARSE",
               "SHARED_PROJECTION", "BASE_EVAL", "SHARED_ABI")
    offsets = []
    for key in anchors:
        marker = "// S4_" + key + "\n"
        if src.count(marker) != 1:
            raise ValueError(f"S4 tiered anchor drift: {key}")
        offsets.append(src.index(marker))
    if offsets != sorted(offsets):
        raise ValueError("S4 tiered section order changed")
    readers, aux, coarse, projection, evaluator, abi = offsets
    # Ordered reads consume the selected AUX half directly.
    return (src[:readers] + ("" if order else src[aux:coarse]) + src[projection:evaluator]
            + alt.rstrip() + "\n\n" + src[abi:])


def _periods(reader, day_empty, dusk_range):
    """Replace only the selected coarse read, after projection and before AUX."""
    if not (day_empty or dusk_range):
        return reader
    begin = "        if (head.columns.y != 0u) {"
    end = "        if (q.complete && head.columns.x != 0u &&"
    if reader.count(begin) != 1 or reader.count(end) != 1 or reader.index(begin) >= reader.index(end):
        raise ValueError("S4 period reader boundaries changed")
    reference = reader[reader.index(begin):reader.index(end)]
    selected = """        const int coarseResult = s4_period_coarse07(dir, head, coarse, day,
                                                      version == 0x07219002u, wantFloor, q, page);
        if (coarseResult != 4) return coarseResult;
"""
    if not (day_empty and dusk_range):
        condition = "day" if day_empty else "!day"
        selected = (f"        if ({condition}) {{\n" + selected + "        } else {\n"
                    + reference + "        }\n")
    return _read("period07.metal") + "\n" + _one(reader, reference, selected + "\n")


def _shared(src, mono_period, day_empty, dusk_range):
    """Reuse the ordered predicates, replace the entire evaluator and lookup."""
    src = _tiered(src, True)
    begin = "template<typename Evidence>\ninline int s4_eval07("
    end = "inline int sun219_residual_min("
    if src.count(begin) != 1 or src.count(end) != 1 or src.index(begin) >= src.index(end):
        raise ValueError("S4 shared reader boundaries changed")
    prefix = src[:src.index(begin)]
    # s4_binding07 guards capacity before the very first DIR access.
    duplicate = ("metal::uint4 frame, thread S4Head07& head) {\n"
                 "    if (frame.x == 0u || frame.y == 0u || frame.z < 32u || frame.w < 4u) return false;")
    prefix = _one(prefix, duplicate, duplicate.splitlines()[0])
    reader = _periods(_read("shared07.metal"), day_empty, dusk_range)
    if mono_period:
        # Specialize after the common loads. Both arms receive a checked address.
        reader = _one(reader, "inline int s4_shared_tail07(",
                      "template<bool day>\ninline int s4_shared_tail07(")
        reader = _one(reader, "bool keep, thread float& hi, bool day) {",
                      "bool keep, thread float& hi) {")
        reader = _one(reader, "return s4_shared_tail07(pool, addr, q.z, q.lower, keep, hi, day);",
                      "if (day) return s4_shared_tail07<true>(pool, addr, q.z, q.lower, keep, hi);\n"
                      "    return s4_shared_tail07<false>(pool, addr, q.z, q.lower, keep, hi);")
    return prefix + reader.rstrip() + "\n\n" + src[src.index(end):]


def _entries(src, row_mask):
    """Every build exports the same two versioned calls. The switch permits
    COL_ROWS; it neither changes the control argument nor selects tiered."""
    if row_mask:
        src = _one(src, "const bool allowRows = false; // S4_ABI_ROWS",
                   "const bool allowRows = true; // S4_ABI_ROWS")
    return src.rstrip() + "\n\n" + _read("rows07.metal")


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
        # Both cover and cell readers already call s4_pair07 with a literal.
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


def msl(*, tiered=False, mono_period=False, coalesce=False, wave=False, fine_rounds=2,
        row_mask=False, order=False, shared=False, day_empty=False, dusk_range=False) -> str:
    if any(type(k) is not bool for k in (tiered, mono_period, coalesce, wave, row_mask, order,
                                         shared, day_empty, dusk_range)):
        raise ValueError("S4 requires boolean switches")
    if (day_empty or dusk_range) and not shared:
        raise ValueError("S4 day_empty and dusk_range require explicit shared=True")
    if shared and (order or tiered or coalesce or wave):
        raise ValueError("S4 shared selects a separate scalar reader")
    if order and (tiered or coalesce or wave):
        raise ValueError("S4 order selects a separate scalar reader")
    if sum((tiered or row_mask, coalesce, wave)) > 1:
        raise ValueError("S4 SIMD drafts require the base scalar layout and exclude one another")
    if type(fine_rounds) is not int or fine_rounds not in (2, 4):
        raise ValueError("S4 fine_rounds must be 2 or 4")
    src = _read("lookup07.metal")
    if shared:
        return _entries(_shared(src, mono_period, day_empty, dusk_range), row_mask)
    if tiered or order:
        src = _tiered(src, order)
    elif coalesce:
        src = _coalesced(src, fine_rounds)
    elif wave:
        src = _wave(src)
    if mono_period:
        src = _mono(src, coalesce, tiered, order)
    return _entries(src, row_mask)


def _directory(value):
    path = Path(value).absolute()
    if path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("S4 requires a direct directory")
    return path


def _clone(root, work, src, d):
    owner = _directory(Path(__file__).absolute().parent)
    snapshot = owner.parent
    if owner.name != "S4" or (src is not None and _directory(src) != snapshot):
        raise ValueError("S4 source must be the loaded same-round tree")
    if work is not None:
        work = _directory(work)
        if d is None:
            d = work.parent
    if d is None:
        d = os.environ.get("SKYARC_S07_D") or next(
            (p for p in owner.parents if (p / "baseline/A1.sha256").is_file()), None)
    if d is None:
        raise ValueError("S4 detached snapshot requires D or work")
    d = _directory(d)
    marker = d / "baseline/A1.sha256"
    if marker.resolve(strict=True) != marker or not marker.is_file():
        raise ValueError("S4 missing baseline manifest")
    base = _directory(d / "work")
    if work is None:
        work = base
    root = _directory(root)
    if (work != base and base not in work.parents) or work not in root.parents:
        raise ValueError("S4 requires a clone below D/work")
    # M2 can narrow work to a subdirectory. Never narrow the exclusions.
    parts = tuple(part.casefold() for part in root.relative_to(base).parts)
    if parts[0] == "app" or "packages" in parts:
        raise ValueError("S4 refuses public targets")
    if root == snapshot or root in snapshot.parents or snapshot in root.parents:
        raise ValueError("S4 source overlaps destination")
    return root


def apply(root: Path, *, tiered=False, mono_period=False, coalesce=False, wave=False, fine_rounds=2,
          row_mask=False, order=False, shared=False, work=None, src=None, d=None,
          day_empty=False, dusk_range=False):
    """Add source only to the designated research clone, before S5 and M2."""
    root = _clone(root, work, src, d)
    apple = root / "graphics/src/apple"
    if apple.resolve(strict=True) != apple:
        raise ValueError("unsafe staging directory")
    for path, expected in (
        (apple / "lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
        (root / "graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
    ):
        if path.resolve(strict=True) != path or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"218 shader drift: {path.name}")
    fragment = msl(tiered=tiered, mono_period=mono_period, coalesce=coalesce,
                   wave=wave, fine_rounds=fine_rounds, row_mask=row_mask, order=order, shared=shared,
                   day_empty=day_empty, dusk_range=dusk_range)
    folder = apple / "solar219"
    if folder.is_symlink():
        raise ValueError("unsafe solar219 directory")
    folder.mkdir(exist_ok=True)
    dst = folder / "sun219.metal"
    with dst.open("x", encoding="utf-8") as output:
        output.write(fragment)
    return [dst]


def transform(src: str, mode="on", *, tiered=False, mono_period=False, row_mask=False, order=False,
              shared=False, day_empty=False, dusk_range=False) -> str:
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
    if src.count(anchor) != 1:
        raise ValueError("S4: missing or duplicate town_sun")
    fragment = msl(tiered=tiered, mono_period=mono_period, row_mask=row_mask, order=order,
                   shared=shared, day_empty=day_empty, dusk_range=dusk_range) if mode == "on" else """
inline int sun219_checked(device const uint*, device const uint*, metal::float3,
                          metal::float3, metal::uint4) {
    return -1;
}
"""
    return src.replace(anchor, fragment + "\n" + anchor)
