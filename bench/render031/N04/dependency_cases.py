"""Negative controls on archived request/complete/keep events, not a renderer test."""
from pathlib import Path
import csv,json,sys
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
out=D/'jobs/N04'/sys.argv[1]
assert out.resolve().parent==D/'jobs/N04'
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
frames=rows(out/'frames.csv')
pairs={}
for suffix in ['30_1','30_2','free_1','free_2']:
    a,b=([r for r in frames if r['run']==f'A-{period}-1-stream-tile{suffix}' and int(r['frame'])>=0] for period in (0,1))
    assert len(a)==len(b)==630
    pairs[suffix]=[int(x['frame']) for x,y in zip(a,b) if x['active_hash']!=y['active_hash']]
run='A-1-1-stream-tile30_1'
events=rows(D/'nora'/run/'tile04_events.csv')
trace=[(int(x['adv']),x['event'],x['info']) for x in events if x['id']=='844' and 339<=int(x['adv'])<=340]
assert (339,'request','') in trace and (340,'complete','kept') in trace
assert any(x[1]=='upload' for x in trace)
# Inject a hypothetical revision between the request and completion.
# Changing the district footprint may alter the grove mask even for a stable terrain id.
base=dict(height=1,forest_mask=1,survey_suns=1,light=1,view=1)
cases=[]
for label,delta,effects in [
 ('add footprint',dict(forest_mask=2),'new region and receivers'),
 ('remove footprint',dict(forest_mask=2),'old region plus exposed geometry and receivers'),
 ('move footprint',dict(forest_mask=2),'swept area and both sets of receivers'),
 ('replace baked sun vectors',dict(survey_suns=2,light=2),'survey masks and light-dependent passes'),
 ('select existing sun channel',dict(light=2),'shading, shadows and reflections'),
 ('reverse camera',dict(view=2),'view, plan, mirrors, shading and visibility')]:
    new={**base,**delta}
    invalid=[k for k in ('height','forest_mask','survey_suns') if new[k]!=base[k]]
    cases.append(dict(change=label,recorded_keep_if_plan_fixed=True,invalid_mesh_dependencies=invalid,other_rechecks=effects))
with (out/'dependencies.json').open('x') as f:
    json.dump(dict(different_active_frames=pairs,run=run,tile=844,events=trace,scope='Offline hypothetical dependency changes only, no production update or drawing tested',cases=cases),f,indent=2)
