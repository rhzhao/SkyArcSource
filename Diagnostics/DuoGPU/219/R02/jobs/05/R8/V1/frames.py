"""Offline V1 receipt check. Never opens a device, creates a run or changes a receipt."""
from __future__ import annotations

import argparse
import zlib
import hashlib
from types import SimpleNamespace
import os
import math
from pathlib import Path
import re
import runpy

HEADER="serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid"
STATS=("batches","candidates","tris","candidate_tris")
HERE=Path(__file__).resolve().parent


LIMIT=4*1024*1024
I2_SHA='08d61f096fc3b4528642db1919589d4d3e4c874003ea90c0d0fd3eb74daa9fd1'
guard=runpy.run_path(str(HERE/'collector.py'))
SCHEMAS=dict(re.findall(r'self.csv\(&meta,"(\w+.csv)","([^"]+)"\)',(HERE/'v219.rs').read_text()))
if set(SCHEMAS)!={'nora.csv','route218.csv','flight.csv'}:
    raise ValueError('V1 join schema drift')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def matching_tool(opt,default,filename):
    path=Path(opt or default).expanduser()
    path=path/filename if path.is_dir() else path
    require(path.is_file(),"missing matching validator "+str(path))
    return path


def load_v3(path=None):
    verifier=matching_tool(path or os.getenv("V1_V3"),HERE.parent/"V3","verify.py")
    for source,h in [(verifier,'92efe43ed77a1b391915aaac0bbd2003421ab528c1adf1c759f1d5422451de70'),
                     (verifier.with_name('inventory.py'),'baa61463ca4e426287d52c1da3312a1840774746ed41cf55c1a1c1f7c8c8da1b'),
                     (verifier.with_name('host_hooks.py'),'81017a5909910ff7029e720cd7cfa4c3f745b7838c42e6e2a9b78c3fae3cedaf')]:
        require(source.is_file() and not source.is_symlink() and hashlib.sha256(source.read_bytes()).hexdigest()==h,
                'wrong V3 validator or companion source')
    return runpy.run_path(str(verifier))


def rows(raw,header):
    # These ledgers are unquoted and LF-delimited on the producer.
    lines=raw.decode('utf-8').splitlines()
    require(len(lines)==691 and lines[0]==header and b'"' not in raw,'ledger schema or length mismatch')
    fields=header.split(',')
    data=[line.split(',') for line in lines[1:]]
    require(all(len(r)==len(fields) for r in data),'wrong row width')
    return [dict(zip(fields,r)) for r in data]


def check(table,route,arm):
    require(arm in ("VS","VO") and len(table)==len(route)==690,"wrong arm or count")
    upload=table[0]['uploads']
    port=slots=proposed=0
    for i,(r,s) in enumerate(zip(table,route),1):
        where=f" at frame {i}"
        require(r['arm']==s['arm']==arm and r['serial']==s['serial']==str(i), "order"+where)
        require((r['pages'],r['compact'],r['valid'])==("23","22","1"),"missing page or invalid frame"+where)
        require(all(re.fullmatch('[0-9a-f]{16}',r[k]) for k in ('uploads','parent_hash','a_hash','merged_hash')),
                "malformed digest"+where)
        require(r['uploads']==upload and r['a_hash']==r['merged_hash'],"stale page or draw mismatch"+where)
        require(all(s[k]==r[k] for k in STATS) and all(counter(r[k]) for k in (*STATS,"parents","draws")),"route statistics"+where)
        n,cut,tri,gone=[int(r[k]) for k in STATS]
        parents,draws=int(r['parents']),int(r['draws'])
        require(0<=draws<=parents and bool(parents)==bool(draws) and (n==0 or draws>0),"empty parent"+where)
        require(n<2**32 and cut<2**32-1 and 0<=cut<=n<=tri and cut<=gone<=tri and bool(n)==bool(tri) and bool(cut)==bool(gone),
                "inconsistent slots"+where)
        require(arm!="VS" or cut==gone==0,"VS must draw in full"+where)
        slots+=n
        proposed+=cut
        if 6.18<=(i-61)/30<7.18:
            port+=n if arm=='VS' else cut
    require(slots>0 and port>0,"zero route or port coverage")
    return dict(arm=arm,frames=len(table),slots=slots,proposals=proposed,empty_frames=sum(r['batches']=='0' for r in table))


