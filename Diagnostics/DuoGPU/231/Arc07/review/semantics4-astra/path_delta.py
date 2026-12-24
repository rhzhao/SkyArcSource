"""Same parent path requested through a symlink by both CLIs. All contents disposable."""
from util import *
res={}
for stem,files in [('wall_counterexamples',['wall27_counterexamples.csv','wall27_summary.json']),('material_semantics_checker',['page_capabilities.csv','checker_selftest.json']),('verify_readonly',[]),('n02_candidate',[])]:
    job='C1' if stem=='n02_candidate' else 'A3'
    root=fresh('links-'+stem)
    v=clone(root,job)
    ext=root/'outside'; ext.mkdir()
    link=ext/'view'
    link.symlink_to(v/'tmp',target_is_directory=True)
    target=link/'..'
    assert target.samefile(v) and Path(os.path.abspath(target)).samefile(ext)
    # Simulate old output evidence by writing markers into our disposable copies only.
    for name in files:(v/name).write_text('prior private artifact '+name+'\n')
    before=trees(v)
    if stem=='verify_readonly':
        r=run(root,['/bin/bash',shproxy(root,v),'--out-dir',target])
    else:
        r=py(root,v/(stem+'.py'),'--out-dir',target)
    after=trees(v)
    changed={k:{'before':before[k][1],'after':after[k][1],'matches_frozen':after[k][1]==pins[J/job/'v4'/k]} for k in before if before[k]!=after[k]}
    r.update(changed=changed,created=sorted(set(after)-set(before)),actual_target_is_script_dir=True,lexically_checked_dir='outside',outside_files=sorted(trees(ext)))
    if files:
        assert r['rc']==0 and set(changed)==set(files) and all(x['matches_frozen'] for x in changed.values()),r
    else:
        assert r['rc']==2 and not changed and not r['created'],r
    res[stem]=r
print(json.dumps(res,indent=2))
