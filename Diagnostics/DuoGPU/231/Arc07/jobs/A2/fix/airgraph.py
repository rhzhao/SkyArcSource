#!/usr/bin/env python3
"""Read-only AIR text (.ll) audit. Compiles nothing, needs no device.

  airgraph.py graph FILE.ll ENTRY [OUT.csv]           reachable functions, hardware-query call graph, gate
  airgraph.py all A.ll B.ll                           is every function defined in A identical in B?
  airgraph.py same A.ll ENTRY_A B.ll ENTRY_B [new=old,...]   compare the two closures function by function
A row counts operations in the program text, never how often a lane runs them.
"""
import csv, re, sys
from collections import defaultdict

RT = {"intersect": "intersect", "reset_intersection_query": "query_reset", "next_intersection_query": "query_next"}


def load(path):
    f, order = {}, []
    for m in re.finditer(r'^define [^\n@]*@"?([^\s("]+)"?\([^\n]*\{\n(.*?)^\}', open(path).read(), re.M | re.S):
        f[m[1]] = m[0]
        order.append(m[1])
    return f


def short(n):
    m = re.match(r"_ZL?(\d+)", n)
    return n[m.end():m.end() + int(m[1])] if m else n


def calls(body):
    """(callee, line inside the function, 1 = define line)"""
    return [(m[1], i) for i, l in enumerate(body.split("\n"), 1)
            for m in re.finditer(r'\bcall\b[^@\n]*@"?([\w.$]+)"?\(', l)]


def closure(f, root):
    if root not in f:
        raise SystemExit(f"entry {root} is not defined")
    seen, q = [], [root]
    while q:
        n = q.pop(0)
        if n not in seen:
            seen.append(n)
            q += [c for c, _ in calls(f[n]) if c in f]
    return seen


def rt_ops(body):
    out = defaultdict(int)
    for c, _ in calls(body):
        m = re.match(r"air\.(\w+)\.", c)
        if m and m[1] in RT:
            out[RT[m[1]]] += 1
    return dict(out)


def blocks(body):
    b, cur = {"entry": []}, "entry"
    for i, l in enumerate(body.split("\n"), 1):
        m = re.match(r"(\d+|[\w.]+):", l)
        if m and i > 1:
            cur = m[1]
            b[cur] = []
        else:
            b[cur].append(l)
    return b


def gated(body, target):
    """True if every path to a call of `target` takes the not-helper edge."""
    b = blocks(body)
    nxt = {k: re.findall(r"label %([\w.]+)", "\n".join(v)) for k, v in b.items()}
    cut = None
    for k, v in b.items():
        m = re.search(r"%(\d+) = [^\n]*@air\.simd_is_helper_thread", "\n".join(v))
        if m:
            e = re.search(rf"br i1 %{m[1]}, label %([\w.]+), label %([\w.]+)", "\n".join(v))
            if e:
                cut = (k, e[2])
    if not cut:
        return False
    nxt[cut[0]] = [x for x in nxt[cut[0]] if x != cut[1]]
    seen, q = set(), ["entry"]
    while q:
        k = q.pop()
        if k not in seen:
            seen.add(k)
            q += nxt[k]
    return not any("@" + target + "(" in l for k in seen for l in b[k])


def graph(path, root, out=None):
    f = load(path)
    R = closure(f, root)
    reach = {n: set(closure(f, n)) for n in R}
    direct = {n: rt_ops(f[n]) for n in R}
    hot = {n for n in R if any(direct[k] for k in reach[n])}
    rows = []
    for n in R:
        if n not in hot:
            continue
        for op, k in direct[n].items():
            rows.append([short(n), "", op, k, ""])
        for c, line in calls(f[n]):
            if c in hot:
                g = "simd_is_helper_thread" in f[n] and gated(f[n], c)
                rows.append([short(n), line, "call " + short(c), 1, "not-helper edge only" if g else ""])
    total = defaultdict(int)
    for n in R:
        for op, k in direct[n].items():
            total[op] += k
    helper = [(short(n), [l for c, l in calls(f[n]) if "is_helper" in c]) for n in R if "simd_is_helper_thread" in f[n]]
    print(f"{path.split('/')[-1]} {root}: {len(R)} functions, RT text ops {dict(total)}, helper tests {helper}")
    grad = [(short(n), c.split('.')[1], l) for n in R for c, l in calls(f[n]) if re.match(r"air\.(dfdx|dfdy|fwidth|discard)", c)]
    imp = []                                       # sample ops whose explicit-LOD flag is false
    for n in R:
        for i, l in enumerate(f[n].split("\n"), 1):
            if "call" in l and "@air.sample" in l and re.search(r"<2 x i32> [^,]+(?:, i32 -?\d+>)?, i1 false,", l):
                imp.append((short(n), i))
    print("  derivatives:", grad)
    print("  implicit-LOD samples:", imp)
    if out:
        with open(out, "w", newline="") as h:
            w = csv.writer(h)
            w.writerow(["function", "ir_line", "edge_or_op", "text_count", "gate"])
            w.writerows(rows)
    return R, dict(total), rows


def norm(body, names):
    for new, old in names.items():
        body = body.replace(f"_Z{len(new)}{new}", f"_Z{len(old)}{old}").replace(f"@{new}(", f"@{old}(")
    return re.sub(r"!\d+|#\d+", "", body)


def same(a, ea, b, eb, names):
    A, B = load(a), load(b)
    x = {n: norm(A[n], names) for n in closure(A, ea)}
    y = {}
    for n in closure(B, eb):
        t = norm(B[n], names)
        y[re.search(r'@"?([^\s("]+)', t)[1]] = t
    diff = sorted(short(n) for n in x.keys() & y.keys() if x[n] != y[n])
    only = sorted(short(n) for n in x.keys() ^ y.keys())
    print(f"  {len(x)} vs {len(y)} reachable functions, changed {diff}, only on one side {only}")
    return diff, only


def everything(a, b):
    A, B = load(a), load(b)
    diff = sorted(short(n) for n in A if n not in B or norm(A[n], {}) != norm(B[n], {}))
    print(f"  {len(A)} functions of A, changed or missing in B {diff}, added in B {sorted(short(n) for n in B.keys() - A.keys())}")
    return diff


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "all":
        sys.exit(bool(everything(*a[1:])))
    if a and a[0] == "graph":
        graph(*a[1:])
    elif a and a[0] == "same":
        d, o = same(*a[1:5], dict(p.split("=") for p in a[5].split(",")) if len(a) > 5 else {})
        sys.exit(bool(d or o))
    else:
        raise SystemExit(__doc__)
