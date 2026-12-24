"""R8 read-only consistency check. Never launches, collects or signs a run."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
from types import SimpleNamespace

import ledger_guard as guard

HERE=Path(__file__).resolve().parent
N=runpy.run_path(str(HERE/'duo-nora.py'))
MAP=runpy.run_path(str(HERE/'duo-map-cut.py'))
require=N['require']
parse=MAP['unique']
plain=MAP['plain']
POST='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest(raw,scope,lab):
    lines=raw.decode().split('\n')
    keys=(*N['LIBS'],'post')
    expected=['state on','scope '+scope]+[f'A {k} {N["BASE"].get(i,POST)}' for i,k in enumerate(keys)]
    require(scope in ('legacy','strict') and lines[:9]==expected and not lines[-1] and b'\r' not in raw
            and not any(x.startswith(('scope ','state ','A ')) for x in lines[9:]),'Build table or scope mismatch')
    require(lab['build_scope']==scope and lab['build_manifest']==sha(raw) and lab['table']=='on'
            and lab['seal_version']==2 and lab['seal']==N['generation'](lab),'Stale build or generation')


def a_close(raw,meta,lab,c03):
    require(raw.endswith(b'\n') and b'Duo219 stale' not in raw and b'Duo219 unbound' not in raw,'Partial, stale or unbound log')
    lines=[r.removesuffix(b'\r').decode(errors='replace') for r in raw.split(b'\n')[:-1]]
    def one(prefix):
        match=[(i,x) for i,x in enumerate(lines) if x.startswith(prefix)]
        require(len(match)==1,'Missing or conflicting '+prefix)
        return match[0]
    i,start=one('Duo start')
    j,done=one('Duo done')
    k,closed=one('Duo219 closed')
    require(i<j<k and re.fullmatch(fr"Duo start mode={meta['mode']} run={meta['run']} legs=1",start)
            and done=='Duo done rows=690 interrupted=false' and closed.startswith('Duo219 closed ')
            and '\r' not in closed and not any(x.startswith(('V219 closed','V3 INVALID','V1 invalid',
            'Duo capture allocation failed','Metal render target allocation failed')) for x in lines),
            'Out-of-order or failed A trial')
    expected=dict(schema=2,valid=True,lock='ok',registered=0,expected=[],missing=[],duplicate=[],
                  late=[],parts=[],requested='A',actual='A',seal=lab['seal'])
    state=parse(closed[14:].encode())
    if c03==6:
        expected['unexpected']=[]
    require(MAP['canonical'](state)==MAP['canonical'](expected),'Unexpected A terminal state')


def check_files(root,receipt,files,dirs):
    paths=list(root.rglob('*'))
    require(not any(p.is_symlink() for p in paths)
            and {str(p.relative_to(root)) for p in paths}==files|dirs|{'complete.json'}
            and all((root/d).is_dir() for d in dirs),'Extra, linked or missing run files')
    require(files==set(receipt['hashes']),'Uncovered run files')
    for name in files:
        p=root/name
        require(p.is_file() and p.stat().st_nlink==1,'Unbound artifact')
        with p.open('rb') as f:
            digest=hashlib.sha256()
            for chunk in iter(lambda:f.read(262144),b''):
                digest.update(chunk)
        require(digest.hexdigest()==receipt['hashes'][name],'Changed '+name)


def fixed(root,meta,receipt,proof,variant,c03):
    mode=meta['mode']
    arm=meta['arm']
    require(mode in ('nora-stages','nora-photos') and arm in ('A','VS','VO') and
            not meta.get('recovery') and not (proof and (mode!='nora-stages' or arm!='VO')),
            'Only fixed diagnostics with declared proof')
    opts=SimpleNamespace(v3_c03_revision=c03,mode=mode,arm=arm,v3_proof=proof,motion219=meta.get('motion219'),
                         v3_hiz=variant=='VB',v3_merge=variant=='VM')
    _,extra=guard.ledger_variant(opts)
    data=root/'data'
    files={'run.json','launch.log','metrics.json','data/nora219.json','data/flight.csv','data/nora.csv','data/route218.csv'}
    dirs={'data'}
    if mode=='nora-stages':
        files.add('data/stages.csv')
    else:
        files.update(f'data/Nora-{i:02}.png' for i in range(1,6))
        if 'motion219' in meta:
            dirs.add('data/Motion')
            files.update(f'data/Motion/frame-{i:04}.png' for i in N['motion_indices'](meta['motion219']))
    if arm!='A':
        files.add('data/v1.frames.csv')
        if proof:
            if extra:
                files.add('data/v3.'+extra+'.csv')
            files.update('data/v3.'+name for name in ('controls.csv','frames.csv','pages.csv','rows.csv','groups.csv','seal'))
    check_files(root,receipt,files,dirs)
    result=N['validate'](root)
    require(MAP['canonical'](parse(plain(root/'metrics.json')))==MAP['canonical'](result),'Metrics changed')
    app=parse(plain(data/'nora219.json'))
    lab=app['lab']
    raw=plain(root/'launch.log')
    if arm=='A':
        a_close(raw,meta,lab,c03)
    else:
        seal,_=guard.ledger_receipt(raw,opts,meta['run'],0,exited=True)
        state=guard.ledger_state(raw)
        require(all(p['artifacts'] for p in state['parts']),'Absent part digests')
        guard.ledger_files(data,opts,meta['run'],seal,state)
    flight=N['read'](data/'flight.csv')
    trace=N['read'](data/'nora.csv')
    require(len(trace)==len(flight)==690 and all(t['present_seen']=='1' and f['status']=='4'
            for t,f in zip(trace,flight)),'Missing presentation or GPU callback')
    zero=[int(t['serial']) for t in trace if t['displayed']=='0']
    require(690 not in zero,'Final frame not displayed')
    check_files(root,receipt,files,dirs)
    return lab,dict(callbacks=690,zero_serials=zero,all_displayed=not zero)


def bind(root,manifest_path,scope,run,build,proof=False,variant="VO",*,c03=6):
    require(type(c03) is int and c03 in (5,6),"Unknown public wire revision")
    require(variant in ("VO","VM","VB") and (proof or variant=="VO"),"Invalid proof variant")
    root=Path(root).absolute()
    path=Path(manifest_path).absolute()
    require(root.resolve(strict=True)==root and path.resolve(strict=True)==path,'Linked input')
    stamp=plain(root/'complete.json')
    receipt=parse(stamp)
    meta=parse(plain(root/'run.json'))
    require(receipt['run']==meta['run']==run and type(build) is int and meta['build']==build,
            'Wrong external identity')
    raw=plain(path)
    if meta['mode'] in ('cold-map','flight-map'):
        require(not proof and receipt.get('protocol')==MAP['PROTOCOL'],'Missing map protocol')
        result=MAP['offline'](root,run=run,build=build)
        require(result['status'] in ('complete','settled_short') and result['handoff_confirmed'] is True
                and re.fullmatch('[a-f0-9]{64}',meta['unit_digest']),'Map handoff not confirmed')
        lab=parse(plain(root/'libraries.json'))
        evidence=dict(callbacks=result['end_records'][0]['handoff']['present_callbacks'],
                      zero_serials=[],all_displayed=True,map_frames=result['frames'])
    else:
        require(set(receipt)=={'run','hashes'},'Unexpected fixed run protocol')
        lab,evidence=fixed(root,meta,receipt,proof,variant,c03)
    manifest(raw,scope,lab)
    require(plain(root/'complete.json')==stamp and plain(path)==raw,'Input changed')
    return dict(acceptance=False,flight_eligible=False,run=run,build=build,mode=meta['mode'],
                proof_variant=variant if proof else None,period=meta['period'],quality=meta['quality'],arm=lab['actual'],resources=lab['resources'],
                content=lab['content'],seal=lab['seal'],scope=scope,manifest_sha256=sha(raw),
                receipt_sha256=sha(stamp),**evidence)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--offline',type=Path,required=True)
    ap.add_argument('--manifest',type=Path,required=True)
    ap.add_argument('--scope',choices=('strict','legacy'),required=True)
    ap.add_argument('--build',type=int,required=True)
    ap.add_argument('--run',required=True)
    ap.add_argument('--v3-proof',action='store_true')
    ap.add_argument('--proof-variant',choices=('VO','VM','VB'),default='VO')
    ap.add_argument('--c03',type=int,choices=(5,6),default=6)
    opts=ap.parse_args()
    try:
        print(json.dumps(bind(opts.offline,opts.manifest,opts.scope,opts.run,opts.build,opts.v3_proof,opts.proof_variant,c03=opts.c03),sort_keys=True))
    except MAP['ERRORS'] as exc:
        ap.error('Unbound input: '+str(exc))
