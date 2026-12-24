#!/usr/bin/env python3
"""Sprint 217 static comparison of complete generated Metal source directories."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

DEFAULT = Path(__file__).resolve().parent.parent.parent / "baseline"
MANIFEST = "8442854ca5eeffcdef1c1d5794e837f9f7fe609b4255f9d77f45e6d0402a14a2"
PROVIDERS = set("nativeHit nativeAny reflectedHit reliefHit reliefAny airHit".split())
TABLES = set("vehicleBox vehiclePaint material surface_hit city_query".split())
PERIOD = set("at_night no_direct_sun period_has sunset".split())
ARC = set("air_vs shadow_vs arcJetTurn arcSocket".split())
CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
STAGE = re.compile(r"\b(vertex|fragment|kernel|mesh|object|intersection)\b")
SLOT = re.compile(r"\[\[\s*(buffer|texture|sampler)\s*\(\s*(\d+)\s*\)\s*\]\]")
LOW_PRECISION = re.compile(r"\b(?:packed_)?(?:b?half|bfloat|float16_t)\d?(?:x\d)?\b|(?<!\w)\d+(?:\.\d*)?(?:[eE][-+]?\d+)?[hH]\b")
OP = re.compile(r"\b(sample(?:_compare)?|read|dfdx|dfdy|fwidth|discard_fragment)\s*\(")
DIRECTIVE = re.compile(r"(?m)^[ \t]*#[^\n]*")
COMMENT = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', re.S)
TOK = re.compile(r"[a-zA-Z_]\w*|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?[uUfFhH]?|::|>=|<=|==|!=|&&|\|\||<<|>>|\+\+|--|[^\s]")
LOCAL_NAME = re.compile(r"\b([a-zA-Z_]\w*)\b")
TYPE = re.compile(r"\btype_\d+\b")
RT_OP = re.compile(r"\b(intersector|intersection_query|intersect|accept_any_intersection|force_opacity|get_candidate_primitive_id|primitive_acceleration_structure)\b")
ARC_SAMPLE = re.compile(r"\boptional_skin\s*\.\s*sample\s*\(")
RT_SITES = re.compile(r"\b(?:" + "|".join(sorted(PROVIDERS | TABLES | {"air_intersection", "flying"})) + r")\s*\(")
AIR = (r"\b(?:(?:painted|coat|uv|footprint|gloss|close)49_?\d*|optional_skin)\b|\bfloat\s+(?:bar|hot)(?:_\d+)?\s*="
       r"|fwidth\s*\([^;]*\.local\b|\bdiscard_fragment\b|g\s*\.\s*(?:seat|origin)\s*\.\s*w\b")
ARC_SITES = {k: re.compile(v) for k, v in {
    "air_fs": AIR, "skin_fs": AIR,
    "articulate": r"\b(?:arcSocket|arcJetTurn|flex(?:_\d+)?)\b",
    "flying": r"\bnear(?:_\d+)?\b",
    "air_intersection": r"\bradial(?:_\d+)?\b",
    "plume_vs": r"\b(?:arcSocket|arcJetTurn|pin(?:_\d+)?)\b",
    "plume_fs": r"\brad(?:_\d+)?\b",
}.items()}


def canonical(text, local=False):
    """Ignore whitespace and bijectively relabel generated suffixes within a slice."""
    if local:
        names = {}
        def rename(m):
            if m.start() and text[m.start() - 1] == ".":
                return m[0]
            stem = "_e" if re.fullmatch(r"_e\d+", m[0]) else re.sub(r"_\d+$", "", m[0])
            family = names.setdefault(stem, {})
            index = family.setdefault(m[0], len(family))
            return stem if not index else stem + "_" + str(index)
        text = LOCAL_NAME.sub(rename, text)
    return " ".join(TOK.findall(text))


def blocks(text):
    """Strip comments and isolate complete top-level definitions, including nested initializers."""
    clean = COMMENT.sub(lambda m: " " + "\n" * m[0].count("\n"), text)
    directives = [canonical(m[0]) for m in DIRECTIVE.finditer(clean)]
    clean = DIRECTIVE.sub("", clean)
    funcs, structs, global_decls = {}, {}, []
    depth = start = last_line_position = 0
    line = 1
    for m in re.finditer(r"[{};]", clean):
        if m[0] == ";":
            if depth == 0:
                decl = clean[start:m.start()].strip()
                if decl:
                    global_decls.append(decl)
                start = m.end()
        elif m[0] == "{":
            if depth == 0:
                head = clean[start:m.start()].strip()
                begin = m.end()
            depth += 1
        else:
            depth -= 1
            if depth < 0:
                raise ValueError("extra closing brace")
            if depth == 0:
                body = clean[begin:m.start()]
                line += clean.count("\n", last_line_position, begin)
                last_line_position = begin
                s = re.fullmatch(r"struct\s+(\w+)", head)
                f = CALL.search(re.sub(r"__attribute__\s*\(\([^()]*\)\)", "", head))
                if s and s[1] not in structs:
                    structs[s[1]] = body
                elif not s and f and f[1] not in funcs:
                    funcs[f[1]] = (head, body, line)
                else:
                    raise ValueError(f"duplicate/unsupported declaration at {line}: {head[:80]}")
                start = m.end()
    if depth or clean[start:].strip():
        raise ValueError("unclosed block or trailing declaration")
    return clean, directives, funcs, structs, global_decls


def selected(body, pattern):
    """Record selected statements AND enclosing branches. Never match comments."""
    scope, out = [], []
    # A renamed temporary reading g.eye must not look like one reading g.sun.
    uniforms = dict(re.findall(r"\b(_e\d+)\s*=\s*(g\s*\.\s*\w+(?:\s*\.\s*\w+)?)\s*;", body))
    for fragment in re.findall(r"[^;{}]*[;{}]", body):
        if fragment[-1] == "}":
            scope.pop()
        elif pattern.search(fragment):
            # Preserve the painted gloss arm. Other surfaces may change locally.
            if re.search(r"=\s*painted49_?\d*\s*\?", fragment):
                fragment = re.split(r"(?<!:):(?!:)", fragment, maxsplit=1)[0]
            out.extend(scope + [fragment])
        if fragment[-1] == "{":
            scope.append(fragment)
    chosen = "\n".join(out)
    chosen = re.sub(r"\b_e\d+\b", lambda m: uniforms.get(m[0], m[0]), chosen)
    return canonical(chosen, local=True)


def inspect(text):
    clean, directives, functions, structs, globals_ = blocks(text)
    aliases = {name: "struct { " + body + " }" for name, body in structs.items() if TYPE.fullmatch(name)}
    for decl in globals_:
        m = re.fullmatch(r"typedef\s+(.+?)\b(type_\d+)\b(.*)", decl, re.S)
        if m:
            aliases[m[2]] = m[1] + m[3]

    def resolve(src):
        return TYPE.sub(lambda m: aliases.get(m[0], m[0]), src)

    rules = {"preprocessor": directives, "precision/low": LOW_PRECISION.findall(clean)}
    meta, stages, graph, slots = {}, Counter(), {}, Counter()
    ops, entry_points = {}, {}
    entry_types = {t for h, _, _ in functions.values() if STAGE.search(h) for t in re.findall(r"\b\w+\b", h)}
    for name, body in structs.items():
        if name in entry_types or name in {"Globals", "_mslBufferSizes", "Surface", "MeshIn", "CityHit", "Bounce"}:
            rules["layout/" + name] = canonical(re.sub(r"\bmember_\d+\b", "member", resolve(body)))
    for name, (head, body, line) in functions.items():
        meta[name] = (sha256((head + body).encode()).hexdigest(), line)
        graph[name] = set(CALL.findall(body)) & functions.keys()
        counts = Counter(OP.findall(body))
        if counts:
            ops[name] = dict(counts)
        stage = STAGE.search(head)
        if stage:
            stages[stage[1]] += 1
            entry_points[name] = stage[1]
            # Keep the resource names, types, address spaces and indices together.
            signature = re.sub(r"\b\w+(?=\s*\[\[\s*(?:position|vertex_id|instance_id|stage_in)\b)", "_builtin", resolve(head))
            rules["entry/" + name] = canonical(signature)
            resources = SLOT.findall(head)
            if len(set(resources)) != len(resources):
                raise ValueError(f"duplicate binding in {name} at {line}")
            slots.update(kind for kind, _ in resources)
            rules["bindings/" + name] = resources
        group = ("provider" if name in PROVIDERS else "hit" if name in TABLES else
                 "period" if name in PERIOD else "arc49" if name in ARC else None)
        if group:
            rules[group + "/" + name] = canonical(resolve(head + "{" + body + "}"), local=True)
        if name in ARC_SITES:
            rules["arc49/" + name] = selected(body, ARC_SITES[name])
        if RT_SITES.search(body):
            rules["ray-call/" + name] = selected(body, RT_SITES)
        rt = RT_OP.findall(body)
        if rt:
            rules["ray-ops/" + name] = rt
        if ARC_SAMPLE.search(body):
            rules["paint-samples/" + name] = len(ARC_SAMPLE.findall(body))

    # A provider left in the file but disconnected from an entry is a regression.
    for key in list(rules):
        if not key.startswith("entry/"):
            continue
        name = key.split("/")[1]
        pending, seen = [name], set()
        while pending:
            fn = pending.pop()
            if fn not in seen:
                seen.add(fn)
                pending.extend(graph[fn] - seen)
        rules["reachable/" + name] = sorted(seen & PROVIDERS)
    rules["specialization/frame-reads"] = sorted(set(re.findall(
        r"\bg\.(sun\.w|climate\.x|atmosphere\.x)\b", re.sub(r"\s*\.\s*", ".", clean))))
    stats = dict(stages=dict(stages), slots=dict(slots), providers=len(PROVIDERS & functions.keys()),
                 intersections=RT_OP.findall(clean).count("intersect"),
                 paint_samples=len(ARC_SAMPLE.findall(clean)))
    return dict(rules=rules, functions=meta, stats=stats, ops=ops, entries=entry_points)


def inventory(obj):
    """Report the actual A1 entry and provider coverage, not a runtime claim."""
    rules = obj["rules"]
    entries = {
        name: dict(stage=stage, line=obj["functions"][name][1],
                   bindings=len(rules["bindings/" + name]), targets=rules["reachable/" + name])
        for name, stage in obj["entries"].items()
    }
    fixed = (PROVIDERS | ARC | ARC_SITES.keys()) & obj["functions"].keys()
    return dict(sha256=obj["sha256"], **obj["stats"], entries=entries,
                protected_lines={fn: obj["functions"][fn][1] for fn in sorted(fixed)})


def changes(a, b):
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def context(a, b):
    # Bound long generated source snippets while retaining the first differing token.
    if not (isinstance(a, str) and isinstance(b, str)):
        return [a, b]
    i = next((i for i, (p, q) in enumerate(zip(a, b)) if p != q), min(len(a), len(b)))
    return [v[max(0, i - 55):i + 85] for v in (a, b)]


def compare(a, b):
    mismatches = {}
    for key in changes(a["rules"], b["rules"]):
        pair = context(a["rules"].get(key), b["rules"].get(key))
        name = key.partition("/")[2]
        lines = [obj["functions"].get(name, (None, None))[1] for obj in (a, b)]
        mismatches[key] = dict(lines=lines, baseline=pair[0], candidate=pair[1])
    fns = [{k: v[0] for k, v in obj["functions"].items()} for obj in (a, b)]
    op_diff = {k: [a["ops"].get(k, {}), b["ops"].get(k, {})] for k in changes(a["ops"], b["ops"])}
    return dict(mismatches=mismatches, changed_functions=changes(*fns), operation_changes=op_diff)


def baseline(path):
    manifest = (path.parent / "A1.sha256").read_bytes()
    if sha256(manifest).hexdigest() != MANIFEST:
        raise ValueError("unexpected Sprint217 A1.sha256")
    result = {}
    for row in manifest.decode().splitlines():
        digest, name = row.split()
        data = (path / name).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError("baseline SHA-256 mismatch in " + name)
        obj = inspect(data.decode())
        obj["sha256"] = digest
        post, off = name == "post.metal", name == "apple.metal"
        expected = (1, 2, 4, 0, 0, 0) if post else (23, 29, 236, 6, 0, 2) if off else (23, 30, 286, 6, 6, 2)
        s = obj["stats"]
        got = (s["stages"]["vertex"], s["stages"]["fragment"], sum(s["slots"].values()),
               s["providers"], s["intersections"], s["paint_samples"])
        if expected != got:
            raise ValueError(f"reference parser incomplete for {name}, got {got}")
        if not post:
            for fn in ARC | ARC_SITES.keys():
                if not obj["rules"].get("arc49/" + fn):
                    raise ValueError(f"reference lacks Arc49 marker {name} {fn}")
        result[name] = obj
    return result


def candidate(path, reference):
    if not path.is_dir():
        return dict(path=str(path), status="error", error="directory missing")
    files = {}
    for name, a in reference.items():
        try:
            raw = (path / name).read_bytes()
            digest = sha256(raw).hexdigest()
            if digest == a["sha256"]:
                files[name] = dict(sha256=digest, status="identical")
                continue
            b = inspect(raw.decode())
            diff = compare(a, b)
            files[name] = dict(sha256=digest, stats=b["stats"], **diff,
                               status="mismatch" if diff["mismatches"] else "review")
        except (OSError, ValueError) as exc:
            files[name] = dict(status="error", error=str(exc))
    extra = sorted(p.name for p in path.glob("*.metal") if p.name not in reference)
    states = {v["status"] for v in files.values()}
    if extra:
        states.add("review")
    status = next(s for s in ("error", "mismatch", "review", "identical") if s in states)
    return dict(path=str(path), status=status, extra_sources_not_checked=extra, files=files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", nargs="*", type=Path, help="one or more paths with all seven .metal files")
    parser.add_argument("--baseline", type=Path, default=DEFAULT, help="A1 library directory, beside A1.sha256")
    parser.add_argument("--json", action="store_true", help="full evidence on stdout")
    args = parser.parse_args()
    try:
        ref = baseline(args.baseline)
    except (OSError, ValueError) as exc:
        print("Invalid reference: " + str(exc), file=sys.stderr)
        return 2
    rows = [candidate(p, ref) for p in args.candidates]
    if args.json:
        print(json.dumps(dict(scope="static MSL source only", baseline=str(args.baseline),
                              inventory={k: inventory(v) for k, v in ref.items()},
                              candidates=rows), indent=2, ensure_ascii=False))
    else:
        print(f"A1 {args.baseline}  7/7 SHA-256 verified, static MSL only")
        for name, item in ref.items():
            print(f'  {name}: {item["stats"]}')
        for row in rows:
            print(row["status"], row["path"], row.get("error", ""))
            for name, item in row.get("files", {}).items():
                if item["status"] == "identical":
                    continue
                print(" ", name, item["status"], item.get("error", ""),
                      ", ".join(item.get("mismatches", {})) or ", ".join(item.get("changed_functions", [])))
            if row.get("extra_sources_not_checked"):
                print("  extra sources not checked:", row["extra_sources_not_checked"])
    return max(({"identical": 0, "review": 0, "mismatch": 1, "error": 2}[r["status"]] for r in rows), default=0)


if __name__ == "__main__":
    sys.exit(main())
