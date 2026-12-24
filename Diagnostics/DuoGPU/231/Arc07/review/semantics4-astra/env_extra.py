"""Check whether an altered triangle count outside the author's embedded mutation anchor is reported in optimized Python."""
from util import *
results={}
for mode in ('0','1'):
    root=fresh('A3-triangles');v=clone(root,'A3')
    work=root/'jobs'
    for name in ('A1/pages.csv','A1/p1_table.csv','A1/n01_required_error.csv','A1/summary31.csv','A1/routes.csv','B2/ability/pages.csv','B2/ability/visible31.json','B2/ability/routes.csv'):
        p=work/name
        p.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(J/name,p)
        assert sha(p)==pins[J/name]
    p=work/'A1/routes.csv'
    s=p.read_bytes();a=b'L0,1,46,19,1453986,1492560,F,F,12858\n'
    assert s.count(a)==1
    p.write_bytes(s.replace(a,a.replace(b'12858',b'12857')))
    (root/'output').mkdir()
    launcher=root/'run.py'
    launcher.write_text("""import sys, pathlib,json
sys.path.insert(0,'A3/v4')
import material_semantics_checker as v
v.JOBS_DIR=pathlib.Path('jobs')
r=v.analyze_d1_and_lock_a1_b2(pathlib.Path('output'))
print(json.dumps({'parent_check':r['a1_b2_l0_routes_audit']['A1'],'deployable':r['deployable_admitted_pages']}))
""")
    results[mode]=py(root,launcher,env={'PYTHONOPTIMIZE':mode})
    if not results[mode]['rc']:results[mode]['summary']=json.loads(results[mode]['summary'])
assert results['0']['rc']==1 and 'BAD_TRIANGLES_OR_RANGE_ROWS' in results['0']['summary']
print(json.dumps(results,indent=2))
