# O03 part 2: does A' beat A only where rays are sparse? + capture (MRT) overhead hint.
import csv, json, statistics as st
N = "/Volumes/SkyArcStorage/Diagnostics/Metal217/nora/"; P = "Capture02-1-1-time-"
def rd(p):
    with open(p, newline="") as f: return list(csv.DictReader(f))
def tot(run):
    return {int(x["frame"]): float(x["ms"]) for x in rd(N+run+"/q03_timing.csv") if x["phase"] == "total" and x["status"] == "ok"}
G = [("q105q_A","q106q_Ap"),("q112q_A","q111q_Ap"),("q216q_A","q215q_Ap"),("q217q_A","q218q_Ap")]
T = {r: tot(P+r) for g in G for r in g}
v = [x for x in rd(N+P+"qall3/q03_verify.csv") if x["variant"] == "A"]
V = {int(x["frame"]): x for x in v}
F = [f for f in range(630) if int(V[f]["valid"]) > 0]
out = []
def say(*a): s = " ".join(map(str, a)); print(s); out.append(s)
d = {f: st.mean(T[p][f]-T[a][f] for a, p in G) for f in F}
a = {f: st.mean(T[a][f] for a, p in G) for f in F}
n = {f: int(V[f]["valid"]) for f in F}
lake = {f: (int(V[f]["valid_lake"])+int(V[f]["valid_sea"]))/n[f] for f in F}
# rays per microsecond of A: crude density/efficiency proxy
def corr(x, y):
    mx, my = st.mean(x), st.mean(y); sx = sum((i-mx)**2 for i in x)**.5; sy = sum((j-my)**2 for j in y)**.5
    return sum((i-mx)*(j-my) for i, j in zip(x, y))/(sx*sy)
say("frames with rays:", len(F))
say("corr(A'-A, water share)", round(corr([d[f] for f in F], [lake[f] for f in F]), 3))
say("corr(A'-A, ray count)", round(corr([d[f] for f in F], [n[f] for f in F]), 3))
for lo, hi in [(0, .25), (.25, .5), (.5, .75), (.75, 1.01)]:
    fr = [f for f in F if lo <= lake[f] < hi]
    if fr: say(f"water share [{lo},{hi}) n={len(fr)} A={st.mean(a[f] for f in fr):.4f} A'-A={st.mean(d[f] for f in fr):+.5f} rel={st.mean(d[f] for f in fr)/st.mean(a[f] for f in fr):+.1%} rays/frame={st.mean(n[f] for f in fr):.0f}")
fr0 = [f for f in range(630) if int(V[f]["valid"]) == 0]
say(f"no-ray frames n={len(fr0)} A'-A={st.mean(st.mean(T[p][f]-T[a][f] for a,p in G) for f in fr0):+.5f} A={st.mean(st.mean(T[a][f] for a,p in G) for f in fr0):.5f}")
# capture overhead hint: MRT-capture runs vs uncaptured AA runs on same route/quality (different processes/times; indicative only)
def g(run):
    r = rd(N+run+"/raw.csv"); return st.mean(float(x["gpu_ms"]) for x in r if 0 <= int(x["frame"]) < 630), json.load(open(N+run+"/run.json")).get("route","")[:12], json.load(open(N+run+"/run.json")).get("exe","")[:12]
for run in ["A-1-1-time-base01","A-1-1-time-base02",P+"certbase_1_mrt",P+"certbase_6_mrt",P+"gmrt",P+"q105q_A",P+"q217q_A"]:
    try: m, ro, ex = g(run); say(f"{run}: gpu_mean {m:.4f} route {ro} exe {ex}")
    except Exception as e: say(run, "n/a", e)
open("o03b_checks.txt","w").write("\n".join(out)+"\n")
