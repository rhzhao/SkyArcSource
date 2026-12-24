from pathlib import Path
import os,csv,json
out=Path(os.environ['DEL'])
C={'06':[],'40':[]}
for r in csv.DictReader((out/'data/shadow-points.csv').open()):
 C[r['id']].append([int(r['x']),int(r['y'])]+[round(float(r[k]),3) for k in 'camera_distance box_d tri_d layer2_tri_d all_tri_d native_188 native_159 balanced_188 balanced_159 world_x world_y world_z'.split()])
assert len(C['06'])==3795 and len(C['40'])==18376
for key,rows in C.items():assert len(set((x[0],x[1]) for x in rows))==len(rows)
(out/'shadows.html').write_text(Path('shadow-template.html').read_text().replace('/*probes*/{}',json.dumps(C,separators=(',',':'))))
