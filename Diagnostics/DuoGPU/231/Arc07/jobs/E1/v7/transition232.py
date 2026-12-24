"""Recreate pinned text transformations and a minimal v6-to-v7 delta without touching the originals."""
from cpu232 import *
from pathlib import Path

def run(out):
    assert out.parent.samefile(HERE/'samples')
    v6=HERE.parent/'samples/v6'
    inputs={};patch=[]
    for rel in a.PIN:
        base=(B/rel).read_text()
        name=Path(rel).name
        old=(v6/name).read_text()
        new=(out/name).read_text()
        assert new==a.patch(base,rel,'FN')
        assert (old==new)==(rel==a.SCENE)
        patch.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+rel,'b/'+rel,n=3))
        inputs[rel]={'source_sha256':a.PIN[rel],'v6_sha256':digest(v6/name),'v7_sha256':digest(out/name)}
    change=out/'delta-v6-v7.diff'
    change.write_text(''.join(patch))
    logs={}
    # Apply and reverse on isolated four-file replicas only. A patch
    # must not touch the original project or any other asset.
    for label,original,diff in [('v6',v6,change),('f230',B,out/'capture232.diff')]:
        folder=out/('patchcheck-'+label)
        folder.mkdir()
        logs[label]=[]
        for rel in a.PIN:
            file=folder/rel
            file.parent.mkdir(parents=True,exist_ok=True)
            src=original/(Path(rel).name if label=='v6' else rel)
            file.write_bytes(src.read_bytes())
        for reverse in (False,True):
            cmd=['/usr/bin/patch','--batch','-p1','-i',str(diff)]
            if reverse:cmd.append('-R')
            proc=subprocess.run(cmd,cwd=folder,text=True,capture_output=True)
            logs[label].append(dict(reverse=reverse,exit=proc.returncode,stdout=proc.stdout,stderr=proc.stderr))
            proc.check_returncode()
            for rel in a.PIN:
                expected=inputs[rel][('v6_sha256' if label=='v6' else 'source_sha256') if reverse else 'v7_sha256']
                assert digest(folder/rel)==expected
    stats=dict(inputs=inputs,tests=logs,assembly_same=True,reverse_restored=True,applications_built=False)
    (out/'patchcheck.json').write_text(json.dumps(stats,indent=2))
    print('four texts regenerated, both delta files applied and reversed')
if __name__=='__main__':
    name=sys.argv[1]
    assert name.isalnum()
    run(HERE/'samples'/name)
