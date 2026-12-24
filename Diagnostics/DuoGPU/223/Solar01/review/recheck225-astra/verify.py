from inspect_runs import *
for num in ('223','225'):
 for p in sorted((H/'runs'/num).iterdir()):
    if not (p/'acquisition.json').is_file():continue
    receipt=json.loads((p/'acquisition.json').read_text())
    run=json.loads((p/'run.json').read_text())
    assert run['run']==receipt['run']
    files=receipt['hashes']
    mismatch=[k for k,v in files.items() if sha(p/k)!=v]
    print(num,p.name,run['package'][:12],len(files),mismatch)
    assert not mismatch
