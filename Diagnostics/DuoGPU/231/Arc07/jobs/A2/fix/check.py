#!/usr/bin/env python3
"""Static source checks for the private HLP chain. No compiler."""
import csv, difflib, hashlib, re, sys
from pathlib import Path
J = Path(__file__).resolve().parent
sys.path.insert(0, str(J))
import hlp as H
ok = True
def want(n, x):
    global ok; ok &= bool(x); print("PASS" if x else "FAIL", n)
def strip(s): return re.sub(r"//[^\n]*", lambda m: " " * len(m[0]), s)
def funcs(s):
    r = {}; d = last = 0
    for m in re.finditer(r"[{};]", s):
        c, i = m[0], m.start()
        if c == "{":
            if d == 0: st, head = i, s[last:i]
            d += 1
        elif c == "}":
            d -= 1
            if d == 0:
                h = re.sub(r"__attribute__\(\(\w+\)\)", " ", head); k = re.search(r"\b(\w+)\s*\(", h)
                if k and not re.search(r"\bstruct\s+\w+\s*$", head) and "=" not in h.split("(")[0]:
                    assert k[1] not in r, k[1]
                    r[k[1]] = (last, st, i + 1)
                last = i + 1
        elif d == 0: last = i + 1
    return r
NUM = re.compile(r"(?<![\w.])(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?[fuh]?(?![\w.])")
src = (H.F / "daylight.metal").read_text(); O = {m: H.transform(src, "daylight", m) for m in H.MODES}
f0 = funcs(strip(src)); names = [c[0] for c in H.CHAIN]; new = [H.P + n for n in names]
entry = lambda s, fn: [n for n in fn if re.match(r"\s*(vertex|fragment|kernel)\b", s[fn[n][0]:fn[n][1]])]
calls = lambda s, fn: {n: {x for x in re.findall(r"\b(\w+)\s*\(", s[b:e]) if x in fn} for n, (a, b, e) in fn.items()}
def reach(c, r):
    seen, q = set(), [r]
    while q:
        n = q.pop()
        if n not in seen: seen.add(n); q += c[n]
    return seen
def deriv(t):
    bad = re.findall(r"\b(?:dfdx|dfdy|fwidth)\s*\(|\bsample_compare\s*\(|\bdiscard_fragment\b", t)
    return bad + ["implicit sample" for l in t.split("\n") if ".sample(" in l and "level(" not in l]
c0 = calls(strip(src), f0); on_path = {n for n in reach(c0, "facade_fs") if "facade_glass" in reach(c0, n)}
want(f"copied set equals every F function between facade_fs and facade_glass: {sorted(on_path)}", on_path == set(names))
for m, t in O.items():
    want(f"{m}: file on disk is the transform output", (J / "out" / f"daylight-{m}.metal").read_text() == t)
    want(f"{m}: F prefix is byte-identical", t.encode()[:len(src.encode())] == src.encode())
    s = strip(t); fn = funcs(s); c = calls(s, fn)
    want(f"{m}: added functions are exactly the six copies", set(fn) - set(f0) == set(new))
    want(f"{m}: one added entry {H.ENTRY}, {len(entry(strip(src), f0))} F entries kept", set(entry(s, fn)) - set(entry(strip(src), f0)) == {H.ENTRY})
    want(f"{m}: no F function reaches a copy", not any(x in reach(c, n) for n in f0 for x in new))
    want(f"{m}: private entry never falls back into an F original of the six", not reach(c, H.ENTRY) & set(names))
    tail = t[len(src):]
    back = tail.replace(H.P, "").replace(H.NEW, H.OLD)
    want(f"{m}: copies map back to the original bytes", back == H.BANNER + "\n".join(H.block(src, h) for _, h, _ in H.CHAIN))
    want(f"{m}: numeric literals unchanged, text and order", NUM.findall(strip(tail)) == [x for _, h, _ in H.CHAIN for x in NUM.findall(strip(H.block(src, h)))])
    want(f"{m}: no function constant, half or pragma added", not re.search(r"function_constant|\bhalf\b|#pragma|fast_math", tail))
    want(f"{m}: helper tests {tail.count('simd_is_helper_thread')} in copies, {src.count('simd_is_helper_thread')} in F", tail.count("simd_is_helper_thread") == (m == "HLP") and "is_helper" not in src)
d = [l for l in difflib.unified_diff(O["COPY"].splitlines(1), O["HLP"].splitlines(1), "COPY", "HLP") if l[0] in "+-" and l[:3] not in ("+++", "---")]
want("COPY to HLP is one line replaced by two", [l[0] for l in d] == ["-", "+", "+"])
s = strip(O["HLP"]); fn = funcs(s); c = calls(s, fn); g = s.index("simd_is_helper_thread"); tails = [("gate", s[g:fn["hlp_facade_glass"][2]])]
for n in new:
    a, b, e = fn[n]
    for k in re.finditer(r"\b(\w+)\s*\(", s[b:e]):
        if k[1] in new: tails.append((f"{n} after {k[1]}", s[b + k.end():e]))
bad = [(n, x) for n, t in tails for x in [deriv(t)] + [deriv(s[fn[k][1]:fn[k][2]]) for q in set(re.findall(r"\b(\w+)\s*\(", t)) & set(fn) for k in reach(c, q)] if x]
want(f"no gradient consumer or discard after the gate, {len(tails)} tails", not bad)
for l in H.UNCHANGED:
    t = (H.F / f"{l}.metal").read_text(); want(f"{l}: unchanged, no private entry", H.transform(t, l, "HLP") == t and H.ENTRY not in t)
for t, l, m, why in ((O["HLP"], "daylight", "HLP", "applied twice"), (src + " ", "daylight", "HLP", "one byte added"), (src, "dayligth", "HLP", "unknown library"),
                     (src, "daylight", "FC", "unknown mode"), ((H.F / "clear_dusk.metal").read_text(), "daylight", "HLP", "wrong library text")):
    try: H.transform(t, l, m); want("rejects " + why, 0)
    except ValueError: want("rejects " + why, 1)
line = lambda t, h: t[:t.index(h)].count("\n") + 1
with open(J / "added.csv", "w", newline="") as h:
    w = csv.writer(h); w.writerow(["added", "kind", "copied_from", "F_line", "line_COPY", "line_HLP", "changed_in_HLP"])
    for n, head, _ in H.CHAIN:
        new_head = head.replace(f" {n}(", f" {H.P}{n}(")
        w.writerow([H.P + n, "fragment entry" if n == "facade_fs" else "function", n, line(src, head), line(O["COPY"], new_head), line(O["HLP"], new_head), "gate" if n == "facade_glass" else "callee names only"])
for m in O: print("sha256", m, hashlib.sha256(O[m].encode()).hexdigest())
print("ALL PASS" if ok else "FAILED"); sys.exit(not ok)
