import json, sys, pathlib
sys.path.insert(0,'A3/v4')
import material_semantics_checker as checker
checker.JOBS_DIR=pathlib.Path('jobs')
r=checker.analyze_d1_and_lock_a1_b2(pathlib.Path('output'))
print(json.dumps(r['a1_b2_l0_routes_audit']['A1']))
print('deployable_admitted_pages',r['deployable_admitted_pages'])
