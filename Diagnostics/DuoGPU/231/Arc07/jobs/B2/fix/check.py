"""Recount of constants/ AIR differences plus CPU controls. Reads existing AIR
and existing maclab images only. No compiler, GPU or engine."""
import csv, hashlib, json, multiprocessing as mp, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
import airdiff as A

H = Path(__file__).resolve().parent; D = H.parents[2]; C = H.parent / "constants"
LIBS = ("daylight", "clear_dusk"); LEVEL = ("identical", "symbol_or_placement", "same_graph_repeated_values", "operand_swap", "association_only", "flow_shape", "flow_shape_and_association", "unresolved")
NEW = {"f1_landscape": "n01_landscape", "f1_forward": "n01_forward", "district_paving": "n01_paving"}


def old_strip(s): return re.sub(r" #\d+", "", re.sub(r"!\w+(?:\.\w+)* !\d+|!\d+", "!", s))      # rule used by constants/check.py
def norm(s):
    s = s.replace("n01_facade_fs", "facade_fs")
    for k, v in NEW.items(): s = s.replace(f"_Z{len(v)}{v}", f"_Z{len(k)}{k}")
    return s


def resolved(ll):
    """Function text with attribute groups and metadata written out."""
    at = dict(re.findall(r"(?m)^attributes (#\d+) = (\{.*\})", ll)); md = dict(re.findall(r"(?m)^(!\d+) = (.*)", ll)); memo = {}
    def node(n, up=()):
        if n in up: return "self"
        if n not in memo or up: 
            t = re.sub(r"!\d+", lambda m: node(m[0], up + (n,)), md.get(n, "?"))
            if up: return t
            memo[n] = hashlib.sha1(t.encode()).hexdigest()[:12]
        return memo[n]
    return lambda s: re.sub(r"(?<!\w)#\d+", lambda m: at.get(m[0], "?"), re.sub(r"!\d+", lambda m: node(m[0]), s))


def closure(fs, root):
    seen, todo = [], [root]
    while todo:
        f = todo.pop()
        if f in seen or f not in fs: continue
        seen.append(f); todo += list(A.CALLS(fs[f]))
    return seen


def job(x): return x[:4] + (A.verdict(*x[4:]),)


def recount(pool):
    ll = {(l, a): (C / f"air/{l}-{a}.ll").read_text() for l in LIBS for a in ("F", "COPY", "TRUE", "UNUSED", "DUMMY", "FC")}
    fs = {k: A.functions(v) for k, v in ll.items()}; rs = {k: resolved(v) for k, v in ll.items()}
    strict = {}
    for l in LIBS:
        f = fs[l, "F"]; reach = closure(f, "facade_fs"); strict[l] = dict(reachable_from_facade_fs=len(reach))
        for a in ("COPY", "TRUE", "UNUSED"):
            g = fs[l, a]; own = {norm(k): g[k] for k in closure(g, "n01_facade_fs")}
            strict[l][a] = dict(originals=len(f), originals_text_and_metadata_equal=sum(rs[l, "F"](f[k]) == rs[l, a](g[k]) for k in f),
                                same_reach=set(own) == set(reach), chain_text_and_metadata_equal=sum(rs[l, "F"](f[k]) == norm(rs[l, a](own[k])) for k in reach))
    work = []
    for l in LIBS:
        f = fs[l, "F"]
        for a in ("DUMMY", "FC"): work += [(l, a, "original", k, f[k], fs[l, a][k], None) for k in f]
        g = fs[l, "FC"]
        for k in closure(g, "n01_facade_fs"): work.append((l, "FC", "p1_chain_true_folded", norm(k), f[norm(k)], norm(g[k]), True))
        g = fs[l, "TRUE"]
        for k in closure(g, "n01_facade_fs"): work.append((l, "TRUE", "p1_chain", norm(k), f[norm(k)], norm(g[k]), None))
    rows = []
    reach = {l: set(closure(fs[l, "F"], "facade_fs")) for l in LIBS}
    for (l, a, scope, k, v), w in zip(pool.imap(job, work, 8), work):
        x, y = A.OPS(w[4]), A.OPS(w[5]); fa = {q: y[q] - x[q] for q in A.FM if x[q] != y[q]}
        rows.append([l, a, scope, k, int(k in reach[l]), int(old_strip(w[4]) != old_strip(w[5])), v, sum(x.values()), sum(y.values()), json.dumps(fa) if fa else "", y["load"] - x["load"]])
    with open(H / "functions.csv", "w", newline="") as o:
        c = csv.writer(o, lineterminator="\n"); c.writerow("library build scope function reachable_from_facade_fs counted_as_changed_before verdict ops_F ops_build float_op_delta load_delta".split()); c.writerows(rows)
    out = defaultdict(dict)
    for l in LIBS:
        for a, scope in (("DUMMY", "original"), ("FC", "original"), ("FC", "p1_chain_true_folded"), ("TRUE", "p1_chain")):
            r = [x for x in rows if x[:3] == [l, a, scope]]; n = Counter(x[6] for x in r)
            out[l][f"{a}/{scope}"] = dict(functions=len(r), counted_as_changed_before=sum(x[5] for x in r), **{k: n[k] for k in LEVEL},
                symbol_only_among_old_count=sum(x[5] and x[6] in LEVEL[:2] for x in r), old_miss=sum((not x[5]) and x[6] not in LEVEL[:2] for x in r),
                names={k: [x[3] for x in r if x[6] == k] for k in LEVEL[2:]})
    return strict, out


