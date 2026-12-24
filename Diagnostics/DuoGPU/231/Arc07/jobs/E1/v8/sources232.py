"""Read-only provenance checks for v8 controls. No Rust execution, package or device access."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
V7=HERE.parent/'v7'
S=V7/'samples/v7'
D=HERE.parents[2]
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
B=O/'work/f230'
GP=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images')
V7_HANDOFF='0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065'
V7_MODULE='be4da39cfdd91d11359405d925044da40e97c8dece91761dbcba843f910a068f'
SOURCE='99734d9cc840754d07b2dfda225c8e0b58471c8fea84313d7d6f9d7211c0a2ab'
SPEC='1629181c7769836d8ef82f1f26872412f2b6dea876f5a327b34d87f030c07810'
TIMING='150d9e5569d7f34ce8ccd7063de953754ec02a45daf93102c7ce5aa1d158ef0d'
PHOTOS='36ad8c0c84be4b39ee03ec4c90090dce888f22b7256195efbf745b1ad6573c89'
ARCHIVE='58f2b59e9b91dbbeebd7a4336d3497d605bc102bda0e4dadd42a3d70375c0437'
V7_APP='c5192ff0a387569a406ba26932d2c44ac8cd0d98c583c7b49634b3f590dbb834'
REVIEWS={
 'review/e1-v7-neon/report.md':'a51dd52f5f530771f272af466ab55f2084b4d03296bb49134ea8df97b5f8d2a9',
 'jobs/E2/e1-v7/report.md':'45e03ab43a504ee0aeb18c668afe91d5dfe05eb1380c3c0d42ca57f4ca96307b',
}
SOURCES=['graphics/src/apple/frame.rs','graphics/src/apple/route/nora.rs','graphics/src/apple/route.rs',
         'graphics/src/session.rs','graphics/src/vapour.rs','graphics/src/panel.rs',
         'crates/sky-world/src/lib.rs','crates/sky-aero/src/airframe.rs','crates/sky-aero/src/propulsion.rs',
         'crates/sky-aero/src/telemetry.rs','crates/sky-sim/src/lib.rs']

def need(ok,message):
    if not ok:raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def read(path,pin):
    need(path.is_file() and not path.is_symlink() and path.resolve()==path.absolute() and
         path.stat().st_nlink==1,'Missing or linked input '+str(path))
    data=path.read_bytes()
    need(sha(data)==pin,'Unpinned input '+str(path))
    return data

def index(path,pin):
    files={}
    for line in read(path,pin).decode().splitlines():
        digest,name=line.split('  ',1)
        need(re.fullmatch('[0-9a-f]{64}',digest) and name not in files and
             not Path(name).is_absolute() and '..' not in Path(name).parts,'Invalid index '+str(path))
        files[name]=digest
    return files

def check_index(root,path,pin,size):
    files=index(path,pin)
    need(len(files)==size,'Unexpected index length')
    for name,digest in files.items():read(root/name,digest)
    return files

def audit():
    v7=check_index(V7,V7/'handoff.sha256',V7_HANDOFF,105)
    mods=check_index(V7,V7/'module.sha256',V7_MODULE,15)
    need(all(v7.get(name)==digest for name,digest in mods.items()),'Inconsistent v7 module index')
    need(mods['samples/v7/duo-nora.py']==V7_APP,'Different v7 validator')
    assembly=json.loads(read(S/'assembly.json',v7['samples/v7/assembly.json']))
    src=index(O/'snapshots/b230/source.sha256',SOURCE)
    need(len(assembly)==4,'Missing transform pins')
    for name,values in assembly.items():
        need(values['input']==src[name] and values['output']==mods['samples/v7/'+Path(name).name],
             'Wrong same-version source or generated output '+name)
    for name in [*assembly,*SOURCES]:read(B/name,src[name])
    for name,digest in REVIEWS.items():read(D/name,digest)
    spec=json.loads(read(O/'snapshots/b230/spec.json',SPEC))
    need(spec['build']==230 and spec['version']=='0.10.37','Invalid f230 spec')
    timed=O/'runs/six2-1-F'
    record=json.loads(read(timed/'record.json',TIMING))
    need(record['build']==230 and record['mode']=='nora' and record['arm']=='F','Invalid timing control source')
    timing_sample=receipt(S/'TEST-TIMING-OFF')
    for name in ('data/nora.csv','data/flight.csv','data/route218.csv'):
        read(timed/name,record['hashes'][name])
        need(record['hashes'][name]==timing_sample['hashes'][name],'Unrelated timing telemetry')
    photos=check_index(O/'runs',HERE/'photos228-230.sha256',PHOTOS,21)
    runs=check_index(D,HERE/'archive231.sha256',ARCHIVE,42)
    return dict(v7_files=len(v7),v7_modules=len(mods),f230_source_files=len(assembly)+len(SOURCES),
                old_photo_receipts=len(photos),archive231_pins=len(runs),reviews=REVIEWS,
                v7_handoff=V7_HANDOFF,v7_module=V7_MODULE,v7_validator=V7_APP,f230_manifest=SOURCE,f230_spec=SPEC,archived_timing_receipt=TIMING)

def receipt(root):
    if root.parent==O/'runs':
        pin=index(HERE/'photos228-230.sha256',PHOTOS)[root.name+'/record.json']
    elif root.parent==S:
        pin=index(V7/'handoff.sha256',V7_HANDOFF)['samples/v7/'+root.name+'/record.json']
    else:
        raise ValueError('Unapproved receipt root')
    return json.loads(read(root/'record.json',pin))

def original(root,name):
    return read(root/name,receipt(root)['hashes'][name])

def csv_rows(data):
    return list(csv.DictReader(io.StringIO(data.decode()),strict=True))

def gp_inputs(period):
    """One 221 run per period, used only for archival/synthetic controls."""
    key=('epAE/02-GP-d0q1','epAE/01-GP-d1q1')[period]
    root=GP/key
    pin=index(V7/'handoff.sha256',V7_HANDOFF)['samples/v7/archive221-observations.json']
    meta=json.loads(read(S/'archive221-observations.json',pin))
    receipt_hash=meta['verified_receipts'][key+'/complete.json']
    receipt=json.loads(read(root/'complete.json',receipt_hash))
    out={}
    for name,digest in receipt['hashes'].items():
        if not name.endswith('.gp219.json'):continue
        j=json.loads(read(root/name,digest))
        i=j['serial']-61
        b=j['inputs']
        need(i not in out and b['period']==period and j['run']==receipt['run'] and
             j['lab']['content']=='9000037dfb342b05' and j['lab']['resources']=='b7223c8befd5f07a'
             and b['quality']==1 and b['camera']==0 and b['planar'] is True,'Changed GP context')
        views={'main':dict(globals=b['globals']),'mirror':dict(globals=b['mirror']['globals'])}
        for k,v in views.items():
            need(v['globals']==b['sources']['bindings'][k]['globals'],'GP source mismatch')
        out[i]=views
    need(sorted(out)==[150,264,429,*range(489,519),549],'Wrong GP source positions')
    return out

if __name__=='__main__':print(json.dumps(audit(),sort_keys=True,indent=2))
