"""Offline first-map causal evidence experiment. No producer, no launch, no acceptance."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys
import map_replay as R

PREFIX=b'DuoCause219 '
PARENTS={'build':None,'installed':'build','encoded':'installed','committed':'encoded',
         'complete':'encoded','present':'encoded'}
KEYS={'schema','kind','run','gen','id','parent'}
FRAME_KEYS={'program','library','serial','epoch','drawable_id','settle_epoch','frame_seq'}
require=R.require


def positive(value):
    return type(value) is int and 0<value<2**64


def seconds(value):
    return type(value) in (Decimal,int) and Decimal(value).is_finite() and value>0


def parse(line):
    def unique(items):
        row=dict(items)
        require(len(items)==len(row),'duplicate JSON key')
        return row
    def invalid(_):
        raise ValueError('nonfinite field')
    row=json.loads(line.decode('utf8'),object_pairs_hook=unique,parse_float=Decimal,parse_constant=invalid)
    require(type(row) is dict,'expected evidence object')
    return row


def chain(log):
    rows=[]
    parts=log.split(b'\n')
    for index,line in enumerate(parts):
        if b'DuoCause219' not in line:
            continue
        require(line.startswith(PREFIX) and index<len(parts)-1 and b'\r' not in line.removesuffix(b'\r'),
                'malformed or truncated cause line')
        rows.append(parse(line[len(PREFIX):]))
        require(len(rows)<=len(PARENTS),'duplicate or extra cause event')
    return rows


def match(nodes,run,seal,events):
    """Trace only explicit parents, never assign a parent by time or line order."""
    kinds={}
    ids=set()
    for row in nodes:
        kind=row['kind']
        require(kind in PARENTS and kind not in kinds and positive(row['id']) and row['id'] not in ids,
                'unknown, dropped, duplicate or branching event')
        extra=({'seal'} if kind=='build' else {'clock','installed_s'} if kind=='installed'
               else FRAME_KEYS | ({'callback_seq'} if kind in ('complete','present') else set()))
        require(set(row)==KEYS|extra and type(row['schema']) is int and row['schema']==1
                and row['run']==run and positive(row['gen']),'wrong event schema, run or generation')
        kinds[kind]=row
        ids.add(row['id'])
    require(kinds.keys()==PARENTS.keys(),'missing explicit parent evidence')
    root=kinds['build']
    require(root['seal']==seal and root['parent'] is None,'wrong build root')
    for k,parent in PARENTS.items():
        row=kinds[k]
        require(row['gen']==root['gen'],'different build generation')
        if parent:
            require(positive(row['parent']) and row['parent']==kinds[parent]['id'],'stale or crossed parent')
    def single(event):
        rows=[r for r in events if r['event']==event and r.get('map') is True and r['serial']==1]
        require(len(rows)==1,'missing or duplicate map-1 '+event)
        return rows[0]
    f,done,shown=map(single,('frame','complete','present'))
    require(not any(r['event']=='skip' and r.get('reason')=='drawable' and r['seq']<f['seq']
                    for r in events),'unresolved earlier drawable loss')
    require(f['library']==1 and f['rt'] is True and f['preview'] is False
            and f['fx'] is (f['quality']==1),'wrong map rendering path')
    ref={k:f[k] for k in ('library','serial','epoch','drawable_id','settle_epoch')}
    ref.update(frame_seq=f['seq'],program=kinds['encoded']['program'])
    require(positive(ref['program']),'unbound program')
    for kind in ('encoded','committed','complete','present'):
        row=kinds[kind]
        require(all(type(row[k]) is int and row[k]==v for k,v in ref.items()),'crossed frame, program or drawable')
    for key,cb in (('complete',done),('present',shown)):
        link=kinds[key]['callback_seq']
        require(type(link) is int and link==cb['seq'] and cb['epoch']==f['epoch'] and link>f['seq'],
                'unbound callback')
    require(shown['drawable_id']==f['drawable_id'] and shown['settle_epoch']==f['settle_epoch'],
            'presentation belongs to another drawable')
    require(type(done['status']) is int and done['status']==4 and seconds(shown['present_s']),
            'failed GPU or no actual display')
    # Only check clock order after causal identity. Never synthesize installed from ready.
    ins=kinds['installed']
    begin,end=done['gpu_start_s'],done['gpu_end_s']
    require(ins['clock']=='ca_mach_seconds' and seconds(ins['installed_s']) and seconds(begin)
            and seconds(end) and ins['installed_s']<=f['submit_s']<=begin<end<=shown['present_s']
            and begin>ins['installed_s'],'unknown, zero or contradictory clock')
    return dict(gen=root['gen'],**ref,parents={k:[v['id'],v['parent']] for k,v in kinds.items()},
                installed_s=str(ins['installed_s']),gpu_start_s=str(begin),gpu_end_s=str(end),
                presented_s=str(shown['present_s']))


def allocation(events):
    """Device allocation includes other clients of the allocator. No residency inference."""
    rows=[]
    previous=None
    for frame in events:
        if frame['event']!='frame' or frame.get('map') is not True:
            continue
        size=frame.get('allocated_bytes')
        if not positive(size):
            previous=None
            continue
        delta=None if previous is None or frame['serial']!=previous[0]+1 else size-previous[1]
        uploaded=frame.get('charged_bytes')
        rows.append(dict(serial=frame['serial'],allocated_bytes=size,delta_bytes=delta,charged_bytes=uploaded,
                         upload_without_growth=bool(delta is not None and delta<=0 and positive(uploaded))))
        previous=(frame['serial'],size)
    return rows


def analyze(root):
    root=Path(root).absolute()
    report=R.replay(root)
    meta,data,old,digest=R.archive(root)
    require(report['receipt_sha256']==digest,'archive changed')
    result=dict(run=meta['run'],receipt_sha256=digest,original_status=old['status'] if old else None,
                acceptance=False,flight_eligible=False,residency='unproven',first_map='unproven',
                clock_order='unknown',allocation=[],trace=None)
    if meta.get('protocol')!='map219-r5':
        # Retain allocation observations even if the original presentation failed.
        # Do not promote a damaged console or manufacture installation times.
        if (report['generation_bound'] and report['export']['qualified_source']
                and report['complete_callback_coverage'] and not report['issues']
                and not report['streaming']['issues'] and report['evidence']=='launch.log'):
            result['allocation']=allocation([parse(line[len(R.PREFIX):])
                for line in data['launch.log'].split(b'\n')[:-1] if line.startswith(R.PREFIX)])
        return dict(result,reason='legacy archive has no bound cause protocol')
    if not (report['generation_bound'] and report['export']['qualified_source']
            and report['complete_callback_coverage'] and not report['issues']
            and not report['streaming']['issues'] and old['handoff_confirmed'] is True):
        return dict(result,reason='original source or handoff failed')
    events=[parse(line) for line in data[R.RAW].split(b'\n')[:-1]]
    result['allocation']=allocation(events)
    try:
        trace=match(chain(data['launch.log']),meta['run'],report['resource_seal'],events)
    except R.ERRORS as exc:
        return dict(result,reason=str(exc))
    return dict(result,first_map='chain_consistent_only',clock_order='consistent_only',trace=trace)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--offline',type=Path,required=True)
    try:
        result=analyze(parser.parse_args().offline)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False))
        if result['trace'] is None:
            sys.exit(1)
    except R.ERRORS as exc:
        sys.exit('Invalid map source: '+str(exc))
