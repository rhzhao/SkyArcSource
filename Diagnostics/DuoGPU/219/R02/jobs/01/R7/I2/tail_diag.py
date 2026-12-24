"""Read-only endpoint annotation for a single sealed Nora or map log. Never scores a run."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
from datetime import datetime
from itertools import zip_longest
import json
from pathlib import Path
import sys
import binding as B
import map_replay as history

N=B.N
require=N['require']


def stamp(value):
    # JSON decimal tokens and original CSV text only. Never round a binary float.
    require(type(value) in (str,int,Decimal),'Unknown timestamp type')
    x=Decimal(value)
    require(x.is_finite() and len(x.as_tuple().digits)<=32 and -24<=x.as_tuple().exponent<=18,
            'Unsupported timestamp precision')
    return x


def split(L,S,B,E,P,C=None):
    fields={k:stamp(v) for k,v in zip('LSBEPC',(L,S,B,E,P,C)) if v is not None}
    places=max(0,*[-v.as_tuple().exponent for v in fields.values()])
    # Work from the coefficient, independent of the ambient Decimal context.
    def integer(x):
        sign,digits,exponent=x.as_tuple()
        return (-1 if sign else 1)*int(''.join(map(str,digits)))*10**(places+exponent)
    ticks={k:integer(v) for k,v in fields.items()}
    l,s,b,e,p=(ticks[k] for k in 'LSBEP')
    c=ticks.get('C')
    require(0<l<p and 0<s<=b<e<=p and (c is None or c>=p),'Contradictory display clock')
    a,g,h=(max(l,t) for t in (s,b,e))
    parts=(a-l,g-a,h-g,p-h)
    require(min(parts)>=0 and sum(parts)==p-l,'Endpoint identity failed')
    return dict(ticks_per_second=10**places,endpoints=ticks,interval=p-l,before_submit=parts[0],
                submit_to_gpu=parts[1],gpu_covered=parts[2],display_tail=parts[3],
                gpu_end_minus_L=e-l,callback_after_P=None if c is None else c-p)


def annotate(source):
    """One previous valid row, no stitching across a missing callback or serial."""
    prev=None
    for row in source:
        k=row['phase']
        i=row['serial']
        require(type(i) is int and i>0 and k in ('nora','flight','map'),'Invalid frame key')
        out={key:row[key] for key in ('phase','serial','library','id','t','epoch','worst_second') if key in row}
        if row.get('failure'):
            yield dict(out,reason=row['failure'])
            prev=None
            continue
        s,b,e,p=(stamp(row[x]) for x in 'SBEP')
        c=None if row.get('C') is None else stamp(row['C'])
        require(0<s<=b<e and p>=e and (c is None or c>=p),'Invalid frame endpoints')
        if prev:
            prior,j,L=prev
            transition=prior=='flight' and j==60 and k=='map' and i==1
            if transition or (prior==k and i==j+1):
                yield dict(out,previous_phase=prior,previous_serial=j,
                           kind='cut' if transition else k,**split(L,s,b,e,p,c))
            else:
                yield dict(out,reason='discontinuity')
        else:
            yield dict(out,reason='no_valid_predecessor')
        prev=k,i,p


def nora_rows(root,checked):
    data=root/'data'
    worst=checked['all']['worst_second']
    with (data/'flight.csv').open(newline='',encoding='utf8') as ff, \
            (data/'nora.csv').open(newline='',encoding='utf8') as ft:
        for i,(f,t) in enumerate(zip_longest(csv.DictReader(ff,strict=True),csv.DictReader(ft,strict=True)),1):
            require(f and t and t['serial']==str(i) and f['t']==t['t'] and f['id']==t['id']
                    and f['status']=='4','Unmatched telemetry')
            p=stamp(f['present_s'])
            problem='missing' if t['present_seen']!='1' else 'zero_not_displayed' if p==0 else None
            yield dict(phase='nora',serial=i,id=t['id'],t=f['t'],library=checked['library'],
                       worst_second=worst['start_serial']<i<=worst['end_serial'],
                       S=t['submit_s'],B=f['gpu_start_s'],E=f['gpu_end_s'],P=p,failure=problem)


def flight_inventory(root,receipt,names):
    # Archived 221 runs have a separate post-run score.json outside the seal.
    # Do not read it or use it as evidence. No other sidecar is allowed.
    extra=set()
    if (root/'score.json').exists():
        require((root/'score.json').is_file() and not (root/'score.json').is_symlink(),'Linked score sidecar')
        extra.add('score.json')
    paths=list(root.rglob('*'))
    require(not any(p.is_symlink() for p in paths) and set(receipt['hashes'])==names
            and {str(p.relative_to(root)) for p in paths}==names|{'data','complete.json'}|extra,
            'Unexpected telemetry file set')
    for name in names:
        require(B.sha(B.plain(root/name))==receipt['hashes'][name],'Changed telemetry '+name)


def nora(root,meta,receipt):
    require(set(receipt) in ({'run','hashes'},{'run','hashes','at'}),'Unknown flight receipt')
    if 'at' in receipt:
        require(type(receipt['at']) is str and datetime.fromisoformat(receipt['at']).tzinfo is not None
                and {'before.json','after.json'}<=set(receipt['hashes']),'Malformed archive stamp')
    require(meta['mode']=='nora' and meta['build']>=221 and not meta.get('recovery')
            and meta['arm'] in ('A','F','F2','FS','G','GS'),'Only sealed non-recovery flight logs')
    names={'run.json','launch.log','metrics.json','data/nora219.json','data/route218.csv','data/flight.csv','data/nora.csv'}
    if 'before.json' in receipt['hashes'] or 'after.json' in receipt['hashes']:
        names.update(('before.json','after.json'))
    flight_inventory(root,receipt,names)
    B.parse(B.plain(root/'data/nora219.json'))
    checked=N['validate'](root)
    old=B.parse(B.plain(root/'metrics.json'))
    require(B.MAP['canonical'](checked)==B.MAP['canonical'](old),'Changed original metrics')
    require(checked['seal'] and checked['content'] and checked['run']==receipt['run'],'Unbound source')
    rows=list(annotate(nora_rows(root,checked)))
    require(len(rows)==checked['rows'],'Incomplete endpoint sequence')
    flight_inventory(root,receipt,names)
    return dict(generation=checked['seal'],resources=checked['resources'],content=checked['content'],
                library_sha256=checked['library_sha256'],original_exclude=old['exclude'],
                original_worst_second=old['all']['worst_second'],rows=rows)


def map_rows(report,raw,console):
    # Look up exact JSON spellings by event index only after the original
    # verifier has checked identity, counts, generation and callback order.
    rows={}
    for line in raw.split(b'\n'):
        if not line or console and not line.startswith(history.PREFIX):
            continue
        event=json.loads(line[len(history.PREFIX):] if console else line,parse_float=Decimal)
        if event['event'] in ('frame','complete','present'):
            rows[event['seq']]=event
    for record in report['callbacks']:
        f=rows[record['frame_seq']]
        item=dict(phase=record['phase'],serial=record['serial'],library=f['library'],epoch=f.get('epoch'))
        if record['state']!='displayed':
            yield dict(item,failure=record['state'])
            continue
        done=rows[record['complete'][0]['seq']]
        shown=rows[record['present'][0]['seq']]
        yield dict(item,S=f['submit_s'],B=done['gpu_start_s'],E=done['gpu_end_s'],
                   P=shown['present_s'],C=shown['s'])


def map_log(root,receipt_sha):
    report=history.replay(root)
    meta,data,_,digest=history.archive(root)
    require(digest==report['receipt_sha256']==receipt_sha and report['generation_bound']
            and report['export']['qualified_source'] and not report['issues'] and not report['streaming']['issues']
            and report['complete_callback_coverage'],'Unproven map source')
    key=report['evidence']
    require(key in ('launch.log',history.RAW),'Unknown map source')
    rows=list(annotate(map_rows(report,data[key],key=='launch.log')))
    return dict(generation=report['resource_seal'],original=report['original'],
                final_settled_display=report['final_settled_display'],rows=rows)


def analyze(path):
    root=Path(path).absolute()
    require(root.resolve(strict=True)==root,'Linked source')
    stamp_bytes=B.plain(root/'complete.json')
    receipt=B.parse(stamp_bytes)
    meta=B.parse(B.plain(root/'run.json'))
    require(receipt['run']==meta['run'],'Mixed run identity')
    identity={k:meta[k] for k in ('run','mode','build','period','quality')}
    digest=B.sha(stamp_bytes)
    if meta['mode'] in ('flight-map','cold-map'):
        result=map_log(root,digest)
        arm='A'
    else:
        result=nora(root,meta,receipt)
        arm=meta['arm']
    require(B.plain(root/'complete.json')==stamp_bytes,'Archive changed')
    return dict(schema=1,acceptance=False,flight_eligible=False,receipt_sha256=digest,arm=arm,**identity,**result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--offline',required=True,type=Path)
    try:
        print(json.dumps(analyze(parser.parse_args().offline),allow_nan=False,ensure_ascii=False))
    except (*history.ERRORS,RuntimeError,InvalidOperation,csv.Error) as exc:
        print('No derived intervals: '+str(exc),file=sys.stderr)
        sys.exit(1)
