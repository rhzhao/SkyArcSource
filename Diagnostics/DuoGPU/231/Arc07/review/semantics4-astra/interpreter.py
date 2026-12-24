"""Compare CLI results in normal mode and under the same python3 -B command with optimized environment."""
from util import *
res={}
def inspect_child(root,argv,mode):
    env=dict(os.environ,PYTHONOPTIMIZE=mode)
    p=subprocess.run(list(map(str,[sys.executable,'-B',*argv])),env=env,capture_output=True,text=True,cwd=root,timeout=180)
    log=(p.stdout+p.stderr).replace(str(root),'PRIVATE').strip().splitlines()
    return dict(rc=p.returncode,summary=log[-1][:500],status=[s for s in log if 'READONLY_VERIFY_OK' in s or 'matches_d1_parent_exact' in s])
for mode in ['0','1']:
    root=fresh('verify-env-C1');v=clone(root,'C1')
    dest=v/'tmp/n02-daylight.metal'
    s=dest.read_text()
    left,right=s.split('metal::float3 wall_finish_n02(',1)
    bad=left+'metal::float3 wall_finish_n02('+right.replace('q_18 * 11.0','q_18 * 12.0',1)
    assert bad!=s;dest.write_text(bad)
    old=trees(v)
    res['C1_changed_metal_OPTIMIZE_'+mode]=inspect_child(root,[v/'test_n02.py'],mode)
    assert trees(v)==old
    root=fresh('verify-env-A3');v=clone(root,'A3')
    jobs=root/'jobs'
    for name in ('A1/pages.csv','A1/p1_table.csv','A1/n01_required_error.csv','A1/summary31.csv','A1/routes.csv','B2/ability/pages.csv','B2/ability/visible31.json','B2/ability/routes.csv'):
        target=jobs/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(J/name,target)
        assert sha(target)==pins[J/name]
    src=jobs/'A1/routes.csv'
    row=b'L0,1,46,19,1453986,1492560,F,F,12858\n'
    assert src.read_bytes().count(row)==1
    src.write_bytes(src.read_bytes().replace(row,row.replace(b',46,',b',45,')))
    (root/'output').mkdir()
    driver=root/'driver.py'
    driver.write_text("""import json, sys, pathlib
sys.path.insert(0,'A3/v4')
import material_semantics_checker as checker
checker.JOBS_DIR=pathlib.Path('jobs')
r=checker.analyze_d1_and_lock_a1_b2(pathlib.Path('output'))
print(json.dumps(r['a1_b2_l0_routes_audit']['A1']))
print('deployable_admitted_pages',r['deployable_admitted_pages'])
""")
    res['A3_wrong_parent_OPTIMIZE_'+mode]=inspect_child(root,[driver],mode)
for job in ('C1_changed_metal','A3_wrong_parent'):
    assert res[job+'_OPTIMIZE_0']['rc']==1
print(json.dumps(res,indent=2))
