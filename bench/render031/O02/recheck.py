"""O02 offline recheck. python3 -B recheck.py NEW_ALNUM_SUBDIR
Independent of BOUND/mirror.py: re-derives the Rust plan (f64) and the MSL coarse
start-cell selection (FP32, plain and fma-contracted) for the N02 witness, then
re-sums the 630-frame ginit/gproof3x/gaudit class.csv and derives proof rates.
Read-only on all inputs; writes only D/jobs/O02/<sub>/."""
import csv, sys, math, json
from pathlib import Path
from collections import defaultdict
import numpy as np
F = np.float32
D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
assert len(sys.argv) == 2 and sys.argv[1].isalnum()
out = D/'jobs/O02'/sys.argv[1]; out.mkdir()
res = {}

# --- 1. Rust plan (bounds.rs 107-158, f64) for local+far ---
PAD, RES = 0.05, 16
def plan(pts, fine=2.0):
    xs=[p[0] for p in pts]; zs=[p[2] for p in pts]
    c=fine*RES
    org=[math.floor((min(xs)-PAD)/c)*c-c, math.floor((min(zs)-PAD)/c)*c-c]
    n=[math.floor((max(xs)+PAD-org[0])/c)+2, math.floor((max(zs)+PAD-org[1])/c)+2]
    reach=max(abs(org[0]),abs(org[1]))+c*max(n)
    return dict(org=org,n=n,cells=n[0]*n[1],reach=reach,reach_ok=reach<fine*2**23)
local=[(-1,-1,10),(1,-1,10),(0,1,10)]; far=[(-600000,0,10),(-599999,0,10),(-600000,1,10)]
for name,pts in (('local',local),('add_far',local+far)):
    p=plan(pts); res['plan_'+name]=p
# --- 2. MSL coarse start (bounds.metal 160-163, 171-173), FP32 ---
def start_cell(ox, x, c=F(32)):
    plain=np.floor((F(x)-F(ox))/c)
    inv=F(1)/c
    fused=np.floor(F(np.float64(F(x))*np.float64(inv)+np.float64(F(-F(ox)*inv))))  # fma(x,1/c,-ox/c)
    return int(plain), int(fused)
g2=F(0.4)*F(0.05)
for name,ox in (('local',-64.0),('add_far',-600064.0)):
    rows=[]
    for j in range(8):
        for i in range(8):
            x=-3/128-i/2048
            cp,cf=start_cell(ox,x)
            x0=F(ox)+F(cp)*F(32)
            truecell=math.floor((x-ox)/32)
            inside=bool(F(x)>=x0-g2 and F(x)<=x0+F(32)+g2)
            rows.append((cp,cf,truecell,inside))
    res['msl_'+name]=dict(lanes=64, wrong_cell=sum(r[0]!=r[2] for r in rows), fma_wrong=sum(r[1]!=r[2] for r in rows), excluded_by_g2=sum(not r[3] for r in rows))
# FP32 safe-domain estimate: worst start-cell error = ulp/2 (px) + ulp/2 (px-ox) must be < g2
safe=[k for k in range(10,24) if 2**(k-23) < float(g2)]  # two half-ulps = one ulp at 2^k
res['coarse_start_safe_abs_coord_below']=2**max(safe)+0.0 if safe else None

# --- 3. 630-frame sums ---
def load(tag):
    S=defaultdict(lambda: defaultdict(int))
    for r in csv.DictReader(open(D/'nora'/f'Capture02-1-1-time-{tag}'/'class.csv')):
        f=int(r['frame'])
        if 0<=f<630:
            for k,v in r.items():
                if k not in ('frame','mode','group'): S[int(r['group'])][k]+=int(v)
    return S
g=load('ginit')
t=sum(g[k]['eligible'] for k in (1,2)); hit=sum(g[k]['opaque'] for k in (1,2))
empty_lanes=t-hit
res['ginit']=dict(scene_ray=g[0]['eligible'], target=t, first_hit=hit, first_empty=empty_lanes, changed=sum(g[k]['changed'] for k in (1,2)), relief_on_target=sum(g[k]['relief'] for k in (1,2)), building=sum(g[k]['building'] for k in (1,2)), hill=sum(g[k]['hill'] for k in (1,2)), aircraft=sum(g[k]['aircraft'] for k in (1,2)), miss=sum(g[k]['miss'] for k in (1,2)))
frames_px=1536*1081*630
for n in (4,8):
    a=load(f'gaudit{n}')[0]; c=load(f'gproof3{n}')[0]
    lanes_judged=a['complete']*n*n; saved=c['proved']*n*n
    groups=math.ceil(1536/n)*math.ceil(1081/n)*630
    res[f'side{n}']=dict(with_target=a['with_target'], complete=a['complete'], posthoc_empty_blocks=a['empty'], proved=c['proved'],
        lane_true=c['examples'], lanes_judged=lanes_judged, saved_first_queries=saved,
        block_proof_rate_vs_posthoc=c['proved']/max(a['empty'],1),
        lane_true_rate_in_complete=c['examples']/max(lanes_judged,1),
        saved_vs_all_first_empty=saved/empty_lanes, saved_vs_target=saved/t,
        judged_per_saved=lanes_judged/max(saved,1), dispatch_groups=groups, groups_per_saved=groups/max(saved,1),
        soundness_lanes_observed=saved, rule_of_three_lane_ub=3/max(saved,1), rule_of_three_block_ub=3/max(c['proved'],1),
        unchecked_true_lanes=c['examples']-saved, false_empty=c['false_empty'], id_error=c['id_error'], d_error=c['d_error'], distinct=c['distinct'], invalid=c['invalid'])
(out/'recheck.json').write_text(json.dumps(res,indent=1,ensure_ascii=False))
print(json.dumps(res,indent=1,ensure_ascii=False))
