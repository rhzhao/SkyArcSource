"""Read-only standalone v9 list verifier. Supply the externally retained digest."""
from pathlib import Path
import hashlib,json,re,sys

HERE=Path(__file__).resolve().parent
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(p):
    need(p.is_file() and not p.is_symlink() and p.stat().st_nlink==1 and p.resolve()==p,'Nonregular '+str(p))
    return hashlib.sha256(p.read_bytes()).hexdigest()
def listed(doc,pin):
    need(sha(doc)==pin,'Changed list '+doc.name)
    result={}
    for row in doc.read_text().splitlines():
        digest,name=row.split('  ',1)
        part=Path(name)
        need(not part.is_absolute() and '..' not in part.parts and part.as_posix()==name and
             name not in result and re.fullmatch('[0-9a-f]{64}',digest),'Malformed list member')
        need(sha(doc.parent/part)==digest,'Changed member '+name)
        result[name]=digest
    need(result,'Empty list')
    return result
def main(pin):
    inventory=listed(HERE/'handoff.sha256',pin)
    actual=set()
    for path in HERE.iterdir():
        if path.name in ('tmp','handoff.sha256'):continue
        need(not path.is_symlink(),'Linked output')
        if path.is_file():actual.add(path.name)
        else:
            need(path.name=='samples' and path.is_dir(),'Unexpected output')
            for child in path.rglob('*'):
                need(not child.is_symlink(),'Linked sample')
                if not child.is_dir():actual.add(child.relative_to(HERE).as_posix())
    need(set(inventory)==actual,'Incomplete or unexpected delivery')
    receipt=json.loads((HERE/'receipt.json').read_text())
    modules=listed(HERE/'module.sha256',receipt['module_sha256'])
    samples=listed(HERE/'samples.sha256',receipt['samples_sha256'])
    need(set(samples)=={k for k in actual if k.startswith('samples/')} and
         receipt['output_files']==len(samples) and receipt['byte_identical'] is True,'Incomplete sample replay')
    summary=json.loads((HERE/'samples/summary.json').read_text())
    for key in ('first','second'):
        result=receipt[key]
        need(result['returncode']==0 and json.loads(result['stdout'])==summary,'Receipt changed')
    need(summary['tests']==len(json.loads((HERE/'samples/checks.json').read_text())) and
         summary['checks_sha256']==samples['samples/checks.json'] and
         summary['series_sha256']==samples['samples/word-controls.json'],'Changed regression results')
    need(summary['assessment']=='indeterminate' and not any(summary[k] for k in
         ('grant_timing','install_permitted','identity_verified','repeat_F_checked','source_authenticated',
          'device_repeat_authenticated','full_day_compare_executed','actual_device_runs')),'Unexpected promotion')
    print(json.dumps(dict(handoff_sha256=pin,files=len(inventory),modules=len(modules),samples=len(samples),
                     checks=summary['tests'],grant_timing=False,assessment=summary['assessment']),sort_keys=True))
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python3 -B verify232.py external-handoff-sha256')
    main(sys.argv[1])
