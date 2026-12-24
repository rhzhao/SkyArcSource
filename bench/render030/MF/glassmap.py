"""Sprint217 MF. Read-only map of the facade-glass module in the five generated MSL
libraries. No writes except stdout. python3 -B glassmap.py <dir with *.metal>"""
import hashlib, pathlib, re, sys, json
LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
ROOTS = ("facade_glass", "window_sky")
FN = re.compile(r"^(?P<ret>[\w:<>, ]+?) (?P<name>\w+)\(\n(?P<args>(?:    .*\n)*)\) \{\n(?P<body>(?:(?!^\}$).*\n)*)^\}$", re.M)
COUNT = {"sample": r"\.sample\(", "gather_or_read": r"\.(?:read|gather)\(",
         "rt": r"intersect\w*\(|intersector<", "sun.w": r"g\.sun\.w", "climate.x": r"g\.climate\.x",
         "atmosphere.x": r"g\.atmosphere\.x", "origin.w": r"g\.origin\.w", "optics.x": r"g\.optics\.x",
         "deriv": r"\b(?:dfdx|dfdy|fwidth)\(", "loop": r"while\(true\)", "discard": r"discard_fragment",
         "pow": r"metal::pow\(", "normalize": r"metal::normalize\("}

def parse(text):
    out = {}
    for m in FN.finditer(text):
        out[m["name"]] = dict(args=m["args"], body=m["body"], line=text.count("\n", 0, m.start()) + 1,
                              lines=m["body"].count("\n"), ret=m["ret"])
    return out

def calls(fns, name):
    body = fns[name]["body"]
    return sorted({c for c in re.findall(r"\b(\w+)\(", body) if c in fns and c != name})

def closure(fns, roots):
    seen, todo = [], list(roots)
    while todo:
        n = todo.pop()
        if n in seen or n not in fns: continue
        seen.append(n); todo += calls(fns, n)
    return sorted(seen)

def sha(s): return hashlib.sha256(s.encode()).hexdigest()[:12]

def main(d):
    d = pathlib.Path(d); lib = {}
    for l in LIBS:
        t = (d / (l + ".metal")).read_text(); lib[l] = (sha(t), parse(t), t)
    ref = lib["hardware"][1]
    print("## library sha / function count")
    for l in LIBS: print(l, lib[l][0], len(lib[l][1]))
    clo = closure(ref, ROOTS)
    print("\n## closure of", ROOTS, "in hardware:", len(clo), "functions,", sum(ref[n]["lines"] for n in clo), "body lines")
    hdr = ["fn", "line", "lines"] + list(COUNT) + ["args_sha"] + ["same5", "variants"]
    print("|".join(hdr))
    for n in clo:
        f = ref[n]
        hs = [sha(lib[l][1][n]["body"]) if n in lib[l][1] else "MISSING" for l in LIBS]
        groups = {}
        for l, h in zip(LIBS, hs): groups.setdefault(h, []).append(l)
        row = [n, f["line"], f["lines"]] + [len(re.findall(p, f["body"])) for p in COUNT.values()]
        row += [sha(f["args"]), len(groups) == 1, "/".join("+".join(v) for v in groups.values()) if len(groups) > 1 else "-"]
        print("|".join(map(str, row)))
    print("\n## call edges inside closure (hardware)")
    for n in clo: print(n, "->", ", ".join(calls(ref, n)) or "-")
    print("\n## callers of roots, per library (caller: call count)")
    for l in LIBS:
        fns = lib[l][1]
        for r in ROOTS + ("city_reflection", "sky_from"):
            who = {n: len(re.findall(r"\b%s\(" % r, f["body"])) for n, f in fns.items()}
            print(l, r, {k: v for k, v in who.items() if v})
    print("\n## entry points reaching roots (hardware)")
    t = lib["hardware"][2]
    entries = re.findall(r"^(fragment|vertex|kernel) \w+ (\w+)\(", t, re.M)
    # entry bodies are not matched by FN (different signature); scan raw text segments
    for kind, name in entries:
        i = t.index(" %s(" % name); j = t.find("\n}\n", i)
        seg = t[i:j]
        hit = sorted({c for c in re.findall(r"\b(\w+)\(", seg) if c in ref and set(closure(ref, [c])) & set(ROOTS)})
        if hit: print(kind, name, "via", hit)
    print("\n## whole-library differences vs hardware (function bodies)")
    for l in LIBS[1:]:
        fns = lib[l][1]
        diff = sorted(n for n in set(ref) | set(fns) if n not in ref or n not in fns or ref[n]["body"] != fns[n]["body"])
        print(l, len(diff), diff[:40])
    print("\n## clear-read totals per library (whole text)")
    for l in LIBS:
        print(l, {k: len(re.findall(COUNT[k], lib[l][2])) for k in ("sun.w", "climate.x", "atmosphere.x")})

if __name__ == "__main__":
    main(sys.argv[1])
