# O03 independent recompute of N03 (light CPU, read-only inputs). Usage: python3 -I -B o03.py
import csv, os, statistics as st, hashlib, itertools
N = "/Volumes/SkyArcStorage/Diagnostics/Metal217/nora/"
P = "Capture02-1-1-time-"
def rd(path):
    with open(path, newline="") as f: return list(csv.DictReader(f))
def raw(run):
    r = rd(N + run + "/raw.csv")
    return {int(x["frame"]): x for x in r}
def timing(run):
    t = {}
    for x in rd(N + run + "/q03_timing.csv"):
        if x["status"] != "ok": continue
        t.setdefault(int(x["frame"]), {})[x["phase"] + ":" + x["variant"]] = float(x["ms"])
    return t
def tot(run):
    return {f: v[[k for k in v if k.startswith("total")][0]] for f, v in timing(run).items() if any(k.startswith("total") for k in v)}
def pct(v, q):
    s = sorted(v); return s[max(0, min(len(s)-1, int(-(-q*len(s)//1)) - 1))]
out = []
def say(*a):
    s = " ".join(str(x) for x in a); print(s); out.append(s)

# ---------- 1. verify file: distance / ID / conservation / order-invariance
v = rd(N + P + "qall3/q03_verify.csv")
bad = ["lost","dup","spurious","oob","dist_bits","dist_tol","hitmiss","id_tie","id_other","narrow_id"]
uses = ["valid_facade","valid_kovik","valid_lake","valid_river","valid_tower","valid_windows","valid_glazing","valid_sea","valid_other"]
rows = [x for x in v if x["variant"] != "ALL"]
allr = [x for x in v if x["variant"] == "ALL"]
say("verify rows", len(rows), "ALL rows", len(allr), "variants", sorted({x["variant"] for x in rows}))
say("nonzero bad fields:", {b: sum(int(x[b]) for x in rows) for b in bad if sum(int(x[b]) for x in rows)})
say("max_diff_m max:", max(float(x["max_diff_m"]) for x in rows))
say("pass!=1:", sum(x["pass"] != "1" for x in rows), "ALL pass!=1:", sum(x["pass"] != "1" for x in allr), "ALL sig!=equal:", sum(x["sig0"] != "equal" for x in allr))
say("written!=valid:", sum(x["written"] != x["valid"] for x in rows))
say("sum(uses)!=valid:", sum(sum(int(x[u]) for u in uses) != int(x["valid"]) for x in rows))
q = [x for x in rows if x["variant"] in ("A'","B","C")]
say("queue arms queued+overflow!=valid:", sum(int(x["queued"]) + int(x["overflow"]) != int(x["valid"]) for x in q),
    "overflow>0:", sum(int(x["overflow"]) > 0 for x in q), "max_batch max:", max(int(x["max_batch"]) for x in q))
byf = {}
for x in rows: byf.setdefault(x["frame"], {})[x["variant"]] = x
diff_valid = sum(len({r["valid"] for r in d.values()}) > 1 for d in byf.values())
diff_sig = sum(len({(r["sig0"], r["sig1"]) for r in d.values()}) > 1 for d in byf.values())
say("frames with valid differing across arms:", diff_valid, " sig differing:", diff_sig)
z = [f for f, d in byf.items() if int(d["A"]["valid"]) == 0]
say("valid==0 frames:", len(z), (min(map(int, z)), max(map(int, z))) if z else "")
form = [d for f, d in byf.items() if int(f) >= 0]
say("formal rays per arm (A):", sum(int(d["A"]["valid"]) for d in form), " narrow:", sum(int(d["A"]["narrow"]) for d in form),
    " ref_hits:", sum(int(d["A"]["ref_hits"]) for d in form))
# order-invariance demonstration of the signature used by q03_check
M = 0xffffffff
def mix(h):
    h ^= h >> 16; h = (h * 0x85ebca6b) & M; h ^= h >> 13; h = (h * 0xc2b2ae35) & M; h ^= h >> 16; return h
def sig(pairs):
    s0 = s1 = 0
    for pix, (d, i) in pairs:
        h = mix(((pix * 0x9e3779b1) & M) ^ d); h = mix(h ^ ((i * 0x27d4eb2f) & M))
        s0 = (s0 + h) & M; s1 = (s1 + (mix((h + 0x165667b1) & M) ^ i)) & M
    return s0, s1
px = [(10, (0x43000000, 5)), (11, (0x43100000, 7)), (12, (0xffffffff & 0x7f7fffff, 0xffffffff))]
say("sig over execution orders identical:", len({sig(p) for p in itertools.permutations(px)}) == 1,
    "| sig after swapping results between pixels differs:", sig(px) != sig([(10, px[1][1]), (11, px[0][1]), px[2]]))

# ---------- 2. timing: same-code drift, A' vs A, full cost
runs = {"q002": "A", "q003": "A", "q105": "A", "q106": "Ap", "q107": "B", "q108": "C", "q109": "C", "q110": "B", "q111": "Ap", "q112": "A",
        "q213": "C", "q214": "B", "q215": "Ap", "q216": "A", "q217": "A", "q218": "Ap", "q219": "B", "q220": "C", "q321": "A", "q322": "Ap"}
name = {k: P + k + "q_" + m for k, m in runs.items()}
T, G, R = {}, {}, {}
for k, n in name.items():
    if not os.path.exists(N + n + "/ok"): continue
    T[k] = tot(n); R[k] = raw(n); G[k] = {f: float(x["gpu_ms"]) for f, x in R[k].items()}
F = range(0, 630)
say("\nrun  arm  bypass_mean  gpu_mean  gpu_P95  gpu_P99  alloc_peak_GB")
for k in T:
    b = [T[k][f] for f in F]; g = [G[k][f] for f in F]
    say(k, runs[k], f"{st.mean(b):.5f}", f"{st.mean(g):.4f}", f"{pct(g,.95):.3f}", f"{pct(g,.99):.3f}", f"{max(int(R[k][f]['allocated']) for f in F)/1e9:.3f}")
def keyset(k, f): return (R[k][f]["pending"],)
res = {}
for k in T:
    rs = rd(N + name[k] + "/resident.csv"); res[k] = {int(x["frame"]): x["keys"] for x in rs}
def md(a, b, src, strict=False):
    fr = [f for f in F if (not strict) or (res[a].get(f) == res[b].get(f) and R[a][f]["pending"] == R[b][f]["pending"])]
    return st.mean(src[a][f] - src[b][f] for f in fr), len(fr)
say("\nsame-code pairs (bypass ms | whole-cmd GPU ms | strict-matched bypass, frames)")
for a, b in [("q003", "q002"), ("q112", "q105"), ("q217", "q216"), ("q321", "q217"), ("q321", "q105"), ("q111", "q106"), ("q218", "q215"), ("q322", "q218"), ("q322", "q106"),
             ("q110", "q107"), ("q219", "q214"), ("q109", "q108"), ("q220", "q213")]:
    if a in T and b in T:
        x, _ = md(a, b, T); y, _ = md(a, b, G); z, n = md(a, b, T, True)
        say(f"{a}-{b} {runs[a]}/{runs[b]}: {x:+.5f} | {y:+.4f} | {z:+.5f} ({n})")
groups = [("fwd1", "q105", "q106", "q107", "q108"), ("rev1", "q112", "q111", "q110", "q109"), ("rev2", "q216", "q215", "q214", "q213"), ("fwd2", "q217", "q218", "q219", "q220")]
say("\ndirectional contrasts: bypass | whole-cmd GPU | gpu P95 diff")
for lab, i, j in [("A'-A", 2, 1), ("B-A'", 3, 2), ("C-B", 4, 3), ("B-A", 3, 1)]:
    xs, ys, ps = [], [], []
    for g in groups:
        a, b = g[i], g[j]
        xs.append(md(a, b, T)[0]); ys.append(md(a, b, G)[0]); ps.append(pct([G[a][f] for f in F], .95) - pct([G[b][f] for f in F], .95))
    say(lab, " ".join(f"{x:+.5f}" for x in xs), f"mean {st.mean(xs):+.5f} |", " ".join(f"{y:+.3f}" for y in ys), f"mean {st.mean(ys):+.4f} |", " ".join(f"{p:+.3f}" for p in ps))
if "q322" in T:
    x, _ = md("q322", "q321", T); y, _ = md("q322", "q321", G)
    say(f"round3 partial A'-A (q322-q321): bypass {x:+.5f} whole-cmd {y:+.4f}")
# phase sums and overlap in A' runs
for k in ["q106", "q111", "q215", "q218"]:
    t = timing(name[k]); e = st.mean(t[f]["enqueue:A'"] for f in F); d = st.mean(t[f]["drain:A'"] for f in F); tt = st.mean(T[k][f] for f in F)
    say(f"{k} A' enqueue {e:.5f} drain {d:.5f} sum {e+d:.5f} total {tt:.5f} sum-total {e+d-tt:+.6f}")
# share of bypass in whole-cmd and windowed A'-A
W = {"port": (6.18, 7.18), "dome": (8.60, 9.60), "lake": (14.3, 15.3), "east": (16.3, 17.3), "over": (17.8, 18.8), "exit": (18.8, 99)}
tf = {f: float(R["q105"][f]["t"]) for f in F}
say("\nA'-A bypass by window (4-group mean, all frames in window)")
for w, (lo, hi) in W.items():
    fr = [f for f in F if lo <= tf[f] < hi]
    d = st.mean(st.mean(T[g[2]][f] - T[g[1]][f] for f in fr) for g in groups)
    a = st.mean(st.mean(T[g[1]][f] for f in fr) for g in groups)
    say(f"{w} n={len(fr)} A={a:.4f} A'-A={d:+.5f}")
open("o03_checks.txt", "w").write("\n".join(out) + "\n")
