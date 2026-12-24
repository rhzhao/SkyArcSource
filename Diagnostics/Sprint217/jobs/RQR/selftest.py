"""RQR self-test.  Lightweight CPU only:  TMPDIR=<this dir>/tmp python3 -B selftest.py
Reads M03stable read-only, never writes outside this directory."""
import hashlib, importlib.util, random, struct, sys, json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
M03 = pathlib.Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/proof/M03stable")
PATCH = pathlib.Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/RQR/patch.py")
spec = importlib.util.spec_from_file_location("rqr_patch", PATCH)
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)

fails = []
def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond: fails.append(msg)

FIVE = ["hardware", "daylight", "clear_dusk", "nocturnal", "night"]
TWO = ["apple", "post"]
src = {n: (M03 / f"{n}.metal").read_text() for n in FIVE + TWO}
sums = dict(l.split()[::-1] for l in (M03 / "SHA256SUMS").read_text().splitlines() if l.strip())
for n in FIVE + TWO:
    check(hashlib.sha256(src[n].encode()).hexdigest() == sums[f"{n}.metal"], f"{n} input digest = SHA256SUMS")

out = {}
COUNTS = ["tracer.intersect(", "opaque.intersect(", "intersection_query<triangle_data>",
          "forced_opacity::non_opaque", "commit_triangle_intersection(", "accept_any_intersection(true)",
          "g.sun.w", "g.climate.x", "g.atmosphere.x", ".sample(", ".read(", "noinline",
          "primitive_acceleration_structure nativeScene", "primitive_acceleration_structure nativeRelief",
          "primitive_acceleration_structure nativeVehicle", "reflectedHit("]
report = {}
for n in FIVE:
    a = P.apply(src[n]); b = P.apply(src[n])
    out[n] = a
    check(a == b and a != src[n], f"{n} applied, deterministic")
    pre, post = src[n].split(P.OLD)
    check(a.startswith(pre) and a.endswith(post), f"{n} bytes outside reflectedHit unchanged")
    check(a.replace(P.NEW, P.OLD) == src[n], f"{n} inverse replacement restores original bytes")
    c = {k: (src[n].count(k), a.count(k)) for k in COUNTS}
    report[n] = c
    for k, (x, y) in c.items():
        want = 0 if k == "opaque.intersect(" else x
        check(y == want, f"{n} count {k!r} {x}->{y}" + (" (expected deviation from pipeline.rs:283)" if k == "opaque.intersect(" else ""))
    check("distance == closest && candidate < index" in a, f"{n} tie expression present (pipeline.rs:286)")
    try:
        P.apply(a); check(False, f"{n} second apply refused")
    except ValueError:
        check(True, f"{n} second apply refused")
for n in TWO:
    check(P.apply(src[n]) is src[n] or P.apply(src[n]) == src[n], f"{n} returned unchanged")
check(out["clear_dusk"] == out["daylight"].replace("g.sun.w", "0.24f").replace("g.climate.x", "0.0f")
      .replace("g.atmosphere.x", "0.0f"), "clear_dusk == daylight specialization still holds after patch")
check(out["hardware"] != out["daylight"] and out["hardware"] != out["night"], "hardware differs from daylight/night")
for bad, label in [(src["hardware"] + " ", "trailing space"), (src["hardware"].replace("0.002f", "0.003f", 1), "band drift"),
                   ("", "empty"), (src["apple"] + "\n", "apple drift"), (b"x", "bytes")]:
    try:
        P.apply(bad); check(False, f"refuse {label}")
    except ValueError:
        check(True, f"refuse {label}")

# ---- semantic model (FP32) ------------------------------------------------
def f32(x): return struct.unpack("f", struct.pack("f", x))[0]
def lexmin(cands):
    best = None
    for t, i in cands:
        if best is None or t < best[0] or (t == best[0] and i < best[1]): best = (t, i)
    return best
