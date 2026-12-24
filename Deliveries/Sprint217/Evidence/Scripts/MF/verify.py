"""Sprint217 MF acceptance gate for MA (facade glass) / MB (swell) pure MSL patches.
Static, CPU only, read-only. Usage:
  python3 -B verify.py <dir with five .metal> <patch.py> <allowed,fn,names> [key]
patch.py exports apply(src:str)->str (or apply(src,key)). Exit 0 = pass."""
import hashlib, importlib.util, pathlib, re, sys
import glassmap as G
LIBS = G.LIBS
INV = {"tracer.intersect(": 5, "opaque.intersect(": 1, "intersection_query<triangle_data>": 1,
       "accept_any_intersection(true)": 2}
SAME = (r"\.sample\(", r"\b(?:dfdx|dfdy|fwidth)\(", r"\bfma\(", r"\bhalf\d?\b", r"#pragma", r"\bprecise::|\bfast::",
        r"discard_fragment", r"\[\[\w+[^\]]*\]\]", r"g\.sun\.w", r"g\.climate\.x", r"g\.atmosphere\.x",
        r"g\.origin\.w", r"g\.optics\.x", r"LOOP_IS_BOUNDED", r"noinline")
ENTRY = re.compile(r"^(?:fragment|vertex|kernel) .*\(\n(?:.*\n)*?\) \{$", re.M)
STRUCT = re.compile(r"^struct \w+ \{\n(?:.*\n)*?\};$", re.M)

def arity(args): return len([a for a in args.splitlines() if a.strip()])

def calls_ok(fns, name):
    bad = []
    body = fns[name]["body"]
    for m in re.finditer(r"\b(\w+)\(", body):
        c = m[1]
        if c not in fns: continue
        i = m.end(); depth = 1; n = 0; empty = True
        while depth:
            ch = body[i]
            if ch in "([{": depth += 1
            elif ch in ")]}": depth -= 1
            elif ch == "," and depth == 1: n += 1
            if depth and not ch.isspace(): empty = False
            i += 1
        got = 0 if empty else n + 1
        if got != arity(fns[c]["args"]): bad.append((c, got, arity(fns[c]["args"])))
    return bad

def check(orig, new, allowed):
    """orig/new: {lib: text}. Returns list of failures."""
    fail = []
    for l in LIBS:
        o, n = orig[l], new[l]; fo, fn = G.parse(o), G.parse(n)
        if set(fo) != set(fn): fail.append((l, "function set changed", sorted(set(fo) ^ set(fn))))
        changed = sorted(k for k in fo if k in fn and fo[k]["body"] != fn[k]["body"])
        if set(changed) - set(allowed): fail.append((l, "edited outside module", sorted(set(changed) - set(allowed))))
        if not changed: fail.append((l, "no change", []))
        for k in fo:
            if k in fn and (fo[k]["args"], fo[k]["ret"]) != (fn[k]["args"], fn[k]["ret"]): fail.append((l, "signature", k))
        if ENTRY.findall(o) != ENTRY.findall(n) or STRUCT.findall(o) != STRUCT.findall(n): fail.append((l, "entry/ABI/struct", []))
        for k, v in INV.items():
            if n.count(k) != v: fail.append((l, "RT invariant " + k, n.count(k)))
        for p in SAME:
            a, b = len(re.findall(p, o)), len(re.findall(p, n))
            if a != b: fail.append((l, "count drift " + p, (a, b)))
        for k in changed:
            bad = calls_ok(fn, k)
            if bad: fail.append((l, "call arity in " + k, bad))
        # outside the function bodies nothing may move
        strip = lambda t, f: G.FN.sub(lambda m: m["name"] if m["name"] in allowed else m[0], t)
        if strip(o, fo) != strip(n, fn): fail.append((l, "text outside allowed bodies changed", []))
    d, c = new["daylight"], new["clear_dusk"]
    if c != d.replace("g.sun.w", "0.24f").replace("g.climate.x", "0.0f").replace("g.atmosphere.x", "0.0f"):
        fail.append(("clear_dusk", "not equal to folded daylight (pipeline.rs:266 test)", []))
    fd, fh, fno = G.parse(d), G.parse(new["hardware"]), G.parse(new["nocturnal"])
    for a, b, skip in ((fh, fd, {"no_direct_sun", "at_night", "period_has"}), (fh, fno, {"at_night", "period_has"})):
        diff = sorted(k for k in a if k not in skip and a[k]["body"] != b.get(k, {}).get("body"))
        if diff: fail.append(("derivation", "period library drift", diff))
    return fail

def load(path):
    spec = importlib.util.spec_from_file_location("candidate", path); m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m); return m

def run(d, patch, allowed, key=None):
    d = pathlib.Path(d); orig = {l: (d / (l + ".metal")).read_text() for l in LIBS}
    before = {l: hashlib.sha256(orig[l].encode()).hexdigest() for l in LIBS}
    f = (lambda s: patch.apply(s, key)) if key else patch.apply
    new = {l: f(orig[l]) for l in LIBS}
    fail = check(orig, new, allowed)
    for l in LIBS:
        if f(orig[l]) != new[l]: fail.append((l, "not deterministic", []))
        try: f(new[l]); fail.append((l, "second application accepted", []))
        except Exception: pass
        if hashlib.sha256((d / (l + ".metal")).read_bytes()).hexdigest() != before[l]: fail.append((l, "input file modified", []))
    return fail

if __name__ == "__main__":
    out = run(sys.argv[1], load(sys.argv[2]), sys.argv[3].split(","), *sys.argv[4:5])
    for x in out: print("FAIL", *x)
    print("PASS" if not out else "FAILED %d" % len(out)); sys.exit(bool(out))
