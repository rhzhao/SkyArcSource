# O03 part 3: is the band-local A' win larger than same-code drift in the same band?
import csv, statistics as st
N = "/Volumes/SkyArcStorage/Diagnostics/Metal217/nora/"; P = "Capture02-1-1-time-"
def rd(p):
    with open(p, newline="") as f: return list(csv.DictReader(f))
def tot(run): return {int(x["frame"]): float(x["ms"]) for x in rd(N+P+run+"/q03_timing.csv") if x["phase"]=="total" and x["status"]=="ok"}
V = {int(x["frame"]): x for x in rd(N+P+"qall3/q03_verify.csv") if x["variant"]=="A"}
raw = {int(x["frame"]): float(x["t"]) for x in rd(N+P+"q105q_A/raw.csv")}
F = [f for f in range(630) if int(V[f]["valid"])>0]
w = {f:(int(V[f]["valid_lake"])+int(V[f]["valid_sea"]))/int(V[f]["valid"]) for f in F}
band = [f for f in F if .5<=w[f]<.75]
dense = [f for f in F if w[f]>=.75]
out=[]
def say(*a): s=" ".join(map(str,a)); print(s); out.append(s)
say("band [0.5,0.75) time range s:", min(raw[f] for f in band), max(raw[f] for f in band))
names = ["q002q_A","q003q_A","q105q_A","q112q_A","q216q_A","q217q_A","q321q_A","q106q_Ap","q111q_Ap","q215q_Ap","q218q_Ap","q322q_Ap","q107q_B","q110q_B","q214q_B","q219q_B"]
T = {n: tot(n) for n in names}
for a,b in [("q003q_A","q002q_A"),("q112q_A","q105q_A"),("q217q_A","q216q_A"),("q321q_A","q217q_A"),("q111q_Ap","q106q_Ap"),("q218q_Ap","q215q_Ap"),("q322q_Ap","q218q_Ap"),("q110q_B","q107q_B"),("q219q_B","q214q_B")]:
    say(f"same-code {a}-{b}: band {st.mean(T[a][f]-T[b][f] for f in band):+.5f}  dense {st.mean(T[a][f]-T[b][f] for f in dense):+.5f}")
for a,p in [("q105q_A","q106q_Ap"),("q112q_A","q111q_Ap"),("q216q_A","q215q_Ap"),("q217q_A","q218q_Ap"),("q321q_A","q322q_Ap")]:
    say(f"A'-A {p}-{a}: band {st.mean(T[p][f]-T[a][f] for f in band):+.5f}  dense {st.mean(T[p][f]-T[a][f] for f in dense):+.5f}")
open("o03c_checks.txt","w").write("\n".join(out)+"\n")
