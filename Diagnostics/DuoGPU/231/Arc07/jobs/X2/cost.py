"""Work and byte bounds from out/result.json. Not time: no weight here comes from hardware."""
import json, csv
from pathlib import Path
H = Path(__file__).resolve().parent; R = json.loads((H/'out/result.json').read_text())['cases']
PX = 1536*1081; rows = []
for k, r in R.items():
    V, Qf, Qs = r['visible_facade_pixels'], r['visible_facade_quads'], r['screen_quads']
    rows.append(dict(case=k, visible_px=V, forward_lanes=4*Qf, forward_helper=round(1-V/(4*Qf),4), resolve_lanes_if_quads=4*Qs,
        heavy_lane_ratio=round(Qs/Qf,4), heavy_lane_ratio_floor=round(V/(4*Qf),4),
        # X2 wins only if store+read per visible-quad lane costs less than this share of one F lighting lane
        breakeven_if_helpers_run_all=round(1-Qs/Qf,4), breakeven_if_helpers_already_dead=0.0,
        covered_after_facade_px=r['facade_shaded_then_covered']))
with open(H/'out/cost.csv','w',newline='') as f: w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
b = [('F',4,0),('G24',24,20),('G60',60,56)]
with open(H/'out/bytes.csv','w',newline='') as f:
    w = csv.writer(f); w.writerow(['layout','color_bytes_per_px','gbuffer_bytes_per_px','documented_limit_per_px','tile32_color_KiB','frame_gbuffer_MB','dram_if_memoryless_MB','dram_if_stored_and_loaded_MB'])
    for n, c, g in b: w.writerow([n, c, g, 128, c*1024/1024, round(PX*g/1e6,2), 0, round(2*PX*g/1e6,2)])
for p in ('cost','bytes'): print((H/f'out/{p}.csv').read_text())