# ------------------------------------------------------------- classifier controls
def controls():
    t = A.functions((C / "air/daylight-F.ll").read_text()); f = t[next(k for k in t if "facade_glass" in k)]; res = {}
    def one(name, want, a, b):
        assert name == "same text" or a != b, name
        got = A.verdict(a, b); assert got in want, (name, got); res[name] = got
    ren = re.sub(r"%(\d+)", lambda m: f"%{int(m[1]) + 4000}" if int(m[1]) > 18 else m[0], f); ren = re.sub(r"(?m)^(\d+):", lambda m: f"{int(m[1]) + 4000}:", ren)
    head = "  %74 = fmul fast <3 x float> %67, %61\n  %75 = fmul fast <3 x float> %74, %70\n"; assert f.count(head) == 1
    # %74 has a second user further down, so the regrouped copy must keep it alive
    loose = f.replace(head, "  %9001 = fmul fast <3 x float> %70, %61\n" + head.replace("%74, %70", "%9001, %67"))
    slow = lambda s: s.replace("%74 = fmul fast", "%74 = fmul").replace("%75 = fmul fast", "%75 = fmul").replace("%9001 = fmul fast", "%9001 = fmul")
    sym = {"symbol_or_placement"}; bad = {"unresolved"}
    one("same text", {"identical"}, f, f)
    one("rename every value and block", sym, f, ren)
    one("drop metadata and attributes", sym, f, re.sub(r" #\d+", "", re.sub(r", !\w+ !\d+", "", f)))
    one("swap two independent lines", sym, f, f.replace("  %62 = fmul fast float %57, 0xBFBAE147A0000000\n  %63 = fmul fast float %59, 0xBFC47AE140000000\n", "  %63 = fmul fast float %59, 0xBFC47AE140000000\n  %62 = fmul fast float %57, 0xBFBAE147A0000000\n"))
    one("compute one value twice", {"same_graph_repeated_values"}, f, f.replace(head, "  %9074 = fmul fast <3 x float> %67, %61\n" + head.replace("%74, %70", "%9074, %70")))
    one("swap factors of one product", {"operand_swap"}, f, f.replace("%74 = fmul fast <3 x float> %67, %61", "%74 = fmul fast <3 x float> %61, %67"))
    one("regroup fast product", {"association_only"}, f, loose)
    one("regroup but let the second user see the new product", bad, f, f.replace(head, head.replace("%67, %61", "%70, %61").replace("%74, %70", "%74, %67")))
    one("regroup product without fast", bad, slow(f), slow(loose))
    one("swap operands of a subtraction", bad, f, f.replace("%77 = fsub fast <3 x float> %54, %76", "%77 = fsub fast <3 x float> %76, %54"))
    one("change one constant bit", bad, f, f.replace("float %57, 0xBFBAE147A0000000", "float %57, 0xBFBAE147C0000000"))
    one("replace product by sum", bad, f, f.replace("%74 = fmul fast <3 x float> %67", "%74 = fadd fast <3 x float> %67"))
    m = re.search(r"br i1 (%\d+), label (%\d+), label (%\d+)", f)
    one("swap branch targets", {"flow_shape", "unresolved"}, f, f.replace(m[0], f"br i1 {m[1]}, label {m[3]}, label {m[2]}", 1))
    g = t[next(k for k in t if "f1_forward" in k)]; m = re.search(r"(?m)^  (%\d+) = fcmp fast oeq ([^\n]*)\n  br i1 \1, label (%\d+), label (%\d+)", g)
    one("invert test and swap targets", sym, g, g.replace(m[0], f"  {m[1]} = fcmp fast une {m[2]}\n  br i1 {m[1]}, label {m[4]}, label {m[3]}"))
    r = t[next(k for k in t if "10nativeHit" in k or "9nativeHit" in k)]; line = next(l for l in r.split("\n") if "intersect" in l and "call" in l)
    one("issue one ray call twice", {"flow_shape", "unresolved"}, r, r.replace(line, re.sub(r"%\d+ =", "%9002 =", line, 1) + "\n" + line, 1))
    try: A.verdict(r, r.replace(line + "\n", "", 1)); raise SystemExit("broken IR accepted")
    except ValueError: res["drop one ray call, result undefined"] = "rejected"
    fc = A.functions((C / "air/daylight-FC.ll").read_text()); k = next(x for x in fc if "n01_forward" in x); o = next(x for x in t if "f1_forward" in x)
    res["FC f1_forward, constant folded true"] = A.verdict(t[o], norm(fc[k]), True); res["FC f1_forward, constant folded false"] = A.verdict(t[o], norm(fc[k]), False)
    return res


