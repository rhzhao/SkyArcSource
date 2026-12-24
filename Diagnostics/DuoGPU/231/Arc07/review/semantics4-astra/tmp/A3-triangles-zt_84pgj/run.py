import sys, pathlib,json
sys.path.insert(0,'A3/v4')
import material_semantics_checker as v
v.JOBS_DIR=pathlib.Path('jobs')
r=v.analyze_d1_and_lock_a1_b2(pathlib.Path('output'))
print(json.dumps({'parent_check':r['a1_b2_l0_routes_audit']['A1'],'deployable':r['deployable_admitted_pages']}))
