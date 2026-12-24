"""Independent ordinary CLI checks. Every invocation gets a new job copy, including negatives."""
from util import *
R3=D/'review/semantics3-astra'
res={'negatives':{},'positives':{},'source_integrity':{},'case_alias_samefile':True}
tested=[
    ('A3','verify_readonly','--out-dir','wall27_summary.json'),
    ('A3','material_semantics_checker','--out-dir','page_capabilities.csv'),
    ('A3','wall_counterexamples','--out-dir','wall27_counterexamples.csv'),
    ('C1','test_n02','--out-dir','wall_27_cases.csv'),
    ('C1','n02_candidate','--out-dir','tmp/n02-daylight.metal'),
    ('C1','wall_audit','--out-dir','wall_windows.csv'),
    ('C1','test_n02','--probe-cli','stale/keep_me.txt'),
    ('C1','test_n02','--test-safety','AuthorBox/keep_me.txt'),
]
for job,stem,flag,collision in tested:
    key=job+'/'+stem+':'+flag
    neg={}
    modes=['inside','child','lower','symlink','symlink_inner','collision']
    if stem=='verify_readonly':modes+=['existing_empty']
    if flag=='--out-dir':modes+=['fresh']
    if stem in ('wall_audit','test_n02') and flag=='--out-dir':modes+=['readonly']
    if flag=='--probe-cli':modes+=['clean_probe']
    for mode in modes:
        root=fresh('cli-'+stem+'-'+mode); v=clone(root,job)
        protected=v.parent if job=='A3' else v
        lower=protected.parent/protected.name.lower()
        if job=='C1': lower=root/'c1'/'v4'
        assert lower.samefile(protected)
        link=root/'via'; link.symlink_to(protected,target_is_directory=True)
        inner=root/'inner';inner.symlink_to(v/'tmp',target_is_directory=True)
        existing=root/'collision'
        marker=existing/collision
        marker.parent.mkdir(parents=True,exist_ok=True)
        marker.write_bytes(b'previous evidence\n')
        empty=root/'empty';empty.mkdir()
        requested={
            'inside':v,'child':v/'tmp'/'nested','lower':root/job.lower()/'v4'/'tmp'/'newcase',
            'symlink':link/('v4' if job=='A3' else '')/'tmp'/'newlink',
            'symlink_inner':inner/'nested','collision':existing,'existing_empty':empty,
            'fresh':root/'new-external' if job=='A3' else empty,
            'readonly':None,'clean_probe':root/'probe',
        }[mode]
        args=[flag,requested] if requested is not None else []
        before=trees(v); prior=trees(existing)
        if stem=='verify_readonly':
            rec=run(root,['/bin/bash',shproxy(root,v),*args])
        else:rec=py(root,v/(stem+'.py'),*args)
        assert trees(v)==before and trees(existing)==prior,(key,mode,rec)
        if mode in ('fresh','readonly','clean_probe'):
            assert rec['rc']==0,(key,mode,rec)
            if mode=='fresh':
                output=trees(requested)
                assert len(output)=={'verify_readonly':4,'material_semantics_checker':2,'wall_counterexamples':2,'test_n02':11,'wall_audit':4,'n02_candidate':9}[stem]
                for name in output:assert sha(requested/name)==pins[J/job/'v4'/name],(key,name)
                rec['matched']=sorted(output)
            if mode=='clean_probe':
                cases=sorted(p.name for p in requested.iterdir()); assert len(cases)==9
                rec['private_cases']=cases
            res['positives'][key+'/'+mode]=rec
        else:
            assert rec['rc']==2,(key,mode,rec)
            if mode in ['child','lower','symlink','symlink_inner']: assert not requested.exists()
            if mode=='existing_empty':assert not list(requested.iterdir())
            neg[mode]=rec
    res['source_integrity'][key]='all copied original bytes + mtimes and old sentinel preserved'
    res['negatives'][key]=neg
res['counts']={job:sum(len(v) for k,v in res['negatives'].items() if k.startswith(job+'/')) for job in ('A3','C1')}
print(json.dumps(res,indent=2))