def callbacks(flight,nora,route,arm):
    require(len(flight)==len(nora)==len(route)==690,'unpaired callbacks')
    previous=sent=gpu=0.
    for serial,(f,t,x) in enumerate(zip(flight,nora,route),1):
        time,submit,show,start,end=map(float,(t['t'],t['submit_s'],f['present_s'],f['gpu_start_s'],f['gpu_end_s']))
        require(t['serial']==x['serial']==str(serial) and t['id']==f['id'] and t['t']==f['t']
                and abs(time-(serial-61)/30)<=.00001 and t['present_seen']=='1'
                and all(map(math.isfinite,(time,submit,show,start,end)))
                and sent<submit<=start<end and gpu<start
                and f['interrupted']=='0' and f['status']=='4'
                and ((show==0 and t['displayed']=='0') or (show>=end and show>previous and t['displayed']=='1')),
                'incomplete callback '+str(serial))
        require(x['arm']==x['requested']==x['actual']==arm and x['library_origin']=='A'
                and (x['uploads'],x['charged'],x['planar'])==(t['uploads'],t['charged_bytes'],t['planar'])
                and x['hidden_sea']=='0' and x['planar'] in ('0','1')
                and all(counter(x[k]) for k in ('uploads','charged')) and int(x['uploads'])<2**32, 'stale telemetry '+str(serial))
        sent,gpu=submit,start
        if show>0: previous=show


def counter(s):
    return re.fullmatch('0|[1-9][0-9]{0,19}',s) is not None and int(s)<2**64


def small(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1 and 0<path.stat().st_size<=LIMIT,
            'missing, linked or oversized '+path.name)
    with path.open('rb') as f:
        raw=f.read(LIMIT+1)
    require(0<len(raw)<=LIMIT and (path.suffix!='.csv' or raw.endswith(b'\n')),'incomplete '+path.name)
    return raw


def preflight(run,*,c03,unprobed=False):
    """Only a prerequisite. I2 and (for VO stages) V3 still own full validation."""
    guard['ledger_revision'](SimpleNamespace(v3_c03_revision=c03))
    run=Path(run).absolute()
    data=run/'data'
    require(run.resolve(strict=True)==run and data.is_dir() and not data.is_symlink(),'linked directory')
    for folder in (run,data):
        require(not any(p.is_symlink() or p.name.endswith('.part') or p.name=='v3.invalid'
                        for p in folder.iterdir()),'invalid, linked or partial receipt')
    index=guard['ledger_json'](small(run/'complete.json'))
    def signed(name):
        raw=small(run/name)
        require(hashlib.sha256(raw).hexdigest()==index['hashes'].get(name),'receipt mismatch '+name)
        return raw
    meta=guard['ledger_json'](signed('run.json'))
    arm,mode,label=meta['arm'],meta['mode'],meta['run']
    require(meta['build']>=221 and not meta.get('recovery') and index['run']==label and
            mode in ('nora-stages','nora-photos') and arm in ('VS','VO'),"need fresh VS/VO fixed replay")
    require(type(unprobed) is bool and (not unprobed or (arm,mode)==('VO','nora-stages')),'unexpected unprobed override')
    proof=(arm,mode)==('VO','nora-stages') and not unprobed
    opts=SimpleNamespace(mode=mode,arm=arm,v3_proof=proof,v3_c03_revision=c03,
                         period=meta['period'],quality=meta['quality'],motion219=meta.get('motion219'))
    console=signed('launch.log')
    # The signed log proves order only. There is no clock evidence in the bytes.
    seal,_=guard['ledger_receipt'](console,opts,label,0,exited=True)
    require(console.endswith(b'\n') and seal is not None,'no terminal receipt')
    app=guard['ledger_json'](signed('data/nora219.json'))
    require(app['build']==str(meta['build']) and meta['quality']==app['quality']
            and meta['period']==app['period'] and type(meta['build']) is int,'mixed builds or settings')
    state=guard['ledger_state'](console)
    bound=guard['ledger_inspect'](data,opts,label,seal,state)
    # Never use a path supplied by the receipt for file access. Require
    # exact coverage of the already checked file inventory, including proof.
    actual={'data/'+p.relative_to(data).as_posix():p for p in data.rglob('*') if p.is_file()}
    require(set(actual)=={k for k in index['hashes'] if k.startswith('data/')},'stale or unsealed file set')
    for name,path in actual.items():
        h=hashlib.sha256()
        with path.open('rb') as stream:
            for buf in iter(lambda:stream.read(262144),b''):
                h.update(buf)
        require(index['hashes'][name]==h.hexdigest(),'unsigned file or digest mismatch '+name)
    lab=app['lab']
    require((app['run'],app['mode'],app['rows'])==(label,mode,690) and app['interrupted'] is False
            and lab['partial']=='' and lab['actual']==lab['requested']==arm,'partial or mixed route')
    if proof:
        require(signed('data/v3.seal')==f'VO,690,{label}\n'.encode(),'wrong VO proof seal')
    else:
        require(not any(data.glob('v3.*')),'unexpected proof on unprobed capture')
    table=rows(signed('data/v1.frames.csv'),HEADER)
    ledgers={}
    for name,header in SCHEMAS.items():
        raw=signed('data/'+name)
        require(app['files_crc32'][name]==f'{zlib.crc32(raw):08x}','I2 CRC mismatch '+name)
        ledgers[name]=rows(raw,header)
    route=ledgers['route218.csv']
    callbacks(ledgers['flight.csv'],ledgers['nora.csv'],route,arm)
    result=check(table,route,arm)
    require(all(re.fullmatch('[0-9a-f]{16}',lab[k]) and meta.get(k) in (None,lab[k])
                for k in ('content','resources')),'different scene identity')
    # R7 I2 requires every declared producer to bind its complete artifacts.
    # Historical empty lists remain inspectable and can never pass verify().
    result.update(artifact_bound=bound,deadline_proven_by_archived_log=False,exit_proven_by_archived_log=False,
                  v_allowed=False,image_equivalence_proven=False,
                  v3_required=proof,build_scope=lab['build_scope'],build_manifest=lab['build_manifest'],
                  c03_revision=6 if 'unexpected' in state else 5,resources=lab['resources'],content=lab['content'])
    return result,table,meta


