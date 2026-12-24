"""Run the archived E2 CPU transfer and mutants on v3 products. Check exactly six added sample points."""
import os,sys,contextlib,io,tempfile,hashlib,json,csv,struct
from pathlib import Path
assert __debug__
R=Path(__file__).resolve().parent;D=R.parents[1];A=R/'frozen/A3';C=R/'frozen/C1'
prev=D/'review/semantics2-astra'
shim=prev/'wall_witness.py'
g={'__file__':str(R/'cpu_transfer_v3.py')}
stream=io.StringIO()
with contextlib.redirect_stdout(stream):exec(compile(shim.read_text(),str(shim),'exec'),g)
data=json.loads(stream.getvalue())
assert (R/data['table']).read_bytes()==(prev/'all81.csv').read_bytes()
assert data['a3_match']==27 and data['mutations']==32 and not data['c1_different_from_cpu']
rows=g['rows'];names=[x for x in g['names'] if x.startswith(('m_','g_'))]
probes={
    'm_stagger40':('x_face',40,'m_stagger40_x_face'),
    'm_floor_projection':('flat',38,'m_floor_projection_flat'),
    'm_x_facing':('x_face',38,'m_x_facing_38'),
    'm_metal_flat_roof':('roof',45,'m_metal_flat_roof_45'),
    'm_fade_metal_far':('far',45,'m_fade_metal_far_45'),
    'm_fade_louver_far':('far',42,'m_fade_louver_far_42')}
assert set(probes)==set(data['blind_at_a3'])
summary=json.loads((A/'wall27_summary.json').read_bytes())['e2_6_supplementary_probes_verified']
assert set(summary)=={v[2] for v in probes.values()}
points=[('A3',k) for k in sorted(rows['A3','day'])]
extra=[(s,(m,0)) for s,m,_ in probes.values()]
def detections(points):
    return {n:sum(rows[scene,n][k]!=rows[scene,'day'][k] for scene,k in points) for n in names}
base=detections(points);extended=detections(points+extra)
assert len(points)==27 and len(extra)==6
assert sum(x>0 for x in base.values())==26 and min(extended.values())>0
details={}
for fault,(s,m,name) in probes.items():
    a=rows[s,'day'][m,0];b=rows[s,fault][m,0]
    assert a[3]==summary[name]['result_hex']
    assert a[3][:8]!=b[3][:8]
    details[fault]={'fixture':s,'nominal':m,'v3':summary[name]['result_hex'],'cpu_F':a[3],'cpu_mutant':b[3],'cpu_F_uv':a[4],'cpu_mutant_uv':b[4]}
    assert not base[fault]
# Hash the retained output table and CPU source to permit local rechecks.
report={'source_sha256':hashlib.sha256(g['cpp'].read_bytes()).hexdigest(),'table_sha256':hashlib.sha256(g['cpp'].with_name('all81.csv').read_bytes()).hexdigest(),'matched_A3':data['a3_match'],'C1_checks':data['checks'],'old27_detected':sum(bool(v) for v in base.values()),'new33_detected':sum(bool(v) for v in extended.values()),'detection_counts_27':base,'detection_counts_33':extended,'supplement':details}
print(json.dumps(report,indent=2))
