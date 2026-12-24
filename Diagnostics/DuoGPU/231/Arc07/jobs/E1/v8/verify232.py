"""Offline read-only handoff verifier. Supply the independently retained SHA-256."""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parent
MODULES=set('archive231.sha256 archive_controls.py chronology232.py collect232.py compare232.py '
            'controls232.py fixtures232.py photos228-230.sha256 replay232.py route230.json '
            'sources232.py uniforms232.py verify232.py'.split())

def require(value,why):
    if not value:raise ValueError(why)

def checked(path,pin):
    require(path.is_file() and not path.is_symlink() and path.resolve()==path.absolute() and
            path.stat().st_nlink==1,'Not a regular input '+str(path))
    data=path.read_bytes()
    require(hashlib.sha256(data).hexdigest()==pin,'Digest mismatch '+str(path))
    return data

def manifest(name,pin):
    files={}
    for line in checked(ROOT/name,pin).decode().splitlines():
        digest,relative=line.split('  ',1)
        require(re.fullmatch('[a-f0-9]{64}',digest) and relative not in files and relative!=name and
                not Path(relative).is_absolute() and '..' not in Path(relative).parts and
                Path(relative).as_posix()==relative,'Malformed or duplicate manifest entry')
        checked(ROOT/relative,digest)
        files[relative]=digest
    return files

def inventory(root,ignore=()):
    out=set()
    for item in root.iterdir():
        if item.name in ignore:continue
        require(not item.is_symlink(),'Linked release item '+str(item))
        if item.is_dir():out.update(item.name+'/'+child for child in inventory(item))
        else:out.add(item.name)
    return out

def verify(pin,rerun=None):
    require(sys.dont_write_bytecode and not sys.flags.optimize,'Use python3 -I -B')
    require(ROOT==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/v8'),'Wrong release')
    files=manifest('handoff.sha256',pin)
    require(set(files)==inventory(ROOT,('tmp','handoff.sha256')),'Unexpected handoff files')
    mods=manifest('module.sha256',files['module.sha256'])
    require(set(mods)==MODULES and all(files.get(k)==v for k,v in mods.items()),'Module mismatch')
    # No application/project module is executed. Reopen the exact verified
    # standard-library-only archival checker, including all 105 v7 entries.
    name='sources232.py'
    raw=checked(ROOT/name,mods[name])
    namespace={'__file__':str(ROOT/name),'__name__':'_pinned_v8_inputs'}
    exec(compile(raw,name,'exec'),namespace)
    result=namespace['audit']()
    require(result==json.loads(checked(ROOT/'samples/source-check.json',files['samples/source-check.json'])),
            'Source audit changed')
    summary=json.loads(checked(ROOT/'samples/summary.json',files['samples/summary.json']))
    for key in ('device_repeat_authenticated','grant_timing','identity_verified','install_permitted','source_authenticated'):
        require(summary[key] is False,'Unexpected grant')
    require(summary['assessment']=='indeterminate','Unexpected assessment')
    count=0
    if rerun is not None:
        require(re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]{0,47}',rerun),'Use one private replay folder')
        directory=ROOT/'tmp'/rerun
        require(directory.is_dir() and directory.resolve()==directory,'Untrusted rerun root')
        expected={name[len('samples/'):]:v for name,v in files.items() if name.startswith('samples/')}
        require(set(expected)==inventory(directory),'Unexpected replay files')
        for k,v in expected.items():checked(directory/k,v)
        count=len(expected)
    print(json.dumps(dict(files=len(files),modules=len(mods),v7_files=result['v7_files'],
                          f230_sources=result['f230_source_files'],rerun_files=count,
                          identity_verified=False,grant_timing=False,install_permitted=False,
                          assessment='indeterminate'),sort_keys=True))

if __name__=='__main__':
    require(len(sys.argv) in (2,3),'Expected independent handoff digest and optional replay name')
    verify(*sys.argv[1:])
