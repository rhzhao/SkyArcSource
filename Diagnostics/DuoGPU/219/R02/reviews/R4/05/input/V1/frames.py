"""Offline V1 receipt check. Never opens a device, creates a run or changes a receipt."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import math
from pathlib import Path
import re
import runpy

HEADER="serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid"
STATS=("batches","candidates","tris","candidate_tris")
HERE=Path(__file__).resolve().parent


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def matching_tool(opt,default,filename):
    path=Path(opt or default).expanduser()
    path=path/filename if path.is_dir() else path
    require(path.is_file(),"missing matching validator "+str(path))
    return path


def load_v3(path=None):
    return runpy.run_path(str(matching_tool(path or os.getenv("V1_V3"),HERE.parent/"V3","verify.py")))


def rows(path,header=None):
    with path.open(newline='') as f:
        stream=csv.DictReader(f,strict=True)
        if header:
            require(stream.fieldnames==header.split(','),"V1 frame schema mismatch")
        data=list(stream)
    require(len(data)==690 and all(None not in r and None not in r.values() for r in data), "incomplete 690-frame ledger")
    return data


def check(table,route,arm):
    require(arm in ("VS","VO") and len(table)==len(route)==690,"wrong arm or count")
    upload=table[0]['uploads']
    port=slots=proposed=0
    for i,(r,s) in enumerate(zip(table,route),1):
        where=f" at frame {i}"
        require(r['arm']==s['arm']==arm and int(r['serial'])==int(s['serial'])==i, "order"+where)
        require((r['pages'],r['compact'],r['valid'])==("23","22","1"),"missing page or invalid frame"+where)
        require(all(re.fullmatch('[0-9a-f]{16}',r[k]) for k in ('uploads','parent_hash','a_hash','merged_hash')),
                "malformed digest"+where)
        require(r['uploads']==upload and r['a_hash']==r['merged_hash'],"stale page or draw mismatch"+where)
        require(all(int(s[k])==int(r[k]) for k in STATS),"route statistics"+where)
        n,cut,tri,gone=[int(r[k]) for k in STATS]
        parents,draws=int(r['parents']),int(r['draws'])
        require(0<=draws<=parents and bool(parents)==bool(draws) and (n==0 or draws>0),"empty parent"+where)
        require(0<=cut<=n<=tri and cut<=gone<=tri and bool(n)==bool(tri) and bool(cut)==bool(gone),
                "inconsistent slots"+where)
        require(arm!="VS" or cut==gone==0,"VS must draw in full"+where)
        slots+=n
        proposed+=cut
        if 6.18<=(i-61)/30<7.18:
            port+=n if arm=='VS' else cut
    require(slots>0 and port>0,"zero route or port coverage")
    return dict(arm=arm,frames=len(table),slots=slots,proposals=proposed,empty_frames=sum(r['batches']=='0' for r in table))


def callbacks(flight,nora):
    require(len(flight)==len(nora)>0,'unpaired callbacks')
    previous=0.
    for serial,(f,t) in enumerate(zip(flight,nora),1):
        show,start,end=map(float,(f['present_s'],f['gpu_start_s'],f['gpu_end_s']))
        require(t['serial']==str(serial) and t['present_seen']=='1'
                and all(map(math.isfinite,(show,start,end))) and 0<start<end
                and f['interrupted']=='0' and f['status']=='4'
                and ((show==0 and t['displayed']=='0') or (show>=end and show>previous and t['displayed']=='1')),
                'incomplete callback '+str(serial))
        if show>0: previous=show


def verify(run, i2=None, v3=None):
    run=Path(run)
    meta=json.loads((run/'run.json').read_text())
    arm,mode=meta['arm'],meta['mode']
    require(mode in ('nora-stages','nora-photos') and arm in ('VS','VO'),"require VS/VO fixed replay")
    if arm=='VO' and mode=='nora-stages':
        load_v3(v3)['verify'](run,i2=i2)
    else:
        path=matching_tool(i2 or os.getenv('V3_I2'), HERE.parents[3]/'packages/dev221c/proof/src/platform/Apple','duo-nora.py')
        runpy.run_path(str(path))['validate'](run,mode=mode,arm=arm)
    callbacks(rows(run/'data/flight.csv'),rows(run/'data/nora.csv'))
    require(not (run/'complete.json').is_symlink(),'linked receipt')
    receipt=json.loads((run/'complete.json').read_text())
    require(receipt['run']==meta['run'],"wrong receipt")
    for name in ("v1.frames.csv","route218.csv","flight.csv","nora.csv","nora219.json"):
        path=run/'data'/name
        require(path.is_file() and not path.is_symlink() and
                hashlib.sha256(path.read_bytes()).hexdigest()==receipt['hashes']['data/'+name],
                "missing or modified "+name)
    table=rows(run/'data/v1.frames.csv',HEADER)
    return check(table,rows(run/'data/route218.csv'),arm),table,meta


def compare(first,second):
    _,a,ma=first
    _,b,mb=second
    require({ma['arm'],mb['arm']}=={'VS','VO'},"need VS and VO")
    require(all(ma[k]==mb[k] for k in ('build','quality','period','model','library_sha256','resources','weather','lock')),"different A controls")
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
    opts=parser.parse_args()
    first=verify(opts.run,opts.i2,opts.v3)
    print(first[0])
    if opts.pair:
        second=verify(opts.pair,opts.i2,opts.v3)
        compare(first,second)
        print(second[0],"matched VS/VO parent and draw sequences")