def hw_range(cands, lo, hi): return [(t, i) for t, i in cands if lo <= t <= hi]  # inclusive assumption
def original(cands, bound, bias, rng, opaque_dist=None):
    hi = f32(max(bound, f32(bias + 0.001)))
    inr = hw_range(cands, bias, hi)
    if not inr: return (bound, -1.0)
    d0 = min(t for t, _ in inr)
    p0 = rng.choice([i for t, i in inr if t == d0])          # hardware tie pick is unspecified
    if opaque_dist: d0 = opaque_dist(d0)
    lo2, hi2 = f32(max(bias, f32(d0 - 0.002))), f32(min(hi, f32(d0 + 0.002)))
    best = (d0, p0)
    for t, i in hw_range(cands, lo2, hi2):
        if t < best[0] or (t == best[0] and i < best[1]): best = (t, i)
    return (best[0], float(best[1]))
def single(cands, bound, bias):
    hi = f32(max(bound, f32(bias + 0.001)))
    b = lexmin(hw_range(cands, bias, hi))
    return (bound, -1.0) if b is None else (b[0], float(b[1]))

rng = random.Random(217)
N = 200000; diff = 0; kinds = {"tie": 0, "near": 0, "edge_hi": 0, "edge_lo": 0, "miss": 0}
for k in range(N):
    bias = f32(rng.choice([0.11, 0.11, 0.58, 0.07])); bound = f32(rng.choice([rng.uniform(0, 3200), 1150.0, 500.0, 0.05]))
    m = rng.randint(0, 12); cands = []
    for j in range(m):
        t = f32(rng.uniform(0, 3300)); cands.append((t, rng.randrange(1 << 20)))
    if cands and rng.random() < .4:  # coplanar ties
        t, _ = rng.choice(cands); cands.append((t, rng.randrange(1 << 20))); kinds["tie"] += 1
    if cands and rng.random() < .3:  # within band but not tie
        t, _ = rng.choice(cands); cands.append((f32(t + rng.uniform(-.002, .002)), rng.randrange(1 << 20))); kinds["near"] += 1
    if rng.random() < .1:
        cands.append((f32(max(bound, f32(bias + .001))), rng.randrange(1 << 20))); kinds["edge_hi"] += 1
    if rng.random() < .1:
        cands.append((f32(bias), rng.randrange(1 << 20))); kinds["edge_lo"] += 1
    o = original(cands, bound, bias, rng); s = single(cands, bound, bias)
    if s[1] < 0: kinds["miss"] += 1
    if o != s: diff += 1
check(diff == 0, f"model: {N} random rays, exact HW distances, single == original (diffs={diff}) {kinds}")

# counter-example A: intersector and query report different FP32 distance for the same triangle
cands = [(f32(100.0), 7), (f32(100.0), 3)]
o = original(cands, 1150.0, f32(.11), random.Random(1), opaque_dist=lambda d: f32(d) + 2 ** -16)
s = single(cands, 1150.0, f32(.11))
print("counterA original", o, "single", s)
check(o[1] == s[1] and o[0] == s[0], "counterA (intersector distance 1ulp-ish high): id same, distance same (band re-finds tri)")
o = original(cands, 1150.0, f32(.11), random.Random(1), opaque_dist=lambda d: f32(d) - 2 ** -16)
print("counterA' original", o, "single", s)
check(o == (f32(100.0) - 2 ** -16, 7.0) and s == (f32(100.0), 3.0), "counterA' recorded divergence: intersector distance below query distance -> original keeps intersector's (d0,p0) even if p0 is the larger tie id; single returns query (100,3)")
caveat_A = o[0] != s[0]
# counter-example B: opaque intersector not the true minimum by > band (would be a HW bug)
cands = [(f32(50.0), 9), (f32(100.0), 1)]
class Fake(random.Random): pass
def orig_wrong():
    hi = 1150.0; d0, p0 = f32(100.0), 1
    best = (d0, p0)
    for t, i in hw_range(cands, f32(d0 - .002), f32(d0 + .002)):
        if t < best[0] or (t == best[0] and i < best[1]): best = (t, i)
    return (best[0], float(best[1]))
print("counterB original(opaque wrong)", orig_wrong(), "single", single(cands, 1150.0, .11))

json.dump({"counts": report, "model_rays": N, "model_diffs": diff, "kinds": kinds,
           "counterA_low_distance_differs": caveat_A, "fails": fails},
          open(HERE / "selftest.json", "w"), indent=1)
print("FAILS", len(fails)); sys.exit(1 if fails else 0)