def verify(run, i2=None, v3=None,*,c03,unprobed=False):
    result=preflight(run,unprobed=unprobed,c03=c03)
    require(result[0]['artifact_bound'],'missing terminal file binding')
    meta=result[2]
    arm,mode=meta['arm'],meta['mode']
    supplied=i2 or os.getenv('V3_I2')
    require(supplied,'supply matching frozen I2 via --i2')
    path=matching_tool(supplied,None,'duo-nora.py')
    require(hashlib.sha256(path.read_bytes()).hexdigest()==I2_SHA,'wrong frozen I2 validator')
    if result[0]['v3_required']:
        peer=load_v3(v3)
        require(peer['I2_SHA']==I2_SHA,'wrong V3 contract')
        peer['verify'](Path(run),i2=path,c03=result[0]['c03_revision'])
    else:
        runpy.run_path(str(path))['validate'](Path(run),mode=mode,arm=arm)
    return result


def compare(first,second):
    x,a,ma=first
    y,b,mb=second
    require(x['artifact_bound'] and y['artifact_bound'],'unbound comparison')
    require(all(x[k]==y[k] for k in ('build_scope','build_manifest','content','resources','c03_revision')),'different build provenance')
    require((x if ma['arm']=='VO' else y)['v3_required'],'VO proof required for a pair')
    require({ma['arm'],mb['arm']}=={'VS','VO'},"need VS and VO")
    require(all(ma[k]==mb[k] for k in ('build','quality','period','model','library_sha256','resources','weather','content')),"different A controls")
    require(all((k in ma)==(k in mb) and ma.get(k)==mb.get(k) for k in ('lock','ids','motion219')),
            'different capture controls')
    require(len(a)==len(b)==690,'different frame counts')
    # Generation numbers identify individual uploads; they need not be equal across processes.
    keys=('serial','pages','compact','parents','draws','batches','tris','parent_hash','a_hash','merged_hash')
    for x,y in zip(a,b):
        require(all(x[k]==y[k] for k in keys),"VS/VO mismatch at frame "+x['serial'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("--pair",type=Path)
    parser.add_argument("--i2",type=Path)
    parser.add_argument("--v3",type=Path)
    parser.add_argument('--unprobed',action='store_true',help='only for standalone VO stages, no proof or pair')
    parser.add_argument('--c03',type=int,choices=(5,6),required=True,help='expected public terminal revision')
    opts=parser.parse_args()
    if opts.unprobed and (opts.pair or opts.v3):
        parser.error('unprobed VO is standalone only')
    first=verify(opts.run,opts.i2,opts.v3,unprobed=opts.unprobed,c03=opts.c03)
    print(first[0])
    if opts.pair:
        second=verify(opts.pair,opts.i2,opts.v3,c03=opts.c03)
        compare(first,second)
        print(second[0],"matched VS/VO parent and draw sequences")