# ------------------------------------------------------------- what regrouping can do
def arithmetic():
    r = np.random.default_rng(231); n = 1 << 21; f = np.float32; u = lambda a, b: r.uniform(a, b, n).astype(f)
    a, b, c, d = u(.6, 1.1), u(.3, 1.2), u(0, 1.5), u(0, 1)               # %67 %61 %70 %73 in facade_glass, assumed ranges
    p, q, s = ((a * b) * c) * d, ((c * b) * a) * d, ((b * a) * c) * d
    ulp = np.abs(p.view(np.int32).astype(np.int64) - q.view(np.int32))
    def out(x):
        x = np.maximum(x * f(1.02), f(0)); y = np.clip((x * (f(2.51) * x + f(.03))) / (x * (f(2.43) * x + f(.59)) + f(.14)), 0, 1).astype(np.float64)
        return np.rint(255 * np.where(y <= .0031308, 12.92 * y, 1.055 * y ** (1 / 2.4) - .055)).astype(int)
    e = np.abs(out(p) - out(q))
    return dict(samples=n, swap_factors_different=int((p.view(np.int32) != s.view(np.int32)).sum()), regroup_different=int((ulp > 0).sum()), regroup_max_ulp=int(ulp.max()),
                eight_bit_different=int((e > 0).sum()), eight_bit_max_step=int(e.max()))


# ------------------------------------------------------------- how often was each image seen
def digest(p): return p, hashlib.sha256(p.read_bytes()).hexdigest()


def samples(pool):
    runs = ["r2b-f", "r2b-f2", "r2b-f3", "r2p-f", "r2p-f2", "r2c-f", "r2c-f2", "ff123-a", "ff123-b", "ff123-c", "ff8-a", "ff8-b", "r2p-p1a", "r2p-p1b"]
    files = [p for r in runs for p in sorted((D / "maclab" / r).glob("*.bgra")) if r.startswith("ff8") or p.name[:3] in ("211", "325", "490", "565", "610")]
    got = defaultdict(list)
    for p, h in pool.imap(digest, files, 4): got[p.parent.name, p.name[:3]].append(h)
    rows = []
    for s in ("211", "325", "490", "565", "610"):
        f = [h for r in runs[:-2] for h in got[r, s]]; main, n = Counter(f).most_common(1)[0]
        x = got["r2p-p1b", s]; y = got["r2p-p1a", s]
        rows.append(dict(serial=s, f_images=len(f), f_processes=sum(bool(got[r, s]) for r in runs[:-2]), f_off_majority=len(f) - n, p1b_images=len(x), p1b_differs=sum(h != main for h in x), p1b_seen_in_any_F=int(any(h in f for h in x)), p1a_images=len(y), p1a_differs=sum(h != main for h in y)))
    draws = {}
    for r in ("r2p-p1a", "r2p-p1b"):
        d = defaultdict(list)
        for x in csv.DictReader(open(D / f"maclab/{r}/draws.csv")): d[x["serial"]].append((x["page"], x["alternate"]))
        draws[r] = {s: dict(draws=len(v), alternate=sum(a == "1" for _, a in v), page19=sum(p == "19" for p, _ in v), drawn_switches=sum(a[1] != b[1] for a, b in zip(v, v[1:]))) for s, v in d.items()}
    with open(H / "samples.csv", "w", newline="") as o:
        w = csv.DictWriter(o, rows[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    return rows, draws


if __name__ == "__main__":
    with mp.get_context("fork").Pool(6) as pool:
        img = None; ctl = pool.apply_async(controls); ari = pool.apply_async(arithmetic)
        strict, count = recount(pool); rows, draws = samples(pool); ctl, ari = ctl.get(), ari.get()
    out = dict(strict=strict, recount=count, controls=ctl, arithmetic=ari, samples=rows, draws=draws)
    (H / "check.json").write_text(json.dumps(out, indent=1) + "\n")
    for l in LIBS:
        print(l, strict[l])
        for k, v in count[l].items(): print("  ", k, {a: b for a, b in v.items() if a != "names"})
        print("   p1 chain:", {k: [x[:22] for x in v] for k, v in count[l]["FC/p1_chain_true_folded"]["names"].items()})
    print(json.dumps(ctl, indent=1)); print(ari); print(*rows, sep="\n"); print(draws)
